"""Two independent Vapi audio calls: Google Gemini text translation, one selected voice."""

import asyncio
import json
import threading
from typing import Callable

import httpx
import numpy as np
import soxr
import websockets


API_URL = "https://api.vapi.ai/call"
SYSTEM_PROMPTS = {
    "out": "Translate every Urdu utterance into natural, professional English. Say only the translation. Never answer, greet, explain, add words, or repeat earlier sentences. Preserve names and numbers.",
    "in": "Translate every English utterance into natural, simple Urdu. Say only the translation. Never answer, greet, explain, add words, or repeat earlier sentences. Preserve names and numbers.",
}


def call_payload(direction: str, provider: str, voice_id: str) -> dict:
    if direction not in SYSTEM_PROMPTS or provider not in ("11labs", "vapi") or not voice_id:
        raise ValueError("Invalid translation direction or voice selection")
    voice = {"provider": provider, "voiceId": voice_id}
    if provider == "11labs":
        # Multilingual v2 lacks Urdu; v4 Turbo supports it and is available in Vapi.
        voice["model"] = "eleven_v4_turbo"
    return {
        "name": f"RTMT-{direction}",
        "assistant": {
            "name": f"RTMT {direction} interpreter",
            "firstMessageMode": "assistant-waits-for-user",
            "transcriber": {"provider": "google", "model": "gemini-2.5-flash", "language": "Multilingual"},
            "model": {
                "provider": "google", "model": "gemini-2.5-flash",
                "messages": [{"role": "system", "content": SYSTEM_PROMPTS[direction]}],
            },
            "voice": voice,
        },
        "transport": {
            "provider": "vapi.websocket",
            "audioFormat": {"format": "pcm_s16le", "container": "raw", "sampleRate": 16000},
        },
    }


class VapiTranslator:
    def __init__(self, key: str, provider: str, voice_id: str,
                 on_status: Callable[[str, str], None],
                 on_text: Callable[[str, str, str], None],
                 on_audio: Callable[[str, bytes], None]):
        self.key = key
        self.provider = provider
        self.voice_id = voice_id
        self.on_status = on_status
        self.on_text = on_text
        self.on_audio = on_audio
        self.loop: asyncio.AbstractEventLoop | None = None
        self.queues: dict[str, asyncio.Queue[bytes]] = {}
        self.stop_event: asyncio.Event | None = None
        self.thread: threading.Thread | None = None
        self.muted = {"out": False, "in": False}
        self.failed = False

    def start(self) -> None:
        if self.thread and self.thread.is_alive():
            return
        self.thread = threading.Thread(target=self._thread_main, daemon=True, name="vapi-translation")
        self.thread.start()

    def _thread_main(self) -> None:
        try:
            asyncio.run(self._run())
        finally:
            self.loop = None
            self.on_status("both", "Error" if self.failed else "Disconnected")

    async def _run(self) -> None:
        self.loop = asyncio.get_running_loop()
        self.stop_event = asyncio.Event()
        self.queues = {name: asyncio.Queue(maxsize=20) for name in ("out", "in")}
        tasks = [asyncio.create_task(self._channel(name)) for name in ("out", "in")]
        try:
            await self.stop_event.wait()
        finally:
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)

    def offer_audio(self, direction: str, pcm: bytes) -> None:
        if not self.loop or not pcm or direction not in self.queues:
            return
        try:
            self.loop.call_soon_threadsafe(self._put_audio, direction, pcm)
        except RuntimeError:
            pass

    def _put_audio(self, direction: str, pcm: bytes) -> None:
        queue = self.queues.get(direction)
        if queue is None:
            return
        if queue.full():
            queue.get_nowait()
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
        retry = 0
        while not self.stop_event.is_set():
            try:
                self.on_status(direction, "Connecting")
                async with httpx.AsyncClient(timeout=20) as client:
                    response = await client.post(
                        API_URL,
                        headers={"Authorization": f"Bearer {self.key}"},
                        json=call_payload(direction, self.provider, self.voice_id),
                    )
                    response.raise_for_status()
                    url = response.json().get("transport", {}).get("websocketCallUrl", "")
                    if not url.startswith("wss://api.vapi.ai/"):
                        raise ValueError("Vapi did not return an audio connection")
                async with websockets.connect(url, max_size=2**22) as socket:
                    queue = self.queues[direction]
                    while not queue.empty():
                        queue.get_nowait()
                    self.on_status(direction, "Connected")
                    retry = 0
                    jobs = [asyncio.create_task(self._send(socket, direction)),
                            asyncio.create_task(self._receive(socket, direction)),
                            asyncio.create_task(self.stop_event.wait())]
                    try:
                        done, _ = await asyncio.wait(jobs, return_when=asyncio.FIRST_COMPLETED)
                        for task in done:
                            task.result()
                    finally:
                        for job in jobs:
                            job.cancel()
                        await asyncio.gather(*jobs, return_exceptions=True)
                        try:
                            await socket.send(json.dumps({"type": "end-call"}))
                        except (websockets.ConnectionClosed, OSError):
                            pass
                if not self.stop_event.is_set():
                    raise ConnectionError("Vapi call ended")
            except asyncio.CancelledError:
                raise
            except httpx.HTTPStatusError as exc:
                if not self.stop_event.is_set():
                    self.on_status(direction, f"Error {exc.response.status_code}")
                    self.failed = True
                    self.stop_event.set()
                break
            except Exception as exc:
                if self.stop_event.is_set():
                    break
                retry += 1
                if retry >= 3:
                    self.on_status(direction, f"Error {type(exc).__name__}")
                    self.failed = True
                    self.stop_event.set()
                    break
                self.on_status(direction, f"Reconnecting ({type(exc).__name__})")
                await asyncio.sleep(min(2 ** min(retry, 3), 8))

    async def _send(self, socket, direction: str) -> None:
        queue = self.queues[direction]
        while True:
            pcm = await queue.get()
            if len(pcm) != 3200:
                continue
            await socket.send(bytes(3200) if self.muted[direction] else pcm)

    async def _receive(self, socket, direction: str) -> None:
        converter = soxr.ResampleStream(16000, 24000, 1, dtype="float32", quality="LQ")
        async for message in socket:
            if isinstance(message, bytes):
                if len(message) % 2:
                    continue
                samples = np.frombuffer(message, dtype="<i2").astype(np.float32) / 32768
                converted = converter.resample_chunk(samples)
                if converted.size:
                    self.on_audio(direction, (np.clip(converted, -1, 1) * 32767).astype("<i2").tobytes())
                continue
            try:
                event = json.loads(message)
            except (TypeError, ValueError):
                continue
            # Vapi may wrap client events in {"message": ...}; final-only
            # transcripts can also use a qualified event type.
            payload = event.get("message", event)
            if not isinstance(payload, dict):
                continue
            event_type = payload.get("type", "")
            is_final = (payload.get("transcriptType") == "final" or
                        event_type == 'transcript[transcriptType="final"]')
            if event_type in ("transcript", 'transcript[transcriptType="final"]') and is_final:
                role = "source" if payload.get("role") == "user" else "translation"
                text = payload.get("transcript", "")
                if text:
                    self.on_text(direction, role, text)
