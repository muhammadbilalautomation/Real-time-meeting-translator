from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import json
import sys
import webbrowser
import numpy as np
from faster_whisper import WhisperModel

model = WhisperModel(sys.argv[1], device="cpu", compute_type="int8", cpu_threads=4)
page = Path(__file__).with_name("listen.html")
origin = "http://127.0.0.1:18746"

class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path != "/":
            return self.send_error(404)
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write(page.read_bytes())

    def do_POST(self):
        if self.path != "/translate" or self.headers.get("Origin") != origin or self.headers.get("Host") != "127.0.0.1:18746":
            return self.send_error(403)
        size = int(self.headers.get("Content-Length", "0"))
        if not 0 < size <= 320000 or size % 2:
            return self.send_error(400)
        samples = np.frombuffer(self.rfile.read(size), dtype="<i2").astype(np.float32) / 32768
        try:
            segments, _ = model.transcribe(samples, language="ur", task="translate", beam_size=1,
                                           condition_on_previous_text=False, vad_filter=True)
            text = " ".join(s.text.strip() for s in segments)
        except Exception:
            return self.send_error(500, "Local translation failed")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps(text).encode())

with ThreadingHTTPServer(("127.0.0.1", 18746), Handler) as server:
    if "--no-browser" not in sys.argv: webbrowser.open(origin)
    server.serve_forever()


