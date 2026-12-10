"""Send speech with a short lead-in, then end idle Live API audio streams."""

from collections import deque

import numpy as np
import webrtcvad


FRAME_BYTES = 3200  # 100 ms, PCM16 mono at 16 kHz
SUBFRAME_BYTES = 640  # 20 ms accepted by WebRTC VAD


class SpeechGate:
    def __init__(self):
        self.vad = webrtcvad.Vad(2)
        self.preroll = deque(maxlen=3)
        self.active = False
        self.quiet_frames = 0

    def reset(self):
        self.preroll.clear()
        self.active = False
        self.quiet_frames = 0

    def flush(self) -> bool:
        was_active = self.active
        self.reset()
        return was_active

    def process(self, pcm: bytes) -> tuple[list[bytes], bool, bool]:
        """Return frames to send, whether to end the stream, and speech start."""
        if len(pcm) != FRAME_BYTES:
            return [], False, False
        voiced = sum(
            self.vad.is_speech(pcm[pos:pos + SUBFRAME_BYTES], 16000)
            for pos in range(0, FRAME_BYTES, SUBFRAME_BYTES)
        ) >= 2
        # Keep louder speech with unusual accents or timbre from being lost.
        if not voiced:
            samples = np.frombuffer(pcm, dtype="<i2").astype(np.float32)
            voiced = float(np.sqrt(np.mean(samples * samples))) >= 500.0

        if not self.active:
            if not voiced:
                self.preroll.append(pcm)
                return [], False, False
            frames = list(self.preroll)
            self.preroll.clear()
            self.active = True
            self.quiet_frames = 0
            frames.append(pcm)
            return frames, False, True

        self.quiet_frames = 0 if voiced else self.quiet_frames + 1
        if self.quiet_frames >= 7:
            self.reset()
            return [pcm], True, False
        return [pcm], False, False
