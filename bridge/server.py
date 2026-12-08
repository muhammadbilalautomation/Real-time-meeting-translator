"""Loopback-only speech bridge. Only the local studio and its private hosted origin can use it."""
import sys
import asyncio
import ctypes
from ctypes import wintypes
import webbrowser
import base64
import json
import os
from pathlib import Path
import shutil
import subprocess
import threading
from urllib.parse import urlsplit, parse_qs
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


ROOT = Path(__file__).resolve().parents[1]
LOCAL = "http://127.0.0.1:18746"
ALLOWED = {LOCAL, "https://bilal-meeting-translator.trusteesbotswana7.chatgpt.site"}
LIVE_KEY_FILE = Path(os.environ.get("LOCALAPPDATA", "")) / "Relay/gemini.dpapi"
live_ready = threading.Event()


class SecretBlob(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("data", ctypes.c_void_p)]


def save_live_key(key):
    raw = key.encode("utf-16-le")
    buffer = ctypes.create_string_buffer(raw)
    source = SecretBlob(len(raw), ctypes.cast(buffer, ctypes.c_void_p))
    result = SecretBlob()
    if not ctypes.windll.crypt32.CryptProtectData(ctypes.byref(source), None, None,
                                                   None, None, 1, ctypes.byref(result)):
        raise OSError("Could not protect Gemini key")
    try:
        LIVE_KEY_FILE.parent.mkdir(parents=True, exist_ok=True)
        LIVE_KEY_FILE.write_text(ctypes.string_at(result.data, result.size).hex(), encoding="ascii")
    finally:
        ctypes.windll.kernel32.LocalFree(ctypes.c_void_p(result.data))


def get_live_key():
    if LIVE_KEY_FILE.is_file():
        raw = bytes.fromhex(LIVE_KEY_FILE.read_text(encoding="ascii").strip())
        buffer = ctypes.create_string_buffer(raw)
        source = SecretBlob(len(raw), ctypes.cast(buffer, ctypes.c_void_p))
        result = SecretBlob()
        if not ctypes.windll.crypt32.CryptUnprotectData(ctypes.byref(source), None, None,
                                                         None, None, 1, ctypes.byref(result)):
            raise OSError("Could not unlock Gemini key")
        try:
            return ctypes.string_at(result.data, result.size).decode("utf-16-le")
        finally:
            ctypes.memset(result.data, 0, result.size)
            ctypes.windll.kernel32.LocalFree(ctypes.c_void_p(result.data))
    return os.environ.get("GEMINI_API_KEY")
espeak = os.environ.get("ESPEAK_PATH") or shutil.which("espeak-ng")
if not espeak:
    candidate = Path(os.environ.get("ProgramFiles", "C:/Program Files")) / "eSpeak NG" / "espeak-ng.exe"
    espeak = str(candidate) if candidate.is_file() else None
if not espeak:
    raise SystemExit("Install eSpeak NG with Urdu voice or set ESPEAK_PATH.")
voice_test = subprocess.run([espeak, "--voices=ur"], capture_output=True, text=True, check=True)
if len(voice_test.stdout.strip().splitlines()) < 2:
    raise SystemExit("Install the eSpeak NG Urdu voice data.")
recognizer = None
recognizer_lock = threading.Lock()

def get_recognizer():
    global recognizer
    with recognizer_lock:
        if recognizer is None:
            from faster_whisper import WhisperModel
            from huggingface_hub import try_to_load_from_cache
            model = os.getenv("WHISPER_MODEL")
            if not model:
                cached = try_to_load_from_cache("Systran/faster-whisper-small", "model.bin")
                model = str(Path(cached).parent) if isinstance(cached, str) else "small"
            recognizer = WhisperModel(model, device="cpu", compute_type="int8", cpu_threads=3, num_workers=1)
        return recognizer

lock = threading.Lock()
translation_pair = None

def translate_english(text, language):
    global translation_pair
    with lock:
        if translation_pair is None or translation_pair[0] != language:
            name = "Helsinki-NLP/opus-mt-en-" + language
            compact = Path(os.getenv("LOCALAPPDATA", "")) / "Relay/models" / f"en-{language}-int8"
            if all((compact / filename).is_file() for filename in ("model.bin", "source.spm", "target.spm")):
                import ctranslate2
                import sentencepiece as spm
                encoder = spm.SentencePieceProcessor(model_file=str(compact / "source.spm"))
                decoder = spm.SentencePieceProcessor(model_file=str(compact / "target.spm"))
                engine = ctranslate2.Translator(str(compact), device="cpu", compute_type="int8", intra_threads=2)
                def translate(text):
                    source = encoder.encode(text, out_type=str) + ["</s>"]
                    result = engine.translate_batch([source], beam_size=3, max_decoding_length=140)[0]
                    return decoder.decode(result.hypotheses[0])
                translation_pair = (language, translate)
            else:
                translation_pair = (language, load_marian(name))
        return translation_pair[1](text)


def load_marian(name):
    from transformers import MarianMTModel, MarianTokenizer
    from huggingface_hub import try_to_load_from_cache
    cached = try_to_load_from_cache(name, "pytorch_model.bin")
    if isinstance(cached, str):
        name = str(Path(cached).parent)
    tokenizer = MarianTokenizer.from_pretrained(name)
    translator = MarianMTModel.from_pretrained(name).eval()
    def translate(text):
        ids = translator.generate(**tokenizer(text, return_tensors="pt", truncation=True), max_new_tokens=140)
        return tokenizer.decode(ids[0], skip_special_tokens=True)
    return translate

def phrase(raw, outgoing, language):
    key = os.getenv("DEEPGRAM_API_KEY")
    if key and not outgoing:
        request = urllib.request.Request(
            "https://api.deepgram.com/v1/listen?model=nova-3&language=en&encoding=linear16&sample_rate=16000&channels=1",
            data=raw, headers={"Authorization":"Token "+key,"Content-Type":"application/octet-stream"})
        with urllib.request.urlopen(request, timeout=20) as response:
            text = json.load(response)["results"]["channels"][0]["alternatives"][0]["transcript"]
    else:
        import numpy as np
        audio = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768
        segments, _ = get_recognizer().transcribe(audio, language=language if outgoing else "en",
            task="translate" if outgoing else "transcribe", beam_size=1, vad_filter=True,
            condition_on_previous_text=False, temperature=0, without_timestamps=True,
            max_new_tokens=max(24, int(len(audio) / 16000) * 8 + 16))
        text = " ".join(s.text.strip() for s in segments).strip()
    if not text:
        return {"text": ""}
    if not outgoing:
        text = translate_english(text, language)
    if outgoing and key:
        request = urllib.request.Request("https://api.deepgram.com/v1/speak?model=aura-2-thalia-en", data=json.dumps({"text":text}).encode(), headers={"Authorization":"Token "+key,"Content-Type":"application/json"})
        with urllib.request.urlopen(request, timeout=20) as response:
            audio_bytes, mime = response.read(), response.headers.get_content_type()
    else:
        audio_bytes = subprocess.run([espeak,"-v","en" if outgoing else language,"-b","1","--stdout","--stdin"],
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
        if self.path=="/health":
            try:
                configured = bool(get_live_key())
            except (OSError, ValueError):
                configured = False
            return self.reply(200,json.dumps({"ready":True,"apiVersion":2,
                                               "liveReady":configured and live_ready.is_set()}).encode())
        if self.path == "/sound-check.wav":
            try:
                sample = subprocess.run([espeak, "-v", "en", "--stdout", "Meeting audio test."],
                                        capture_output=True, timeout=8, check=True)
            except (OSError, subprocess.SubprocessError):
                return self.reply(503)
            return self.reply(200, sample.stdout, "audio/wav")
        files={"/":("index.html","text/html"),"/style.css":("style.css","text/css"),"/app.js":("app.js","text/javascript"),"/strings.js":("strings.js","text/javascript")}
        if self.path not in files:return self.reply(404)
        name,mime=files[self.path]
        self.reply(200,(ROOT/"dist"/name).read_bytes(),mime+"; charset=utf-8")
    def do_POST(self):
        if not self.allowed() or self.headers.get("Origin") not in ALLOWED:return self.reply(403)
        route = urlsplit(self.path)
        if route.path == "/gemini-key":
            try:
                size = int(self.headers.get("Content-Length", "0"))
                if not 0 < size <= 512:
                    return self.reply(400)
                key = json.loads(self.rfile.read(size))["key"].strip()
                if not 20 <= len(key) <= 256 or not key.isascii() or any(ch.isspace() for ch in key):
                    return self.reply(400)
                save_live_key(key)
            except (KeyError, ValueError, TypeError, OSError):
                return self.reply(400)
            return self.reply(200,b'{"saved":true}')
        language = parse_qs(route.query).get("language", ["ur"])[0]
        if language not in ("ur", "hi"):return self.reply(400)
        if route.path not in ("/phrase/in","/phrase/out"):return self.reply(404)
        try:size=int(self.headers.get("Content-Length","0"))
        except ValueError:return self.reply(400)
        if not 0<size<=256000 or size%2:return self.reply(400)
        try:payload=phrase(self.rfile.read(size),route.path.endswith("/out"),language)
        except Exception:return self.reply(503,b'{"error":"speech_failed"}')
        self.reply(200,json.dumps(payload).encode())
if __name__=="__main__":
    from live import run as run_live
    threading.Thread(target=lambda: asyncio.run(run_live(get_live_key, live_ready)),
                     daemon=True, name="live-translation").start()
    with ThreadingHTTPServer(("127.0.0.1",18746),API) as server:
        print("Open "+LOCAL,flush=True)
        if "--open" in sys.argv:
            webbrowser.open_new_tab(LOCAL)
        server.serve_forever()
