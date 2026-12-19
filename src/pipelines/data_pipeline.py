import pandas as pd
from io import StringIO
import json
from pipelines.llm_client import call_local_llm
from prompts import SYSTEM_PROMPTS

async def process_extract_table(content: str, model_tier: str = "primary") -> str:
    """
    Extrae datos tabulares del texto, los parsea como CSV y aplica limpieza básica con pandas.
    Retorna CSV limpio en string O, si hay error, un JSON Graceful Degradation.
    """
    csv_raw = await call_local_llm(content, SYSTEM_PROMPTS["extract_table"], model_tier=model_tier)

    # call_local_llm no lanza excepciones: si fallan Gemini y Groq devuelve un texto que empieza por "Error"
    if csv_raw.startswith("Error"):
        return json.dumps({
            "status": "error",
            "error_type": "LLMError",
            "message": csv_raw
        })

    # Limpiar posibles artefactos de markdown que el LLM pueda añadir
    csv_clean = csv_raw.replace("```json", "").replace("```csv", "").replace("```", "").strip()

    # Descartar el texto previo a la cabecera (p. ej. "Aquí tienes la tabla:"): la tabla empieza en la primera línea con comas
    lineas = csv_clean.splitlines()
    inicio = next((i for i, linea in enumerate(lineas) if "," in linea), None)
    if inicio is None:
        return json.dumps({
            "status": "error",
            "error_type": "NoTable",
            "message": "El modelo no devolvió una tabla CSV.",
            "raw_llm_output": csv_raw
        })
    csv_clean = "\n".join(lineas[inicio:])

    try:
        df = pd.read_csv(StringIO(csv_clean))

        # --- Pipeline de limpieza ---
        # 1. Eliminar filas y columnas completamente vacías
        df.dropna(how="all", inplace=True)
        df.dropna(axis=1, how="all", inplace=True)
        if df.empty or df.shape[1] < 2:
            return json.dumps({
                "status": "error",
                "error_type": "NoTable",
                "message": "El modelo no devolvió una tabla con al menos dos columnas y una fila.",
                "raw_llm_output": csv_raw
            })

        # 2. Strip de strings en todas las columnas de texto
        str_cols = df.select_dtypes(include="str").columns
        df[str_cols] = df[str_cols].apply(lambda c: c.str.strip())

        # 3. Intentar parsear columnas de fecha automáticamente
        for col in df.columns:
            if any(kw in col.lower() for kw in ["date", "fecha", "time", "timestamp"]):
                try:
                    df[col] = pd.to_datetime(df[col], errors='coerce')
                except (ValueError, TypeError):
                    pass

        # Devolvemos el CSV final como str plano
        return df.to_csv(index=False)

    except pd.errors.ParserError as e:
        # Fallo Ruidoso pero Controlado (Graceful Degradation)
        return json.dumps({
            "status": "error",
            "error_type": "ParserError",
            "message": "El LLM generó un formato tabular corrupto.",
            "raw_llm_output": csv_raw
        })
    except Exception as e:
        import os
        gemini_key = os.getenv("GEMINI_API_KEY", "")
        safe_msg = str(e).replace(gemini_key, "***SECRET_KEY***") if gemini_key else str(e)
        return json.dumps({
            "status": "error",
            "error_type": "UnexpectedPipelineError",
            "message": safe_msg,
            "raw_llm_output": locals().get('csv_raw', "N/A")
        })
