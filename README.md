# Real Time Meeting Translator

Windows meeting audio translation between Urdu or Hindi and English. The interface starts in English. Open Settings to switch to Urdu.

## Start the studio

On Bilal's laptop, double-click the Real Time Meeting Translator desktop shortcut. From this repository, double-click Open-Relay.cmd and leave its window open during your call. The launcher opens http://127.0.0.1:18746 when ready. The private hosted interface also needs the local service. A fresh installation needs Python, eSpeak NG with Urdu and Hindi voices, a virtual audio cable and internet access for the initial model downloads. Use desktop Chrome and physical headphones.

## Join a call

1. Open the call and select Google Meet, Zoom Web or Zoom Desktop in the studio. Choose your spoken language. The client's language is English.
2. Press Detect devices and allow microphone access. Check the displayed physical microphone and headphones. On some laptops, wired headphones appear as Speakers (Realtek). The studio sends English to the virtual cable input.
3. In the meeting's own audio settings, use the matching cable Output as its microphone. With Meet or Zoom Web, choose headphones as its speaker. Start translation and share only the meeting tab with tab audio enabled. You may also hear the original audio. For Zoom Desktop, use two independent cables. Select the second cable Input as Zoom's speaker and the matching second Output as the return source in the studio.
4. The connection monitor distinguishes ready devices, waiting for sound, incoming sound detected and translated audio playback. Ask your client to speak and confirm hearing your reply. These indicators reflect audio on the selected routes. The app cannot read the meeting's settings or verify what another person hears.

## Speech and data

The local bridge recognizes Urdu or Hindi with Whisper and translates it to English. English-to-Urdu/Hindi text translation uses Marian. Local speech synthesis uses eSpeak NG. If a Deepgram key is configured in the bridge, incoming English audio goes to Nova-3 and outgoing English text to Aura. Keep provider credentials outside the browser and repository. Both directions process short phrases independently. The incoming stream combines everyone on the call.

Device preferences persist in this browser. Captured audio and transcripts are not saved by the studio. Ending a session releases the capture streams. Reloading clears the transcript.
