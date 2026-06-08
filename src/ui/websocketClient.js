/**
 * websocketClient.js - Capa 1 (Frontend UserScript)
 * STRCITLY Vanilla JS (ES6+) con aislamiento en Shadow DOM para respuestas del LLM.
 */

const API_URL = 'http://127.0.0.1:8000/analyze';
let currentText = '';
let katexInitialized = false;

export function sendToBridge(payload) {
    if (typeof GM_xmlhttpRequest === 'undefined') {
        alert('[Bridge] Error: GM_xmlhttpRequest no está disponible. Asegurate de que estás ejecutando esto como UserScript y le has dado el grant correspondiente.');
        return;
    }

    showUI('Cargando...', true);

    GM_xmlhttpRequest({
        method: "POST",
        url: API_URL,
        headers: {
            "Content-Type": "application/json"
        },
        data: JSON.stringify(payload),
        onload: function(response) {
            try {
                const res = JSON.parse(response.responseText);
                if (res.status === 'success') {
                    showUI(res.result);
                } else if (res.status === 'error') {
                    let errorMsg = `⚠️ Fallo Controlado [${res.error_type || 'Error'}]:\n${res.message || res.result}\n`;
                    if (res.raw_llm_output) {
                        errorMsg += `\n[Muestra cruda generada por Gemini]:\n${'-'.repeat(30)}\n${res.raw_llm_output}\n${'-'.repeat(30)}`;
                    }
                    showUI(errorMsg, false, true);
                } else {
                    showUI(JSON.stringify(res, null, 2));
                }
            } catch (e) {
                showUI('Error: respuesta del servidor malformada.\n' + response.responseText, false, true);
            }
        },
        onerror: function(err) {
            console.error('[Bridge] Request Error:', err);
            showUI('Error de red al conectar con el servidor puente.', false, true);
        }
    });
}

export function closeUI() {
    const el = document.getElementById('ai-bridge-ui-host');
    if (el) el.remove();
}

function showUI(text, isLoading = false, isError = false) {
    closeUI();
    currentText = text;

    const host = document.createElement('div');
    host.id = 'ai-bridge-ui-host';
    
    // Aislamiento completo en las coordenadas de la pantalla host
    host.style.position = 'fixed';
    host.style.bottom = '20px';
    host.style.right = '20px';
    host.style.zIndex = '2147483647'; // Highest possible safe z-index
    
    const shadow = host.attachShadow({ mode: 'open' }); // open para permitir KaTeX acceder
    host._enclosedShadow = shadow; // hack seguro interno para referenciarlo en el módulo

    
    const colorFuente = isLoading ? '#569cd6' : (isError ? '#e06c75' : '#d4d4d4');
    
    const style = document.createElement('style');
    style.textContent = `
        :host { all: initial; }
        .ui-container {
            width: 420px;
            max-height: 520px;
            overflow-y: auto;
            background: #1e1e1e;
            color: ${colorFuente};
            padding: 35px 15px 15px 15px;
            border-radius: 8px;
            font-family: monospace, sans-serif;
            box-shadow: 0 4px 12px rgba(0,0,0,0.5);
            white-space: pre-wrap;
            font-size: 13px;
            line-height: 1.8;
            position: relative;
            word-wrap: break-word;
        }
        .katex-display { margin: 10px 0; }
        .katex { font-size: 1em; color: #d4d4d4; }
        .copy-btn {
            position: absolute;
            top: 8px;
            right: 8px;
            padding: 2px 8px;
            background: #2d2d2d;
            color: #d4d4d4;
            border: 1px solid #444;
            border-radius: 4px;
            cursor: pointer;
            font-size: 11px;
            font-family: monospace, sans-serif;
            transition: all 0.2s ease;
        }
        .copy-btn:hover { background: #3d3d3d; }
    `;

    const container = document.createElement('div');
    container.className = 'ui-container';
    
    // Renderizar LaTeX si no está en modo error/cargando
    if (!isLoading && !isError) {
        renderLatexContent(text, container, shadow);
    } else {
        container.textContent = text;
    }

    const copyBtn = document.createElement('button');
    copyBtn.className = 'copy-btn';
    copyBtn.textContent = '📋 Copiar';
    copyBtn.addEventListener('click', (e) => {
        e.stopPropagation();
        // Copiar el texto original (currentText)
        navigator.clipboard.writeText(currentText);
        copyBtn.textContent = '✓ Copiado';
        copyBtn.style.background = '#28a745';
        setTimeout(() => { 
            copyBtn.textContent = '📋 Copiar'; 
            copyBtn.style.background = '#2d2d2d'; 
        }, 1500);
    });

    const bottomCloseBtn = document.createElement('button');
    bottomCloseBtn.className = 'close-bottom-btn';
    bottomCloseBtn.textContent = 'Cerrar';
    bottomCloseBtn.addEventListener('click', (e) => {
        e.stopPropagation();
        closeUI();
    });
    
    container.appendChild(copyBtn);
    container.appendChild(bottomCloseBtn);
    shadow.appendChild(style);
    shadow.appendChild(container);
    document.body.appendChild(host);
}

/**
 * Renderiza contenido con soporte para LaTeX usando KaTeX
 * Soporta delimitadores: $...$ (inline) y $$...$$ (display)
 */
function renderLatexContent(text, container, shadow) {
    // Cargar KaTeX CSS en el shadow DOM
    const katexCSS = document.createElement('link');
    katexCSS.rel = 'stylesheet';
    katexCSS.href = 'https://cdn.jsdelivr.net/npm/katex@0.16.8/dist/katex.min.css';
    shadow.appendChild(katexCSS);

    // Si KaTeX ya está disponible, renderizar inmediatamente
    if (window.katex) {
        console.log('[Bridge] KaTeX disponible, renderizando LaTeX...');
        renderWithKaTeX(text, container);
    } else {
        // Si no está disponible, cargar y esperar
        console.log('[Bridge] Cargando KaTeX...');
        loadKatexAndRender(text, container);
    }
}

/**
 * Carga KaTeX y luego renderiza
 */
function loadKatexAndRender(text, container, attempts = 0) {
    if (window.katex) {
        console.log('[Bridge] KaTeX cargado, renderizando...');
        renderWithKaTeX(text, container);
        return;
    }

    if (attempts === 0) {
        // Primera carga: inyectar script en document.head
        const script = document.createElement('script');
        script.src = 'https://cdn.jsdelivr.net/npm/katex@0.16.8/dist/katex.min.js';
        script.async = true;
        script.onload = () => {
            console.log('[Bridge] Script KaTeX cargado');
            renderWithKaTeX(text, container);
        };
        script.onerror = () => {
            console.error('[Bridge] Error cargando KaTeX');
            renderWithoutKaTeX(text, container);
        };
        document.head.appendChild(script);
    } else if (attempts < 100) {
        // Reintentar cada 50ms hasta 5 segundos
        setTimeout(() => loadKatexAndRender(text, container, attempts + 1), 50);
    } else {
        console.error('[Bridge] Timeout esperando KaTeX');
        renderWithoutKaTeX(text, container);
    }
}

/**
 * Renderiza texto SIN KaTeX (fallback)
 */
function renderWithoutKaTeX(text, container) {
    console.log('[Bridge] Renderizando sin KaTeX (fallback)');
    container.textContent = text;
}

/**
 * Renderiza texto parseando LaTeX con KaTeX
 */
function renderWithKaTeX(text, container) {
    container.innerHTML = ''; // Limpiar contenido anterior
    
    if (!window.katex) {
        console.warn('[Bridge] KaTeX no disponible en renderWithKaTeX');
        container.textContent = text;
        return;
    }
    
    // Regex para detectar $$ (display) antes que $ (inline)
    const regex = /(\$\$[\s\S]*?\$\$)|(\$[^\$\n]+?\$)|([^\$]+)/g;
    let match;
    
    while ((match = regex.exec(text)) !== null) {
        if (match[1]) {
            // Display math: $$...$$
            const mathText = match[1].slice(2, -2).trim();
            const div = document.createElement('div');
            div.className = 'katex-display';
            div.style.margin = '10px 0';
            try {
                window.katex.render(mathText, div, { displayMode: true, output: 'htmlAndMathml', strict: 'warn' });
                container.appendChild(div);
            } catch (e) {
                console.warn('[Bridge] Error LaTeX:', e.message, 'en:', mathText);
                const errorSpan = document.createElement('span');
                errorSpan.textContent = match[1];
                errorSpan.style.color = '#ffcc00';
                div.appendChild(errorSpan);
                container.appendChild(div);
            }
        } else if (match[2]) {
            // Inline math: $...$
            const mathText = match[2].slice(1, -1).trim();
            const span = document.createElement('span');
            try {
                window.katex.render(mathText, span, { displayMode: false, output: 'htmlAndMathml', strict: 'warn' });
                container.appendChild(span);
            } catch (e) {
                console.warn('[Bridge] Error LaTeX:', e.message, 'en:', mathText);
                const errorSpan = document.createElement('span');
                errorSpan.textContent = match[2];
                errorSpan.style.color = '#ffcc00';
                container.appendChild(errorSpan);
            }
        } else if (match[3]) {
            // Texto normal
            const textSpan = document.createElement('span');
            textSpan.textContent = match[3];
            container.appendChild(textSpan);
        }
    }
}

