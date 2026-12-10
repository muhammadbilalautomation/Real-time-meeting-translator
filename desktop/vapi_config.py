"""Local, non-secret voice selection for the optional Vapi route."""

import json
import os
from pathlib import Path
import re


VOICE_FILE = Path(os.environ.get("LOCALAPPDATA", "")) / "RealTimeMeetingTranslator" / "vapi-voice.json"


def load_voice() -> tuple[str, str]:
    try:
        data = json.loads(VOICE_FILE.read_text(encoding="utf-8"))
        provider = data.get("provider", "11labs")
        voice_id = data.get("voice_id", "")
        if provider in ("11labs", "vapi") and isinstance(voice_id, str):
            return provider, voice_id
    except (OSError, ValueError, TypeError):
        pass
    return "11labs", ""


def save_voice(provider: str, voice_id: str) -> None:
    voice_id = voice_id.strip()
    if provider not in ("11labs", "vapi") or not re.fullmatch(r"[A-Za-z0-9_-]{2,80}", voice_id):
        raise ValueError("Choose a provider and enter a valid voice ID.")
    VOICE_FILE.parent.mkdir(parents=True, exist_ok=True)
    VOICE_FILE.write_text(json.dumps({"provider": provider, "voice_id": voice_id}), encoding="utf-8")
