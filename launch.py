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
QUIET = "--no-open" in sys.argv
NO_WINDOW = subprocess.CREATE_NO_WINDOW if QUIET else 0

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

def repair_runtime(python):
    """Reconnect a Windows venv if its original Store runtime was updated."""
    config = ROOT / ".venv/pyvenv.cfg"
    fields = dict(line.split(" = ", 1) for line in config.read_text().splitlines() if " = " in line)
    original = Path(fields.get("home", "")) / "python.exe"
    if original.is_file():
        return
    version = ".".join(fields.get("version", "").split(".")[:2])
    candidates = [Path(sys.executable)]
    if "OpenAI.CodexPrimaryRuntime." in str(original):
        query = "Get-AppxPackage '*CodexPrimaryRuntime*' | Sort-Object Version -Descending | ForEach-Object { $_.InstallLocation }"
        locations = subprocess.check_output(["powershell", "-NoProfile", "-Command", query], text=True,
                                            creationflags=NO_WINDOW)
        candidates.extend(Path(line) / "dependencies/python/python.exe" for line in locations.splitlines())
    for candidate in candidates:
        if not candidate.is_file():
            continue
        probe = subprocess.run([str(candidate), "-c", "import sys; print('%d.%d' % sys.version_info[:2])"],
                               capture_output=True, text=True, creationflags=NO_WINDOW)
        if probe.stdout.strip() == version:
            subprocess.run([str(candidate), "-m", "venv", "--without-pip", "--upgrade", str(python.parents[1])],
                           check=True, creationflags=NO_WINDOW)
            return
    raise RuntimeError(f"Install Python {version} to restore the local speech service.")


def main():
    try:
        with urllib.request.urlopen(URL+"/health", timeout=1) as response:
            import json
            health = json.load(response)
            if health.get("ready") and health.get("apiVersion") == 2:
                if not QUIET:
                    webbrowser.open_new_tab(URL)
                return 0
            if health.get("ready"):
                print("Close the older translator window, then start this shortcut again.")
                return 1
    except (OSError, ValueError):
        pass
    python = ROOT/".venv/Scripts/python.exe"
    if not python.exists():
        subprocess.run([sys.executable,"-m","venv",str(ROOT/".venv")],check=True,
                       creationflags=NO_WINDOW)
    else:
        repair_runtime(python)
    probe = subprocess.run([str(python),"-c","import importlib.util as u; assert all(u.find_spec(n) for n in ('websockets','google.genai'))"],
                           creationflags=NO_WINDOW)
    if probe.returncode:
        subprocess.run([str(python),"-m","pip","install","-r",str(ROOT/"bridge/requirements.txt")],
                       check=True, creationflags=NO_WINDOW)
    env=os.environ.copy()
    env.update(OMP_NUM_THREADS="2", MKL_NUM_THREADS="2")
    key=Path(env["LOCALAPPDATA"])/"Relay/speech.dpapi"
    if key.is_file() and not env.get("DEEPGRAM_API_KEY"):
        env["DEEPGRAM_API_KEY"]=read_voice_key(key)
    command = [str(python), "-u", str(ROOT/"bridge/server.py")]
    if not QUIET:
        command.append("--open")
        return subprocess.call(command, env=env, cwd=ROOT)
    log_path = Path(env["LOCALAPPDATA"]) / "Relay/service.log"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with log_path.open("a", encoding="utf-8") as log:
        return subprocess.call(command, env=env, cwd=ROOT, stdin=subprocess.DEVNULL,
                               stdout=log, stderr=subprocess.STDOUT, creationflags=NO_WINDOW)

if __name__=="__main__":
    sys.exit(main())
