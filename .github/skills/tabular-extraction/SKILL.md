---
name: tabular-extraction
description: "Implementa el flujo de extracción de datos tabulares (CSV) procesando texto crudo a través del LLM local, limpiando la salida defensivamente y normalizando con Pandas."
argument-hint: "Texto crudo a procesar..."
---

# Flujo de Extracción Tabular

Este skill define el procedimiento estricto y repetible para extraer datos estructurados (CSV) a partir de texto crudo utilizando el LLM local (`localhost:11434`) y la librería Pandas (v2.2+).

## Cuándo usar este skill
- Cuando necesites procesar texto no estructurado y convertirlo en un formato tabular (CSV).
- Cuando el usuario solicite crear o arreglar pipelines de extracción de datos usando el backend (Capa 3).
- Cuando necesites asegurar que la salida del LLM es un CSV válido y limpio.

## Procedimiento Paso a Paso

1. **Recepción del Texto:**
   - Toma el texto crudo proporcionado como input.

2. **Llamada al LLM Local:**
   - Invoca a la función `call_local_llm` enviando el texto crudo.
   - Es **obligatorio** inyectar el `CSV_SYSTEM_PROMPT` para instruir al modelo a que devuelva únicamente formato CSV.

3. **Limpieza Defensiva (Sanitization):**
   - No asumas que la salida es perfecta. Ejecuta lógica de limpieza sobre el string devuelto.
   - **Elimina** las vallas de markdown (ej. ```csv y ```).
   - Limpia espacios en blanco innecesarios al inicio y final del string (`.strip()`).

4. **Carga en Pandas:**
   - Utiliza `io.StringIO` para convertir el string limpio en un buffer de texto.
   - Carga el buffer usando `pd.read_csv()`.

5. **Normalización y Limpieza de DataFrame:**
   - Aplica `df.dropna(how='all')` para eliminar filas y/o columnas completamente vacías.
   - Identifica columnas que representen fechas o marcas de tiempo y aplícales un casteo estricto usando `pd.to_datetime(df['columna'], errors='coerce')`.

6. **Retorno Validad:**
   - Si la conversión es exitosa, convierte el `DataFrame` procesado nuevamente a un string CSV usando `df.to_csv(index=False)`.
   - Envía la respuesta empaquetada como JSON sobre el WebSocket (Capa 2/3).

## Criterios de Calidad
- El código resultante debe ser asíncrono y utilizar `httpx` para interacciones con LLMs.
- **Fallo Ruidoso pero Controlado (Graceful Degradation)**: Envuelve `pd.read_csv` en un bloque `try/except pd.errors.ParserError`. Si falla de forma irremediable, **NO tires la conexión ni devuelvas datos vacíos**. Envía un payload JSON indicando el fallo y adjuntando la basura original del modelo para que el Frontend la muestre en rojo y facilite la auditoría:
  ```json
  {
    "status": "error",
    "error_type": "ParserError",
    "message": "El LLM generó un formato tabular corrupto.",
    "raw_llm_output": "Aquí el texto alucinado que rompió pandas..."
  }
  ```
- Revisa el [código boilerplate de referencia](./scripts/example_extraction.py) para asegurarte de cumplir este contrato en FastAPI.
