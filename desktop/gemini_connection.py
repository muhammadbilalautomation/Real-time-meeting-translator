"""Verify a Gemini Live Translate connection without exposing the stored key."""

import asyncio

from google import genai
from google.genai import types

from gemini_translator import MODEL, VOICE


async def _connect(key: str) -> None:
    client = genai.Client(api_key=key, http_options={"api_version": "v1beta"})
    try:
        config = types.LiveConnectConfig(
            response_modalities=[types.Modality.AUDIO],
            translation_config=types.TranslationConfig(
                target_language_code="en", echo_target_language=False
            ),
            speech_config=types.SpeechConfig(
                voice_config=types.VoiceConfig(
                    prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name=VOICE)
                )
            ),
        )
        async with client.aio.live.connect(model=MODEL, config=config):
            pass
    finally:
        await client.aio.aclose()


def verify_connection(key: str) -> str:
    """Return connected, invalid, or failed; never return server text with secrets."""
    try:
        asyncio.run(asyncio.wait_for(_connect(key), timeout=15))
        return "connected"
    except Exception as exc:
        text = str(exc).lower()
        if any(part in text for part in ("api key", "api_key", "invalid key", "401", "403", "permission denied")):
            return "invalid"
        return "failed"
