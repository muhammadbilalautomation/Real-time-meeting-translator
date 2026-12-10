"""A translated turn must not end a meeting's live audio stream."""

import asyncio
import json
import unittest
from contextlib import asynccontextmanager
from types import SimpleNamespace
from unittest.mock import patch

from bridge import live


class Browser:
    request = SimpleNamespace(path="/live?direction=out&language=ur")

    def __init__(self):
        self.sent = []
        self.two_audio_chunks = asyncio.Event()

    async def send(self, data):
        self.sent.append(data)
        if sum(isinstance(item, bytes) for item in self.sent) == 2:
            self.two_audio_chunks.set()

    async def close(self, **_):
        pass

    async def __aiter__(self):
        while True:
            await asyncio.sleep(3600)
            yield b"\0\0"


class Session:
    def __init__(self):
        self.receive_calls = 0

    async def receive(self):
        self.receive_calls += 1
        if self.receive_calls > 2:
            await asyncio.Future()
        index = self.receive_calls
        yield SimpleNamespace(server_content=SimpleNamespace(
            input_transcription=SimpleNamespace(text=f"heard {index}"),
            output_transcription=SimpleNamespace(text=f"translated {index}"),
            model_turn=SimpleNamespace(parts=[SimpleNamespace(
                inline_data=SimpleNamespace(data=bytes([index, 0]))
            )]),
        ))


class Client:
    def __init__(self, session):
        self.aio = SimpleNamespace(live=self, aclose=self.aclose)
        self.session = session

    @asynccontextmanager
    async def connect(self, **_):
        yield self.session

    async def aclose(self):
        pass


class LiveStreamTest(unittest.IsolatedAsyncioTestCase):
    async def test_multiple_translated_turns_share_one_meeting_stream(self):
        browser = Browser()
        session = Session()
        with patch.object(live.genai, "Client", return_value=Client(session)):
            relay_task = asyncio.create_task(live.relay(browser, lambda: "test-key"))
            try:
                await asyncio.wait_for(browser.two_audio_chunks.wait(), timeout=2)
                self.assertFalse(relay_task.done())
            finally:
                relay_task.cancel()
                await asyncio.gather(relay_task, return_exceptions=True)

        self.assertGreaterEqual(session.receive_calls, 2)
        transcripts = [json.loads(item)["text"] for item in browser.sent
                       if isinstance(item, str) and '"transcript"' in item]
        self.assertEqual(transcripts, ["translated 1", "translated 2"])
        sources = [json.loads(item)["text"] for item in browser.sent
                   if isinstance(item, str) and '"source_transcript"' in item]
        self.assertEqual(sources, ["heard 1", "heard 2"])
        self.assertEqual([item for item in browser.sent if isinstance(item, bytes)],
                         [b"\x01\x00", b"\x02\x00"])


if __name__ == "__main__":
    unittest.main()
