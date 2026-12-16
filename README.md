# NavegadorIA — Local Inference Bridge

Puente entre tu navegador y la **API gratuita de Gemini**. Lanza un servidor local y abre Brave Beta; desde cualquier página web seleccionas texto, pulsas `Ctrl+Shift+X`, eliges una acción y el servidor reenvía tu petición a Gemini, devolviéndote la respuesta en streaming dentro de una ventana flotante sobre la propia página.

Todo el tráfico de IA pasa por **tu** servidor local (`localhost:8000`): el navegador nunca habla directamente con Google, así que tu API key vive solo en el backend y nunca se expone al sitio web que estés visitando.

---

## ¿Cómo funciona?

Tres capas:

```
┌─────────────────────────────────────────────────────────────┐
│ CAPA 1 — Navegador (Brave Beta + userscript Tampermonkey)   │
│   Seleccionas texto → Ctrl+Shift+X → eliges acción           │
│   WebSocket ws://localhost:8000/ws                           │
└───────────────────────────┬─────────────────────────────────┘
                            │
┌───────────────────────────▼─────────────────────────────────┐
│ CAPA 2 — Backend (FastAPI + Python async, puerto 8000)      │
│   Enruta la acción, aplica el system prompt y hace streaming │
└───────────────────────────┬─────────────────────────────────┘
                            │  httpx async (SSE)
┌───────────────────────────▼─────────────────────────────────┐
│ CAPA 3 — Gemini API (gratis, Google AI Studio)              │
│   Fallback automático a Groq si Gemini falla (opcional)     │
└─────────────────────────────────────────────────────────────┘
```

El script `launcher.ps1` orquesta todo: arranca el servidor FastAPI en segundo plano, abre Brave Beta (con flags de bajo consumo y afinidad de CPU), y al cerrar el navegador mata el servidor y libera el puerto 8000.

### Acciones disponibles

| Acción | Qué hace |
|--------|----------|
| 📋 Resumir | Resumen técnico conservando datos numéricos |
| 🔍 Explicar código | Explica la lógica y señala bugs/mejoras |
| 📊 Extraer tabla (CSV) | Convierte el texto en un CSV limpio (validado con pandas) |
| 🐼 Generar código pandas | Genera un script de carga/procesado |
| 🔬 Detectar anomalías | Outliers, gaps temporales, inconsistencias |
| 💬 Pregunta libre | Instrucción personalizada sobre el texto |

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

Tras clonar el repo y crear tu `.env`, ejecuta el instalador automático desde la raíz del proyecto:

```powershell
git clone git@github.com:jaizu23/NavegadorIA.git
cd NavegadorIA
powershell -ExecutionPolicy Bypass -File .\setup.ps1
```

`setup.ps1` hace todo de una pasada y es **idempotente** (puedes re-ejecutarlo sin miedo, en cualquier punto de la instalación):

1. Instala las dependencias de Python (`uv sync`).
2. Compila el userscript (`npm install` + `npm run build`).
3. Crea `.env` a partir de `.env.example` si aún no existe (recuerda rellenar tu `GEMINI_API_KEY`).
4. Crea el acceso directo **NavegadorIA** (menú Inicio + Escritorio) con el icono de Brave Beta.
5. Intenta fijarlo a la barra de tareas.

> **Nota sobre la barra de tareas:** Windows 10 (1903+) y Windows 11 bloquean el anclaje programático. El script lo intenta, pero si tu sistema lo rechaza te lo indicará para que lo ancles a mano (clic derecho sobre el acceso directo → *Anclar a la barra de tareas*).

Después solo queda **instalar el userscript en Tampermonkey** (paso 3 de abajo). Si prefieres hacerlo todo manualmente, sigue los pasos detallados:

### 1. Clonar e instalar dependencias

```powershell
git clone git@github.com:jaizu23/NavegadorIA.git
cd NavegadorIA
uv sync          # crea el entorno y descarga dependencias de Python
```

### 2. Configurar la API key

Crea un archivo `.env` en la raíz del proyecto:

```env
# Obligatorio — tu clave de Google AI Studio (debe tener más de 20 caracteres)
GEMINI_API_KEY=tu_clave_aqui

# Modelos (opcional, estos son los valores por defecto)
MODEL_NAME_PRIMARY=gemini-3.5-flash
MODEL_NAME_SECONDARY=gemini-3.1-pro

# Fallback opcional a Groq si Gemini falla
GROQ_API_KEY=
MODEL_NAME_FALLBACK=llama-3.3-70b-versatile

# Tiempo máximo de espera por petición (segundos)
GEMINI_TIMEOUT=120
```

> El servidor hace *fail-fast*: si `GEMINI_API_KEY` falta o es demasiado corta, no arranca.

### 3. Compilar e instalar el userscript

```powershell
npm install
npm run build    # genera dist/local_inference_bridge.user.js
```

Luego, en Brave Beta:
1. Instala **[Tampermonkey](https://chromewebstore.google.com/detail/tampermonkey/dhdgffkkebhmkfjojejmpbldmpobfkfo)** desde la Chrome Web Store.
2. Ve a `brave://extensions` → tarjeta de Tampermonkey → **Detalles** → activa **"Permitir scripts de usuario"** (*Allow user scripts*). Si tu versión de Brave no muestra ese toggle, activa el **Modo desarrollador** (esquina superior derecha de `brave://extensions`). Sin esto, Tampermonkey **no inyecta ningún script** (requisito de Manifest V3).
3. Reinicia Brave.
4. Abre el panel de **Tampermonkey** → **Crear nuevo script** (o arrastra el `.user.js` a una pestaña).
5. Pega el contenido de `dist/local_inference_bridge.user.js` y guarda.
6. La primera vez que el script llame a `127.0.0.1:8000`, Tampermonkey puede pedir confirmación cross-origin → elige **"Siempre permitir"** (la cabecera `@connect 127.0.0.1` ya viene incluida).

### 4. Crear el acceso directo (lanzador con icono de Brave Beta)

Este es el punto de entrada cómodo: un acceso directo que ejecuta `launcher.ps1` y luce el icono de Brave Beta.

**Opción A — Automática (recomendada).** Ejecuta esto una vez desde la raíz del proyecto en PowerShell; crea `NavegadorIA.lnk` en tu Escritorio:

```powershell
$proj    = (Get-Location).Path
$brave   = "C:\Program Files\BraveSoftware\Brave-Browser-Beta\Application\brave.exe"
$lnkPath = "$env:USERPROFILE\Desktop\NavegadorIA.lnk"

$shell = New-Object -ComObject WScript.Shell
$lnk = $shell.CreateShortcut($lnkPath)
$lnk.TargetPath       = "$env:SystemRoot\System32\wscript.exe"
$lnk.Arguments        = "`"$proj\launcher.vbs`""
$lnk.WorkingDirectory = $proj
$lnk.IconLocation     = "$brave,0"          # icono de Brave Beta
# Alternativa si prefieres el .ico incluido en el repo:
# $lnk.IconLocation   = "$proj\Brave_logo.ico"
$lnk.Description      = "Lanza NavegadorIA (servidor local + Brave Beta)"
$lnk.Save()

Write-Host "✅ Acceso directo creado en: $lnkPath"
```

**Opción B — Manual.**
1. Clic derecho en el Escritorio → **Nuevo → Acceso directo**.
2. En *ubicación del elemento*, pega (ajusta la ruta del proyecto):
   ```
   wscript.exe "D:\Personal\Proyectos\NavegadorIA\launcher.vbs"
   ```
3. Nómbralo `NavegadorIA` y finaliza.
4. Clic derecho sobre el acceso directo → **Propiedades** → **Cambiar icono…** → busca:
   `C:\Program Files\BraveSoftware\Brave-Browser-Beta\Application\brave.exe`
   (o el `Brave_logo.ico` de este repo) → Aceptar.

---

## Uso

1. Doble clic en el acceso directo **NavegadorIA**.
   - Arranca el servidor FastAPI (oculto) y abre Brave Beta.
2. Navega a cualquier página y **selecciona un fragmento de texto**.
3. Pulsa `Ctrl+Shift+X` → aparece el menú de acciones.
4. Elige una acción → la respuesta se transmite en tiempo real en la ventana flotante.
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
- WebSocket de streaming: `ws://localhost:8000/ws`
- Endpoint REST sin streaming: `POST /analyze`
- Modelos configurados: `GET /models`

Los *system prompts* de cada acción están centralizados en [`src/prompts.py`](src/prompts.py); para añadir una acción nueva basta con registrar su prompt ahí y su botón en el userscript.

---

## Variables de entorno

| Variable | Obligatoria | Por defecto | Descripción |
|----------|:-----------:|-------------|-------------|
| `GEMINI_API_KEY` | ✅ | — | Clave de Google AI Studio (>20 caracteres) |
| `MODEL_NAME_PRIMARY` | ❌ | `gemini-3.5-flash` | Modelo rápido (tier "primary") |
| `MODEL_NAME_SECONDARY` | ❌ | `gemini-3.1-pro` | Modelo de mayor calidad (tier "secondary") |
| `GROQ_API_KEY` | ❌ | — | Habilita el fallback a Groq si Gemini falla |
| `MODEL_NAME_FALLBACK` | ❌ | `llama-3.3-70b-versatile` | Modelo de Groq para el fallback |
| `GEMINI_TIMEOUT` | ❌ | `120` | Timeout por petición (segundos) |
| `ALLOWED_ORIGINS` | ❌ | — | Lista de orígenes permitidos para el WebSocket (CSRF) |

---

## Notas

- La API key nunca llega al navegador: vive solo en el backend y se enmascara en los logs/errores.
- `launcher.ps1` aplica a Brave prioridad `BelowNormal` y afinidad a los núcleos 12–15 (máscara `61440`). Ajusta `ProcessorAffinity` en el script si tu CPU tiene menos núcleos.
- El hook `pre-commit` (`.githooks/pre-commit`) bloquea el uso de la librería síncrona `requests` para no bloquear el *event loop*: usa siempre `httpx`.
</content>
</invoke>
