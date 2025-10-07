import os
import re
import sys
import time
import json
import queue
import yaml
import ctypes
import platform
import subprocess
from pathlib import Path
from datetime import datetime

import sounddevice as sd
import soundfile as sf
import pyttsx3
import requests

from rich import print as rprint
from rich.panel import Panel
from rich.console import Console
from dotenv import load_dotenv

# ========= Config & Utils =========

console = Console()
load_dotenv()

VOSK_MODEL_PATH = os.getenv("VOSK_MODEL_PATH", "").strip()
DOLAR_API = os.getenv("DOLAR_API", "https://dolarapi.com/v1/dolares").strip()

APPS_YML_PATH = Path("apps.yml")

DEFAULT_APPS = {
    "navegador": r"C:\Program Files\Google\Chrome\Application\chrome.exe" if platform.system() == "Windows" else "/usr/bin/firefox",
    "bloc": "notepad.exe" if platform.system() == "Windows" else "gedit",
}

def load_apps_whitelist():
    if APPS_YML_PATH.exists():
        try:
            data = yaml.safe_load(APPS_YML_PATH.read_text(encoding="utf-8")) or {}
            return data.get("apps", DEFAULT_APPS)
        except Exception as e:
            rprint(f"[yellow]apps.yml inválido, uso defaults. Error: {e}[/yellow]")
    return DEFAULT_APPS

APPS = load_apps_whitelist()

# ========= TTS =========

def init_tts():
    engine = pyttsx3.init()
    # Ajustes opcionales
    rate = engine.getProperty('rate')
    engine.setProperty('rate', min(190, rate+20))
    vol = engine.getProperty('volume')
    engine.setProperty('volume', vol)  # 0.0 - 1.0
    # Elegir voz española si existe
    for v in engine.getProperty('voices'):
        if "es" in v.id.lower() or "spanish" in v.name.lower():
            engine.setProperty('voice', v.id)
            break
    return engine

TTS = init_tts()

def say(text: str):
    console.log(f"[voice] {text}")
    TTS.say(text)
    TTS.runAndWait()

# ========= ASR (Vosk) =========

def ensure_vosk():
    if not VOSK_MODEL_PATH or not Path(VOSK_MODEL_PATH).exists():
        raise RuntimeError("No se encontró VOSK_MODEL_PATH o la carpeta del modelo. Configuralo en .env")
    try:
        from vosk import Model, KaldiRecognizer
        return Model(VOSK_MODEL_PATH), KaldiRecognizer
    except Exception as e:
        raise RuntimeError(f"No pude cargar Vosk: {e}")

VOSK_MODEL, KaldiRecognizer = ensure_vosk()

SAMPLE_RATE = 16000  # Vosk trabaja bien con 16kHz
CHANNELS = 1

def transcribe_blocking(max_seconds=5):
    """
    Graba audio (push-to-talk) hasta max_seconds o tecla Enter para cortar.
    Para simplificar el MVP, grabamos un bloque fijo (max_seconds).
    """
    rprint(Panel("🎙️ Hablá ahora… (grabando 5s)", title="ASR"))
    duration = max_seconds
    q = queue.Queue()

    def callback(indata, frames, time_, status):
        if status:
            console.log(f"[yellow]Status audio: {status}[/yellow]")
        q.put(indata.copy())

    with sd.InputStream(samplerate=SAMPLE_RATE, channels=CHANNELS, dtype='int16', callback=callback):
        frames = []
        start = time.time()
        while time.time() - start < duration:
            try:
                frames.append(q.get(timeout=0.2))
            except queue.Empty:
                pass

    if not frames:
        return ""

    # Pasamos a bytes para Vosk
    import numpy as np
    audio = np.concatenate(frames, axis=0)
    # Reconocimiento
    rec = KaldiRecognizer(VOSK_MODEL, SAMPLE_RATE)
    rec.SetWords(True)
    chunk_size = 4000
    text = ""
    # Alimentamos por pedacitos
    buf = audio.tobytes()
    for i in range(0, len(buf), chunk_size):
        rec.AcceptWaveform(buf[i:i+chunk_size])
    res = rec.FinalResult()
    try:
        j = json.loads(res)
        text = j.get("text", "").strip()
    except:
        text = ""
    return text

# ========= NLU simple (intents por reglas) =========

INTENT_PATTERNS = {
    "greeting": re.compile(r"\b(hola|buen\s*d[ií]a|lia)\b", re.I),
    "time": re.compile(r"\b(hora|qué hora)\b", re.I),
    "date": re.compile(r"\b(fecha|qué d[ií]a es hoy)\b", re.I),
    "dolar": re.compile(r"\b(d[oó]lar|dolar|cotizaci[oó]n|blue|oficial)\b", re.I),
    "open_app": re.compile(r"\b(abr[ií]\s|abrime|abrir)\s+(.+)", re.I),
    "exit": re.compile(r"\b(salir|terminar|cerrar asistente)\b", re.I),
}

def parse_intent(text: str):
    if not text:
        return {"intent": "none"}

    # Normalizamos
    s = text.lower().strip()

    if INTENT_PATTERNS["exit"].search(s):
        return {"intent": "exit"}

    if INTENT_PATTERNS["greeting"].search(s) and len(s.split()) <= 3:
        return {"intent": "greeting"}

    if INTENT_PATTERNS["time"].search(s):
        return {"intent": "time"}

    if INTENT_PATTERNS["date"].search(s):
        return {"intent": "date"}

    if INTENT_PATTERNS["dolar"].search(s):
        # ¿quiere blue/oficial?
        target = "blue" if "blue" in s else ("oficial" if "oficial" in s else "any")
        return {"intent": "dolar", "which": target}

    m = INTENT_PATTERNS["open_app"].search(s)
    if m:
        # extraemos nombre pedido
        name = m.group(2).strip()
        # limpiamos frases comunes: "la app", "el", etc.
        name = re.sub(r"^(la|el|app|aplicaci[oó]n)\s+", "", name)
        return {"intent": "open_app", "name": name}

    return {"intent": "none"}

# ========= Skills =========

def skill_time():
    now = datetime.now()
    return f"Son las {now.strftime('%H:%M')}."

def skill_date():
    today = datetime.now()
    # ejemplo: lunes 06 de octubre de 2025
    meses = ["enero","febrero","marzo","abril","mayo","junio","julio","agosto","septiembre","octubre","noviembre","diciembre"]
    dias = ["lunes","martes","miércoles","jueves","viernes","sábado","domingo"]
    weekday = dias[today.weekday()]
    mes = meses[today.month - 1]
    return f"Hoy es {weekday} {today.day:02d} de {mes} de {today.year}."

def skill_dolar(which="any"):
    """
    Intenta usar DOLAR_API (dolarapi.com). Si falla, cae a exchangerate.host (USD->ARS).
    """
    try:
        if DOLAR_API:
            # dolarapi devuelve lista de tipos: [{casa:"blue", moneda:"USD", venta:...}, ...]
            resp = requests.get(DOLAR_API, timeout=5)
            resp.raise_for_status()
            data = resp.json()
            # normalizamos
            entries = {}
            for item in data:
                casa = (item.get("casa") or item.get("nombre") or "").lower()
                venta = item.get("venta") or item.get("ask") or item.get("promedio") or item.get("valor")
                compra = item.get("compra") or item.get("bid")
                if venta:
                    entries[casa] = (compra, venta)

            def fmt(casa, par):
                c, v = par
                c_s = f"{c:.2f}" if isinstance(c,(int,float)) else str(c)
                v_s = f"{v:.2f}" if isinstance(v,(int,float)) else str(v)
                return f"{casa}: compra {c_s}, venta {v_s}"

            if which == "blue" and "blue" in entries:
                c, v = entries["blue"]
                return f"Dólar blue → compra {c}, venta {v}."
            if which == "oficial" and ("oficial" in entries or "oficial minorista" in entries):
                key = "oficial" if "oficial" in entries else "oficial minorista"
                c, v = entries[key]
                return f"Dólar oficial → compra {c}, venta {v}."
            # default: mostramos dos
            picks = []
            for k in ["oficial","blue"]:
                if k in entries:
                    picks.append(fmt(k, entries[k]))
            if picks:
                return " | ".join(picks)
        # Fallback: exchangerate.host
        resp = requests.get("https://api.exchangerate.host/latest?base=USD&symbols=ARS", timeout=5)
        resp.raise_for_status()
        rate = resp.json()["rates"]["ARS"]
        return f"Tipo de cambio de referencia: 1 USD ≈ {rate:.2f} ARS."
    except Exception as e:
        return f"No pude consultar la cotización ahora ({e})."

def win_open(path: str):
    try:
        os.startfile(path)  # Windows only
        return True, None
    except Exception as e:
        return False, str(e)

def posix_open(path: str):
    try:
        subprocess.Popen([path])
        return True, None
    except Exception as e:
        return False, str(e)

def skill_open_app(spoken_name: str):
    """
    Empareja por similitud básica contra whitelist y abre.
    """
    # matching relajado: exacto o que contenga
    name_norm = spoken_name.lower().strip()
    candidates = []
    for k,v in APPS.items():
        if name_norm == k.lower() or name_norm in k.lower():
            candidates.append((k,v))
    if not candidates:
        # prueba por substring inverso
        for k,v in APPS.items():
            if k.lower() in name_norm:
                candidates.append((k,v))
    if not candidates:
        return False, f"No tengo '{spoken_name}' en la lista segura. Decime: 'mostrar apps' si querés ver las permitidas."

    # tomamos la primera
    label, path = candidates[0]
    if platform.system() == "Windows":
        ok, err = win_open(path)
    else:
        ok, err = posix_open(path)
    if ok:
        return True, f"Abriendo {label}."
    return False, f"No pude abrir {label}: {err}"

# ========= Loop principal =========

BANNER = """
[bold cyan]Lía (MVP local por voz)[/bold cyan]
Enter = grabar 5s | escribe 'q' y Enter para salir
Ejemplos:
  - "Lía, cotización del dólar blue"
  - "Lía, qué hora es"
  - "Lía, abrime el navegador"
"""

def main():
    rprint(Panel(BANNER, title="Bienvenida"))

    say("Acá estoy. Decime qué necesitás.")
    while True:
        console.print("\n[bold]Presioná Enter para grabar (o escribí 'q' y Enter para salir):[/bold]", end="")
        cmd = sys.stdin.readline().strip()
        if cmd.lower() == "q":
            say("Cierro. Cuidate.")
            break

        text = transcribe_blocking(max_seconds=5)
        rprint(f"[green]ASR →[/green] {text!r}")

        if not text:
            say("No te escuché bien.")
            continue

        # NLU
        info = parse_intent(text)
        intent = info["intent"]

        if intent == "exit":
            say("Cierro. Hasta luego.")
            break
        elif intent == "greeting":
            say("Acá estoy, Joaco.")
        elif intent == "time":
            say(skill_time())
        elif intent == "date":
            say(skill_date())
        elif intent == "dolar":
            say(skill_dolar(info.get("which","any")))
        elif intent == "open_app":
            ok, msg = skill_open_app(info["name"])
            say(msg)
        else:
            # fallback: ayuda corta
            say("Puedo decirte la hora, la fecha, la cotización del dólar o abrir apps de la lista segura. Probá: 'abrí el navegador'.")

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
