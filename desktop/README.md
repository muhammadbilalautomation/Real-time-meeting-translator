# Real Time Meeting Translator — desktop

Windows desktop studio with two independent Gemini Live Translate sessions. Your physical microphone is translated to English and played to the virtual cable. Audio from a meeting application or a separate return device is translated to Urdu and played in your headphones. The key is protected with Windows DPAPI in the existing `%LOCALAPPDATA%\Relay\gemini.dpapi` file. No key is committed to source control.

The interface starts in English. Use **Interface language** at the upper right to switch to Urdu; the choice is saved for the next launch. The Gemini panel has a **Test Gemini connection** button and shows a verified connection when both live routes connect. A verified connection confirms that the live translation service accepted the key, but audio starts only after **Start live translation** and valid device selection.

## Run

Run `Open-Desktop.cmd` from this folder. It creates `venv`, installs `requirements.txt`, and opens the desktop window. The first launch needs internet access. Select the four routes, then set the meeting microphone to `CABLE Output (VB-Audio Virtual Cable)` and the meeting speaker to your real headphones. The desktop app plays English into `CABLE Input (VB-Audio Virtual Cable)`.

For the return route, choose the actual meeting application in **Meeting audio capture**. On Windows this uses process loopback so the app's own Urdu playback is excluded. For Chrome, audio from other Chrome tabs may also be captured; close tabs that make sound during a meeting. If your meeting app is absent, open it and press **Refresh devices**. A second, independent cable input can also be used if installed. Never select the same `CABLE Output` that the meeting uses as its microphone for incoming meeting audio: it is the recording side of the outgoing cable and causes feedback.

The app detects whether the meeting process is running, whether it captures non-silent audio, and whether translated audio reaches the outbound cable. It cannot inspect or change the microphone selected inside a separate running Meet, Zoom, or Teams window, nor can it prove what a remote participant hears. Use **Send cable test tone** and listen on a second device. With the meeting speaker set to headphones, its original English may remain audible alongside the Urdu translation. Fully isolated Urdu-only playback requires a separate return audio route and a real meeting test.

Start a test meeting with a second device. The app shows both source and translated text. A provider's live preview can still delay, omit, or repeat words or change the translated voice. The status shows connected streams, but only a remote participant can confirm what they actually hear. Microsoft Teams, Zoom, and Google Meet must use the selected cable as their microphone; the app does not change their settings automatically.

For diagnostics, run `venv\Scripts\python.exe check_audio.py` to check the four local routes, `check_connections.py` to open both cloud sessions, `check_translation.py` to send synthesized test phrases, and `check_gui.py` to exercise the complete Start path. The audio and GUI checks use the device names on Bilal's current laptop and may need adapting on another PC.

## Windows application package

Run `Build-Windows.ps1`, then `Install-Desktop.ps1`. The first script makes an original multi-size Windows icon and a one-folder executable; the second places the complete app in `Desktop\Real Time Meeting Translator` and points the desktop shortcut at the executable. The source remains in the GitHub repository. PyInstaller and Pillow are build-only dependencies.

The connection design follows each meeting application's documented microphone/speaker selection and Windows process loopback capture. It does not embed a Zoom or Meet SDK. Google has announced that the [Meet Media API will be turned down on 15 January 2027](https://developers.google.com/workspace/meet/release-notes); [Zoom RTMS](https://developers.zoom.us/docs/rtms/meetings/media/) supplies incoming meeting media but is not an audio-injection path for the existing desktop meeting client.
