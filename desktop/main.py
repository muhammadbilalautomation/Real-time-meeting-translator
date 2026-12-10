"""Real Time Meeting Translator: two isolated live interpretation routes."""

import queue
import threading
import sys
import time
from pathlib import Path
from tkinter import messagebox

import customtkinter as ctk
import numpy as np

from audio_handler import (AudioSink, MeetingCapture, MicrophoneCapture,
                           meeting_applications, sound_devices, validate_routes)
from gemini_translator import LiveTranslator, MODEL
from key_store import load_key, save_key


ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")
BG = "#0A101B"
CARD = "#121D2D"
LINE = "#263449"
TEXT = "#F0F5FB"
MUTED = "#9EADC2"
TEAL = "#63E3C3"


class TranslatorApp(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("Real Time Meeting Translator")
        icon = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent)) / "assets" / "app-icon.ico"
        if icon.is_file():
            self.iconbitmap(str(icon))
        self.geometry("1130x820")
        self.minsize(860, 670)
        self.configure(fg_color=BG)
        self.events = queue.Queue()
        self.inputs = []
        self.outputs = []
        self.apps = []
        self.routes = {}
        self.translator = None
        self.mic_capture = None
        self.meeting_capture = None
        self.english_sink = None
        self.urdu_sink = None
        self.running = False
        self.mic_muted = False
        self.client_muted = False
        self.channel_state = {"out": "Disconnected", "in": "Disconnected"}
        self.meeting_heard = False
        self.cable_sent = False
        self._build()
        self.after(80, self._drain_events)
        self.protocol("WM_DELETE_WINDOW", self._close)
        self.refresh_devices()
        try:
            if load_key():
                self.key_status.configure(text="Saved securely for this Windows user", text_color=TEAL)
        except Exception:
            self.key_status.configure(text="Saved key could not be opened", text_color="#FFAB99")

    def _label(self, parent, text, size=13, color=TEXT, weight="normal"):
        return ctk.CTkLabel(parent, text=text, text_color=color,
                            font=ctk.CTkFont(family="Segoe UI", size=size, weight=weight),
                            anchor="w")

    def _card(self, parent):
        return ctk.CTkFrame(parent, fg_color=CARD, corner_radius=18,
                            border_width=1, border_color=LINE)

    def _build(self):
        page = ctk.CTkScrollableFrame(self, fg_color=BG, corner_radius=0)
        page.pack(fill="both", expand=True)
        page.grid_columnconfigure(0, weight=3)
        page.grid_columnconfigure(1, weight=2)

        header = ctk.CTkFrame(page, fg_color="transparent")
        header.grid(row=0, column=0, columnspan=2, sticky="ew", padx=34, pady=(24, 15))
        self._label(header, "◉  REAL TIME MEETING TRANSLATOR", 23, TEXT, "bold").pack(anchor="w")
        self._label(header, "Urdu ↔ English  ·  Private desktop interpreter  ·  Zoom, Meet & Teams", 13, MUTED).pack(anchor="w", pady=(5, 0))

        setup = self._card(page)
        setup.grid(row=1, column=0, sticky="nsew", padx=(34, 10), pady=8)
        setup.grid_columnconfigure(0, weight=1)
        setup.grid_columnconfigure(1, weight=1)
        self._label(setup, "Audio routes", 20, TEXT, "bold").grid(row=0, column=0, sticky="w", padx=24, pady=(22, 2))
        ctk.CTkButton(setup, text="↻  Refresh devices", command=self.refresh_devices,
                      fg_color="#22374A", hover_color="#304B60", width=150,
                      height=34).grid(row=0, column=1, sticky="e", padx=24, pady=(22, 2))
        self._label(setup, "Choose the four separate paths before joining a call.", 12, MUTED).grid(
            row=1, column=0, columnspan=2, sticky="w", padx=24, pady=(0, 12))
        specs = [
            ("mic", "01  My physical microphone", "Speak Urdu here", 2, 0),
            ("cable", "02  English to meeting", "Choose CABLE Input; meeting mic = CABLE Output", 2, 1),
            ("meeting", "03  Client meeting audio", "Choose the meeting app or a separate capture device", 4, 0),
            ("headphones", "04  Urdu to my headphones", "Choose physical headphones", 4, 1),
        ]
        self.selectors = {}
        for key, title, hint, row, column in specs:
            box = ctk.CTkFrame(setup, fg_color="transparent")
            box.grid(row=row, column=column, sticky="ew", padx=(24, 12) if column == 0 else (12, 24), pady=(8, 10))
            self._label(box, title, 13, TEXT, "bold").pack(anchor="w")
            self._label(box, hint, 11, MUTED).pack(anchor="w", pady=(0, 5))
            selector = ctk.CTkOptionMenu(box, values=["Searching…"], dynamic_resizing=False,
                                         fg_color="#203248", button_color="#314A63",
                                         button_hover_color="#3B5B78", height=40,
                                         font=ctk.CTkFont(family="Segoe UI", size=12))
            selector.pack(fill="x")
            self.selectors[key] = selector

        auth = self._card(page)
        auth.grid(row=2, column=0, sticky="ew", padx=(34, 10), pady=8)
        auth.grid_columnconfigure(0, weight=1)
        self._label(auth, "Gemini connection", 17, TEXT, "bold").grid(row=0, column=0, sticky="w", padx=24, pady=(18, 4))
        self._label(auth, f"Live model: {MODEL}", 11, MUTED).grid(row=1, column=0, sticky="w", padx=24)
        self.key_entry = ctk.CTkEntry(auth, placeholder_text="Paste Gemini API key to save it on this PC",
                                      show="•", height=38, fg_color="#0C1725", border_color=LINE)
        self.key_entry.grid(row=2, column=0, sticky="ew", padx=(24, 8), pady=(12, 5))
        ctk.CTkButton(auth, text="Save key", width=100, height=38, command=self._save_key,
                      fg_color="#226B64", hover_color="#2B897F").grid(
                          row=2, column=1, padx=(0, 24), pady=(12, 5))
        self.key_status = self._label(auth, "Key stays on this Windows account", 11, MUTED)
        self.key_status.grid(row=3, column=0, columnspan=2, sticky="w", padx=24, pady=(0, 17))

        live = self._card(page)
        live.grid(row=1, column=1, rowspan=2, sticky="nsew", padx=(10, 34), pady=8)
        self._label(live, "Live session", 20, TEXT, "bold").pack(anchor="w", padx=24, pady=(22, 4))
        self.global_status = self._label(live, "●  Not connected", 14, MUTED, "bold")
        self.global_status.pack(anchor="w", padx=24, pady=(0, 15))
        self.out_status = self._label(live, "Urdu → English     Disconnected", 12, MUTED)
        self.out_status.pack(anchor="w", padx=24, pady=3)
        self.in_status = self._label(live, "English → Urdu     Disconnected", 12, MUTED)
        self.in_status.pack(anchor="w", padx=24, pady=3)
        self.meeting_status = self._label(live, "Meeting app     Not selected", 12, MUTED)
        self.meeting_status.pack(anchor="w", padx=24, pady=3)
        self.cable_status = self._label(live, "Meeting mic     Select CABLE Output in your call", 12, "#F1C874")
        self.cable_status.pack(anchor="w", padx=24, pady=3)
        self._label(live, "The meeting app's own mic selection cannot be verified here.",
                    11, MUTED).pack(anchor="w", padx=24, pady=(1, 3))
        self.start_button = ctk.CTkButton(live, text="Start live translation", height=52,
                                          fg_color="#39C8A4", hover_color="#2BA687",
                                          text_color="#06171B", font=ctk.CTkFont(size=16, weight="bold"),
                                          command=self._toggle)
        self.start_button.pack(fill="x", padx=24, pady=(23, 11))
        self.mic_button = ctk.CTkButton(live, text="🎙  Mute my mic", height=40,
                                        fg_color="#25384E", command=lambda: self._mute("out"))
        self.mic_button.pack(fill="x", padx=24, pady=5)
        self.client_button = ctk.CTkButton(live, text="◉  Mute client audio", height=40,
                                           fg_color="#25384E", command=lambda: self._mute("in"))
        self.client_button.pack(fill="x", padx=24, pady=5)
        ctk.CTkButton(live, text="Send cable test tone", height=37,
                      fg_color="#25384E", command=self._test_cable).pack(fill="x", padx=24, pady=(16, 5))
        ctk.CTkButton(live, text="Meet / Zoom / Teams setup guide", height=37,
                      fg_color="#25384E", command=self._show_setup).pack(fill="x", padx=24, pady=5)
        self._label(live, "In Meet / Zoom / Teams: select CABLE Output as your microphone. Keep your real headphones as the meeting speaker.",
                    12, MUTED).pack(anchor="w", padx=24, pady=(18, 12))

        transcript = self._card(page)
        transcript.grid(row=3, column=0, columnspan=2, sticky="nsew", padx=34, pady=(10, 24))
        transcript.grid_columnconfigure(0, weight=1)
        transcript.grid_columnconfigure(1, weight=1)
        self._label(transcript, "Live subtitles", 19, TEXT, "bold").grid(
            row=0, column=0, columnspan=2, sticky="w", padx=24, pady=(18, 4))
        self._label(transcript, "You speak  ·  Urdu → English", 13, TEAL, "bold").grid(
            row=1, column=0, sticky="w", padx=24, pady=(10, 5))
        self._label(transcript, "Client speaks  ·  English → Urdu", 13, "#B9A6FF", "bold").grid(
            row=1, column=1, sticky="w", padx=24, pady=(10, 5))
        self.out_text = ctk.CTkTextbox(transcript, height=160, fg_color="#0B1726", border_color=LINE,
                                       border_width=1, wrap="word", font=ctk.CTkFont(size=13))
        self.out_text.grid(row=2, column=0, sticky="ew", padx=(24, 10), pady=(0, 22))
        self.in_text = ctk.CTkTextbox(transcript, height=160, fg_color="#0B1726", border_color=LINE,
                                      border_width=1, wrap="word", font=ctk.CTkFont(size=13))
        self.in_text.grid(row=2, column=1, sticky="ew", padx=(10, 24), pady=(0, 22))
        for widget in (self.out_text, self.in_text):
            widget.configure(state="disabled")

    def refresh_devices(self):
        if self.running:
            return
        self.global_status.configure(text="●  Searching for audio devices…", text_color=MUTED)

        def discover():
            try:
                ins, outs = sound_devices()
                try:
                    apps = meeting_applications()
                except Exception:
                    apps = []
                self.events.put(("devices", ins, outs, apps))
            except Exception as exc:
                self.events.put(("error", f"Device scan failed: {exc}"))

        threading.Thread(target=discover, daemon=True).start()

    def _set_options(self, key, devices, preferred):
        selector = self.selectors[key]
        old = self.routes.get(selector.get())
        values = [device.label for device in devices] or ["No device found"]
        selector.configure(values=values)
        self.routes.update({device.label: device for device in devices})
        chosen = next((d for d in devices if old and d.route == old.route), None)
        if not chosen:
            chosen = next((d for d in devices if preferred(d)), None)
        selector.set(chosen.label if chosen else values[0])

    def _save_key(self):
        try:
            save_key(self.key_entry.get())
            self.key_entry.delete(0, "end")
            self.key_status.configure(text="Saved securely for this Windows user", text_color=TEAL)
        except Exception as exc:
            messagebox.showerror("API key", str(exc))

    def _selected(self, key):
        item = self.routes.get(self.selectors[key].get())
        if not item:
            raise ValueError(f"Choose a device for {key}.")
        return item

    def _toggle(self):
        if self.running:
            self._stop()
        else:
            self._start()

    def _start(self):
        try:
            key = load_key()
            if not key:
                raise ValueError("Save your Gemini API key first.")
            mic, cable, meeting, headphones = [self._selected(k) for k in
                                                ("mic", "cable", "meeting", "headphones")]
            validate_routes(mic, cable, meeting, headphones)
            self.meeting_heard = False
            self.cable_sent = False
            self.english_sink = AudioSink(cable, lambda: self.events.put(("lag", "out")))
            self.urdu_sink = AudioSink(headphones, lambda: self.events.put(("lag", "in")))
            self.english_sink.start()
            self.urdu_sink.start()
            self.translator = LiveTranslator(
                key, lambda d, s: self.events.put(("status", d, s)),
                lambda d, role, text: self.events.put(("text", d, role, text)),
                self._play_audio)
            self.translator.start()
            self.mic_capture = MicrophoneCapture(mic, lambda pcm: self.translator.offer_audio("out", pcm))
            self.meeting_capture = MeetingCapture(
                meeting, self._capture_meeting,
                lambda error: self.events.put(("error", error)))
            self.mic_capture.start()
            self.meeting_capture.start()
            self.translator.set_muted("out", self.mic_muted)
            self.translator.set_muted("in", self.client_muted)
            self.running = True
            self.meeting_status.configure(text=f"Meeting app     {meeting.name} · listening",
                                          text_color="#F1C874")
            self.start_button.configure(text="Stop translation", fg_color="#D76C76",
                                        hover_color="#B95762", text_color="white")
            self.global_status.configure(text="●  Connecting both directions…", text_color="#F1C874")
        except Exception as exc:
            self._stop()
            messagebox.showerror("Cannot start translation", str(exc))

    def _play_audio(self, direction, pcm):
        sink = self.english_sink if direction == "out" else self.urdu_sink
        if sink:
            sink.push_pcm(pcm)
            if direction == "out" and not self.cable_sent and any(pcm):
                self.cable_sent = True
                self.events.put(("cable_audio",))

    def _capture_meeting(self, pcm):
        if self.translator:
            self.translator.offer_audio("in", pcm)
        if not self.meeting_heard and any(pcm):
            self.meeting_heard = True
            self.events.put(("meeting_audio",))

    def _test_cable(self):
        try:
            device = self._selected("cable")
            if "cable" not in device.name.lower():
                raise ValueError("Choose CABLE Input for English to meeting first.")
        except Exception as exc:
            messagebox.showerror("Cable test", str(exc))
            return

        def play():
            temporary = None
            try:
                sink = self.english_sink
                if sink is None:
                    temporary = AudioSink(device, lambda: None)
                    temporary.start()
                    sink = temporary
                samples = np.arange(9600, dtype=np.float32)
                envelope = np.sin(np.pi * samples / 9600) ** 2
                tone = (np.sin(2 * np.pi * 523.25 * samples / 24000) * envelope * 0.12 * 32767)
                sink.push_pcm(tone.astype("<i2").tobytes())
                time.sleep(0.7)
                self.events.put(("test_tone",))
            except Exception as exc:
                self.events.put(("error", f"Cable test failed: {exc}"))
            finally:
                if temporary:
                    temporary.stop()

        threading.Thread(target=play, daemon=True).start()

    def _show_setup(self):
        dialog = ctk.CTkToplevel(self)
        dialog.title("Connect a meeting")
        dialog.geometry("570x435")
        dialog.resizable(False, False)
        dialog.configure(fg_color=BG)
        dialog.transient(self)
        self._label(dialog, "Connect your meeting audio", 21, TEXT, "bold").pack(
            anchor="w", padx=25, pady=(24, 5))
        ctk.CTkLabel(dialog, text="The meeting app must use CABLE Output as its microphone. This desktop app cannot change another app's selected microphone automatically.",
                     wraplength=515, justify="left", text_color=MUTED,
                     font=ctk.CTkFont(size=12)).pack(anchor="w", padx=25, pady=(0, 14))
        tabs = ctk.CTkTabview(dialog, fg_color=CARD)
        tabs.pack(fill="both", expand=True, padx=23, pady=(0, 15))
        guides = {
            "Google Meet": "1. Open or join your meeting in Chrome.\n2. In Meet Audio settings: Microphone = CABLE Output.\n3. Speaker = your physical headphones.\n4. In this app: Client meeting audio = chrome.exe.\n5. Start translation and test with a phone or a second participant. Original English may also play in your headphones.",
            "Zoom": "1. Open Zoom and join Computer Audio.\n2. In Zoom Audio settings: Microphone = CABLE Output.\n3. Speaker = your physical headphones.\n4. In this app: Client meeting audio = Zoom.exe.\n5. Start translation and test with a second participant. Original English may also play in your headphones.",
            "Teams": "1. Open Teams and join your call.\n2. In Teams device settings: Microphone = CABLE Output.\n3. Speaker = your physical headphones.\n4. In this app: Client meeting audio = ms-teams.exe.\n5. Start translation and test with a second participant. Original English may also play in your headphones.",
        }
        for name, guide in guides.items():
            tab = tabs.add(name)
            ctk.CTkLabel(tab, text=guide, wraplength=485, justify="left", anchor="nw",
                         text_color=TEXT, font=ctk.CTkFont(size=13)).pack(
                             fill="both", expand=True, padx=17, pady=18)
        ctk.CTkButton(dialog, text="Done", command=dialog.destroy, height=35,
                      fg_color="#226B64", hover_color="#2B897F").pack(pady=(0, 16))

    def _mute(self, direction):
        if direction == "out":
            self.mic_muted = not self.mic_muted
            muted = self.mic_muted
            self.mic_button.configure(text="🎙  Unmute my mic" if muted else "🎙  Mute my mic",
                                      fg_color="#834750" if muted else "#25384E")
        else:
            self.client_muted = not self.client_muted
            muted = self.client_muted
            self.client_button.configure(text="◉  Unmute client audio" if muted else "◉  Mute client audio",
                                         fg_color="#834750" if muted else "#25384E")
        if self.translator:
            self.translator.set_muted(direction, muted)

    def _stop(self):
        self.running = False
        for name in ("mic_capture", "meeting_capture", "translator", "english_sink", "urdu_sink"):
            resource = getattr(self, name)
            setattr(self, name, None)
            if resource:
                try:
                    resource.stop()
                except Exception:
                    pass
        self.channel_state = {"out": "Disconnected", "in": "Disconnected"}
        self.meeting_heard = False
        self.cable_sent = False
        if not self.winfo_exists():
            return
        self.out_status.configure(text="Urdu → English     Disconnected", text_color=MUTED)
        self.in_status.configure(text="English → Urdu     Disconnected", text_color=MUTED)
        self.meeting_status.configure(text="Meeting app     Not connected", text_color=MUTED)
        self.cable_status.configure(text="Meeting mic     Select CABLE Output in your call", text_color="#F1C874")
        self.global_status.configure(text="●  Not connected", text_color=MUTED)
        self.start_button.configure(text="Start live translation", fg_color="#39C8A4",
                                    hover_color="#2BA687", text_color="#06171B")

    def _append_text(self, direction, role, content):
        box = self.out_text if direction == "out" else self.in_text
        marker = "Heard" if role == "source" else "Translation"
        box.configure(state="normal")
        box.insert("end", f"{marker}: {content}\n")
        box.see("end")
        box.configure(state="disabled")

    def _drain_events(self):
        if not self.winfo_exists():
            return
        try:
            while True:
                event = self.events.get_nowait()
                kind = event[0]
                if kind == "devices":
                    _, self.inputs, self.outputs, self.apps = event
                    self.routes.clear()
                    self._set_options("mic", self.inputs,
                                      lambda d: "microphone" in d.name.lower() and "cable" not in d.name.lower())
                    self._set_options("cable", self.outputs,
                                      lambda d: "cable input" in d.name.lower())
                    selected_mic = self.routes.get(self.selectors["mic"].get())
                    safe_inputs = [d for d in self.inputs if
                                   (not selected_mic or d.route != selected_mic.route)
                                   and "vb-audio virtual cable" not in d.name.lower()]
                    self._set_options("meeting", self.apps + safe_inputs,
                                      lambda d: "chrome" in d.name.lower())
                    physical_outputs = [d for d in self.outputs if "cable" not in d.name.lower()]
                    self._set_options("headphones", physical_outputs,
                                      lambda d: any(x in d.name.lower() for x in ("airpods", "headphones", "headset")))
                    self.global_status.configure(text="●  Devices found · ready to connect", text_color=MUTED)
                    chosen = self.routes.get(self.selectors["meeting"].get())
                    self.meeting_status.configure(
                        text=f"Meeting app     {chosen.name} available" if chosen else
                             "Meeting app     Open Meet / Zoom / Teams and refresh",
                        text_color=TEAL if chosen else "#F1C874")
                elif kind == "status" and self.running:
                    _, direction, state = event
                    if direction in self.channel_state:
                        self.channel_state[direction] = state
                    target = self.out_status if direction == "out" else self.in_status
                    prefix = "Urdu → English" if direction == "out" else "English → Urdu"
                    if direction in self.channel_state:
                        target.configure(text=f"{prefix}     {state}",
                                         text_color=TEAL if state == "Connected" else "#F1C874")
                    if all(s == "Connected" for s in self.channel_state.values()):
                        self.global_status.configure(text="●  Both translation routes connected", text_color=TEAL)
                    else:
                        self.global_status.configure(text="●  Waiting for both routes", text_color="#F1C874")
                elif kind == "text" and self.running:
                    self._append_text(*event[1:])
                elif kind == "lag" and self.running:
                    self.global_status.configure(text="●  Audio delay cleared", text_color="#F1C874")
                elif kind == "meeting_audio" and self.running:
                    self.meeting_status.configure(text="Meeting app     Audio detected", text_color=TEAL)
                elif kind == "cable_audio" and self.running:
                    self.cable_status.configure(text="Cable     Translated audio sent · check meeting mic",
                                                text_color=TEAL)
                elif kind == "test_tone":
                    self.cable_status.configure(text="Cable     Test tone sent · check your phone / client",
                                                text_color=TEAL)
                elif kind == "error":
                    self._stop()
                    messagebox.showerror("Audio or connection error", event[1])
        except queue.Empty:
            pass
        self.after(80, self._drain_events)

    def _close(self):
        self._stop()
        self.destroy()


if __name__ == "__main__":
    TranslatorApp().mainloop()
