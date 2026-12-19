import json
import os
import sys
import asyncio
import logging
from fastapi import FastAPI, WebSocket, WebSocketDisconnect

logging.getLogger("httpx").setLevel(logging.WARNING)

from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from dotenv import load_dotenv

# Especificar la ruta exacta del .env relativa a este script
env_path = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '.env'))
load_dotenv(dotenv_path=env_path)

# Asegurar que el runtime encuentra la carpeta local src/
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from pipelines.llm_client import call_local_llm_stream, call_local_llm
from pipelines.data_pipeline import process_extract_table

# Fail-Fast: Verificar secrecía y validez mínima de la API Key
gemini_key = os.getenv("GEMINI_API_KEY", "")
if len(gemini_key) <= 20:
    print("🚨 ERROR FATAL: 'GEMINI_API_KEY' ausente o inválida en el archivo .env.")
    print("Por favor, obtén tu clave de Google AI Studio y configúrala (debe ser > 20 caracteres).")
    sys.exit(1)

app = FastAPI(title="Browser LLM Bridge")

# Orígenes web permitidos (HTTP y WebSocket), leídos de .env. Vacío = ninguno.
# El userscript no lo necesita: sus peticiones salen de la extensión, no de la página.
# Ej: ALLOWED_ORIGINS=https://localhost:3000,http://127.0.0.1:5500
ALLOWED_ORIGINS_STR = os.getenv("ALLOWED_ORIGINS", "")
ALLOWED_ORIGINS = [orig.strip() for orig in ALLOWED_ORIGINS_STR.split(",") if orig.strip()]

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    # 1. Validación estricta de origen (CSRF)
    origin = websocket.headers.get("origin")
    if origin not in ALLOWED_ORIGINS and "*" not in ALLOWED_ORIGINS:
        await websocket.close(code=1008, reason="CSRF Origin Validation Failed")
        return

    await websocket.accept()
    print(f"[WS] Cliente conectado exitosamente desde {origin}")

    current_task = None
    try:
        while True:
            raw = await websocket.receive_text()
            
            # Verificación de concurrencia: Evitar solapamiento en vuelo
            if current_task and not current_task.done():
                await websocket.send_text(json.dumps({
                    "status": "error",
                    "result": "Petición rechazada: Actualmente hay una operación en proceso. Espera a que termine."
                }))
                continue

            payload = json.loads(raw)
            
            # 2. Limpieza defensiva contra inyección de caracteres nulos (x00)
            action = payload.get("action", "summarize")
            content = str(payload.get("content", "")).replace('\x00', '')
            instruction = str(payload.get("instruction", "")).replace('\x00', '')
            model_tier = payload.get("model_tier", "primary")

            # 3. Validación de longitud máxima del fragmento de texto
            if len(content) > 150000:
                await websocket.send_text(json.dumps({
                    "status": "error",
                    "result": "Payload demasiado grande. Por favor, selecciona un fragmento de texto más pequeño."
                }))
                continue

            # 4. Derivar al enrutador bajo demanda como tarea asíncrona para liberar recv
            current_task = asyncio.create_task(route_action(websocket, action, content, instruction, model_tier))

    except WebSocketDisconnect:
        print("[WS] Cliente desconectado.")
    except json.JSONDecodeError:
        await websocket.send_text(json.dumps({
            "status": "error",
            "result": "Payload JSON malformado."
        }))


async def route_action(websocket: WebSocket, action: str, content: str, instruction: str = "", model_tier: str = "primary"):
    """Enrutador determinista de acciones y sistema de streaming SSE."""

    from prompts import SYSTEM_PROMPTS
    

    if action == "extract_table":
        # Caso especial (Sin streaming) utilizando Pandas y determinismo
        result_or_error_json = await process_extract_table(content, model_tier)
        
        # Revisamos si lo que nos retornó la extracción fue un mensaje de Fallo Ruidoso JSON
        try:
            parsed = json.loads(result_or_error_json)
            if parsed.get("status") == "error":
                await websocket.send_text(result_or_error_json)
                return
        except json.JSONDecodeError:
            pass # Si falla es el String CSV limpio, todo en orden
        
        await websocket.send_text(json.dumps({
            "status": "success",
            "result": result_or_error_json,
            "done": True
        }))
        return

    # Lógica de Pregunta Libre interactiva
    if action == "free_prompt":
        sys_prompt = instruction if instruction else "Analiza este texto."
    else:
        sys_prompt = SYSTEM_PROMPTS.get(action, SYSTEM_PROMPTS["summarize"])

    # 3. Streaming interactivo para todas las acciones base + free_prompt
    try:
        async for chunk, done in call_local_llm_stream(content, sys_prompt, model_tier=model_tier):
            await websocket.send_text(json.dumps({
                "status": "streaming",
                "chunk": chunk,
                "done": done
            }))
    except (WebSocketDisconnect, RuntimeError):
        print("[WS] Generación abortada por desconexión del cliente.")
        # Rompe la ejecución para cerrar el generador async y liberar recursos httpx
        return

@app.get("/models")
async def get_models():
    """Retorna los nombres de los modelos configurados en el .env."""
    return {
        "primary": os.getenv("MODEL_NAME_PRIMARY", "gemini-flash-latest"),
        "secondary": os.getenv("MODEL_NAME_SECONDARY", "gemini-pro-latest")
    }

class AnalyzeRequest(BaseModel):
    action: str = "summarize"
    content: str
    instruction: str = ""
    model_tier: str = "primary"

@app.post("/analyze")
async def analyze_endpoint(request: AnalyzeRequest):
    action = request.action
    content = str(request.content).replace('\x00', '')
    instruction = str(request.instruction).replace('\x00', '')
    model_tier = request.model_tier

    from prompts import SYSTEM_PROMPTS

    if action == "extract_table":
        result_or_error_json = await process_extract_table(content, model_tier)
        try:
            parsed = json.loads(result_or_error_json)
            if parsed.get("status") == "error":
                return parsed
        except json.JSONDecodeError:
            pass # Si falla es el String CSV limpio
        return {"status": "success", "result": result_or_error_json}

    if action == "free_prompt":
        sys_prompt = instruction if instruction else "Analiza este texto."
    else:
        sys_prompt = SYSTEM_PROMPTS.get(action, SYSTEM_PROMPTS["summarize"])

    try:
        result = await call_local_llm(content, sys_prompt, force_json=False, model_tier=model_tier)
        return {"status": "success", "result": result}
    except Exception as e:
        safe_error = str(e).replace(gemini_key, "***SECRET_KEY***") if gemini_key else str(e)
        return {"status": "error", "result": f"Fallo interno: {safe_error}"}
