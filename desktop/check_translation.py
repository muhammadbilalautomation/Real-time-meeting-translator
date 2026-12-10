"""Optional synthetic speech test for both cloud translation channels."""

import io
import subprocess
import sys
import time
import wave

import numpy as np
import soxr

from gemini_translator import LiveTranslator
from key_store import load_key


ESPEAK = r"C:\Program Files\eSpeak NG\espeak-ng.exe"
sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")


def speech(voice: str, words: str) -> bytes:
    wav = subprocess.run([ESPEAK, "-v", voice, "--stdout", words],
                         capture_output=True, check=True).stdout
    with wave.open(io.BytesIO(wav), "rb") as reader:
        source_rate = reader.getframerate()
        data = np.frombuffer(reader.readframes(reader.getnframes()), dtype="<i2")
    resampled = soxr.resample(data.astype(np.float32) / 32768,
                             source_rate, 16000)
    return (np.clip(resampled, -1, 1) * 32767).astype("<i2").tobytes()


def main():
    key = load_key()
    if not key:
        raise SystemExit("No saved Gemini key")
    states = {"out": "", "in": ""}
    audible = {"out": 0, "in": 0}
    texts = {"out": [], "in": []}

    def status(direction, value):
        if direction in states:
            states[direction] = value
            print(f"{direction}: {value}", flush=True)

    def text(direction, kind, value):
        texts[direction].append((kind, value))
        print(f"{direction} {kind}: {value}", flush=True)

    def audio(direction, pcm):
        if any(pcm):
            audible[direction] += len(pcm)

    translator = LiveTranslator(key, status, text, audio)
    translator.start()
    try:
        until = time.monotonic() + 20
        while time.monotonic() < until and not all(v == "Connected" for v in states.values()):
            time.sleep(0.1)
        if not all(v == "Connected" for v in states.values()):
            raise RuntimeError(f"Connection incomplete: {states}")
        samples = {
            "out": speech("ur", "آپ کہاں ہیں؟"),
            "in": speech("en", "Hello. Where are you today?"),
        }
        for offset in range(0, max(map(len, samples.values())) + 16000, 3200):
            for direction, data in samples.items():
                translator.offer_audio(direction, data[offset:offset + 3200] or bytes(3200))
            time.sleep(0.1)
        time.sleep(12)
        print(f"audio bytes: {audible}", flush=True)
        print(f"text events: { {name: len(items) for name, items in texts.items()} }", flush=True)
    finally:
        translator.stop()


if __name__ == "__main__":
    main()
