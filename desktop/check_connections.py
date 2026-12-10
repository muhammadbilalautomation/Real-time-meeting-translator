"""Optional read-only check of both Gemini Live session handshakes."""

import asyncio

from google import genai
from google.genai import types

from gemini_translator import INSTRUCTIONS, MODEL
from key_store import load_key


async def main():
    key = load_key()
    if not key:
        raise SystemExit("No saved Gemini API key")
    client = genai.Client(api_key=key)
    try:
        for direction, target in (("out", "en"), ("in", "ur")):
            config = types.LiveConnectConfig(
                response_modalities=[types.Modality.AUDIO],
                translation_config=types.TranslationConfig(
                    target_language_code=target, echo_target_language=False
                ),
                system_instruction=INSTRUCTIONS[direction],
                input_audio_transcription=types.AudioTranscriptionConfig(),
                output_audio_transcription=types.AudioTranscriptionConfig(),
            )
            try:
                async with client.aio.live.connect(model=MODEL, config=config):
                    print(f"{direction}: connected", flush=True)
            except Exception as exc:
                print(f"{direction}: {type(exc).__name__}: {str(exc)[:200]}", flush=True)
    finally:
        await client.aio.aclose()


if __name__ == "__main__":
    asyncio.run(main())
