"""Protect the Gemini key for the current Windows user with DPAPI."""

import ctypes
from ctypes import wintypes
import os
from pathlib import Path


KEY_FILE = Path(os.environ.get("LOCALAPPDATA", "")) / "Relay" / "gemini.dpapi"
VAPI_KEY_FILE = Path(os.environ.get("LOCALAPPDATA", "")) / "RealTimeMeetingTranslator" / "vapi.dpapi"


class Blob(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("data", ctypes.c_void_p)]


def save_key(key: str, path: Path = KEY_FILE) -> None:
    key = key.strip()
    if not key:
        raise ValueError("Enter a Gemini API key first.")
    raw = bytearray(key.encode("utf-16-le"))
    buffer = ctypes.create_string_buffer(bytes(raw))
    source = Blob(len(raw), ctypes.cast(buffer, ctypes.c_void_p))
    result = Blob()
    try:
        if not ctypes.windll.crypt32.CryptProtectData(
            ctypes.byref(source), None, None, None, None, 1, ctypes.byref(result)
        ):
            raise OSError("Windows could not protect the API key.")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(ctypes.string_at(result.data, result.size).hex(), encoding="ascii")
    finally:
        ctypes.memset(ctypes.addressof(buffer), 0, len(buffer))
        for i in range(len(raw)):
            raw[i] = 0
        if result.data:
            ctypes.windll.kernel32.LocalFree(ctypes.c_void_p(result.data))


def load_key(path: Path = KEY_FILE) -> str | None:
    if not path.is_file():
        return os.environ.get("GEMINI_API_KEY" if path == KEY_FILE else "VAPI_API_KEY")
    raw = bytes.fromhex(path.read_text(encoding="utf-8-sig").strip())
    buffer = ctypes.create_string_buffer(raw)
    source = Blob(len(raw), ctypes.cast(buffer, ctypes.c_void_p))
    result = Blob()
    if not ctypes.windll.crypt32.CryptUnprotectData(
        ctypes.byref(source), None, None, None, None, 1, ctypes.byref(result)
    ):
        raise OSError("Windows could not unlock the saved API key.")
    try:
        return ctypes.string_at(result.data, result.size).decode("utf-16-le")
    finally:
        ctypes.memset(result.data, 0, result.size)
        ctypes.windll.kernel32.LocalFree(ctypes.c_void_p(result.data))
