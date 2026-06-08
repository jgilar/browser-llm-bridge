import { closeUI } from './websocketClient.js';
import { showActionPicker } from './actionPicker.js';

console.log('[Bridge] 🚀 Local Inference Bridge (Capa 1) INYECTADO CORRECTAMENTE en:', window.location.href);

// Listener global de teclado
window.addEventListener('keydown', (e) => {
    // Log para debuggear cualquier tecla presionada
    console.log(`[Bridge DEBUG] Tecla presionada: ${e.key}, ctrl: ${e.ctrlKey}, shift: ${e.shiftKey}, alt: ${e.altKey}`);
    
    // Ctrl+Shift+X = Abrir menú contextual de IA
    if (e.ctrlKey && e.shiftKey && e.key.toLowerCase() === 'x') {
        console.log('[Bridge DEBUG] Atajo Ctrl+Shift+X detectado exitosamente.');
        e.preventDefault();
        e.stopPropagation();
        const selection = window.getSelection().toString().trim();
        console.log('[Bridge DEBUG] Texto seleccionado detectado:', selection ? `Sí (${selection.length} chars)` : 'No');
        
        if (!selection) {
            alert('[Bridge] Selecciona texto primero.');
            return;
        }
        
        console.log('[Bridge DEBUG] Llamando a showActionPicker...');
        showActionPicker(selection);
    }

    // Escape = Cerrar cualquier UI activa (Menú o Result Box)
    if (e.key === 'Escape') {
        const picker = document.getElementById('ai-bridge-picker-host');
        if (picker) picker.remove();
        closeUI();
    }
});