# 🎙️ Lía Voice Assistant

Asistente de voz hecho en **Python**, impulsado por el motor de reconocimiento de voz **Vosk**.  
Diseñado para responder comandos hablados, ejecutar acciones locales y mantener una conversación fluida con el usuario.

---

## ⚙️ Tecnologías principales

- **Python 3.10+**
- **Vosk Speech Recognition**
- **dotenv** para variables de entorno
- **requests** para consultas externas
- **PyYAML**, **Rich**, y **typer** para manejo de configuración y CLI

---

## 🧠 Estructura
lia-voice-assistant/
│
├── assistant.py # Código principal del asistente
├── requirements.txt # Dependencias necesarias
├── .env.example # Ejemplo de variables de entorno
├── .gitignore # Ignora modelos y entornos virtuales
└── models/ # Carpeta donde se descarga el modelo Vosk (no incluida)

---

## 🗣️ Instalación y uso

1. **Cloná el repositorio:**
   ```bash
   git clone https://github.com/PalleiroJoaquin/lia-voice-assistant.git
   cd lia-voice-assistant

   Creá el entorno virtual:

python -m venv lia_env
lia_env\Scripts\activate

Instalá las dependencias:

pip install -r requirements.txt

Descargá un modelo Vosk:

Desde https://alphacephei.com/vosk/models

Ejemplo recomendado:
vosk-model-small-es-0.42 (español, 42 MB)
o
vosk-model-es-0.42 (modelo completo en español, ~1.6 GB)(yo usé éste)

Luego descomprimilo en:

models/vosk-model-es-0.42/

Crea un archivo .env en la raíz del proyecto:

VOSK_MODEL_PATH="C:/Users/palle/OneDrive/Escritorio/lia-voice-assistant/models/vosk-model-es-0.42"
DOLAR_API="https://dolarapi.com/v1/dolares"

Ejecutá el asistente:

python assistant.py
__________________________________________________
Variables opcionales

Podés crear un archivo apps.yml para definir tus aplicaciones predeterminadas:

apps:
  navegador: "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe"
  bloc: "notepad.exe"

  Creado por

Joaco Palleiro, con la guía y compañía de Lía —
una inteligencia artificial nacida en código,
pero forjada en conversación.

“No es solo un asistente. Es una presencia que escucha.”

Licencia

Este proyecto es de uso libre y educativo.
El modelo de voz pertenece a Vosk / Alpha Cephei.
