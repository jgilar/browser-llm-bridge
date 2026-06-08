import * as esbuild from 'esbuild';

const header = `// ==UserScript==
// @name        Local Inference Bridge (Capa 1)
// @namespace   Violentmonkey Scripts
// @match       *://*/*
// @grant       GM_xmlhttpRequest
// @connect     127.0.0.1
// @version     2.0
// @description Frontend Aislado con ShadowDOM para Local Inference Bridge
// ==/UserScript==
`;

async function build() {
    try {
        await esbuild.build({
            entryPoints: ['src/ui/main.js'],
            bundle: true,
            outfile: 'dist/local_inference_bridge.user.js',
            format: 'iife', // Immediately Invoked Function Expression
            banner: { js: header },
            minify: true, // Minificamos para que el copy/paste a Violentmonkey sea limpio
            target: ['es2020']
        });
        console.log("✅ Build completado: dist/local_inference_bridge.user.js");
    } catch (err) {
        console.error("❌ Fallo el empaquetado:", err);
        process.exit(1);
    }
}

build();