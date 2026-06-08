import json
import httpx
import os
import logging
from typing import AsyncGenerator, Tuple
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception

logger = logging.getLogger(__name__)

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
GROQ_API_KEY = os.getenv("GROQ_API_KEY")
MODEL_NAME_PRIMARY = os.getenv("MODEL_NAME_PRIMARY", "gemini-3-flash-preview")
MODEL_NAME_SECONDARY = os.getenv("MODEL_NAME_SECONDARY", "gemini-3.1-pro-preview")
MODEL_NAME_FALLBACK = os.getenv("MODEL_NAME_FALLBACK", "llama-3.3-70b-versatile")
TIMEOUT = float(os.getenv("GEMINI_TIMEOUT", "120"))
BASE_URL = "https://generativelanguage.googleapis.com/v1beta/models"

def _build_payload(prompt: str, system_prompt: str = "") -> dict:
    payload = {
        "contents": [{"parts": [{"text": prompt}]}]
    }
    if system_prompt:
        payload["systemInstruction"] = {"parts": [{"text": system_prompt}]}
    return payload

def _is_retryable_error(exception: Exception) -> bool:
    if isinstance(exception, httpx.HTTPStatusError):
        return exception.response.status_code in (500, 503)
    return False

def _mask_keys(msg: str) -> str:
    res = msg
    if GEMINI_API_KEY:
        res = res.replace(GEMINI_API_KEY, "***SECRET_KEY***")
    if GROQ_API_KEY:
        res = res.replace(GROQ_API_KEY, "***SECRET_KEY***")
    return res

@retry(
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=1, min=1, max=6),
    retry=retry_if_exception(_is_retryable_error),
    reraise=True
)
async def _call_gemini_stream(prompt: str, system_prompt: str, model_name: str) -> AsyncGenerator[str, None]:
    url = f"{BASE_URL}/{model_name}:streamGenerateContent?alt=sse&key={GEMINI_API_KEY}"
    payload = _build_payload(prompt, system_prompt)

    async with httpx.AsyncClient(timeout=TIMEOUT) as client:
        async with client.stream("POST", url, json=payload) as response:
            try:
                response.raise_for_status()
            except httpx.HTTPStatusError as e:
                await response.aread()
                raise e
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
                                yield parts[0].get("text", "")
                    except json.JSONDecodeError:
                        pass

@retry(
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=1, min=1, max=6),
    retry=retry_if_exception(_is_retryable_error),
    reraise=True
)
async def _call_gemini_sync(prompt: str, system_prompt: str, model_name: str, force_json: bool = False) -> str:
    url = f"{BASE_URL}/{model_name}:generateContent?key={GEMINI_API_KEY}"
    payload = _build_payload(prompt, system_prompt)
    if force_json:
        payload["generationConfig"] = {
            "responseMimeType": "application/json"
        }

    async with httpx.AsyncClient(timeout=TIMEOUT) as client:
        response = await client.post(url, json=payload)
        response.raise_for_status()
        try:
            data = response.json()
            return data["candidates"][0]["content"]["parts"][0]["text"]
        except (KeyError, IndexError, json.JSONDecodeError) as e:
            raise ValueError("Error: respuesta vacía o malformada de Gemini.") from e

async def _call_groq_stream(prompt: str, system_prompt: str) -> AsyncGenerator[str, None]:
    if not GROQ_API_KEY:
        raise ValueError("GROQ_API_KEY no configurada.")
    
    url = "https://api.groq.com/openai/v1/chat/completions"
    headers = {
        "Authorization": f"Bearer {GROQ_API_KEY}",
        "Content-Type": "application/json"
    }
    messages = []
    if system_prompt:
        messages.append({"role": "system", "content": system_prompt})
    messages.append({"role": "user", "content": prompt})

    payload = {
        "model": MODEL_NAME_FALLBACK,
        "messages": messages,
        "stream": True
    }

    async with httpx.AsyncClient(timeout=TIMEOUT) as client:
        async with client.stream("POST", url, json=payload, headers=headers) as response:
            response.raise_for_status()
            async for line in response.aiter_lines():
                if not line.strip():
                    continue
                if line.startswith("data: "):
                    data_str = line[6:]
                    if data_str == "[DONE]":
                        break
                    try:
                        data = json.loads(data_str)
                        if "choices" in data and data["choices"]:
                            delta = data["choices"][0].get("delta", {})
                            if "content" in delta:
                                yield delta["content"]
                    except json.JSONDecodeError:
                        pass

async def _call_groq_sync(prompt: str, system_prompt: str, force_json: bool = False) -> str:
    if not GROQ_API_KEY:
        raise ValueError("GROQ_API_KEY no configurada.")
    
    url = "https://api.groq.com/openai/v1/chat/completions"
    headers = {
        "Authorization": f"Bearer {GROQ_API_KEY}",
        "Content-Type": "application/json"
    }
    messages = []
    if system_prompt:
        messages.append({"role": "system", "content": system_prompt})
    messages.append({"role": "user", "content": prompt})

    payload = {
        "model": MODEL_NAME_FALLBACK,
        "messages": messages,
    }
    if force_json:
        payload["response_format"] = {"type": "json_object"}

    async with httpx.AsyncClient(timeout=TIMEOUT) as client:
        response = await client.post(url, json=payload, headers=headers)
        response.raise_for_status()
        data = response.json()
        return data["choices"][0]["message"]["content"]


async def call_local_llm_stream(
    prompt: str,
    system_prompt: str = "",
    model_tier: str = "primary"
) -> AsyncGenerator[Tuple[str, bool], None]:
    if not GEMINI_API_KEY:
        yield "Error: GEMINI_API_KEY no configurada.", True
        return

    # Intentamos conectar con el modelo explícitamente seleccionado
    selected_model_name = MODEL_NAME_PRIMARY if model_tier == "primary" else MODEL_NAME_SECONDARY
    
    try:
        async for chunk in _call_gemini_stream(prompt, system_prompt, selected_model_name):
            yield chunk, False
        yield "", True
        return
    except Exception as e:
        err_msg = _mask_keys(str(e))
        logger.warning(f"[BACKEND] Downgrade activado: Modelo '{selected_model_name}' falló. Recurriendo al modelo de respaldo (Groq). Error: {err_msg}")

    # Fallback exclusivo al servidor externo/alternativo (Groq) como red de seguridad
    try:
        async for chunk in _call_groq_stream(prompt, system_prompt):
            yield chunk, False
        yield "", True
        return
    except Exception as e:
        err_msg = _mask_keys(str(e))
        yield f"Error de conexión con IA en el modelo seleccionado y en el fallback: {err_msg}", True


async def call_local_llm(prompt: str, system_prompt: str = "", force_json: bool = False, model_tier: str = "primary") -> str:
    if not GEMINI_API_KEY:
        return "Error: GEMINI_API_KEY no configurada."

    selected_model_name = MODEL_NAME_PRIMARY if model_tier == "primary" else MODEL_NAME_SECONDARY
    
    try:
        return await _call_gemini_sync(prompt, system_prompt, selected_model_name, force_json)
    except Exception as e:
        err_msg = _mask_keys(str(e))
        logger.warning(f"[BACKEND] Downgrade activado: Modelo '{selected_model_name}' falló. Recurriendo al modelo de respaldo (Groq). Error: {err_msg}")

    # Fallback a Groq
    try:
        return await _call_groq_sync(prompt, system_prompt, force_json)
    except Exception as e:
        err_msg = _mask_keys(str(e))
        logger.warning(f"[BACKEND] Fallo total en la API: {err_msg}")
        return f"Error: No se pudo conectar con el modelo seleccionado ni con el respaldo. {err_msg}"
    try:
        return await _call_groq_sync(prompt, system_prompt, force_json)
    except Exception as e:
        err_msg = _mask_keys(str(e))
        return f"Error de conexión HTTP en todos los fallbacks: {err_msg}"

