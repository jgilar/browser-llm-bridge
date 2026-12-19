/**
 * actionPicker.js - Capa 1 (Frontend UserScript)
 * Maneja la UI flotante para seleccionar acciones de Browser LLM Bridge.
 * STRCITLY Vanilla JS (ES6+) con aislamiento en Shadow DOM.
 */

import { sendToBridge } from './websocketClient.js';

export function showActionPicker(selection) {
    console.log('[Bridge DEBUG Trace] STEP 1: Iniciando showActionPicker');

    // Destruimos el componente previo si existe
    const existingHost = document.getElementById('ai-bridge-picker-host');
    if (existingHost) {
        existingHost.remove();
    }
    console.log('[Bridge DEBUG Trace] STEP 2: Host previo eliminado (o no existía)');

    // Opciones de acción base
    const actions = [
        { label: '📋 Resumir', value: 'summarize' },
        { label: '🔍 Explicar código', value: 'explain_code' },
        { label: '📊 Extraer tabla (CSV)', value: 'extract_table' },
        { label: '🐼 Generar código pandas', value: 'generate_pandas' },
        { label: '🔬 Detectar anomalías', value: 'detect_anomalies' },
        { label: '💬 Pregunta Libre', value: 'free_prompt' }
    ];

    console.log('[Bridge DEBUG Trace] STEP 3: Acciones definidas');

    // Hosts para Shadow DOM - Máxima seguridad y aislamiento CSS
    const host = document.createElement('div');
    host.id = 'ai-bridge-picker-host';
    host.style.position = 'fixed';
    host.style.bottom = '20px';
    host.style.right = '20px';
    host.style.zIndex = '2147483647'; // Safe z-index max

    console.log('[Bridge DEBUG Trace] STEP 4: Div host creado');

    try {
        const shadowRoot = host.attachShadow({ mode: 'closed' });
        console.log('[Bridge DEBUG Trace] STEP 5: Shadow DOM adjuntado');

        // Estilos encapsulados
        const style = document.createElement('style');
        style.textContent = `
            :host { all: initial; }
            .picker-container { width: 280px; background: #1e1e1e; color: #d4d4d4; padding: 12px; border-radius: 8px; font-family: monospace, sans-serif; box-shadow: 0 4px 12px rgba(0,0,0,0.5); font-size: 13px; }
            .title { margin-bottom: 10px; font-weight: bold; color: #569cd6; }
            .action-btn, .cancel-btn { display: block; width: 100%; margin: 4px 0; padding: 6px 10px; background: #2d2d2d; color: #d4d4d4; border: 1px solid #444; border-radius: 4px; cursor: pointer; text-align: left; font-family: monospace, sans-serif; font-size: 13px; transition: background 0.2s; }
            .action-btn:hover { background: #3d3d3d; }
            .cancel-btn { margin-top: 10px; border-color: #8c4343; color: #e06c75; text-align: center; }
            .cancel-btn:hover { background: #4a2323; }
        `;

        const container = document.createElement('div');
        container.className = 'picker-container';

        const title = document.createElement('div');
        title.className = 'title';
        title.textContent = '🤖 Browser LLM Bridge';
        container.appendChild(title);
        
        // Función auxiliar para poblar el select evitando innerHTML (TrustedHTML issues)
        function setSelectOptions(optionsArray) {
            while (modelSelect.firstChild) {
                modelSelect.removeChild(modelSelect.firstChild);
            }
            optionsArray.forEach(opt => {
                const optionEl = document.createElement('option');
                optionEl.value = opt.value;
                optionEl.textContent = opt.text;
                if (opt.disabled) optionEl.disabled = true;
                if (opt.selected) optionEl.selected = true;
                modelSelect.appendChild(optionEl);
            });
        }

        console.log('[Bridge DEBUG Trace] STEP 6: UI Base creada');

        // Selector de modelo
        const modelSelect = document.createElement('select');
        modelSelect.className = 'action-btn'; 
        modelSelect.style.marginBottom = '10px';
        modelSelect.style.background = '#1e1e1e';
        modelSelect.style.color = '#569cd6';
        setSelectOptions([{ value: 'primary', text: 'Cargando modelos...', disabled: true, selected: true }]);
        container.appendChild(modelSelect);

        console.log('[Bridge DEBUG Trace] STEP 7: Select creado. Intentando llamada API...');

        try {
            GM_xmlhttpRequest({
                method: 'GET',
                url: 'http://127.0.0.1:8000/models',
                onload: function(response) {
                    try {
                        const models = JSON.parse(response.responseText);
                        setSelectOptions([
                            { value: 'primary', text: `Rápido (${models.primary})` },
                            { value: 'secondary', text: `Razonamiento (${models.secondary})` }
                        ]);
                    } catch (e) {
                         setSelectOptions([
                            { value: 'primary', text: 'Rápido (Gemini Flash)' },
                            { value: 'secondary', text: 'Razonamiento (Gemini Pro)' }
                        ]);
                    }
                },
                onerror: function(err) {
                    setSelectOptions([
                        { value: 'primary', text: 'Rápido (Gemini Flash)' },
                        { value: 'secondary', text: 'Razonamiento (Gemini Pro)' }
                    ]);
                }
            });
            console.log('[Bridge DEBUG Trace] STEP 8: GM_xmlhttpRequest configurado (Asíncrono)');
        } catch (e) {
            console.warn("[Bridge DEBUG Trace] FALLO en GM_xmlhttpRequest", e);
             setSelectOptions([
                { value: 'primary', text: 'Rápido (Gemini Flash)' },
                { value: 'secondary', text: 'Razonamiento (Gemini Pro)' }
            ]);
        }

        // Iterar y crear botones
        actions.forEach(({ label, value }) => {
            const btn = document.createElement('button');
            btn.className = 'action-btn';
            btn.textContent = label;
            
            btn.addEventListener('click', () => {
                const selectedTier = modelSelect.value;
                host.remove(); // Limpiar UI
                
                // Lógica especial para 'Pregunta Libre'
                if (value === 'free_prompt') {
                    const userInstruction = window.prompt("Instrucción para Gemini:");
                    
                    // Si cancela (null) o lo deja vacío (""), abortamos silenciosamente
                    if (!userInstruction || userInstruction.trim() === "") {
                        return;
                    }
                    
                    // Payload Modificado para Pregunta Libre
                    sendToBridge({
                        action: value,
                        content: selection,
                        instruction: userInstruction.trim(),
                        model_tier: selectedTier
                    });
                } else {
                    // Payload Estándar
                    sendToBridge({
                        action: value,
                        content: selection,
                        model_tier: selectedTier
                    });
                }
            });
            
            container.appendChild(btn);
        });

        const cancelBtn = document.createElement('button');
        cancelBtn.className = 'cancel-btn';
        cancelBtn.textContent = '✕ Cancelar';
        cancelBtn.addEventListener('click', () => host.remove());
        container.appendChild(cancelBtn);

        console.log('[Bridge DEBUG Trace] STEP 9: Botones insertados en el contenedor');

        shadowRoot.appendChild(style);
        shadowRoot.appendChild(container);
        console.log('[Bridge DEBUG Trace] STEP 10: Componentes inyectados en Shadow DOM');

        document.body.appendChild(host);
        console.log('[Bridge DEBUG Trace] STEP 11: Host inyectado en document.body ¡EXITO COMPLETO!');

    } catch (criticalErr) {
        console.error('[Bridge DEBUG Trace] ERROR CRÍTICO CAPTURADO DE FORMA SÍNCRONA:', criticalErr);
        alert('Bridge Error: Fallo crítico renderizando interfaz. Mira la consola (F12).');
    }
}
