"""Create a spoken cable test with Windows' built-in English voice."""

import base64
from pathlib import Path
import subprocess
import tempfile
import wave

import numpy as np
import soxr


MESSAGE = "This is a test of the meeting translator. Can you hear this English voice?"


def spoken_test_pcm() -> bytes:
    with tempfile.TemporaryDirectory(prefix="rtmt-speech-") as directory:
        target = Path(directory) / "test.wav"
        script = (
            "Add-Type -AssemblyName System.Speech; "
            "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
            f"$s.SetOutputToWaveFile('{target}'); "
            f"$s.Speak('{MESSAGE}'); "
            "$s.Dispose()"
        )
        encoded = base64.b64encode(script.encode("utf-16-le")).decode("ascii")
        subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-EncodedCommand", encoded],
            check=True, capture_output=True, timeout=20,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        with wave.open(str(target), "rb") as reader:
            channels = reader.getnchannels()
            rate = reader.getframerate()
            width = reader.getsampwidth()
            if width != 2:
                raise ValueError("Windows test voice did not produce 16-bit audio")
            samples = np.frombuffer(reader.readframes(reader.getnframes()), dtype="<i2")
    if channels > 1:
        samples = samples.reshape(-1, channels).mean(axis=1)
    converted = soxr.resample(samples.astype(np.float32) / 32768, rate, 24000)
    return (np.clip(converted, -1, 1) * 32767).astype("<i2").tobytes()
