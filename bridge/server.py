"""Loopback-only speech bridge. Only the local studio and its private hosted origin can use it."""
import base64
import json
import os
from pathlib import Path
import shutil
import subprocess
import threading
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import numpy as np
from faster_whisper import WhisperModel
from transformers import MarianMTModel, MarianTokenizer

ROOT = Path(__file__).resolve().parents[1]
LOCAL = "http://127.0.0.1:18746"
ALLOWED = {LOCAL, "https://bilal-meeting-translator.trusteesbotswana7.chatgpt.site"}
espeak = os.environ.get("ESPEAK_PATH") or shutil.which("espeak-ng")
if not espeak:
    candidate = Path(os.environ.get("ProgramFiles", "C:/Program Files")) / "eSpeak NG" / "espeak-ng.exe"
    espeak = str(candidate) if candidate.is_file() else None
if not espeak:
    raise SystemExit("Install eSpeak NG with Urdu voice or set ESPEAK_PATH.")
voice_test = subprocess.run([espeak, "--voices=ur"], capture_output=True, text=True, check=True)
if len(voice_test.stdout.strip().splitlines()) < 2:
    raise SystemExit("Install the eSpeak NG Urdu voice data.")
recognizer = WhisperModel(os.getenv("WHISPER_MODEL", "small"), device="cpu", compute_type="int8", num_workers=2)
model_name = "Helsinki-NLP/opus-mt-en-ur"
tokenizer = MarianTokenizer.from_pretrained(model_name)
translator = MarianMTModel.from_pretrained(model_name).eval()
lock = threading.Lock()

def phrase(raw, outgoing):
    audio = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768
    segments, _ = recognizer.transcribe(audio, language="ur" if outgoing else "en",
        task="translate" if outgoing else "transcribe", beam_size=1, vad_filter=True,
        condition_on_previous_text=False)
    text = " ".join(s.text.strip() for s in segments).strip()
    if not text:
        return {"text": ""}
    if not outgoing:
        with lock:
            ids = translator.generate(**tokenizer(text, return_tensors="pt", truncation=True), max_new_tokens=140)
            text = tokenizer.decode(ids[0], skip_special_tokens=True)
    key = os.getenv("DEEPGRAM_API_KEY")
    if outgoing and key:
        request = urllib.request.Request("https://api.deepgram.com/v1/speak?model=aura-2-thalia-en", data=json.dumps({"text":text}).encode(), headers={"Authorization":"Token "+key,"Content-Type":"application/json"})
        with urllib.request.urlopen(request, timeout=20) as response:
            audio_bytes, mime = response.read(), response.headers.get_content_type()
    else:
        audio_bytes = subprocess.run([espeak,"-v","en" if outgoing else "ur","--stdout","--stdin"],
            input=text.encode("utf-8"),capture_output=True,timeout=20,check=True).stdout
        mime="audio/wav"
    return {"text":text,"audio":base64.b64encode(audio_bytes).decode(),"mime":mime}

class API(BaseHTTPRequestHandler):
    def allowed(self):
        return self.headers.get("Host")=="127.0.0.1:18746" and self.headers.get("Origin",LOCAL) in ALLOWED
    def reply(self, code, body=b"", mime="application/json"):
        self.send_response(code)
        origin=self.headers.get("Origin")
        if origin in ALLOWED:
            self.send_header("Access-Control-Allow-Origin",origin)
            self.send_header("Vary","Origin")
            self.send_header("Access-Control-Allow-Private-Network","true")
        self.send_header("Access-Control-Allow-Methods","GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers","Content-Type")
        self.send_header("Cache-Control","no-store")
        self.send_header("Content-Type",mime)
        self.send_header("Content-Length",str(len(body)))
        self.end_headers()
        self.wfile.write(body)
    def do_OPTIONS(self):
        self.reply(204 if self.allowed() else 403)
    def do_GET(self):
        if not self.allowed():return self.reply(403)
        if self.path=="/health":return self.reply(200,b'{"ready":true}')
        files={"/":("index.html","text/html"),"/style.css":("style.css","text/css"),"/app.js":("app.js","text/javascript"),"/strings.js":("strings.js","text/javascript")}
        if self.path not in files:return self.reply(404)
        name,mime=files[self.path]
        self.reply(200,(ROOT/"dist"/name).read_bytes(),mime+"; charset=utf-8")
    def do_POST(self):
        if not self.allowed() or self.headers.get("Origin") not in ALLOWED:return self.reply(403)
        if self.path not in ("/phrase/in","/phrase/out"):return self.reply(404)
        try:size=int(self.headers.get("Content-Length","0"))
        except ValueError:return self.reply(400)
        if not 0<size<=256000 or size%2:return self.reply(400)
        try:payload=phrase(self.rfile.read(size),self.path.endswith("/out"))
        except Exception:return self.reply(503,b'{"error":"speech_failed"}')
        self.reply(200,json.dumps(payload).encode())
if __name__=="__main__":
    print("Open "+LOCAL,flush=True)
    ThreadingHTTPServer(("127.0.0.1",18746),API).serve_forever()
