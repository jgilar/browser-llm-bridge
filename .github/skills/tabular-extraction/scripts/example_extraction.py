import io
import pandas as pd
import httpx
from fastapi import WebSocket

async def extract_tabular_data(websocket: WebSocket, raw_text: str):
    """
    Ejemplo de boilerplate de la habilidad tabular-extraction.
    Comunica de forma asíncrona con el LLM local, limpia el texto,
    procesa el CSV con Pandas, y notifica por WebSocket.
    """
    CSV_SYSTEM_PROMPT = "Return ONLY valid CSV format representing the tabular data in the text."
    
    raw_llm_output = ""
    # 1 & 2. Llama al LLM local usando httpx asíncrono
    try:
        async with httpx.AsyncClient() as client:
            response = await client.post(
                "http://localhost:11434/api/generate",
                json={
                    "model": "llama3", # O el modelo en uso
                    "system": CSV_SYSTEM_PROMPT,
                    "prompt": raw_text,
                    "stream": False
                }
            )
            response.raise_for_status()
            data = response.json()
            raw_llm_output = data.get("response", "")
    except httpx.HTTPError as e:
        await websocket.send_json({
            "status": "error",
            "error_type": "HTTPException",
            "message": f"Falló la conexión con el LLM local: {str(e)}"
        })
        return

    # 3. Limpieza defensiva
    clean_csv = raw_llm_output.replace("```csv", "").replace("```", "").strip()
    
    # 4 & 5. Carga y Normalización en Pandas con manejo de errores
    try:
        # Carga en Pandas
        df = pd.read_csv(io.StringIO(clean_csv))
        
        # Elimina vacíos
        df = df.dropna(how='all', axis=0).dropna(how='all', axis=1)
        
        # Casteo de fechas básico (ejemplo)
        for col in df.columns:
            if 'fecha' in col.lower() or 'date' in col.lower() or 'time' in col.lower():
                df[col] = pd.to_datetime(df[col], errors='coerce')
                
        # 6. Retorno Validado
        final_csv_string = df.to_csv(index=False)
        
        await websocket.send_json({
            "status": "success",
            "chunk": final_csv_string,
            "done": True
        })
        
    except pd.errors.ParserError as e:
        # Fallo Ruidoso pero Controlado (Graceful Degradation)
        await websocket.send_json({
            "status": "error",
            "error_type": "ParserError",
            "message": "El LLM generó un formato tabular corrupto.",
            "raw_llm_output": raw_llm_output
        })
