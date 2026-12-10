"""Check the optional Vapi pipeline without making billable calls."""

import asyncio
import json
from pathlib import Path
import sys
import unittest

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "desktop"))

from vapi_translator import VapiTranslator, call_payload


class FakeSocket:
    def __init__(self, messages):
        self.messages = messages

    def __aiter__(self):
        return self

    async def __anext__(self):
        if not self.messages:
            raise StopAsyncIteration
        return self.messages.pop(0)


class VapiTranslatorTest(unittest.IsolatedAsyncioTestCase):
    def test_two_transient_calls_have_separate_translation_prompts(self):
        outgoing = call_payload("out", "11labs", "voice123")
        incoming = call_payload("in", "11labs", "voice123")
        self.assertIn("Urdu", outgoing["assistant"]["model"]["messages"][0]["content"])
        self.assertIn("English", incoming["assistant"]["model"]["messages"][0]["content"])
        self.assertEqual(outgoing["assistant"]["voice"]["voiceId"],
                         incoming["assistant"]["voice"]["voiceId"])
        self.assertEqual(incoming["assistant"]["voice"]["model"], "eleven_v4_turbo")
        self.assertEqual(outgoing["transport"]["audioFormat"]["sampleRate"], 16000)

    async def test_audio_and_final_transcripts_are_forwarded_once(self):
        texts = []
        audio = []
        translator = VapiTranslator("test", "11labs", "voice123", lambda *_: None,
                                    lambda *parts: texts.append(parts),
                                    lambda *parts: audio.append(parts))
        pcm = np.full(1600, 1000, dtype="<i2").tobytes()
        socket = FakeSocket([
            json.dumps({"type": "transcript", "role": "user", "transcriptType": "partial", "transcript": "hello"}),
            json.dumps({"type": "transcript", "role": "user", "transcriptType": "final", "transcript": "hello"}),
            pcm,
            json.dumps({"type": "transcript", "role": "assistant", "transcriptType": "final", "transcript": "سلام"}),
            json.dumps({"message": {"type": 'transcript[transcriptType="final"]',
                                    "role": "assistant", "transcript": "آپ کیسے ہیں؟"}}),
        ])
        await translator._receive(socket, "in")
        self.assertEqual(texts, [("in", "source", "hello"), ("in", "translation", "سلام"),
                                 ("in", "translation", "آپ کیسے ہیں؟")])
        self.assertEqual(len(audio), 1)
        self.assertGreater(len(audio[0][1]), len(pcm))


if __name__ == "__main__":
    unittest.main()
