"""Two independent, continuously streaming Gemini speech interpreters."""

import asyncio
import threading
from typing import Callable

from google import genai
from google.genai import types
from speech_gate import SpeechGate


# Dedicated translation model: generic Flash chat models do not provide the
# same simultaneous speech-to-speech translation configuration.
MODEL = "gemini-4-live-translate"
VOICE = "Charon"
INSTRUCTIONS = {
    "out": (
        "You are a simultaneous interpreter for a live freelance client meeting. "
        "Translate only newly received Urdu speech into professional English. "
        "Never answer, explain, summarize, or repeat any words translated earlier. "
        "Output each spoken idea once, in order. Preserve names, numbers and technical terms."
    ),
    "in": (
        "You are a simultaneous interpreter for a live freelance client meeting. "
        "Translate only newly received English speech into natural, simple Urdu. "
        "Never answer, explain, summarize, or repeat any words translated earlier. "
        "Output each spoken idea once, in order. Preserve names, numbers and technical terms."
    ),
}


class LiveTranslator:
    def __init__(self, key: str, on_status: Callable[[str, str], None],
                 on_text: Callable[[str, str, str], None],
                 on_audio: Callable[[str, bytes], None]):
        self.key = key
        self.on_status = on_status
        self.on_text = on_text
        self.on_audio = on_audio
        self.loop: asyncio.AbstractEventLoop | None = None
        self.queues: dict[str, asyncio.Queue[bytes]] = {}
        self.stop_event: asyncio.Event | None = None
        self.thread: threading.Thread | None = None
        self.muted = {"out": False, "in": False}

    def start(self) -> None:
        if self.thread and self.thread.is_alive():
            return
        self.thread = threading.Thread(target=self._thread_main, daemon=True,
                                       name="gemini-live-translation")
        self.thread.start()

    def _thread_main(self) -> None:
        try:
            asyncio.run(self._run())
        finally:
            self.loop = None
            self.on_status("both", "Disconnected")

    async def _run(self) -> None:
        self.loop = asyncio.get_running_loop()
        self.stop_event = asyncio.Event()
        self.queues = {name: asyncio.Queue(maxsize=30) for name in ("out", "in")}
        tasks = [asyncio.create_task(self._channel(name)) for name in ("out", "in")]
        try:
            await self.stop_event.wait()
        finally:
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)

    def offer_audio(self, direction: str, pcm: bytes) -> None:
        loop = self.loop
        if not loop or direction not in ("out", "in") or not pcm:
            return
        try:
            loop.call_soon_threadsafe(self._put_audio, direction, pcm)
        except RuntimeError:
            pass

    def _put_audio(self, direction: str, pcm: bytes) -> None:
        queue = self.queues.get(direction)
        if queue is None:
            return
        if queue.full():
            queue.get_nowait()  # Drop stale input instead of translating seconds late.
        queue.put_nowait(pcm)

    def set_muted(self, direction: str, muted: bool) -> None:
        self.muted[direction] = muted

    def stop(self) -> None:
        if self.loop and self.stop_event:
            try:
                self.loop.call_soon_threadsafe(self.stop_event.set)
            except RuntimeError:
                pass
        if self.thread and self.thread.is_alive():
            self.thread.join(timeout=4)

    async def _channel(self, direction: str) -> None:
        target = "en" if direction == "out" else "ur"
        retry = 0
        while not self.stop_event.is_set():
            client = genai.Client(api_key=self.key, http_options={"api_version": "v1beta"})
            config = types.LiveConnectConfig(
                response_modalities=[types.Modality.AUDIO],
                translation_config=types.TranslationConfig(
                    target_language_code=target, echo_target_language=False
                ),
                system_instruction=INSTRUCTIONS[direction],
                speech_config=types.SpeechConfig(
                    voice_config=types.VoiceConfig(
                        prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name=VOICE)
                    )
                ),
                input_audio_transcription=types.AudioTranscriptionConfig(),
                output_audio_transcription=types.AudioTranscriptionConfig(),
            )
            try:
                self.on_status(direction, "Connecting")
                async with client.aio.live.connect(model=MODEL, config=config) as session:
                    # Captured frames from an earlier socket must never play again.
                    queue = self.queues[direction]
                    while not queue.empty():
                        queue.get_nowait()
                    retry = 0
                    self.on_status(direction, "Connected")
                    jobs = [asyncio.create_task(self._send(session, direction)),
                            asyncio.create_task(self._receive(session, direction)),
                            asyncio.create_task(self.stop_event.wait())]
                    try:
                        done, _ = await asyncio.wait(jobs, return_when=asyncio.FIRST_COMPLETED)
                        for task in done:
                            task.result()
                    finally:
                        for job in jobs:
                            job.cancel()
                        await asyncio.gather(*jobs, return_exceptions=True)
                if not self.stop_event.is_set():
                    raise ConnectionError("Live session ended")
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                if self.stop_event.is_set():
                    break
                self.on_status(direction, f"Reconnecting ({type(exc).__name__})")
                retry += 1
                await asyncio.sleep(min(2 ** min(retry, 3), 8))
            finally:
                await client.aio.aclose()

    async def _send(self, session, direction: str) -> None:
        queue = self.queues[direction]
        gate = SpeechGate()
        while True:
            pcm = await queue.get()
            if len(pcm) % 2 or len(pcm) > 32768:
                continue
            if self.muted[direction]:
                if gate.flush():
                    await session.send_realtime_input(audio_stream_end=True)
                continue
            frames, stream_end, _ = gate.process(pcm)
            for frame in frames:
                await session.send_realtime_input(
                    audio=types.Blob(data=frame, mime_type="audio/pcm;rate=16000")
                )
            if stream_end:
                await session.send_realtime_input(audio_stream_end=True)

    async def _receive(self, session, direction: str) -> None:
        # google-genai receive() finishes after each translated turn.
        while True:
            async for response in session.receive():
                content = response.server_content
                if not content:
                    continue
                if content.input_transcription and content.input_transcription.text:
                    self.on_text(direction, "source", content.input_transcription.text)
                if content.output_transcription and content.output_transcription.text:
                    self.on_text(direction, "translation", content.output_transcription.text)
                if content.model_turn:
                    for part in content.model_turn.parts:
                        if part.inline_data and isinstance(part.inline_data.data, bytes):
                            self.on_audio(direction, part.inline_data.data)
