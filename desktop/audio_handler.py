"""Isolated meeting capture and low-latency physical audio routes."""

from collections import deque
from dataclasses import dataclass
import threading
from typing import Callable

import capture_system_or_process_audio as cspa
import numpy as np
import psutil
import sounddevice as sd
import soxr


INPUT_RATE = 16000
OUTPUT_RATE = 24000
FRAME_SAMPLES = 1600  # 100 ms sent to Gemini


@dataclass(frozen=True)
class DeviceRef:
    route: str
    label: str
    name: str
    rate: int
    channels: int


def sound_devices() -> tuple[list[DeviceRef], list[DeviceRef]]:
    inputs: list[DeviceRef] = []
    outputs: list[DeviceRef] = []
    apis = sd.query_hostapis()
    all_devices = sd.query_devices()
    wasapi_available = any("WASAPI" in api["name"].upper() for api in apis)
    for index, item in enumerate(all_devices):
        api_name = apis[item["hostapi"]]["name"]
        # VB-Audio Point's virtual endpoints may be exposed only by WDM-KS.
        lower_name = item["name"].lower()
        point_cable = "vb-audio point" in lower_name
        bluetooth_headphones = any(token in lower_name for token in ("airpads pro", "airpods pro"))
        if wasapi_available and "WASAPI" not in api_name.upper() and not (point_cable or bluetooth_headphones):
            continue
        label = f"{item['name']} · {api_name}"
        rate = int(round(item["default_samplerate"]))
        if item["max_input_channels"]:
            inputs.append(DeviceRef(f"audio:{index}", label, item["name"], rate,
                                    item["max_input_channels"]))
        if item["max_output_channels"]:
            outputs.append(DeviceRef(f"audio:{index}", label, item["name"], rate,
                                     item["max_output_channels"]))
    return inputs, outputs


def current_audio_route(selected: DeviceRef, available: list[DeviceRef]) -> DeviceRef:
    """Resolve a displayed device again because Windows may renumber it."""
    if not selected.route.startswith("audio:"):
        return selected
    match = next((device for device in available if device.label == selected.label), None)
    if match is None:
        raise ValueError(
            f"{selected.name} is no longer available. Reconnect it, then press Refresh devices."
        )
    return match


def meeting_applications() -> list[DeviceRef]:
    results: list[DeviceRef] = []
    seen: set[int] = set()
    try:
        catalog = cspa.discover(active_only=False)
        for target in catalog.applications:
            pid = target.pid
            name = target.name or "Application"
            if not pid or pid in seen:
                continue
            if not any(word in name.lower() for word in ("chrome", "zoom", "teams", "edge")):
                continue
            seen.add(pid)
            results.append(DeviceRef(f"app:{pid}", f"{name} · meeting app (PID {pid})",
                                     name, INPUT_RATE, 1))
    except Exception:
        pass
    # The capture catalog can omit a silent browser before a meeting starts.
    # Include its root process so the user can set up routes in advance.
    for process in psutil.process_iter(["pid", "name", "ppid", "cmdline"]):
        try:
            info = process.info
            name = info["name"] or ""
            lower = name.lower()
            if not any(word in lower for word in ("chrome.exe", "msedge.exe", "zoom.exe", "teams.exe", "ms-teams.exe")):
                continue
            args = info["cmdline"] or []
            if any(arg.startswith("--type=") for arg in args):
                continue
            parent = process.parent()
            if parent and (parent.name() or "").lower() == lower:
                continue
            pid = info["pid"]
            if pid not in seen:
                seen.add(pid)
                results.append(DeviceRef(f"app:{pid}", f"{name} · meeting app (PID {pid})",
                                         name, INPUT_RATE, 1))
        except (psutil.Error, OSError):
            continue
    return results


def validate_routes(mic: DeviceRef, cable: DeviceRef, meeting: DeviceRef,
                    headphones: DeviceRef) -> None:
    if mic.route == meeting.route:
        raise ValueError("The meeting capture cannot use your microphone.")
    if cable.route == headphones.route:
        raise ValueError("Choose physical headphones, separate from the meeting cable.")
    if "cable" not in cable.name.lower() and "virtual" not in cable.name.lower():
        raise ValueError("Send English to a virtual cable output such as CABLE Input.")
    if meeting.route.startswith("audio:"):
        output_name = cable.name.lower()
        input_name = meeting.name.lower()
        # VB-CABLE's Input/Output endpoints are one route, even though Windows
        # lists them as two devices. CABLE-A and CABLE-B are independent routes.
        def family(name: str) -> str | None:
            if "cable-a" in name or "cable a" in name:
                return "a"
            if "cable-b" in name or "cable b" in name:
                return "b"
            if "vb-audio virtual cable" in name:
                return "default"
            return None

        if family(input_name) is not None and family(input_name) == family(output_name):
            raise ValueError("Meeting input and translated output use the same virtual cable. Choose a separate return cable.")
        if input_name == output_name.replace("input", "output"):
            raise ValueError("The incoming route is the same cable used as the meeting microphone.")


class MicrophoneCapture:
    def __init__(self, device: DeviceRef, on_pcm: Callable[[bytes], None]):
        self.device = device
        self.on_pcm = on_pcm
        self.resampler = soxr.ResampleStream(device.rate, INPUT_RATE, 1,
                                              dtype="float32", quality="LQ")
        self.pending = bytearray()
        self.stream = None

    def start(self) -> None:
        def callback(indata, frames, time_info, status):
            mono = indata[:, 0].copy()
            converted = self.resampler.resample_chunk(mono)
            if not converted.size:
                return
            pcm = (np.clip(converted, -1.0, 1.0) * 32767).astype("<i2")
            self.pending.extend(pcm.tobytes())
            while len(self.pending) >= FRAME_SAMPLES * 2:
                self.on_pcm(bytes(self.pending[:FRAME_SAMPLES * 2]))
                del self.pending[:FRAME_SAMPLES * 2]

        self.stream = sd.InputStream(device=int(self.device.route.split(":")[1]),
                                     samplerate=self.device.rate, channels=1,
                                     dtype="float32", blocksize=0, callback=callback)
        self.stream.start()

    def stop(self) -> None:
        if self.stream:
            self.stream.stop()
            self.stream.close()
            self.stream = None


class MeetingCapture:
    def __init__(self, device: DeviceRef, on_pcm: Callable[[bytes], None],
                 on_error: Callable[[str], None]):
        self.device = device
        self.on_pcm = on_pcm
        self.on_error = on_error
        self.stop_event = threading.Event()
        self.thread: threading.Thread | None = None
        self.mic: MicrophoneCapture | None = None

    def start(self) -> None:
        if self.device.route.startswith("audio:"):
            self.mic = MicrophoneCapture(self.device, self.on_pcm)
            self.mic.start()
            return
        pid = int(self.device.route.split(":")[1])
        self.thread = threading.Thread(target=self._run_process, args=(pid,), daemon=True,
                                       name="meeting-process-audio")
        self.thread.start()

    def _run_process(self, pid: int) -> None:
        try:
            converter = cspa.OutputConverter(rate=INPUT_RATE, channels=1,
                                             sample_format=cspa.SampleType.I16)
            pending = bytearray()
            with cspa.capture(cspa.process(pid, scope="tree"),
                              output_converter=converter, silence_on_idle=True) as stream:
                while not self.stop_event.is_set():
                    outcome = stream.read(frames=FRAME_SAMPLES, timeout_ms=250)
                    for block in outcome.blocks:
                        data = block.to_bytes()
                        if data:
                            pending.extend(data)
                    while len(pending) >= FRAME_SAMPLES * 2:
                        self.on_pcm(bytes(pending[:FRAME_SAMPLES * 2]))
                        del pending[:FRAME_SAMPLES * 2]
        except Exception as exc:
            if not self.stop_event.is_set():
                self.on_error(f"Meeting audio capture failed: {type(exc).__name__}: {exc}")

    def stop(self) -> None:
        self.stop_event.set()
        if self.mic:
            self.mic.stop()
        if self.thread and self.thread.is_alive():
            self.thread.join(timeout=2)


class AudioSink:
    def __init__(self, device: DeviceRef, on_lag: Callable[[], None]):
        self.device = device
        self.on_lag = on_lag
        self.resampler = soxr.ResampleStream(OUTPUT_RATE, device.rate, 1,
                                              dtype="float32", quality="LQ")
        self.lock = threading.Lock()
        self.chunks: deque[np.ndarray] = deque()
        self.head = 0
        self.queued = 0
        self.stream = None

    def start(self) -> None:
        channels = min(2, self.device.channels)

        def callback(outdata, frames, time_info, status):
            outdata.fill(0)
            pos = 0
            with self.lock:
                while pos < frames and self.chunks:
                    first = self.chunks[0]
                    count = min(frames - pos, len(first) - self.head)
                    outdata[pos:pos + count, :] = first[self.head:self.head + count, None]
                    pos += count
                    self.head += count
                    self.queued -= count
                    if self.head == len(first):
                        self.chunks.popleft()
                        self.head = 0

        self.stream = sd.OutputStream(device=int(self.device.route.split(":")[1]),
                                      samplerate=self.device.rate, channels=channels,
                                      dtype="float32", blocksize=0, callback=callback)
        self.stream.start()

    def push_pcm(self, pcm: bytes) -> bool:
        if len(pcm) < 2 or len(pcm) % 2:
            return False
        samples = np.frombuffer(pcm, dtype="<i2")
        if not np.any(samples):
            return False  # The provider often streams many seconds of zero-filled audio.
        floating = samples.astype(np.float32) / 32768
        converted = self.resampler.resample_chunk(floating)
        if not converted.size:
            return False
        with self.lock:
            if self.queued > self.device.rate * 2:
                self.chunks.clear()
                self.head = self.queued = 0
                self.on_lag()
            self.chunks.append(converted)
            self.queued += len(converted)
        return True

    def stop(self) -> None:
        if self.stream:
            self.stream.stop()
            self.stream.close()
            self.stream = None
        with self.lock:
            self.chunks.clear()
            self.head = self.queued = 0
