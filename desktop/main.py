"""Real Time Meeting Translator: two isolated live interpretation routes."""

import queue
import threading
import sys
import time
from pathlib import Path
from tkinter import messagebox

import customtkinter as ctk
import numpy as np
import sounddevice as sd

from audio_handler import (AudioSink, MeetingCapture, MicrophoneCapture, current_audio_route,
                           meeting_applications, sound_devices, validate_routes)
from gemini_translator import LiveTranslator, MODEL
from gemini_connection import verify_connection
from key_store import VAPI_KEY_FILE, load_key, save_key
from localization import STRINGS, load_language, save_language
from test_speech import spoken_test_pcm
from vapi_config import load_voice, save_voice
from vapi_translator import VapiTranslator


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
        self.language = load_language()
        self.title("Real Time Meeting Translator" if self.language == "en" else
                   "ریئل ٹائم میٹنگ ٹرانسلیٹر")
        icon = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent)) / "assets" / "app-icon.ico"
        if icon.is_file():
            self.iconbitmap(str(icon))
        self.geometry("1130x820")
        self.minsize(860, 670)
        self.configure(fg_color=BG)
        self.localized = []
        self.status_keys = {}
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
        self.headphones_sent = False
        self.vapi_provider, self.vapi_voice_id = load_voice()
        self.recent_text = {}
        self._build()
        self.after(80, self._drain_events)
        self.protocol("WM_DELETE_WINDOW", self._close)
        self.refresh_devices()
        try:
            if load_key():
                self._status(self.key_status, "key_saved", color=TEAL)
        except Exception:
            self._status(self.key_status, "key_unreadable", color="#FFAB99")

    def _t(self, key, **values):
        return STRINGS[self.language][key].format(**values)

    def _localize(self, widget, key, **values):
        self.localized.append((widget, key, values))
        widget.configure(text=self._t(key, **values))
        return widget

    def _status(self, widget, key, color=None, **values):
        self.status_keys[widget] = (key, values)
        options = {"text": self._t(key, **values)}
        if color:
            options["text_color"] = color
        widget.configure(**options)

    def _change_language(self, choice):
        self.language = "ur" if choice == "اردو" else "en"
        save_language(self.language)
        self.title("Real Time Meeting Translator" if self.language == "en" else
                   "ریئل ٹائم میٹنگ ٹرانسلیٹر")
        for widget, key, values in self.localized:
            if widget.winfo_exists():
                widget.configure(text=self._t(key, **values))
        for widget, (key, values) in self.status_keys.items():
            if widget.winfo_exists():
                widget.configure(text=self._t(key, **values))
        self.key_entry.configure(placeholder_text=self._t("key_placeholder"))
        self._refresh_channel_labels()
        self.start_button.configure(text=self._t("stop" if self.running else "start"))
        self.mic_button.configure(text=self._t("unmute_mic" if self.mic_muted else "mute_mic"))
        self.client_button.configure(text=self._t("unmute_client" if self.client_muted else "mute_client"))
        if not self.running:
            for selector in self.selectors.values():
                if selector.get() in ("Searching…", "تلاش جاری ہے…"):
                    selector.set(self._t("searching"))
                elif selector.get() in ("No device found", "کوئی آلہ نہیں ملا"):
                    selector.set(self._t("no_device"))

    def _label(self, parent, text, size=13, color=TEXT, weight="normal", key=None):
        widget = ctk.CTkLabel(parent, text=self._t(key) if key else text, text_color=color,
                            font=ctk.CTkFont(family="Segoe UI", size=size, weight=weight),
                            anchor="w")
        if key:
            self.localized.append((widget, key, {}))
        return widget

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
        top = ctk.CTkFrame(header, fg_color="transparent")
        top.pack(fill="x")
        self._label(top, "◉  REAL TIME MEETING TRANSLATOR", 23, TEXT, "bold").pack(side="left")
        language_box = ctk.CTkFrame(top, fg_color="transparent")
        language_box.pack(side="right")
        self._label(language_box, "", 12, MUTED, key="language").pack(side="left", padx=(0, 9))
        self.language_menu = ctk.CTkOptionMenu(
            language_box, values=["English", "اردو"], width=105,
            command=self._change_language, fg_color="#203248", button_color="#314A63")
        self.language_menu.pack(side="left")
        self.language_menu.set("اردو" if self.language == "ur" else "English")
        self._label(header, "", 13, MUTED, key="subtitle").pack(anchor="w", pady=(5, 0))

        setup = self._card(page)
        setup.grid(row=1, column=0, sticky="nsew", padx=(34, 10), pady=8)
        setup.grid_columnconfigure(0, weight=1)
        setup.grid_columnconfigure(1, weight=1)
        self._label(setup, "", 20, TEXT, "bold", key="audio_routes").grid(row=0, column=0, sticky="w", padx=24, pady=(22, 2))
        self._localize(ctk.CTkButton(setup, text="", command=self.refresh_devices,
                      fg_color="#22374A", hover_color="#304B60", width=150,
                      height=34), "refresh").grid(row=0, column=1, sticky="e", padx=24, pady=(22, 2))
        self._label(setup, "", 12, MUTED, key="routes_hint").grid(
            row=1, column=0, columnspan=2, sticky="w", padx=24, pady=(0, 12))
        specs = [
            ("mic", "mic_title", "mic_hint", 2, 0),
            ("cable", "cable_title", "cable_hint", 2, 1),
            ("meeting", "meeting_title", "meeting_hint", 4, 0),
            ("headphones", "headphones_title", "headphones_hint", 4, 1),
        ]
        self.selectors = {}
        for key, title_key, hint_key, row, column in specs:
            box = ctk.CTkFrame(setup, fg_color="transparent")
            box.grid(row=row, column=column, sticky="ew", padx=(24, 12) if column == 0 else (12, 24), pady=(8, 10))
            self._label(box, "", 13, TEXT, "bold", key=title_key).pack(anchor="w")
            self._label(box, "", 11, MUTED, key=hint_key).pack(anchor="w", pady=(0, 5))
            selector = ctk.CTkOptionMenu(box, values=[self._t("searching")], dynamic_resizing=False,
                                         fg_color="#203248", button_color="#314A63",
                                         button_hover_color="#3B5B78", height=40,
                                         font=ctk.CTkFont(family="Segoe UI", size=12))
            selector.pack(fill="x")
            self.selectors[key] = selector

        auth = self._card(page)
        auth.grid(row=2, column=0, sticky="ew", padx=(34, 10), pady=8)
        auth.grid_columnconfigure(0, weight=1)
        self._label(auth, "", 17, TEXT, "bold", key="gemini").grid(row=0, column=0, sticky="w", padx=24, pady=(18, 4))
        self._localize(self._label(auth, "", 11, MUTED), "model", model=MODEL).grid(row=1, column=0, sticky="w", padx=24)
        self.key_entry = ctk.CTkEntry(auth, placeholder_text=self._t("key_placeholder"),
                                      show="•", height=38, fg_color="#0C1725", border_color=LINE)
        self.key_entry.grid(row=2, column=0, sticky="ew", padx=(24, 8), pady=(12, 5))
        self._localize(ctk.CTkButton(auth, text="", width=120, height=38, command=self._save_key,
                      fg_color="#226B64", hover_color="#2B897F"), "save_key").grid(
                          row=2, column=1, padx=(0, 24), pady=(12, 5))
        self.test_key_button = self._localize(ctk.CTkButton(
            auth, text="", command=self._test_gemini, height=34,
            fg_color="#22374A", hover_color="#304B60"), "test_gemini")
        self.test_key_button.grid(row=3, column=0, columnspan=2, sticky="ew", padx=24, pady=(4, 7))
        self.key_status = self._label(auth, "", 11, MUTED)
        self._status(self.key_status, "key_intro")
        self.key_status.grid(row=4, column=0, columnspan=2, sticky="w", padx=24, pady=(0, 17))

        vapi = self._card(page)
        vapi.grid(row=3, column=0, columnspan=2, sticky="ew", padx=34, pady=8)
        vapi.grid_columnconfigure(0, weight=1)
        self._label(vapi, "", 18, TEXT, "bold", key="vapi_title").grid(
            row=0, column=0, sticky="w", padx=24, pady=(18, 3))
        self._label(vapi, "", 12, MUTED, key="vapi_explain").grid(
            row=1, column=0, columnspan=2, sticky="w", padx=24, pady=(0, 10))
        self.mode_menu = ctk.CTkOptionMenu(
            vapi, values=["Gemini voice", "Vapi + Gemini"], width=190,
            fg_color="#203248", button_color="#314A63")
        self.mode_menu.grid(row=0, column=1, sticky="e", padx=24, pady=(18, 3))
        self.mode_menu.set("Gemini voice")
        self.vapi_key_entry = ctk.CTkEntry(vapi, placeholder_text=self._t("vapi_key_placeholder"),
                                           show="•", height=38, fg_color="#0C1725", border_color=LINE)
        self.vapi_key_entry.grid(row=2, column=0, sticky="ew", padx=(24, 8), pady=5)
        self.vapi_provider_menu = ctk.CTkOptionMenu(
            vapi, values=["ElevenLabs via Vapi", "Vapi voice"], width=190,
            fg_color="#203248", button_color="#314A63")
        self.vapi_provider_menu.grid(row=2, column=1, sticky="e", padx=24, pady=5)
        self.vapi_provider_menu.set("ElevenLabs via Vapi" if self.vapi_provider == "11labs" else "Vapi voice")
        self.vapi_voice_entry = ctk.CTkEntry(vapi, placeholder_text=self._t("vapi_voice_placeholder"),
                                             height=38, fg_color="#0C1725", border_color=LINE)
        self.vapi_voice_entry.grid(row=3, column=0, sticky="ew", padx=(24, 8), pady=5)
        if self.vapi_voice_id:
            self.vapi_voice_entry.insert(0, self.vapi_voice_id)
        self._localize(ctk.CTkButton(vapi, text="", width=190, height=38,
                      fg_color="#226B64", hover_color="#2B897F", command=self._save_vapi),
                      "vapi_save").grid(row=3, column=1, sticky="e", padx=24, pady=5)
        self.vapi_status = self._label(vapi, "", 11, MUTED)
        try:
            vapi_ready = bool(load_key(VAPI_KEY_FILE) and self.vapi_voice_id)
        except Exception:
            vapi_ready = False
        self._status(self.vapi_status, "vapi_saved" if vapi_ready else "vapi_needed")
        self.vapi_status.grid(row=4, column=0, columnspan=2, sticky="w", padx=24, pady=(2, 17))

        live = self._card(page)
        live.grid(row=1, column=1, rowspan=2, sticky="nsew", padx=(10, 34), pady=8)
        self._label(live, "", 20, TEXT, "bold", key="live_session").pack(anchor="w", padx=24, pady=(22, 4))
        self.global_status = self._label(live, "", 14, MUTED, "bold")
        self._status(self.global_status, "not_connected")
        self.global_status.pack(anchor="w", padx=24, pady=(0, 15))
        self.out_status = self._label(live, "", 12, MUTED)
        self._status(self.out_status, "out_state", state=self._t("disconnected"))
        self.out_status.pack(anchor="w", padx=24, pady=3)
        self.in_status = self._label(live, "", 12, MUTED)
        self._status(self.in_status, "in_state", state=self._t("disconnected"))
        self.in_status.pack(anchor="w", padx=24, pady=3)
        self.meeting_status = self._label(live, "", 12, MUTED)
        self._status(self.meeting_status, "meeting_not_selected")
        self.meeting_status.pack(anchor="w", padx=24, pady=3)
        self.cable_status = self._label(live, "", 12, "#F1C874")
        self._status(self.cable_status, "cable_select")
        self.cable_status.pack(anchor="w", padx=24, pady=3)
        self.headphone_status = self._label(live, "", 12, "#F1C874")
        self._status(self.headphone_status, "headphone_waiting")
        self.headphone_status.pack(anchor="w", padx=24, pady=3)
        self._label(live, "", 11, MUTED, key="mic_unverified").pack(anchor="w", padx=24, pady=(1, 3))
        self.start_button = ctk.CTkButton(live, text=self._t("start"), height=52,
                                          fg_color="#39C8A4", hover_color="#2BA687",
                                          text_color="#06171B", font=ctk.CTkFont(size=16, weight="bold"),
                                          command=self._toggle)
        self.start_button.pack(fill="x", padx=24, pady=(23, 11))
        self.mic_button = ctk.CTkButton(live, text=self._t("mute_mic"), height=40,
                                        fg_color="#25384E", command=lambda: self._mute("out"))
        self.mic_button.pack(fill="x", padx=24, pady=5)
        self.client_button = ctk.CTkButton(live, text=self._t("mute_client"), height=40,
                                           fg_color="#25384E", command=lambda: self._mute("in"))
        self.client_button.pack(fill="x", padx=24, pady=5)
        self._localize(ctk.CTkButton(live, text="", height=37,
                      fg_color="#25384E", command=self._test_cable), "test_tone").pack(fill="x", padx=24, pady=(16, 5))
        self._localize(ctk.CTkButton(live, text="", height=37,
                      fg_color="#25384E", command=self._test_headphones), "test_headphones").pack(fill="x", padx=24, pady=5)
        self._localize(ctk.CTkButton(live, text="", height=37,
                      fg_color="#25384E", command=self._show_setup), "setup_guide").pack(fill="x", padx=24, pady=5)
        self._label(live, "", 12, MUTED, key="call_hint").pack(anchor="w", padx=24, pady=(18, 12))

        transcript = self._card(page)
        transcript.grid(row=4, column=0, columnspan=2, sticky="nsew", padx=34, pady=(10, 24))
        transcript.grid_columnconfigure(0, weight=1)
        transcript.grid_columnconfigure(1, weight=1)
        self._label(transcript, "", 19, TEXT, "bold", key="subtitles").grid(
            row=0, column=0, columnspan=2, sticky="w", padx=24, pady=(18, 4))
        self._label(transcript, "", 13, TEAL, "bold", key="you_speak").grid(
            row=1, column=0, sticky="w", padx=24, pady=(10, 5))
        self._label(transcript, "", 13, "#B9A6FF", "bold", key="client_speaks").grid(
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
        self._status(self.global_status, "devices_search", color=MUTED)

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
        values = [device.label for device in devices] or [self._t("no_device")]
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
            self._status(self.key_status, "key_saved", color=TEAL)
            self._test_gemini()
        except Exception as exc:
            messagebox.showerror(self._t("api_key_title"), str(exc))

    def _save_vapi(self):
        try:
            key = self.vapi_key_entry.get().strip()
            if key:
                save_key(key, VAPI_KEY_FILE)
                self.vapi_key_entry.delete(0, "end")
            if not load_key(VAPI_KEY_FILE):
                raise ValueError(self._t("vapi_key_first"))
            provider = "11labs" if self.vapi_provider_menu.get() == "ElevenLabs via Vapi" else "vapi"
            voice_id = self.vapi_voice_entry.get().strip()
            save_voice(provider, voice_id)
            self.vapi_provider, self.vapi_voice_id = provider, voice_id
            self._status(self.vapi_status, "vapi_saved", color=TEAL)
        except Exception as exc:
            messagebox.showerror(self._t("api_key_title"), str(exc))

    def _test_gemini(self):
        if self.running or self.test_key_button.cget("state") == "disabled":
            return
        try:
            key = load_key()
            if not key:
                raise ValueError(self._t("key_first"))
        except Exception as exc:
            messagebox.showerror(self._t("api_key_title"), str(exc))
            return
        self.test_key_button.configure(state="disabled")
        self.start_button.configure(state="disabled")
        self._status(self.key_status, "key_testing", color="#F1C874")

        def check():
            self.events.put(("key_test", verify_connection(key)))

        threading.Thread(target=check, daemon=True).start()

    def _selected(self, key):
        item = self.routes.get(self.selectors[key].get())
        if not item:
            raise ValueError(self._t("device_first", name=self._t(key + "_title")))
        return item

    def _toggle(self):
        if self.running:
            self._stop()
        else:
            self._start()

    def _start(self):
        try:
            use_vapi = self.mode_menu.get() == "Vapi + Gemini"
            key = load_key(VAPI_KEY_FILE) if use_vapi else load_key()
            if not key:
                raise ValueError(self._t("vapi_key_first" if use_vapi else "key_first"))
            provider, voice_id = load_voice() if use_vapi else ("", "")
            if use_vapi and not voice_id:
                raise ValueError(self._t("vapi_voice_first"))
            mic, cable, meeting, headphones = [self._selected(k) for k in
                                                ("mic", "cable", "meeting", "headphones")]
            current_inputs, current_outputs = sound_devices()
            mic = current_audio_route(mic, current_inputs)
            cable = current_audio_route(cable, current_outputs)
            meeting = current_audio_route(meeting, current_inputs)
            headphones = current_audio_route(headphones, current_outputs)
            validate_routes(mic, cable, meeting, headphones)
            self.meeting_heard = False
            self.cable_sent = False
            self.headphones_sent = False
            self.recent_text.clear()
            self.english_sink = AudioSink(cable, lambda: self.events.put(("lag", "out")))
            self.urdu_sink = AudioSink(headphones, lambda: self.events.put(("lag", "in")))
            self.english_sink.start()
            self.urdu_sink.start()
            callbacks = (lambda d, s: self.events.put(("status", d, s)),
                         lambda d, role, text: self.events.put(("text", d, role, text)),
                         self._play_audio)
            self.translator = (VapiTranslator(key, provider, voice_id, *callbacks)
                               if use_vapi else LiveTranslator(key, *callbacks))
            self.using_vapi = use_vapi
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
            self.test_key_button.configure(state="disabled")
            self._status(self.meeting_status, "meeting_listening", color="#F1C874", name=meeting.name)
            self.start_button.configure(text=self._t("stop"), fg_color="#D76C76",
                                        hover_color="#B95762", text_color="white")
            self._status(self.global_status, "both_connecting", color="#F1C874")
        except Exception as exc:
            self._stop()
            if isinstance(exc, sd.PortAudioError):
                detail = self._t("device_changed", error=str(exc))
                self.refresh_devices()
            else:
                detail = str(exc)
            messagebox.showerror(self._t("cannot_start"), detail)

    def _play_audio(self, direction, pcm):
        sink = self.english_sink if direction == "out" else self.urdu_sink
        if sink:
            accepted = sink.push_pcm(pcm)
            if direction == "out" and not self.cable_sent and accepted:
                self.cable_sent = True
                self.events.put(("cable_audio",))
            if direction == "in" and not self.headphones_sent and accepted:
                self.headphones_sent = True
                self.events.put(("headphone_audio",))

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
                raise ValueError(self._t("cable_first"))
        except Exception as exc:
            messagebox.showerror(self._t("cable_test_title"), str(exc))
            return

        def play():
            temporary = None
            try:
                sink = self.english_sink
                if sink is None:
                    temporary = AudioSink(device, lambda: None)
                    temporary.start()
                    sink = temporary
                speech = spoken_test_pcm()
                sink.push_pcm(speech)
                time.sleep(len(speech) / 48000 + 0.3)
                self.events.put(("test_tone",))
            except Exception as exc:
                self.events.put(("error", f"Cable test failed: {exc}"))
            finally:
                if temporary:
                    temporary.stop()

        threading.Thread(target=play, daemon=True).start()

    def _test_headphones(self):
        try:
            device = self._selected("headphones")
        except Exception as exc:
            messagebox.showerror(self._t("headphone_test_title"), str(exc))
            return

        def play():
            temporary = None
            try:
                sink = self.urdu_sink
                if sink is None:
                    temporary = AudioSink(device, lambda: None)
                    temporary.start()
                    sink = temporary
                samples = np.arange(12000, dtype=np.float32)
                envelope = np.sin(np.pi * samples / 12000) ** 2
                tone = np.sin(2 * np.pi * 660 * samples / 24000) * envelope * 0.16 * 32767
                sink.push_pcm(tone.astype("<i2").tobytes())
                time.sleep(0.8)
                self.events.put(("headphone_tone",))
            except Exception as exc:
                self.events.put(("error", f"Headphone test failed: {exc}"))
            finally:
                if temporary:
                    temporary.stop()

        threading.Thread(target=play, daemon=True).start()

    def _show_setup(self):
        dialog = ctk.CTkToplevel(self)
        dialog.title(self._t("setup_title"))
        dialog.geometry("570x435")
        dialog.resizable(False, False)
        dialog.configure(fg_color=BG)
        dialog.transient(self)
        self._label(dialog, "", 21, TEXT, "bold", key="setup_heading").pack(
            anchor="w", padx=25, pady=(24, 5))
        self._localize(ctk.CTkLabel(dialog, text="",
                     wraplength=515, justify="left", text_color=MUTED,
                     font=ctk.CTkFont(size=12)), "setup_intro").pack(anchor="w", padx=25, pady=(0, 14))
        tabs = ctk.CTkTabview(dialog, fg_color=CARD)
        tabs.pack(fill="both", expand=True, padx=23, pady=(0, 15))
        guides = {
            "Google Meet": "meet_steps",
            "Zoom": "zoom_steps",
            "Teams": "teams_steps",
        }
        for name, guide_key in guides.items():
            tab = tabs.add(name)
            self._localize(ctk.CTkLabel(tab, text="", wraplength=485, justify="left", anchor="nw",
                         text_color=TEXT, font=ctk.CTkFont(size=13)), guide_key).pack(
                             fill="both", expand=True, padx=17, pady=18)
        self._localize(ctk.CTkButton(dialog, text="", command=dialog.destroy, height=35,
                      fg_color="#226B64", hover_color="#2B897F"), "done").pack(pady=(0, 16))

    def _mute(self, direction):
        if direction == "out":
            self.mic_muted = not self.mic_muted
            muted = self.mic_muted
            self.mic_button.configure(text=self._t("unmute_mic" if muted else "mute_mic"),
                                      fg_color="#834750" if muted else "#25384E")
        else:
            self.client_muted = not self.client_muted
            muted = self.client_muted
            self.client_button.configure(text=self._t("unmute_client" if muted else "mute_client"),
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
        self.headphones_sent = False
        if not self.winfo_exists():
            return
        self.test_key_button.configure(state="normal")
        self.start_button.configure(state="normal")
        self._refresh_channel_labels()
        self._status(self.meeting_status, "meeting_not_connected", color=MUTED)
        self._status(self.cable_status, "cable_select", color="#F1C874")
        self._status(self.headphone_status, "headphone_waiting", color="#F1C874")
        self._status(self.global_status, "not_connected", color=MUTED)
        self.start_button.configure(text=self._t("start"), fg_color="#39C8A4",
                                    hover_color="#2BA687", text_color="#06171B")

    def _refresh_channel_labels(self):
        for direction, widget, label in (("out", self.out_status, "out_state"),
                                         ("in", self.in_status, "in_state")):
            state = self.channel_state[direction]
            state_key = "reconnecting" if state.startswith("Reconnecting") else (
                "error" if state.startswith("Error") else state.lower())
            self._status(widget, label,
                         color=TEAL if state == "Connected" else MUTED if state == "Disconnected" else "#F1C874",
                         state=self._t(state_key))

    def _append_text(self, direction, role, content):
        content = content.strip()
        if not content:
            return
        marker_key = (direction, role)
        previous = self.recent_text.get(marker_key)
        now = time.monotonic()
        box = self.out_text if direction == "out" else self.in_text
        marker = self._t("heard" if role == "source" else "translation")
        if previous and now - previous["time"] < 4:
            old = previous["text"]
            if content == old or content.startswith(old):
                # Providers often send the same live sentence as growing
                # transcript updates. Replace the prior line instead of
                # displaying every prefix as a new repeated sentence.
                box.configure(state="normal")
                box.delete(previous["start"], f'{previous["start"]} lineend')
                box.insert(previous["start"], f"{marker}: {content}")
                box.configure(state="disabled")
                previous.update(text=content, time=now)
                return
            if old.startswith(content):
                return
        start = box.index("end-1c")
        self.recent_text[marker_key] = {"text": content, "time": now, "start": start}
        box.configure(state="normal")
        box.insert(start, f"{marker}: {content}\n")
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
                    # A/B are independent return cables; the base CABLE Output
                    # is already used as the meeting microphone.
                    point_inputs = [d for d in safe_inputs if "cable output (vb-audio point)" in d.name.lower()]
                    other_inputs = [d for d in safe_inputs if d not in point_inputs]
                    self._set_options("meeting", point_inputs + self.apps + other_inputs,
                                      lambda d: "cable output (vb-audio point)" in d.name.lower()
                                      or "chrome" in d.name.lower())
                    physical_outputs = [d for d in self.outputs if "cable" not in d.name.lower()]
                    self._set_options("headphones", physical_outputs,
                                      lambda d: any(x in d.name.lower() for x in ("airpods", "headphones", "headset")))
                    self._status(self.global_status, "devices_ready", color=MUTED)
                    chosen = self.routes.get(self.selectors["meeting"].get())
                    if chosen:
                        self._status(self.meeting_status, "meeting_available", color=TEAL, name=chosen.name)
                    else:
                        self._status(self.meeting_status, "meeting_open", color="#F1C874")
                elif kind == "status" and self.running:
                    _, direction, state = event
                    if direction == "both":
                        for name in self.channel_state:
                            self.channel_state[name] = state
                        self._refresh_channel_labels()
                        self._status(self.global_status, "vapi_failed" if state == "Error" else "not_connected",
                                     color="#FFAB99" if state == "Error" else MUTED)
                        continue
                    if direction in self.channel_state:
                        self.channel_state[direction] = state
                        self._refresh_channel_labels()
                    if all(s == "Connected" for s in self.channel_state.values()):
                        self._status(self.global_status, "both_connected", color=TEAL)
                        self._status(self.vapi_status if getattr(self, "using_vapi", False) else self.key_status,
                                     "vapi_connected" if getattr(self, "using_vapi", False) else "key_connected", color=TEAL)
                    else:
                        self._status(self.global_status, "both_waiting", color="#F1C874")
                elif kind == "text" and self.running:
                    self._append_text(*event[1:])
                elif kind == "lag" and self.running:
                    self._status(self.global_status, "delay_cleared", color="#F1C874")
                elif kind == "meeting_audio" and self.running:
                    self._status(self.meeting_status, "meeting_audio", color=TEAL)
                elif kind == "cable_audio" and self.running:
                    self._status(self.cable_status, "cable_sent", color=TEAL)
                elif kind == "headphone_audio" and self.running:
                    self._status(self.headphone_status, "headphone_sent", color=TEAL)
                elif kind == "test_tone":
                    self._status(self.cable_status, "cable_tone", color=TEAL)
                elif kind == "headphone_tone":
                    self._status(self.headphone_status, "headphone_tone", color=TEAL)
                elif kind == "key_test":
                    self.test_key_button.configure(state="normal")
                    self.start_button.configure(state="normal")
                    result = event[1]
                    name = "key_connected" if result == "connected" else (
                        "key_invalid" if result == "invalid" else "key_failed")
                    self._status(self.key_status, name, color=TEAL if result == "connected" else "#FFAB99")
                elif kind == "error":
                    self._stop()
                    messagebox.showerror(self._t("audio_error"), event[1])
        except queue.Empty:
            pass
        self.after(80, self._drain_events)

    def _close(self):
        self._stop()
        self.destroy()


if __name__ == "__main__":
    TranslatorApp().mainloop()
