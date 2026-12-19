# Browser LLM Bridge

[Español](README.es.md)

A bridge between your browser and the **free Gemini API**. It starts a local server and opens Brave Beta; on any web page you select text, press `Ctrl+Shift+X`, pick an action, and the server forwards your request to Gemini and shows the answer in a floating window on top of the page.

All AI traffic goes through **your** local server (`127.0.0.1:8000`): the browser never talks to Google directly, so your API key lives only in the backend and is never exposed to the site you are visiting.

---

## How it works

Three layers:

```
┌─────────────────────────────────────────────────────────────┐
│ LAYER 1 — Browser (Brave Beta + Tampermonkey userscript)    │
│   Select text → Ctrl+Shift+X → pick an action               │
│   HTTP POST http://127.0.0.1:8000/analyze                   │
└───────────────────────────┬─────────────────────────────────┘
                            │
┌───────────────────────────▼─────────────────────────────────┐
│ LAYER 2 — Backend (FastAPI + async Python, port 8000)       │
│   Routes the action and applies its system prompt           │
└───────────────────────────┬─────────────────────────────────┘
                            │  httpx (async)
┌───────────────────────────▼─────────────────────────────────┐
│ LAYER 3 — Gemini API (free, Google AI Studio)               │
│   Automatic fallback to Groq if Gemini fails (optional)     │
└─────────────────────────────────────────────────────────────┘
```

`launcher.ps1` orchestrates everything: it starts the FastAPI server in the background, opens Brave Beta with flags that reduce its resource use, at lower priority and pinned to four CPU cores, and when you close the browser it stops the server and frees port 8000.

### Available actions

The menu labels are in Spanish.

| Action | What it does |
|--------|--------------|
| 📋 Resumir (summarise) | Technical summary that keeps the numerical data |
| 🔍 Explicar código (explain code) | Explains the logic and points out bugs and improvements |
| 📊 Extraer tabla (CSV) (extract table) | Turns the text into a clean CSV (validated with pandas) |
| 🐼 Generar código pandas (generate pandas code) | Generates a loading and processing script |
| 🔬 Detectar anomalías (detect anomalies) | Outliers, time gaps, inconsistencies |
| 💬 Pregunta Libre (free question) | A custom instruction about the text |

---

## Prerequisites

- **Windows 10/11**
- **[Brave Beta](https://brave.com/download-beta/)** installed in the default path:
  `C:\Program Files\BraveSoftware\Brave-Browser-Beta\Application\brave.exe`
- **[uv](https://docs.astral.sh/uv/)** (Python package manager): `winget install astral-sh.uv`
- **[Node.js](https://nodejs.org/)** (only to build the userscript once)
- The **[Tampermonkey](https://www.tampermonkey.net/)** extension in Brave Beta
  > Violentmonkey was discontinued on Chromium browsers when Manifest V2 support was removed. Tampermonkey (Manifest V3) replaces it and requires enabling **"Allow user scripts"** (see step 3).
- A **free Gemini API key** → [Google AI Studio](https://aistudio.google.com/apikey)

---

## Installation

### Quick option — `setup.ps1` (recommended)

After cloning the repo, run the installer from the project root:

```powershell
git clone https://github.com/jgilar/browser-llm-bridge.git
cd browser-llm-bridge
powershell -ExecutionPolicy Bypass -File .\setup.ps1
```

`setup.ps1` does everything in one pass and is **idempotent** (you can safely re-run it at any point of the installation):

1. Installs the Python dependencies (`uv sync`).
2. Builds the userscript (`npm install` + `npm run build`).
3. Creates `.env` from `.env.example` if it does not exist yet (remember to fill in your `GEMINI_API_KEY`).
4. Creates the **Browser LLM Bridge** shortcut (Start menu + Desktop). If you save an `icon.ico` in the project root, it uses it as the icon; otherwise the shortcut has no custom icon.
5. Tries to pin it to the taskbar.

> **Note on the taskbar:** Windows 10 (1903+) and Windows 11 block programmatic pinning. The script tries, and if your system refuses it tells you so that you can pin it by hand (right-click the shortcut → *Pin to taskbar*).

After that, you only need to **install the userscript in Tampermonkey** (step 3 below). If you prefer to do everything manually, follow the detailed steps:

### 1. Clone and install dependencies

```powershell
git clone https://github.com/jgilar/browser-llm-bridge.git
cd browser-llm-bridge
uv sync          # creates the environment and downloads the Python dependencies
```

### 2. Configure the API key

Copy `.env.example` to `.env` in the project root and fill in your key:

```powershell
Copy-Item .env.example .env
```

Only `GEMINI_API_KEY` is required; the other variables have defaults (see [Environment variables](#environment-variables)).

> The server *fails fast*: if `GEMINI_API_KEY` is missing or too short, it does not start.

### 3. Build and install the userscript

```powershell
npm install
npm run build    # generates dist/browser_llm_bridge.user.js
```

Then, in Brave Beta:
1. Install **[Tampermonkey](https://chromewebstore.google.com/detail/tampermonkey/dhdgffkkebhmkfjojejmpbldmpobfkfo)** from the Chrome Web Store.
2. Go to `brave://extensions` → Tampermonkey card → **Details** → enable **"Allow user scripts"**. If your Brave version does not show that toggle, enable **Developer mode** (top-right corner of `brave://extensions`). Without this, Tampermonkey **does not inject any script** (a Manifest V3 requirement).
3. Restart Brave.
4. Open the **Tampermonkey** dashboard → **Create a new script** (or drag the `.user.js` onto a tab).
5. Paste the contents of `dist/browser_llm_bridge.user.js` and save.
6. The first time the script calls `127.0.0.1:8000`, Tampermonkey may ask for cross-origin confirmation → choose **"Always allow"** (the `@connect 127.0.0.1` header is already included).

### 4. Create the shortcut (launcher)

This is the convenient entry point: a shortcut that runs `launcher.ps1`.

**Option A — Automatic (recommended).** Run `setup.ps1` from the project root. It creates the shortcut in the Start menu and on the Desktop, and it is safe to re-run:

```powershell
powershell -ExecutionPolicy Bypass -File .\setup.ps1
```

To give the shortcut your own icon, save an `icon.ico` in the project root before running it.

**Option B — Manual.**
1. Right-click the Desktop → **New → Shortcut**.
2. In *location of the item*, paste (adjust the project path):
   ```
   wscript.exe "C:\path\to\browser-llm-bridge\launcher.vbs"
   ```
3. Name it `Browser LLM Bridge` and finish.
4. Optional, if you want your own icon: right-click the shortcut → **Properties** → **Change Icon…** → pick your `.ico` file → OK.

---

## Usage

1. Double-click the **Browser LLM Bridge** shortcut.
   - It starts the FastAPI server (hidden) and opens Brave Beta.
2. Go to any page and **select some text**.
3. Press `Ctrl+Shift+X` → the action menu appears. It also lets you choose between the fast and the higher-quality model.
4. Pick an action → the answer appears in the floating window.
   - `Esc` closes the menu or the result.
5. When you **close Brave**, the server shuts down by itself and port 8000 is freed.

> Changed the userscript? Run `npm run build` again and reload the script in Tampermonkey.

---

## Development

Start only the backend (without Brave) to test the API:

```powershell
uv run uvicorn src.server:app --reload --port 8000
```

- Swagger UI: <http://localhost:8000/docs>
- Endpoint used by the userscript: `POST /analyze` (returns the whole answer at once)
- Streaming WebSocket, not used by the userscript: `ws://localhost:8000/ws` (your origin must be in `ALLOWED_ORIGINS`)
- Configured models: `GET /models`

The *system prompts* for each action live in [`src/prompts.py`](src/prompts.py); to add a new action, register its prompt there and its button in the userscript.

---

## Environment variables

| Variable | Required | Default | Description |
|----------|:--------:|---------|-------------|
| `GEMINI_API_KEY` | ✅ | — | Google AI Studio key (>20 characters) |
| `MODEL_NAME_PRIMARY` | ❌ | `gemini-flash-latest` | Fast model ("primary" tier) |
| `MODEL_NAME_SECONDARY` | ❌ | `gemini-pro-latest` | Higher-quality model ("secondary" tier) |
| `GROQ_API_KEY` | ❌ | — | Enables the fallback to Groq if Gemini fails |
| `MODEL_NAME_FALLBACK` | ❌ | `openai/gpt-oss-120b` | Groq model used for the fallback |
| `GEMINI_TIMEOUT` | ❌ | `120` | Timeout per request (seconds) |
| `ALLOWED_ORIGINS` | ❌ | — | Web origins allowed to call the server (HTTP and WebSocket), comma-separated. Empty means none; the userscript does not need it |

---

## Notes

- The API key never reaches the browser: it lives only in the backend and is masked in logs and errors.
- `launcher.ps1` gives Brave `BelowNormal` priority and pins it to the last four logical cores. The mask is computed from the cores detected (`61440`, cores 12–15, on a 16-thread CPU). If Brave was already open, neither is applied.
- The server listens only on `127.0.0.1`, and web pages cannot call it: cross-origin HTTP requests fail the CORS check and WebSocket connections are refused unless the origin is listed in `ALLOWED_ORIGINS`. The userscript is not affected, because its requests come from the extension, not from the page.
- The `pre-commit` hook (`.githooks/pre-commit`) blocks the synchronous `requests` library so as not to block the *event loop*: always use `httpx`.

---

## License

MIT. See [LICENSE](LICENSE).
