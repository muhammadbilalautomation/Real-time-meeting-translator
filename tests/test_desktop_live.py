"""Desktop stream keeps translating after the provider ends a spoken turn."""

import asyncio
import numpy as np
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "desktop"))

from audio_handler import AudioSink, DeviceRef, current_audio_route, validate_routes
from gemini_translator import LiveTranslator
from speech_gate import SpeechGate


class FakeSession:
    def __init__(self):
        self.calls = 0

    async def receive(self):
        self.calls += 1
        if self.calls > 2:
            await asyncio.Future()
        number = self.calls
        yield SimpleNamespace(server_content=SimpleNamespace(
            input_transcription=SimpleNamespace(text=f"source {number}"),
            output_transcription=SimpleNamespace(text=f"translated {number}"),
            model_turn=SimpleNamespace(parts=[SimpleNamespace(
                inline_data=SimpleNamespace(data=bytes([number, 0]))
            )]),
        ))


class DesktopLiveTest(unittest.IsolatedAsyncioTestCase):
    async def test_two_turns_on_one_session(self):
        texts = []
        audio = []
        translator = LiveTranslator("test", lambda *_: None,
                                    lambda *parts: texts.append(parts),
                                    lambda *parts: audio.append(parts))
        session = FakeSession()
        task = asyncio.create_task(translator._receive(session, "out"))
        try:
            for _ in range(10):
                await asyncio.sleep(0)
                if len(audio) == 2:
                    break
            self.assertEqual(session.calls, 3)
            self.assertEqual([entry[2] for entry in texts if entry[1] == "translation"],
                             ["translated 1", "translated 2"])
            self.assertEqual([item[1] for item in audio], [b"\x01\x00", b"\x02\x00"])
        finally:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)

    def test_one_cable_cannot_feed_both_directions(self):
        mic = DeviceRef("audio:1", "Mic", "Microphone", 48000, 1)
        cable = DeviceRef("audio:2", "Cable In", "CABLE Input (VB-Audio Virtual Cable)", 48000, 2)
        meeting = DeviceRef("audio:3", "Cable Out", "CABLE Output (VB-Audio Virtual Cable)", 48000, 1)
        headphones = DeviceRef("audio:4", "Headphones", "Headphones", 48000, 2)
        with self.assertRaises(ValueError):
            validate_routes(mic, cable, meeting, headphones)

    def test_independent_return_cable_is_allowed(self):
        mic = DeviceRef("audio:1", "Mic", "Microphone", 48000, 1)
        cable = DeviceRef("audio:2", "Cable In", "CABLE Input (VB-Audio Virtual Cable)", 48000, 2)
        meeting = DeviceRef("audio:3", "Cable A Out", "CABLE-A Output (VB-Audio Cable A)", 48000, 1)
        headphones = DeviceRef("audio:4", "Headphones", "Headphones", 48000, 2)
        validate_routes(mic, cable, meeting, headphones)

    def test_audio_device_is_resolved_after_windows_renumbers_it(self):
        selected = DeviceRef("audio:24", "Realtek mic · WASAPI", "Realtek mic", 48000, 2)
        current = DeviceRef("audio:22", "Realtek mic · WASAPI", "Realtek mic", 48000, 2)
        self.assertEqual(current_audio_route(selected, [current]), current)
        with self.assertRaisesRegex(ValueError, "Refresh devices"):
            current_audio_route(selected, [])

    def test_speech_gate_stops_idle_audio_and_resumes(self):
        gate = SpeechGate()
        silent = bytes(3200)
        loud = np.full(1600, 1200, dtype="<i2").tobytes()
        for _ in range(4):
            self.assertEqual(gate.process(silent), ([], False, False))
        frames, ended, started = gate.process(loud)
        self.assertTrue(started)
        self.assertFalse(ended)
        self.assertEqual(frames[-1], loud)
        endings = sum(gate.process(silent)[1] for _ in range(20))
        self.assertEqual(endings, 1)
        frames, ended, started = gate.process(loud)
        self.assertTrue(started)
        self.assertEqual(frames[-1], loud)

    def test_sink_reports_real_audio_only(self):
        headphones = DeviceRef("audio:4", "Headphones", "Headphones", 48000, 2)
        sink = AudioSink(headphones, lambda: None)
        self.assertFalse(sink.push_pcm(bytes(4800)))
        tone = (np.sin(np.arange(2400) * 2 * np.pi * 440 / 24000) * 3000).astype("<i2")
        self.assertTrue(sink.push_pcm(tone.tobytes()))
        self.assertGreater(sink.queued, 0)


if __name__ == "__main__":
    unittest.main()
