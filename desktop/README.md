# Real Time Meeting Translator — desktop

Windows desktop studio with two independent Gemini Live Translate sessions. Your physical microphone is translated to English and played to the virtual cable. Audio from a meeting application or a separate return device is translated to Urdu and played in your headphones. The key is protected with Windows DPAPI in the existing `%LOCALAPPDATA%\Relay\gemini.dpapi` file. No key is committed to source control.

## Run

Run `Open-Desktop.cmd` from this folder. It creates `venv`, installs `requirements.txt`, and opens the desktop window. The first launch needs internet access. Select the four routes, then set the meeting microphone to `CABLE Output (VB-Audio Virtual Cable)` and the meeting speaker to your real headphones. The desktop app plays English into `CABLE Input (VB-Audio Virtual Cable)`.

For the return route, choose the actual meeting application in **Meeting audio capture**. On Windows this uses process loopback so the app's own Urdu playback is excluded. For Chrome, audio from other Chrome tabs may also be captured; close tabs that make sound during a meeting. If your meeting app is absent, open it and press **Refresh devices**. A second, independent cable input can also be used if installed. Never select the same `CABLE Output` that the meeting uses as its microphone for incoming meeting audio: it is the recording side of the outgoing cable and causes feedback.

Start a test meeting with a second device. The app shows both source and translated text. A provider's live preview can still delay, omit, or repeat words or change the translated voice. The status shows connected streams, but only a remote participant can confirm what they actually hear. Microsoft Teams, Zoom, and Google Meet must use the selected cable as their microphone; the app does not change their settings automatically.

For diagnostics, run `venv\Scripts\python.exe check_audio.py` to check the four local routes, `check_connections.py` to open both cloud sessions, `check_translation.py` to send synthesized test phrases, and `check_gui.py` to exercise the complete Start path. The audio and GUI checks use the device names on Bilal's current laptop and may need adapting on another PC.
