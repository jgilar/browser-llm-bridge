import os
from dotenv import load_dotenv
import google.generativeai as genai
from groq import Groq

# Cargar variables de entorno
load_dotenv()

def audit_gemini():
    print("--- [AUDITORÍA GEMINI] ---")
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        print("❌ Error: GEMINI_API_KEY no encontrada.")
        return

    genai.configure(api_key=api_key)
    try:
        # Listar modelos que soportan generación de texto
        models = [m.name.replace('models/', '') for m in genai.list_models() 
                  if 'generateContent' in m.supported_generation_methods]
        for m in models:
            # Resaltamos los recomendados para 2026
            tag = "⭐ RECOMENDADO" if "1.5-pro" in m or "1.5-flash" in m else ""
            print(f"ID: {m:<30} {tag}")
    except Exception as e:
        print(f"❌ Error al conectar con Google: {e}")

def audit_groq():
    print("\n--- [AUDITORÍA GROQ] ---")
    api_key = os.getenv("GROQ_API_KEY")
    if not api_key:
        print("❌ Error: GROQ_API_KEY no encontrada.")
        return

    client = Groq(api_key=api_key)
    try:
        models = client.models.list()
        # Groq suele tener muchos modelos, filtramos los Llama más potentes
        for m in models.data:
            id = m.id
            tag = "🚀 TOP VELOCIDAD" if "instant" in id else ""
            tag = "🧠 TOP PRECISIÓN" if "versatile" in id or "70b" in id else tag
            print(f"ID: {id:<30} {tag}")
    except Exception as e:
        print(f"❌ Error al conectar con Groq: {e}")

if __name__ == "__main__":
    audit_gemini()
    audit_groq()