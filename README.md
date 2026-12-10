# Real Time Meeting Translator

Windows meeting audio translation between Urdu or Hindi and English. The interface starts in English. Open Settings to switch to Urdu.

## Start the studio

On Bilal's laptop, double-click the Real Time Meeting Translator desktop shortcut. From this repository, double-click Open-Relay.cmd and leave its window open during your call. The launcher opens http://127.0.0.1:18746 when ready. The private hosted interface also needs the local service. A fresh installation needs Python, eSpeak NG with Urdu and Hindi voices, a virtual audio cable and internet access for the initial model downloads. Use desktop Chrome and physical headphones.

The 127.0.0.1 address works only while the local service is running. On this Windows user account, run Install-Startup.ps1 once to start it quietly at sign-in. The desktop shortcut can still start it on demand. If Chrome says the address refused the connection, open the desktop shortcut, wait for the studio, and reload the tab. Disable the startup entry in Windows Startup Apps if you no longer want it at sign-in.

## Join a call

1. Open the call and select Google Meet, Zoom Web or Zoom Desktop in the studio. Choose your spoken language. The client's language is English.
2. Press Detect devices and allow microphone access. Check the displayed physical microphone and headphones. On some laptops, wired headphones appear as Speakers (Realtek). The studio sends English to the virtual cable input.
3. In the meeting's own audio settings, use the matching cable Output as its microphone. With Meet or Zoom Web, choose headphones as its speaker. Start translation and share only the meeting tab with tab audio enabled. The studio asks Chrome to silence the tab's original audio locally during capture. For Zoom Desktop, use two independent cables. Select the second cable Input as Zoom's speaker and the matching second Output as the return source in the studio.
4. The connection monitor distinguishes ready devices, waiting for sound, incoming sound detected and translated audio playback. Ask your client to speak and confirm hearing your reply. These indicators reflect audio on the selected routes. The app cannot read the meeting's settings or verify what another person hears.

## Live translation and data

The studio now uses two independent Gemini 3.5 Live Translate streams: Urdu/Hindi microphone audio to English speech on the meeting cable, and English meeting audio to Urdu/Hindi speech in headphones. To enable this, create a Gemini API key in Google AI Studio, open Settings, and save it on this laptop. The local bridge protects the key with Windows DPAPI and never sends it to the browser or the repository. The key field is only for entering a replacement key; the saved key is never displayed. The new streaming path is required to start a session. The existing Deepgram key is separate and does not enable Gemini live translation.

The bridge keeps receiving after each translated turn; the browser skips silent provider audio so it does not queue needless playback. The transcript shows both the model's source words and its translation, which helps locate missed words. If Chrome cannot confirm that tab capture suppresses the original meeting audio, the connection monitor warns that the original may still play. Gemini 3.5 Live Translate can take several seconds and may change the synthesized voice; this version does not offer a male/female voice selector. The live studio needs a fresh meeting test after any change.

The Google model is a preview service. Its free tier has limits and may use submitted audio to improve Google products. Check those terms before translating a client's meeting. The interface's connection monitor confirms local audio routing and provider audio playback, but cannot prove what a remote attendee hears. Test both directions with a second device before a client call.

## Previous phrase engine

This endpoint remains for compatibility and is not used by the live studio. Its large local models are not installed automatically on a fresh laptop.

The local bridge recognizes Urdu or Hindi with Whisper and translates it to English. English-to-Urdu/Hindi text translation uses Marian. Local speech synthesis uses eSpeak NG. If a Deepgram key is configured in the bridge, incoming English audio goes to Nova-3 and outgoing English text to Aura. Keep provider credentials outside the browser and repository. For a lower-memory English-to-Urdu installation on Windows, convert the cached Helsinki model once using the installed venv's ct2-transformers-converter with --model pointing at the cached snapshot, --quantization int8, --copy_files source.spm target.spm, and --output_dir pointing at %LOCALAPPDATA%/Relay/models/en-ur-int8. The bridge detects this optional copy at runtime. Both directions process short phrases independently. The incoming stream combines everyone on the call.

Device preferences persist in this browser. Captured audio and transcripts are not saved by the studio. Ending a session releases the capture streams. Reloading clears the transcript.
