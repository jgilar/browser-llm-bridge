# Local Inference Bridge - Project Rules

These are the critical core rules for the Local Inference Bridge project. Always adhere strictly to these constraints:

1. **Network Code**:
   - All network code MUST use asynchronous `httpx`.
   - NEVER use `requests`.
   - NEVER use `websockets` (use the internal Starlette implementation instead).

2. **Technology Stack**:
   - Backend: Python 3.11+, FastAPI 0.111, Pandas 2.2.

3. **Frontend**:
   - Strictly Vanilla JS (ES6+).
   - Designed specifically for Tampermonkey (Manifest V3; requiere "Allow user scripts" en el navegador).
   - NO frontend frameworks are allowed.

4. **LLM Output Handling**:
   - NEVER assume that JSON or CSV returned by the LLM is perfect or strictly formatted.
   - Always implement defensive string cleaning.
   - Always strip markdown fences (e.g., ```json ... ``` or ```csv ... ```) before parsing LLM responses.
