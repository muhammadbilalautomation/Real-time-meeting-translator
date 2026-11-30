# Relay meeting translator

English and Urdu desktop-browser studio, with independent device selection, microphone mute, in-memory transcript, and local speech synthesis. Static hosting serves the interface. Each tester needs the local speech bridge and a virtual cable for Meet tab capture, or two independent routes for desktop Zoom.

## Windows setup
Install Python 3.11 or 3.12, eSpeak NG (including Urdu voice data) and two independent virtual audio cables. Put espeak-ng.exe on PATH or set ESPEAK_PATH. Run Start-Relay.ps1. First launch installs Python packages and downloads Whisper small and Helsinki-NLP/opus-mt-en-ur. WHISPER_MODEL may point at an existing faster-whisper model folder. Stop the earlier translator on port 18746 before launching. Open http://127.0.0.1:18746 in a desktop browser supporting setSinkId. The private hosted page may also request permission to access local devices.

In Settings, enable audio devices. Select the physical mic, Cable A Input, Cable B Output and physical headphones, respectively. In Meet or Zoom select Cable A Output as microphone and Cable B Input as speaker. Short phrases are processed independently; simultaneous speech by different remote participants arrives mixed. Stop releases both capture streams. Reload clears the transcript.

## Voice providers
The default local voices use eSpeak NG. Optionally supply DEEPGRAM_API_KEY in the environment of the bridge to synthesize outbound English with Aura. The translated English text then goes to Deepgram. Incoming Urdu uses the local Urdu voice. No provider key belongs in the browser, source repository or chat. Free quota and latency depend on the account and device.

## Testing
Check both meters, directions, headphones, virtual cables, microphone mute and stop in a two-person call. Test dates, prices, overlapping speech and sustained speech. Client-side settings are stored per origin. Capture and conversation text are not saved by the app. The legacy directory preserves the former single-direction local and Azure prototypes.

For Google Meet with one cable, choose Meeting browser tab as incoming audio and share the Meet tab with audio enabled. Only audio is processed by the bridge. The original meeting audio may also be audible through the headphones.
