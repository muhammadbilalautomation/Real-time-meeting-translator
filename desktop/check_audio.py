"""Short local hardware check; sends no audio to the cloud."""

import time

from audio_handler import (AudioSink, MeetingCapture, MicrophoneCapture,
                           meeting_applications, sound_devices, validate_routes)


def main():
    inputs, outputs = sound_devices()
    apps = meeting_applications()
    mic = next(d for d in inputs if "Microphone (Realtek" in d.name)
    cable = next(d for d in outputs if "CABLE Input" in d.name)
    headphones = next(d for d in outputs if "AirPads" in d.name)
    meeting = next(d for d in apps if "chrome" in d.name.lower())
    validate_routes(mic, cable, meeting, headphones)
    counters = {"mic": 0, "meeting": 0}
    errors = []
    outgoing = AudioSink(cable, lambda: errors.append("outgoing backlog"))
    incoming = AudioSink(headphones, lambda: errors.append("incoming backlog"))
    source = MicrophoneCapture(mic, lambda data: counters.__setitem__("mic", counters["mic"] + 1))
    return_audio = MeetingCapture(meeting,
                                  lambda data: counters.__setitem__("meeting", counters["meeting"] + 1),
                                  errors.append)
    opened = []
    try:
        for route in (outgoing, incoming, source, return_audio):
            route.start()
            opened.append(route)
            print(f"opened: {type(route).__name__}", flush=True)
        time.sleep(2)
        print(f"captured: {counters}; errors: {errors}", flush=True)
    finally:
        for route in reversed(opened):
            route.stop()


if __name__ == "__main__":
    main()
