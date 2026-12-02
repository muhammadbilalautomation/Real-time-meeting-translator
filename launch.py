"""Start the installed studio, or guide a fresh Windows installation."""
import ctypes
from ctypes import wintypes
import os
from pathlib import Path
import subprocess
import sys
import urllib.request
import webbrowser

ROOT = Path(__file__).resolve().parent
URL = "http://127.0.0.1:18746"

def read_voice_key(path):
    class Blob(ctypes.Structure):
        _fields_ = [("size", wintypes.DWORD), ("data", ctypes.c_void_p)]
    data = bytes.fromhex(path.read_text(encoding="utf-8-sig").strip())
    buffer = ctypes.create_string_buffer(data)
    source = Blob(len(data), ctypes.cast(buffer, ctypes.c_void_p))
    result = Blob()
    if not ctypes.windll.crypt32.CryptUnprotectData(ctypes.byref(source), None, None, None, None, 1, ctypes.byref(result)):
        raise OSError("Windows could not unlock the saved Relay key.")
    try:
        return ctypes.string_at(result.data, result.size).decode("utf-16-le")
    finally:
        ctypes.memset(result.data, 0, result.size)
        ctypes.windll.kernel32.LocalFree(ctypes.c_void_p(result.data))

def main():
    try:
        with urllib.request.urlopen(URL+"/health", timeout=1) as response:
            import json
            if json.load(response).get("ready"):
                webbrowser.open_new_tab(URL)
                return 0
    except (OSError, ValueError):
        pass
    python = ROOT/".venv/Scripts/python.exe"
    if not python.exists():
        subprocess.run([sys.executable,"-m","venv",str(ROOT/".venv")],check=True)
    probe = subprocess.run([str(python),"-c","import importlib.util as u; assert all(u.find_spec(n) for n in ('torch','transformers','faster_whisper','sentencepiece','sacremoses'))"])
    if probe.returncode:
        subprocess.run([str(python),"-m","pip","install","-r",str(ROOT/"bridge/requirements.txt")],check=True)
    env=os.environ.copy()
    env.update(OMP_NUM_THREADS="2", MKL_NUM_THREADS="2")
    key=Path(env["LOCALAPPDATA"])/"Relay/speech.dpapi"
    if key.is_file() and not env.get("DEEPGRAM_API_KEY"):
        env["DEEPGRAM_API_KEY"]=read_voice_key(key)
    return subprocess.call([str(python),"-u",str(ROOT/"bridge/server.py"),"--open"],env=env,cwd=ROOT)

if __name__=="__main__":
    sys.exit(main())
