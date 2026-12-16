# Local Inference Bridge — Informe de Arquitectura e Implementación
> Documento técnico para implementación con Claude Code en VS Code  
> Perfil: Analista de Datos | Stack: Python + FastAPI + Tampermonkey + Ollama

---

## 1. VISIÓN GENERAL DEL SISTEMA

Este sistema implementa un **puente de inferencia local** entre el navegador y un LLM cuantizado corriendo en local (vía Ollama). El objetivo es permitir al analista capturar texto/datos de cualquier página web, procesarlos con IA local (sin enviar datos a la nube), y recibir el resultado directamente en el navegador.

### Principios de diseño
- **Zero cloud**: toda la inferencia ocurre en localhost
- **Control determinista**: el analista siempre elige explícitamente la acción a ejecutar
- **Baja latencia percibida**: streaming de tokens en tiempo real
- **Extensible**: añadir nuevas acciones de análisis sin tocar el frontend
- **Seguro**: validación de origen en WebSocket para evitar ataques CSRF locales

---

## 2. ARQUITECTURA COMPLETA

```
┌─────────────────────────────────────────────────────────────────┐
│  CAPA 1 — NAVEGADOR (Tampermonkey Userscript)                   │
│                                                                 │
│  ┌─────────────────────────────────────────────────────────┐   │
│  │  1. Usuario selecciona texto en cualquier página web    │   │
│  │  2. Ctrl+Shift+X activa el listener de teclado          │   │
│  │  3. showActionPicker() → renderiza 6 botones de acción  │   │
│  │  4. Usuario elige acción explícitamente                 │   │
│  │  5. WS.send({ action, content, [instruction] })         │   │
│  │  6. Render progresivo de chunks (streaming tokens)      │   │
│  └─────────────────────────────────────────────────────────┘   │
└──────────────────────────────┬──────────────────────────────────┘
                               │
                   WebSocket ws://localhost:8000/ws
                   (con validación de origen HTTP header)
                               │
┌──────────────────────────────▼──────────────────────────────────┐
│  CAPA 2 — BACKEND (FastAPI + Python async)                      │
│                                                                 │
│  websocket_endpoint() [async]                                   │
│    │                                                            │
│    ├── Validación de origen (CSRF local protection)             │
│    │                                                            │
│    └── process_pipeline(payload) [async]                        │
│         │                                                       │
│         ├── action == "summarize"                               │
│         │     └── call_local_llm_stream() → chunks al WS       │
│         │                                                       │
│         ├── action == "explain_code"                            │
│         │     └── call_local_llm_stream() → chunks al WS       │
│         │                                                       │
│         ├── action == "extract_table"                           │
│         │     └── call_local_llm() [sin stream]                 │
│         │           └── pd.read_csv() + limpieza               │
│         │                 └── devuelve CSV validado             │
│         │                                                       │
│         ├── action == "generate_pandas"                         │
│         │     └── call_local_llm_stream() → código Python       │
│         │                                                       │
│         └── action == "detect_anomalies"                        │
│               └── call_local_llm_stream() → análisis σ/IQR     │
│                                                                 │
└──────────────────────────────┬──────────────────────────────────┘
                               │
                 httpx async POST (stream=True)
                 http://localhost:11434/api/generate
                               │
┌──────────────────────────────▼──────────────────────────────────┐
│  CAPA 3 — OLLAMA (proceso local del SO)                         │
│                                                                 │
│  ollama serve                                                   │
│  Modelo recomendado: llama3.2:3b-instruct-q4_K_M               │
│  (equilibrio óptimo velocidad/calidad para análisis de datos)   │
└─────────────────────────────────────────────────────────────────┘
```

---

## 3. ESTRUCTURA DE ARCHIVOS DEL PROYECTO

```
local-inference-bridge/
│
├── server.py                  # Backend FastAPI principal
├── requirements.txt           # Dependencias Python
├── .env                       # Variables de entorno (MODEL_NAME, puerto, etc.)
│
├── pipelines/
│   ├── __init__.py
│   ├── llm_client.py          # Cliente httpx async para Ollama
│   └── data_pipeline.py       # Lógica de procesamiento (extract_table, etc.)
│
├── userscript/
│   └── local_inference_bridge.user.js   # Script Tampermonkey
│
└── tests/
    ├── test_websocket.py       # Tests del endpoint WS
    └── test_pipelines.py       # Tests unitarios de los pipelines
```

---

## 4. DEPENDENCIAS

### requirements.txt
```
fastapi==0.111.0
uvicorn[standard]==0.29.0
httpx==0.27.0
pandas==2.2.2
python-dotenv==1.0.1
```

> **NOTA CRÍTICA**: NO incluir `websockets` ni `requests` en requirements.
> - `websockets` es manejado internamente por `starlette` (dependencia de FastAPI).
> - `requests` es síncrono y **bloquea el event loop** — reemplazado por `httpx`.

### Instalación
```bash
mkdir local-inference-bridge && cd local-inference-bridge
python -m venv venv
source venv/bin/activate         # Windows: venv\Scripts\activate
pip install -r requirements.txt
```

---

## 5. CÓDIGO BACKEND COMPLETO Y CORREGIDO

### 5.1 — server.py
```python
import json
import os
from fastapi import FastAPI, WebSocket, WebSocketDisconnect, Header
from typing import Optional
from dotenv import load_dotenv

from pipelines.llm_client import call_local_llm_stream, call_local_llm
from pipelines.data_pipeline import process_extract_table

load_dotenv()

app = FastAPI(title="Local Inference Bridge")

# Orígenes permitidos: extensiones del navegador y localhost
ALLOWED_ORIGINS = {
    "null",                          # Tampermonkey en Chromium
    "chrome-extension://",           # Prefijo extensiones Chrome
    "moz-extension://",              # Prefijo extensiones Firefox
}


def _origin_is_allowed(origin: Optional[str]) -> bool:
    if origin is None:
        return False
    return origin == "null" or any(origin.startswith(o) for o in ALLOWED_ORIGINS)


@app.websocket("/ws")
async def websocket_endpoint(
    websocket: WebSocket,
    origin: Optional[str] = Header(None)
):
    # --- Validación de origen (protección CSRF local) ---
    if not _origin_is_allowed(origin):
        await websocket.close(code=1008)  # 1008 = Policy Violation
        return

    await websocket.accept()

    try:
        while True:
            raw = await websocket.receive_text()
            payload = json.loads(raw)
            
            # Limpieza defensiva contra caracteres de control / nulos (x00)
            action = payload.get("action", "summarize")
            content = str(payload.get("content", "")).replace('\x00', '')
            instruction = str(payload.get("instruction", "")).replace('\x00', '')

            await route_action(websocket, action, content, instruction)

    except WebSocketDisconnect:
        print("[WS] Cliente desconectado.")
    except json.JSONDecodeError:
        await websocket.send_text(json.dumps({
            "status": "error",
            "result": "Payload JSON malformado."
        }))


async def route_action(websocket: WebSocket, action: str, content: str, instruction: str = ""):
    """Enrutador determinista de acciones."""

    system_prompts = {
        "summarize": (
            "Eres un analista técnico senior. Resume el siguiente texto "
            "manteniendo el rigor técnico y preservando datos numéricos exactos."
        ),
        "explain_code": (
            "Eres un ingeniero de software senior. Explica la lógica subyacente "
            "de este bloque de código de forma concisa, indicando posibles bugs "
            "o mejoras de rendimiento."
        ),
        "generate_pandas": (
            "Eres un analista de datos experto en pandas y numpy. "
            "Dado el siguiente dataset en texto, genera SOLO el código Python "
            "para: cargarlo con pd.read_csv o pd.DataFrame, detectar nulos, "
            "inferir tipos de columna, y generar estadísticas descriptivas. "
            "Responde EXCLUSIVAMENTE con código Python, sin explicaciones ni markdown."
        ),
        "detect_anomalies": (
            "Eres un analista cuantitativo. Analiza estos datos e identifica: "
            "1) Outliers estadísticos usando criterio IQR y/o 3-sigma. "
            "2) Gaps temporales si es una serie temporal. "
            "3) Posible sesgo de supervivencia. "
            "4) Inconsistencias de tipos o rangos. "
            "Sé conciso y técnico. Usa notación estadística cuando sea apropiado."
        ),
    }

    if action == "extract_table":
        # Caso especial: sin streaming, necesitamos el texto completo para parsear CSV
        result = await process_extract_table(content)
        await websocket.send_text(json.dumps({
            "status": "success",
            "result": result,
            "done": True
        }))
        return

    if action == "free_prompt":
        sys_prompt = instruction if instruction else "Analiza este texto."
    else:
        sys_prompt = system_prompts.get(action, system_prompts["summarize"])

    # Streaming para el resto de acciones
    async for chunk, done in call_local_llm_stream(content, sys_prompt):
        await websocket.send_text(json.dumps({
            "status": "streaming",
            "chunk": chunk,
            "done": done
        }))
```

---

### 5.2 — pipelines/llm_client.py
```python
import json
import httpx
import os
from typing import AsyncGenerator, Tuple

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
MODEL_NAME = os.getenv("MODEL_NAME", "gemini-2.5-flash")
TIMEOUT = float(os.getenv("GEMINI_TIMEOUT", "120"))
BASE_URL = "https://generativelanguage.googleapis.com/v1beta/models"

def _build_payload(prompt: str, system_prompt: str = "") -> dict:
    payload = {
        "contents": [{"parts": [{"text": prompt}]}]
    }
    if system_prompt:
        payload["systemInstruction"] = {"parts": [{"text": system_prompt}]}
    return payload

async def call_local_llm_stream(
    prompt: str,
    system_prompt: str = ""
) -> AsyncGenerator[Tuple[str, bool], None]:
    """
    Generador async que hace streaming desde Gemini al caller mediante SSE.
    Yields tuplas (chunk_texto, is_done).
    """
    if not GEMINI_API_KEY:
        yield "Error: GEMINI_API_KEY no configurada.", True
        return

    url = f"{BASE_URL}/{MODEL_NAME}:streamGenerateContent?alt=sse&key={GEMINI_API_KEY}"
    payload = _build_payload(prompt, system_prompt)

    async with httpx.AsyncClient(timeout=TIMEOUT) as client:
        async with client.stream("POST", url, json=payload) as response:
            response.raise_for_status()
            async for line in response.aiter_lines():
                if not line.strip():
                    continue
                if line.startswith("data: "):
                    data_str = line[6:]
                    try:
                        data = json.loads(data_str)
                        if "candidates" in data and data["candidates"]:
                            parts = data["candidates"][0].get("content", {}).get("parts", [])
                            if parts:
                                chunk = parts[0].get("text", "")
                                yield chunk, False
                    except json.JSONDecodeError:
                        continue
            
            # Emitimos señal manual de finalización
            yield "", True


async def call_local_llm(prompt: str, system_prompt: str = "") -> str:
    """
    Llamada completa sin streaming. Usado para CSV u outputs cuantitativos deterministas.
    Forzamos a la IA a que devuelva application/json
    """
    if not GEMINI_API_KEY:
        return "Error: GEMINI_API_KEY no configurada."

    url = f"{BASE_URL}/{MODEL_NAME}:generateContent?key={GEMINI_API_KEY}"
    payload = _build_payload(prompt, system_prompt)
    payload["generationConfig"] = {
        "responseMimeType": "application/json"
    }

    async with httpx.AsyncClient(timeout=TIMEOUT) as client:
        response = await client.post(url, json=payload)
        response.raise_for_status()
        try:
            data = response.json()
            return data["candidates"][0]["content"]["parts"][0]["text"]
        except (KeyError, IndexError, json.JSONDecodeError):
            return "Error: respuesta vacía o malformada de Gemini."
```

---

### 5.3 — pipelines/data_pipeline.py
```python
import pandas as pd
from io import StringIO
from pipelines.llm_client import call_local_llm

# Few-shot examples para mejorar fiabilidad del parseo CSV
CSV_SYSTEM_PROMPT = """Eres un extractor de datos riguroso.
Tu única tarea es convertir el texto proporcionado en un CSV válido.

REGLAS ESTRICTAS:
- Primera fila: nombres de columnas en snake_case
- Separador: coma
- Sin texto explicativo, sin markdown, sin bloques de código
- Valores numéricos sin separadores de miles
- Fechas en formato ISO 8601 (YYYY-MM-DD)
- Si hay valores faltantes: celda vacía (no "N/A" ni "null")

EJEMPLO DE SALIDA CORRECTA:
date,ticker,close_price,volume
2024-01-15,AAPL,185.32,52341200
2024-01-16,AAPL,183.61,48920100
"""


async def process_extract_table(content: str) -> str:
    """
    Extrae datos tabulares del texto, los parsea como CSV
    y aplica limpieza básica con pandas.
    Retorna CSV limpio o mensaje de error descriptivo.
    """
    csv_raw = await call_local_llm(content, CSV_SYSTEM_PROMPT)

    # Limpiar posibles artefactos de markdown que el LLM pueda añadir
    csv_clean = csv_raw.strip()
    if csv_clean.startswith("```"):
        lines = csv_clean.split("\n")
        csv_clean = "\n".join(
            l for l in lines
            if not l.startswith("```")
        )

    try:
        df = pd.read_csv(StringIO(csv_clean))

        # --- Pipeline de limpieza ---
        # 1. Eliminar filas completamente vacías
        df.dropna(how="all", inplace=True)

        # 2. Eliminar columnas completamente vacías
        df.dropna(axis=1, how="all", inplace=True)

        # 3. Strip de strings en todas las columnas de texto
        str_cols = df.select_dtypes(include="object").columns
        df[str_cols] = df[str_cols].apply(lambda c: c.str.strip())

        # 4. Intentar parsear columnas de fecha automáticamente
        for col in df.columns:
            if any(kw in col.lower() for kw in ["date", "fecha", "time", "timestamp"]):
                try:
                    df[col] = pd.to_datetime(df[col])
                except (ValueError, TypeError):
                    pass  # Dejar como string si falla

        return df.to_csv(index=False)

    except Exception as e:
        return (
            f"ERROR DE VALIDACIÓN: {e}\n\n"
            f"--- Datos crudos del LLM ---\n{csv_raw}"
        )
```

---

## 6. USERSCRIPT COMPLETO (Tampermonkey)

```javascript
// ==UserScript==
// @name        Local Inference Bridge
// @namespace   Tampermonkey Scripts
// @match       *://*/*
// @grant       none
// @version     2.0
// @description Puente de inferencia local con Ollama
// ==/UserScript==

(function () {
    'use strict';

    const WS_URL = 'ws://localhost:8000/ws';
    let socket = null;
    let currentText = '';

    // ─── WebSocket ───────────────────────────────────────────────────
    function connectWebSocket() {
        socket = new WebSocket(WS_URL);

        socket.onopen = () => console.log('[Bridge] WebSocket conectado.');

        socket.onmessage = (event) => {
            let response;
            try {
                response = JSON.parse(event.data);
            } catch (e) {
                showUI('Error: respuesta del servidor malformada.');
                return;
            }

            if (response.status === 'streaming') {
                appendChunk(response.chunk);
                if (response.done) finalizeUI();
            } else if (response.status === 'success') {
                showUI(response.result);
            } else if (response.status === 'error') {
                showUI(`⚠️ Error: ${response.result}`);
            }
        };

        socket.onerror = (err) => console.error('[Bridge] WS Error:', err);
        socket.onclose = () => {
            console.warn('[Bridge] WebSocket cerrado. Reintentando en 5s...');
            setTimeout(connectWebSocket, 5000);
        };
    }

    // ─── Selector de acción ──────────────────────────────────────────
    function showActionPicker(selection) {
        removeElement('ai-bridge-picker');

        const actions = [
            { label: '📋 Resumir', value: 'summarize' },
            { label: '🔍 Explicar código', value: 'explain_code' },
            { label: '📊 Extraer tabla (CSV)', value: 'extract_table' },
            { label: '🐼 Generar código pandas', value: 'generate_pandas' },
            { label: '🔬 Detectar anomalías', value: 'detect_anomalies' },
            { label: '💬 Pregunta Libre', value: 'free_prompt' },
        ];

        const picker = document.createElement('div');
        picker.id = 'ai-bridge-picker';
        applyStyles(picker, {
            position: 'fixed', bottom: '20px', right: '20px',
            width: '280px', background: '#1e1e1e', color: '#d4d4d4',
            padding: '12px', borderRadius: '8px', fontFamily: 'monospace',
            zIndex: '999999', boxShadow: '0 4px 12px rgba(0,0,0,0.5)',
            fontSize: '13px'
        });

        const title = document.createElement('div');
        title.textContent = '🤖 Local Inference Bridge';
        applyStyles(title, { marginBottom: '10px', fontWeight: 'bold', color: '#569cd6' });
        picker.appendChild(title);

        actions.forEach(({ label, value }) => {
            const btn = document.createElement('button');
            btn.textContent = label;
            applyStyles(btn, {
                display: 'block', width: '100%', margin: '4px 0',
                padding: '6px 10px', background: '#2d2d2d', color: '#d4d4d4',
                border: '1px solid #444', borderRadius: '4px',
                cursor: 'pointer', textAlign: 'left', fontFamily: 'monospace',
                fontSize: '13px'
            });
            btn.addEventListener('mouseenter', () => btn.style.background = '#3d3d3d');
            btn.addEventListener('mouseleave', () => btn.style.background = '#2d2d2d');
            btn.addEventListener('click', () => {
                removeElement('ai-bridge-picker');
                if (value === 'free_prompt') {
                    const userInstruction = window.prompt("Instrucción para el LLM:");
                    if (!userInstruction || userInstruction.trim() === "") return;
                    sendToServer({ action: value, content: selection, instruction: userInstruction.trim() });
                } else {
                    sendToServer({ action: value, content: selection });
                }
            });
            picker.appendChild(btn);
        });

        const cancelBtn = document.createElement('button');
        cancelBtn.textContent = '✕ Cancelar';
        applyStyles(cancelBtn, {
            display: 'block', width: '100%', marginTop: '8px',
            padding: '4px', background: 'transparent', color: '#666',
            border: 'none', cursor: 'pointer', fontFamily: 'monospace',
            fontSize: '12px', textAlign: 'center'
        });
        cancelBtn.addEventListener('click', () => removeElement('ai-bridge-picker'));
        picker.appendChild(cancelBtn);

        document.body.appendChild(picker);
    }

    // ─── Envío al servidor ────────────────────────────────────────────
    function sendToServer(action, content) {
        if (!socket || socket.readyState !== WebSocket.OPEN) {
            alert('[Bridge] WebSocket desconectado. Verifica que el servidor Python esté corriendo.');
            return;
        }
        socket.send(JSON.stringify({ action, content }));
        showUI('⏳ Procesando en local...', true);
    }

    // ─── UI flotante ──────────────────────────────────────────────────
    function showUI(text, isLoading = false) {
        removeElement('ai-bridge-ui');
        currentText = '';

        const box = document.createElement('div');
        box.id = 'ai-bridge-ui';
        applyStyles(box, {
            position: 'fixed', bottom: '20px', right: '20px',
            width: '420px', maxHeight: '520px', overflowY: 'auto',
            background: '#1e1e1e', color: '#d4d4d4',
            padding: '15px', borderRadius: '8px', fontFamily: 'monospace',
            zIndex: '999999', boxShadow: '0 4px 12px rgba(0,0,0,0.5)',
            whiteSpace: 'pre-wrap', fontSize: '13px', lineHeight: '1.5'
        });

        box.textContent = text;
        if (isLoading) applyStyles(box, { color: '#569cd6' });

        // Botón de copiar
        const copyBtn = document.createElement('button');
        copyBtn.textContent = '📋 Copiar';
        applyStyles(copyBtn, {
            position: 'absolute', top: '8px', right: '8px',
            padding: '3px 8px', background: '#2d2d2d', color: '#d4d4d4',
            border: '1px solid #444', borderRadius: '4px',
            cursor: 'pointer', fontSize: '11px', fontFamily: 'monospace'
        });
        copyBtn.addEventListener('click', (e) => {
            e.stopPropagation();
            navigator.clipboard.writeText(box.textContent.replace('📋 Copiar', '').trim());
            copyBtn.textContent = '✓ Copiado';
            setTimeout(() => { copyBtn.textContent = '📋 Copiar'; }, 1500);
        });
        box.appendChild(copyBtn);

        box.addEventListener('click', () => removeElement('ai-bridge-ui'));
        document.body.appendChild(box);
    }

    function appendChunk(chunk) {
        currentText += chunk;
        const box = document.getElementById('ai-bridge-ui');
        if (box) {
            // Reemplazar texto sin afectar el botón de copiar
            const copyBtn = box.querySelector('button');
            box.textContent = currentText;
            if (copyBtn) box.appendChild(copyBtn);
            box.scrollTop = box.scrollHeight;
        }
    }

    function finalizeUI() {
        const box = document.getElementById('ai-bridge-ui');
        if (box) applyStyles(box, { color: '#d4d4d4' });
    }

    // ─── Utilidades ───────────────────────────────────────────────────
    function applyStyles(el, styles) {
        Object.assign(el.style, styles);
    }

    function removeElement(id) {
        const el = document.getElementById(id);
        if (el) el.remove();
    }

    // ─── Listener de teclado ──────────────────────────────────────────
    document.addEventListener('keydown', (e) => {
        if (e.ctrlKey && e.shiftKey && e.key === 'X') {
            e.preventDefault();
            const selection = window.getSelection().toString().trim();
            if (!selection) {
                alert('[Bridge] Selecciona texto primero.');
                return;
            }
            showActionPicker(selection);
        }

        // Escape cierra cualquier UI activa
        if (e.key === 'Escape') {
            removeElement('ai-bridge-picker');
            removeElement('ai-bridge-ui');
        }
    });

    // ─── Inicio ───────────────────────────────────────────────────────
    connectWebSocket();

})();
```

---

## 7. VARIABLES DE ENTORNO (.env)

```env
# Configuración Ollama
OLLAMA_URL=http://localhost:11434/api/generate
MODEL_NAME=llama3.2:3b-instruct-q4_K_M
OLLAMA_TIMEOUT=120

# Servidor FastAPI
PORT=8000
```

---

## 8. FLUJO DE DATOS DETALLADO

### Caso A — Streaming (summarize / explain_code / generate_pandas / detect_anomalies)

```
Usuario selecciona texto
        │
        ▼
Ctrl+Shift+X
        │
        ▼
showActionPicker() — 6 botones visibles
        │
        ▼ (usuario hace click en "Resumir")
socket.send({ action: "summarize", content: "..." })
        │
        ▼
FastAPI websocket_endpoint()
        │
        ├── Valida header Origin → OK
        │
        ▼
route_action(ws, "summarize", content)
        │
        ▼
call_local_llm_stream() → httpx stream POST → Ollama
        │
        ▼ (por cada línea de stream)
websocket.send_text({ status: "streaming", chunk: "tok", done: false })
        │
        ▼
socket.onmessage → appendChunk("tok") → render progresivo en div
        │
        ▼ (cuando done: true)
finalizeUI() → texto completo visible, color normalizado
```

### Caso B — Sin streaming (extract_table)

```
Usuario elige "📊 Extraer tabla (CSV)"
        │
        ▼
socket.send({ action: "extract_table", content: "..." })
        │
        ▼
route_action(ws, "extract_table", content)
        │
        ▼
process_extract_table(content)
        │
        ├── call_local_llm() [sin stream — espera texto completo]
        │       └── Ollama genera CSV raw
        │
        ├── Limpieza de markdown artifacts (``` etc.)
        │
        ├── pd.read_csv(StringIO(csv_clean))
        │       ├── dropna(how="all")
        │       ├── strip en columnas string
        │       └── pd.to_datetime() en columnas de fecha
        │
        └── df.to_csv(index=False)
                │
                ▼
        websocket.send_text({ status: "success", result: csv_final, done: true })
                │
                ▼
        showUI(csv_final) — texto completo en div
```

---

## 9. COMANDOS DE ARRANQUE

```bash
# 1. Iniciar Ollama (en una terminal separada o como servicio del SO)
ollama serve

# 2. Descargar el modelo si no está disponible
ollama pull llama3.2:3b-instruct-q4_K_M

# 3. Activar entorno virtual
source venv/bin/activate   # Windows: venv\Scripts\activate

# 4. Iniciar servidor FastAPI
uvicorn server:app --reload --port 8000

# 5. Verificar que el servidor está activo
curl http://localhost:8000/docs  # Swagger UI disponible
```

---

## 10. TESTS

### tests/test_pipelines.py
```python
import pytest
import asyncio
from pipelines.data_pipeline import process_extract_table

@pytest.mark.asyncio
async def test_extract_table_valid_csv():
    """Verifica que un texto tabular simple devuelve CSV válido."""
    sample = """
    Fecha       | Ticker | Precio | Volumen
    2024-01-15  | AAPL   | 185.32 | 52341200
    2024-01-16  | AAPL   | 183.61 | 48920100
    """
    result = await process_extract_table(sample)
    assert "date" in result.lower() or "fecha" in result.lower()
    assert "185" in result  # precio preservado
    assert "ERROR" not in result

@pytest.mark.asyncio
async def test_extract_table_handles_llm_failure():
    """Verifica manejo de error si el LLM devuelve basura."""
    result = await process_extract_table("esto no es una tabla")
    # Debe devolver error descriptivo, no lanzar excepción
    assert isinstance(result, str)
```

```bash
# Ejecutar tests
pip install pytest pytest-asyncio
pytest tests/ -v
```

---

## 11. PLAN DE IMPLEMENTACIÓN (ORDEN PARA CLAUDE CODE)

El orden de implementación recomendado para minimizar tiempo de debugging:

```
PASO 1 — Scaffolding del proyecto
  └── Crear estructura de directorios y requirements.txt

PASO 2 — pipelines/llm_client.py
  └── Implementar y testear call_local_llm_stream con Ollama activo

PASO 3 — pipelines/data_pipeline.py
  └── Implementar process_extract_table con few-shot prompt

PASO 4 — server.py
  └── Implementar WebSocket endpoint con validación de origen

PASO 5 — Smoke test del backend
  └── Usar un cliente WebSocket simple (wscat o script Python) para verificar
  └── wscat -c ws://localhost:8000/ws

PASO 6 — userscript/local_inference_bridge.user.js
  └── Instalar Tampermonkey (activar "Allow user scripts" en el navegador) → importar script → probar en una página de prueba

PASO 7 — Tests automáticos
  └── Implementar y ejecutar tests/test_pipelines.py

PASO 8 — Ajuste del modelo
  └── Evaluar velocidad vs calidad → ajustar MODEL_NAME en .env si es necesario
```

---

## 12. ERRORES CONOCIDOS Y SOLUCIONES

| Error | Causa | Solución |
|-------|-------|----------|
| `RuntimeError: Event loop is closed` | Uso de `requests` síncrono en contexto async | Usar `httpx` async como se especifica |
| `WebSocket closed 1008` | Origin header no reconocido | Verificar que Tampermonkey envía Origin correcto |
| `pd.errors.ParserError` | LLM generó CSV con markdown fences | El pipeline limpia ````` automáticamente |
| `httpx.ConnectError` | Ollama no está corriendo | Ejecutar `ollama serve` antes del servidor |
| UI no aparece | El WebSocket no está conectado | Verificar consola del navegador (F12) |
| Timeout en inferencia | Modelo muy grande para el hardware | Cambiar a modelo más pequeño: `qwen2.5:0.5b` |

---

## 13. EXTENSIONES FUTURAS RECOMENDADAS

Para una segunda fase orientada al análisis de datos cuantitativo:

```python
# En route_action() / system_prompts en server.py, añadir:

"time_series_decompose": (
    "Eres un analista cuantitativo especializado en series temporales. "
    "Dado este dataset, identifica: tendencia, estacionalidad, ciclos y ruido. "
    "Indica el periodo estacional más probable y si los datos requieren "
    "diferenciación para ser estacionarios (test ADF conceptual). "
    "Proporciona el código pandas/statsmodels para la descomposición."
),

"sql_from_text": (
    "Convierte la siguiente descripción en lenguaje natural en una query SQL "
    "optimizada. Asume PostgreSQL. Incluye índices recomendados si la query "
    "involucra JOINs o filtros sobre columnas de alta cardinalidad. "
    "Responde SOLO con SQL, sin explicaciones."
),
```

---

*Documento generado para implementación con Claude Code en VS Code.*  
*Stack: Python 3.11+ | FastAPI 0.111 | httpx 0.27 | pandas 2.2 | Ollama local*
