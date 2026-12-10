"""Two independent, loopback-only Gemini Live Translate audio streams."""
import asyncio
import json
from contextlib import AsyncExitStack
from urllib.parse import parse_qs, urlsplit

from google import genai
from google.genai import types
from websockets.asyncio.server import serve


MODEL = "gemini-3.5-live-translate-preview"
ORIGINS = ["http://127.0.0.1:18746", "https://bilal-meeting-translator.trusteesbotswana7.chatgpt.site"]
PORT = 18747


async def relay(browser, get_key):
    route = urlsplit(browser.request.path)
    if route.path != "/live":
        await browser.close(code=1008, reason="Unknown route")
        return
    query = parse_qs(route.query)
    direction = query.get("direction", [""])[0]
    language = query.get("language", [""])[0]
    if direction not in ("in", "out") or language not in ("ur", "hi"):
        await browser.close(code=1008, reason="Invalid language or direction")
        return
    key = get_key()
    if not key:
        await browser.send(json.dumps({"type": "error", "code": "key_missing"}))
        await browser.close()
        return
    target = "en" if direction == "out" else language
    client = genai.Client(api_key=key)
    config = types.LiveConnectConfig(
        response_modalities=[types.Modality.AUDIO],
        translation_config=types.TranslationConfig(
            target_language_code=target, echo_target_language=False
        ),
        input_audio_transcription=types.AudioTranscriptionConfig(),
        output_audio_transcription=types.AudioTranscriptionConfig(),
    )
    try:
        async with AsyncExitStack() as stack:
            for attempt in range(2):
                try:
                    session = await stack.enter_async_context(
                        client.aio.live.connect(model=MODEL, config=config)
                    )
                except OSError:
                    if attempt:
                        raise
                    await asyncio.sleep(0.75)
                else:
                    break
            await browser.send(json.dumps({"type": "ready"}))

            async def send_audio():
                async for pcm in browser:
                    if not isinstance(pcm, bytes) or not 0 < len(pcm) <= 32768 or len(pcm) % 2:
                        continue
                    await session.send_realtime_input(
                        audio=types.Blob(data=pcm, mime_type="audio/pcm;rate=16000")
                    )

            async def receive_audio():
                # The SDK's receive() iterator ends after each translated turn,
                # while the meeting and its audio stream must continue.
                while True:
                    async for response in session.receive():
                        content = response.server_content
                        if not content:
                            continue
                        if content.input_transcription and content.input_transcription.text:
                            await browser.send(json.dumps({
                                "type": "source_transcript", "text": content.input_transcription.text
                            }))
                        if content.output_transcription and content.output_transcription.text:
                            await browser.send(json.dumps({
                                "type": "transcript", "text": content.output_transcription.text
                            }))
                        if content.model_turn:
                            for part in content.model_turn.parts:
                                if part.inline_data and isinstance(part.inline_data.data, bytes):
                                    await browser.send(part.inline_data.data)

            tasks = [asyncio.create_task(send_audio()), asyncio.create_task(receive_audio())]
            try:
                done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
                for task in done:
                    task.result()
            finally:
                for task in tasks:
                    task.cancel()
                await asyncio.gather(*tasks, return_exceptions=True)
    except Exception as exc:
        # Never send credentials or provider exception bodies to the browser.
        print(f"Live {direction} stream failed: {type(exc).__name__}", flush=True)
        try:
            await browser.send(json.dumps({"type": "error", "code": "provider_unavailable"}))
        except Exception:
            pass
    finally:
        await client.aio.aclose()


async def run(get_key, ready):
    async with serve(lambda ws: relay(ws, get_key), "127.0.0.1", PORT,
                     origins=ORIGINS, max_size=32768) as server:
        ready.set()
        await server.serve_forever()
