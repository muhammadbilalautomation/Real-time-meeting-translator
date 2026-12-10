# Meeting integration findings

## What was inspected

- [Google Meet help](https://support.google.com/meet/answer/10409699?co=GENIE.Platform%3DDesktop): a participant selects a microphone and speaker before or during a call, and can test both inside Meet.
- [Zoom audio help](https://support.zoom.com/hc/en/article?id=zm_kb&sysparm_article=KB0060836): Zoom's desktop client similarly selects and tests a microphone and speaker in its own Audio settings.
- [Zoom Meeting SDK](https://developers.zoom.us/docs/meeting-sdk/windows/default-ui/basic-features/in-meeting-audio/): its `SelectMic` and `SelectSpeaker` calls operate inside an application embedding the Meeting SDK. They are not a control interface for a separate user's already-running Zoom desktop client.
- [Zoom RTMS](https://developers.zoom.us/docs/rtms/meetings/media/): provides incoming meeting media, with app registration, scopes and service costs; it does not inject translated microphone audio into the regular desktop client.
- [Google Meet release notes](https://developers.google.com/workspace/meet/release-notes): the preview Meet Media API is being retired, with endpoints ending on 15 January 2027. It is not a stable foundation for this product.
- [Microsoft application loopback sample](https://learn.microsoft.com/en-us/samples/microsoft/windows-classic-samples/applicationloopbackaudio-sample/): Windows can capture audio from a selected process tree independently of the user's microphone or this translator's playback.

## Implemented route

The desktop app sends translated English speech to VB-CABLE Input. Meet, Zoom or Teams must select VB-CABLE Output as its microphone. The app captures the selected meeting process's audio with Windows application loopback, translates it to Urdu and plays it in physical headphones. Its UI shows separate Gemini connection states, whether a meeting process exists, whether non-silent meeting audio was captured, and whether translated audio reached the cable. A test tone checks the cable-to-meeting route with a second device.

The app cannot read the selected microphone from an unrelated Meet/Zoom/Teams process or assert that a remote participant hears audio. It also cannot suppress the meeting application's original English playback through the same headphones; a separate return route is needed for Urdu-only listening. A two-device meeting test remains the acceptance check.

REA was considered for runtime inspection. The first CLI doctor attempt failed because the npm cache omitted `@toon-format/toon`; a fresh-cache doctor reported aligned Codex registration, but this active session still has no connected REA tools. Therefore this document does not claim binary or browser runtime reverse-engineering evidence. The design above follows the linked vendor and Windows documentation.
