# Browser LLM Bridge

[English](README.md)

Puente entre tu navegador y la **API gratuita de Gemini**. Lanza un servidor local y abre Brave Beta; desde cualquier página web seleccionas texto, pulsas `Ctrl+Shift+X`, eliges una acción y el servidor reenvía tu petición a Gemini y te muestra la respuesta en una ventana flotante sobre la propia página.

Todo el tráfico de IA pasa por **tu** servidor local (`127.0.0.1:8000`): el navegador nunca habla directamente con Google, así que tu API key vive solo en el backend y nunca se expone al sitio web que estés visitando.

---

## ¿Cómo funciona?

Tres capas:

```
┌─────────────────────────────────────────────────────────────┐
│ CAPA 1 — Navegador (Brave Beta + userscript Tampermonkey)   │
│   Seleccionas texto → Ctrl+Shift+X → eliges acción          │
│   HTTP POST http://127.0.0.1:8000/analyze                   │
└───────────────────────────┬─────────────────────────────────┘
                            │
┌───────────────────────────▼─────────────────────────────────┐
│ CAPA 2 — Backend (FastAPI + Python async, puerto 8000)      │
│   Enruta la acción y aplica su system prompt                │
└───────────────────────────┬─────────────────────────────────┘
                            │  httpx (async)
┌───────────────────────────▼─────────────────────────────────┐
│ CAPA 3 — Gemini API (gratis, Google AI Studio)              │
│   Fallback automático a Groq si Gemini falla (opcional)     │
└─────────────────────────────────────────────────────────────┘
```

El script `launcher.ps1` orquesta todo: arranca el servidor FastAPI en segundo plano, abre Brave Beta con flags que reducen su consumo, con prioridad baja y fijado a cuatro núcleos de la CPU, y al cerrar el navegador mata el servidor y libera el puerto 8000.

### Acciones disponibles

| Acción | Qué hace |
|--------|----------|
| 📋 Resumir | Resumen técnico conservando datos numéricos |
| 🔍 Explicar código | Explica la lógica y señala bugs/mejoras |
| 📊 Extraer tabla (CSV) | Convierte el texto en un CSV limpio (validado con pandas) |
| 🐼 Generar código pandas | Genera un script de carga/procesado |
| 🔬 Detectar anomalías | Outliers, gaps temporales, inconsistencias |
| 💬 Pregunta Libre | Instrucción personalizada sobre el texto |

---

## Requisitos previos

- **Windows 10/11**
- **[Brave Beta](https://brave.com/download-beta/)** instalado en la ruta por defecto:
  `C:\Program Files\BraveSoftware\Brave-Browser-Beta\Application\brave.exe`
- **[uv](https://docs.astral.sh/uv/)** (gestor de Python) — `winget install astral-sh.uv`
- **[Node.js](https://nodejs.org/)** (solo para compilar el userscript una vez)
- Extensión **[Tampermonkey](https://www.tampermonkey.net/)** en Brave Beta
  > Violentmonkey quedó descatalogada en navegadores Chromium al eliminarse el soporte de Manifest V2. Tampermonkey (Manifest V3) es el sustituto y requiere activar **"Permitir scripts de usuario"** (ver paso 3).
- Una **API key gratuita de Gemini** → [Google AI Studio](https://aistudio.google.com/apikey)

---

## Instalación

### Opción rápida — `setup.ps1` (recomendada)

Tras clonar el repo, ejecuta el instalador automático desde la raíz del proyecto:

```powershell
git clone https://github.com/jgilar/browser-llm-bridge.git
cd browser-llm-bridge
powershell -ExecutionPolicy Bypass -File .\setup.ps1
```

`setup.ps1` hace todo de una pasada y es **idempotente** (puedes re-ejecutarlo sin miedo, en cualquier punto de la instalación):

1. Instala las dependencias de Python (`uv sync`).
2. Compila el userscript (`npm install` + `npm run build`).
3. Crea `.env` a partir de `.env.example` si aún no existe (recuerda rellenar tu `GEMINI_API_KEY`).
4. Crea el acceso directo **Browser LLM Bridge** (menú Inicio + Escritorio). Si guardas un `icon.ico` en la raíz del proyecto, lo usa como icono; si no, el acceso directo queda sin icono propio.
5. Intenta fijarlo a la barra de tareas.

> **Nota sobre la barra de tareas:** Windows 10 (1903+) y Windows 11 bloquean el anclaje programático. El script lo intenta, pero si tu sistema lo rechaza te lo indicará para que lo ancles a mano (clic derecho sobre el acceso directo → *Anclar a la barra de tareas*).

Después solo queda **instalar el userscript en Tampermonkey** (paso 3 de abajo). Si prefieres hacerlo todo manualmente, sigue los pasos detallados:

### 1. Clonar e instalar dependencias

```powershell
git clone https://github.com/jgilar/browser-llm-bridge.git
cd browser-llm-bridge
uv sync          # crea el entorno y descarga dependencias de Python
```

### 2. Configurar la API key

Copia `.env.example` a `.env` en la raíz del proyecto y rellena tu clave:

```powershell
Copy-Item .env.example .env
```

Solo `GEMINI_API_KEY` es obligatoria; las demás variables tienen valores por defecto (ver [Variables de entorno](#variables-de-entorno)).

> El servidor hace *fail-fast*: si `GEMINI_API_KEY` falta o es demasiado corta, no arranca.

### 3. Compilar e instalar el userscript

```powershell
npm install
npm run build    # genera dist/browser_llm_bridge.user.js
```

Luego, en Brave Beta:
1. Instala **[Tampermonkey](https://chromewebstore.google.com/detail/tampermonkey/dhdgffkkebhmkfjojejmpbldmpobfkfo)** desde la Chrome Web Store.
2. Ve a `brave://extensions` → tarjeta de Tampermonkey → **Detalles** → activa **"Permitir scripts de usuario"** (*Allow user scripts*). Si tu versión de Brave no muestra ese toggle, activa el **Modo desarrollador** (esquina superior derecha de `brave://extensions`). Sin esto, Tampermonkey **no inyecta ningún script** (requisito de Manifest V3).
3. Reinicia Brave.
4. Abre el panel de **Tampermonkey** → **Crear nuevo script** (o arrastra el `.user.js` a una pestaña).
5. Pega el contenido de `dist/browser_llm_bridge.user.js` y guarda.
6. La primera vez que el script llame a `127.0.0.1:8000`, Tampermonkey puede pedir confirmación cross-origin → elige **"Siempre permitir"** (la cabecera `@connect 127.0.0.1` ya viene incluida).

### 4. Crear el acceso directo (lanzador)

Este es el punto de entrada cómodo: un acceso directo que ejecuta `launcher.ps1`.

**Opción A — Automática (recomendada).** Ejecuta `setup.ps1` desde la raíz del proyecto. Crea el acceso directo en el menú Inicio y en el Escritorio, y se puede volver a ejecutar sin problema:

```powershell
powershell -ExecutionPolicy Bypass -File .\setup.ps1
```

Si quieres un icono propio, guarda un `icon.ico` en la raíz del proyecto antes de ejecutarlo.

**Opción B — Manual.**
1. Clic derecho en el Escritorio → **Nuevo → Acceso directo**.
2. En *ubicación del elemento*, pega (ajusta la ruta del proyecto):
   ```
   wscript.exe "C:\ruta\a\browser-llm-bridge\launcher.vbs"
   ```
3. Nómbralo `Browser LLM Bridge` y finaliza.
4. Opcional, si quieres un icono propio: clic derecho sobre el acceso directo → **Propiedades** → **Cambiar icono…** → elige tu archivo `.ico` → Aceptar.

---

## Uso

1. Doble clic en el acceso directo **Browser LLM Bridge**.
   - Arranca el servidor FastAPI (oculto) y abre Brave Beta.
2. Navega a cualquier página y **selecciona un fragmento de texto**.
3. Pulsa `Ctrl+Shift+X` → aparece el menú de acciones. También permite elegir entre el modelo rápido y el de mayor calidad.
4. Elige una acción → la respuesta aparece en la ventana flotante.
   - `Esc` cierra el menú o el resultado.
5. Al **cerrar Brave**, el servidor se apaga solo y se libera el puerto 8000.

> ¿Cambiaste el userscript? Vuelve a ejecutar `npm run build` y recarga el script en Tampermonkey.

---

## Desarrollo

Arrancar solo el backend (sin Brave) para probar la API:

```powershell
uv run uvicorn src.server:app --reload --port 8000
```

- Swagger UI: <http://localhost:8000/docs>
- Endpoint que usa el userscript: `POST /analyze` (devuelve la respuesta completa de una vez)
- WebSocket de streaming, que el userscript no usa: `ws://localhost:8000/ws` (tu origen tiene que estar en `ALLOWED_ORIGINS`)
- Modelos configurados: `GET /models`

Los *system prompts* de cada acción están centralizados en [`src/prompts.py`](src/prompts.py); para añadir una acción nueva basta con registrar su prompt ahí y su botón en el userscript.

---

## Variables de entorno

| Variable | Obligatoria | Por defecto | Descripción |
|----------|:-----------:|-------------|-------------|
| `GEMINI_API_KEY` | ✅ | — | Clave de Google AI Studio (>20 caracteres) |
| `MODEL_NAME_PRIMARY` | ❌ | `gemini-flash-latest` | Modelo rápido (tier "primary") |
| `MODEL_NAME_SECONDARY` | ❌ | `gemini-pro-latest` | Modelo de mayor calidad (tier "secondary") |
| `GROQ_API_KEY` | ❌ | — | Habilita el fallback a Groq si Gemini falla |
| `MODEL_NAME_FALLBACK` | ❌ | `openai/gpt-oss-120b` | Modelo de Groq para el fallback |
| `GEMINI_TIMEOUT` | ❌ | `120` | Timeout por petición (segundos) |
| `ALLOWED_ORIGINS` | ❌ | — | Orígenes web que pueden llamar al servidor (HTTP y WebSocket), separados por comas. Vacío significa ninguno; el userscript no lo necesita |

---

## Notas

- La API key nunca llega al navegador: vive solo en el backend y se enmascara en los logs/errores.
- `launcher.ps1` aplica a Brave prioridad `BelowNormal` y lo fija a los cuatro últimos núcleos lógicos. La máscara se calcula a partir de los núcleos detectados (`61440`, núcleos 12–15, en una CPU de 16 hilos). Si Brave ya estaba abierto, no se aplica ninguna de las dos cosas.
- El servidor escucha solo en `127.0.0.1` y las páginas web no pueden llamarlo: las peticiones HTTP de otro origen no pasan la comprobación de CORS, y las conexiones WebSocket se rechazan salvo que su origen esté en `ALLOWED_ORIGINS`. Al userscript no le afecta, porque sus peticiones salen de la extensión y no de la página.
- El hook `pre-commit` (`.githooks/pre-commit`) bloquea el uso de la librería síncrona `requests` para no bloquear el *event loop*: usa siempre `httpx`.
</content>
</invoke>

---

## Licencia

MIT. Consulta [LICENSE](LICENSE).
