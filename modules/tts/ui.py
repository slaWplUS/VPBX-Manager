import os
from core.tasks import WorkerThread
import base64
import tempfile
import subprocess
import queue
import customtkinter as ctk
import core.tts_wilga as wilga_tts
from core import win_audio
from core.api_client import VPBXClient
from core.theme import *
import core.settings as settings
from core import credentials
from core.secret_entry import SecretEntry

POPULAR_VOICES = [
    ("Antoni (Wielojęzyczny - męski)", "ErXwobaYiN019PkySvjV"),
    ("George (Angielski - męski)", "JBFqnCBsd6RMkjVDRZzb"),
    ("Rachel (Angielski - damski)", "21m00Tcm4TlvDq8ikWAM"),
    ("Matilda (Angielski - damski)", "XrExE9yKIg1WjnnlVkGX"),
    ("Oxley (Amerykański - męski)", "2gPFXx8pN3Avh27Dw5Ma"),
    ("Rob (Brytyjski - męski)", "2ajXGJNYBR0iNHpS4VZb"),
    ("Edward (Brytyjski - męski)", "goT3UYdM9bhm0n2lmKQx"),
    ("Marta (Polski - damski)", "lehrjHysCyPSvjt0uSy6"),
    ("Krzysztof (Polski - męski)", "LeJkBH6NhkF9qbdnV1Ok"),
    ("Milena (Wielojęzyczny - damski)", "M1ydWt7KnBCiuv4CnEDC"),
    ("Audrey (Wielojęzyczny - damski)", "McVZB9hVxVSk3Equu8EH"),
    ("Daniel (Polski - męski)", "xAVsdcJvD1uegu8lFEE2"),
    ("Daniel Pro (Wielojęzyczny - męski)", "I9ZSbssU8pRgE3rHwira"),
    ("Hanna (Polski - damski)", "NacdHGUYR1k3M0FAbAia"),
]

# Modele ElevenLabs (wszystkie obsługują format MP3)
AVAILABLE_MODELS = [
    ("Multilingual v2 (Zalecany - wielojęzyczny, wysoka jakość)", "eleven_multilingual_v2"),
    ("ElevenLabs v3 (Najnowszy, najlepsza jakość)", "eleven_v3"),
    ("Turbo v2.5 (Szybki, wielojęzyczny)", "eleven_turbo_v2_5"),
    ("Flash v2.5 (Ultra-szybki, wielojęzyczny)", "eleven_flash_v2_5"),
    ("Monolingual v1 (Angielski)", "eleven_monolingual_v1"),
]

ENGINE_EL = "ElevenLabs"
ENGINE_WILGA = "Wilga (lokalnie)"
WILGA_VOICES = list(wilga_tts.VOICES_PL.values())


class TtsModuleView(ctk.CTkFrame):
    def __init__(self, master, app, api_client: VPBXClient, **kwargs):
        super().__init__(master, fg_color=BG_APP, **kwargs)
        self.app = app
        self.api_client = api_client
        self.generated_audio = None  # Przechowuje binarne bajty MP3
        self._play_proc = None        # Referencja do procesu odtwarzacza (Stop)
        self._events = queue.Queue()  # wątki tła -> wątek UI (bezpieczne też przed mainloop)
        self._wilga_ready = False
        self._wilga_error = None
        self._wilga_missing = False
        
        # Wczytanie konfiguracji ElevenLabs
        opts = settings.load()
        self.api_key_stored = self._load_el_key()
        self.voice_id_stored = opts.get("elevenlabs_voice_id", "ErXwobaYiN019PkySvjV")

        self.grid_columnconfigure(0, weight=1)  # Lewa strona (Formularz)
        self.grid_columnconfigure(1, weight=0)  # Prawa strona (Diagnostyka)
        self.grid_rowconfigure(0, weight=1)

        # ── Lewa strona: Zawartość formularzy ─────────────────────────────────
        left_pane = ctk.CTkFrame(self, fg_color="transparent")
        left_pane.grid(row=0, column=0, sticky="nsew", padx=(12, 6), pady=12)
        left_pane.grid_columnconfigure(0, weight=1)

        # Sekcja 1: Konfiguracja ElevenLabs
        el_frame = ctk.CTkFrame(left_pane, fg_color=BG_FRAME, corner_radius=8)
        el_frame.grid(row=0, column=0, sticky="ew", padx=4, pady=6)
        el_frame.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(
            el_frame, text="Komunikaty głosowe",
            font=ctk.CTkFont(size=20, weight="bold"),
            text_color=TEXT_PRIMARY
        ).grid(row=0, column=0, columnspan=2, sticky="w", padx=14, pady=(14, 10))

        self.engine_var = ctk.StringVar(value=ENGINE_EL)
        self.engine_btn = ctk.CTkSegmentedButton(
            el_frame, values=[ENGINE_EL, ENGINE_WILGA], variable=self.engine_var,
            command=self._on_engine_changed)
        self.engine_btn.grid(row=0, column=2, sticky="e", padx=14, pady=(14, 10))

        # Pole Klucza API
        lbl_kw = dict(text_color=TEXT_SECONDARY, font=ctk.CTkFont(size=12))
        ent_kw = dict(fg_color=BG_INPUT, border_color=SEP_COLOR, text_color=TEXT_PRIMARY, font=ctk.CTkFont(size=12))

        self.key_lbl = ctk.CTkLabel(el_frame, text="Klucz API ElevenLabs:", **lbl_kw)
        self.key_lbl.grid(row=1, column=0, sticky="w", padx=14, pady=6)
        
        self.api_key_entry = SecretEntry(el_frame, placeholder_text="xi-api-key", show="*", **ent_kw)
        self.api_key_entry.grid(row=1, column=1, sticky="ew", padx=(0, 4), pady=6)
        self.api_key_entry.insert(0, self.api_key_stored)

        key_btns_frame = ctk.CTkFrame(el_frame, fg_color="transparent")
        key_btns_frame.grid(row=1, column=2, sticky="ew", padx=(0, 14), pady=6)
        self.key_btns_frame = key_btns_frame
        
        self.btn_toggle_key = ctk.CTkButton(
            key_btns_frame, text="👁", width=34,
            fg_color=BTN_NEUTRAL, hover_color=BTN_NEUTRAL_H,
            text_color=TEXT_PRIMARY, font=ctk.CTkFont(size=13),
            command=self._toggle_api_key_visibility
        )
        self.btn_toggle_key.pack(side="left", padx=(0, 4))
        
        self.btn_save_key = ctk.CTkButton(
            key_btns_frame, text="Zapisz", width=50,
            fg_color=BTN_NEUTRAL, hover_color=BTN_NEUTRAL_H,
            text_color=TEXT_PRIMARY, font=ctk.CTkFont(size=11),
            command=self._save_el_key_action
        )
        self.btn_save_key.pack(side="left", padx=2)
        
        self.btn_del_key = ctk.CTkButton(
            key_btns_frame, text="Usuń", width=40,
            fg_color=BTN_DANGER, hover_color=BTN_DANGER_H,
            text_color="#FFFFFF", font=ctk.CTkFont(size=11),
            command=self._delete_el_key_action
        )
        self.btn_del_key.pack(side="left", padx=(2, 0))

        # Wybór Głosu (Voice ID)
        ctk.CTkLabel(el_frame, text="Wybierz Głos:", **lbl_kw).grid(row=2, column=0, sticky="w", padx=14, pady=6)
        
        self.voice_names = [v[0] for v in POPULAR_VOICES]
        self.voice_names.append("Własny ID...")
        
        self.voice_combo = ctk.CTkComboBox(
            el_frame, values=self.voice_names,
            command=self._on_voice_changed,
            fg_color=BG_INPUT, border_color=SEP_COLOR,
            button_color=BTN_NEUTRAL, button_hover_color=BTN_NEUTRAL_H,
            text_color=TEXT_PRIMARY, font=ctk.CTkFont(size=12)
        )
        self.voice_combo.grid(row=2, column=1, columnspan=2, sticky="ew", padx=(0, 14), pady=6)
        
        # Ustawienie domyślnej wartości w ComboBox
        found_name = next((v[0] for v in POPULAR_VOICES if v[1] == self.voice_id_stored), "Własny ID...")
        self.voice_combo.set(found_name)

        # Pole na własny Voice ID (aktywne tylko przy "Własny ID...")
        self.custom_voice_lbl = ctk.CTkLabel(el_frame, text="Własny Voice ID:", **lbl_kw)
        self.custom_voice_entry = ctk.CTkEntry(el_frame, placeholder_text="Podaj ID głosu ElevenLabs...", **ent_kw)
        
        if found_name == "Własny ID...":
            self.custom_voice_lbl.grid(row=3, column=0, sticky="w", padx=14, pady=6)
            self.custom_voice_entry.grid(row=3, column=1, columnspan=2, sticky="ew", padx=(0, 14), pady=6)
            self.custom_voice_entry.insert(0, self.voice_id_stored)

        # Treść Zapowiedzi
        ctk.CTkLabel(el_frame, text="Treść zapowiedzi:", **lbl_kw).grid(row=4, column=0, sticky="nw", padx=14, pady=(10, 6))
        
        self.text_prompt = ctk.CTkTextbox(
            el_frame, fg_color=BG_INPUT, border_color=SEP_COLOR, border_width=1,
            text_color=TEXT_PRIMARY, font=ctk.CTkFont(size=12), height=100
        )
        self.text_prompt.grid(row=4, column=1, columnspan=2, sticky="ew", padx=(0, 14), pady=(10, 10))
        self.text_prompt.insert("1.0", "Dzień dobry! Witamy w naszej firmie. Połączenie zostanie zaraz przekazane do konsultanta.")

        # Wybór modelu ElevenLabs
        self.model_lbl = ctk.CTkLabel(el_frame, text="Model ElevenLabs:", **lbl_kw)
        self.model_lbl.grid(row=5, column=0, sticky="w", padx=14, pady=6)
        
        self.model_names = [m[0] for m in AVAILABLE_MODELS]
        self.model_combo = ctk.CTkComboBox(
            el_frame, values=self.model_names,
            fg_color=BG_INPUT, border_color=SEP_COLOR,
            button_color=BTN_NEUTRAL, button_hover_color=BTN_NEUTRAL_H,
            text_color=TEXT_PRIMARY, font=ctk.CTkFont(size=12)
        )
        self.model_combo.grid(row=5, column=1, columnspan=2, sticky="ew", padx=(0, 14), pady=6)
        self.model_combo.set(self.model_names[0])  # Turbo v2.5 jako domyślny

        # Tempo (tylko Wilga) – w wierszu modelu ElevenLabs
        self.speed_lbl = ctk.CTkLabel(el_frame, text="Tempo mowy:", **lbl_kw)
        self.speed_row = ctk.CTkFrame(el_frame, fg_color="transparent")
        self.speed_slider = ctk.CTkSlider(
            self.speed_row, from_=0.7, to=1.3, number_of_steps=12, width=220,
            command=lambda v: self.speed_val_lbl.configure(text=f"{v:.2f}×"))
        self.speed_slider.set(1.0)
        self.speed_slider.pack(side="left")
        self.speed_val_lbl = ctk.CTkLabel(self.speed_row, text="1.00×", width=50, **lbl_kw)
        self.speed_val_lbl.pack(side="left", padx=8)
        self.wilga_info = ctk.CTkLabel(
            el_frame, text="Model Wilga (lion-ai) – licencja CC BY-NC 4.0 (użytek niekomercyjny).",
            text_color=TEXT_MUTED, font=ctk.CTkFont(size=10), anchor="w")

        # Model Wilga: stan + pobieranie z Hugging Face do folderu aplikacji
        self.wilga_model_row = ctk.CTkFrame(el_frame, fg_color="transparent")
        self.wilga_model_row.grid_columnconfigure(0, weight=1)
        self.wilga_model_lbl = ctk.CTkLabel(
            self.wilga_model_row, text="", text_color=TEXT_SECONDARY,
            font=ctk.CTkFont(size=11), anchor="w", justify="left")
        self.wilga_model_lbl.grid(row=0, column=0, sticky="w")
        self.btn_wilga_download = ctk.CTkButton(
            self.wilga_model_row, text="Pobierz model Wilga (~24 MB)", width=210,
            fg_color=BTN_PRIMARY, hover_color=BTN_PRIMARY_H,
            text_color="#FFFFFF", font=ctk.CTkFont(size=12),
            command=self._download_wilga_model)
        self.btn_wilga_download.grid(row=0, column=1, sticky="e", padx=(8, 0))

        # Przycisk Generowania
        self.btn_generate = ctk.CTkButton(
            el_frame, text="Generuj nagranie",
            fg_color=BTN_PRIMARY, hover_color=BTN_PRIMARY_H,
            text_color="#FFFFFF", font=ctk.CTkFont(size=13, weight="bold"),
            command=self.generate_tts
        )
        self.btn_generate.grid(row=6, column=0, columnspan=3, sticky="ew", padx=14, pady=(6, 14))

        # Przyciski akcji audio (w sekcji generowania)
        audio_btn_row = ctk.CTkFrame(el_frame, fg_color="transparent")
        audio_btn_row.grid(row=7, column=0, columnspan=3, sticky="ew", padx=14, pady=(0, 14))
        audio_btn_row.grid_columnconfigure(0, weight=1)
        audio_btn_row.grid_columnconfigure(1, weight=0)
        audio_btn_row.grid_columnconfigure(2, weight=0)

        self.audio_status_lbl = ctk.CTkLabel(
            audio_btn_row, text="Brak wygenerowanego audio.",
            text_color=TEXT_MUTED, font=ctk.CTkFont(size=11, slant="italic"), anchor="w"
        )
        self.audio_status_lbl.grid(row=0, column=0, sticky="w")

        self.btn_play_audio = ctk.CTkButton(
            audio_btn_row, text="▶️", width=38, state="disabled",
            fg_color=BTN_NEUTRAL, hover_color=BTN_NEUTRAL_H,
            text_color=TEXT_MUTED, command=self.play_audio
        )
        self.btn_play_audio.grid(row=0, column=1, padx=(4, 2))

        self.btn_stop_audio = ctk.CTkButton(
            audio_btn_row, text="⏹", width=38, state="disabled",
            fg_color=BTN_DANGER, hover_color=BTN_DANGER_H,
            text_color="#FFFFFF", command=self.stop_audio
        )
        self.btn_stop_audio.grid(row=0, column=2, padx=(2, 2))

        self.btn_save_audio = ctk.CTkButton(
            audio_btn_row, text="Zapisz jako MP3…", width=140, state="disabled",
            fg_color=BTN_NEUTRAL, hover_color=BTN_NEUTRAL_H,
            text_color=TEXT_MUTED, command=self.save_audio_file
        )
        self.btn_save_audio.grid(row=0, column=3, padx=(2, 0))

        # ── Prawa strona: Panel diagnostyczny RAW debug ───────────────────────
        right_pane = ctk.CTkFrame(self, fg_color=BG_FRAME, corner_radius=8)
        right_pane.grid(row=1, column=0, sticky="ew", padx=16, pady=(0, 16))
        right_pane.grid_columnconfigure(0, weight=1)
        right_pane.grid_rowconfigure(2, weight=1)

        ctk.CTkLabel(
            right_pane, text="Status i szczegóły operacji",
            font=ctk.CTkFont(size=13, weight="bold"), text_color=TEXT_PRIMARY
        ).grid(row=0, column=0, sticky="w", padx=14, pady=(14, 4))

        self.status_lbl = ctk.CTkLabel(
            right_pane, text="Gotowy", text_color=TEXT_SECONDARY,
            font=ctk.CTkFont(size=11)
        )
        self.status_lbl.grid(row=1, column=0, sticky="w", padx=14, pady=(0, 8))

        self.debug_text = ctk.CTkTextbox(
            right_pane, fg_color=BG_APP, text_color=TEXT_SECONDARY,
            font=ctk.CTkFont(family="Courier New", size=11),
            border_color=SEP_COLOR, border_width=1
        )
        self.debug_text.grid(row=2, column=0, sticky="nsew", padx=10, pady=(0, 10))
        self.debug_text.insert("1.0", "Tutaj pojawią się surowe logi HTTP oraz odpowiedzi API.")
        self.debug_text.configure(height=180)
        self.debug_text.grid_remove()
        ctk.CTkButton(right_pane, text="Pokaż / ukryj szczegóły", width=180,
                      fg_color=BTN_NEUTRAL, hover_color=BTN_NEUTRAL_H, text_color=TEXT_PRIMARY,
                      command=self._toggle_debug).grid(row=0, column=1, padx=14, pady=12)
        self.debug_text.grid_configure(columnspan=2)
        self.debug_text.grid_remove()

        self._poll_events()
        self._start_wilga_preload()

    # ── Silnik Wilga (lokalny) ────────────────────────────────────────────────
    def _poll_events(self):
        """Wykonuje w wątku UI zdarzenia zgłoszone przez wątki tła."""
        try:
            while True:
                fn, args = self._events.get_nowait()
                fn(*args)
        except queue.Empty:
            pass
        self.after(100, self._poll_events)

    def _post(self, fn, *args):
        self._events.put((fn, args))

    def _start_wilga_preload(self):
        """Przy starcie: w tle doinstaluj pakiety i załaduj model Wilga."""
        WorkerThread(target=self._wilga_preload_worker, daemon=True).start()

    def _wilga_preload_worker(self):
        try:
            loaded = wilga_tts.preload(lambda t: self._post(self._on_wilga_status, t))
            self._post(self._on_wilga_ready, None, not loaded)
        except Exception as e:
            self._post(self._on_wilga_ready, str(e), False)

    def _on_wilga_status(self, text):
        if self.engine_var.get() == ENGINE_WILGA:
            self.status_lbl.configure(text=text, text_color=ACCENT_ORANGE)

    def _on_wilga_ready(self, error, missing=False):
        self._wilga_error = error
        self._wilga_missing = missing and error is None
        self._wilga_ready = error is None and not missing
        self._refresh_wilga_model_row()
        if self.engine_var.get() == ENGINE_WILGA:
            self._show_wilga_status()

    def _show_wilga_status(self):
        if self._wilga_error:
            self.status_lbl.configure(text="Wilga niedostępna – szczegóły w logu.", text_color=ACCENT_RED)
            self._log_debug("WILGA – BŁĄD ŁADOWANIA", self._wilga_error)
        elif self._wilga_missing:
            self.status_lbl.configure(
                text="Model Wilga nie jest pobrany – kliknij „Pobierz model Wilga”.",
                text_color=ACCENT_ORANGE)
        elif not self._wilga_ready:
            self.status_lbl.configure(text="Wilga: ładowanie modelu w tle…", text_color=ACCENT_ORANGE)
        else:
            self.status_lbl.configure(text="Wilga gotowa.", text_color=ACCENT_GREEN)

    def _refresh_wilga_model_row(self):
        if wilga_tts.model_installed():
            self.wilga_model_lbl.configure(
                text=f"Model pobrany: {wilga_tts.model_dir()}", text_color=TEXT_MUTED)
            self.btn_wilga_download.grid_remove()
        else:
            self.wilga_model_lbl.configure(
                text="Model głosu nie jest pobrany (jednorazowo, potrzebny internet).",
                text_color=ACCENT_ORANGE)
            self.btn_wilga_download.grid()
            self.btn_wilga_download.configure(state="normal", text="Pobierz model Wilga (~24 MB)")

    def _download_wilga_model(self):
        self.btn_wilga_download.configure(state="disabled", text="Pobieranie…")
        self.btn_generate.configure(state="disabled")
        self.status_lbl.configure(text="Pobieranie modelu Wilga z Hugging Face…", text_color=ACCENT_ORANGE)
        WorkerThread(target=self._wilga_download_worker, daemon=True).start()

    def _wilga_download_worker(self):
        last = [-1]

        def progress(got, total):
            pct = int(got * 100 / total) if total else None
            key = pct if pct is not None else got // (1024 * 1024)
            if key != last[0]:
                last[0] = key
                self._post(self._on_wilga_download_progress, got, total)

        try:
            wilga_tts.download_model(progress)
            self._post(self._on_wilga_downloaded, None)
        except Exception as e:
            self._post(self._on_wilga_downloaded, str(e))

    def _on_wilga_download_progress(self, got, total):
        mb = got / (1024 * 1024)
        text = f"Pobieranie… {mb:.1f} MB" + (f" / {total / (1024 * 1024):.1f} MB" if total else "")
        self.btn_wilga_download.configure(text=text)

    def _on_wilga_downloaded(self, error):
        self.btn_generate.configure(state="normal")
        if error:
            self._refresh_wilga_model_row()
            self.status_lbl.configure(text="Nie udało się pobrać modelu Wilga – szczegóły w logu.",
                                      text_color=ACCENT_RED)
            self._log_debug("WILGA – BŁĄD POBIERANIA", error)
            return
        self._wilga_missing = False
        self._wilga_error = None
        self._refresh_wilga_model_row()
        self._start_wilga_preload()
        if self.engine_var.get() == ENGINE_WILGA:
            self._show_wilga_status()

    def _on_engine_changed(self, engine):
        wilga = engine == ENGINE_WILGA
        for w in (self.key_lbl, self.key_btns_frame, self.api_key_entry, self.model_lbl, self.model_combo):
            w.grid_remove() if wilga else w.grid()
        if wilga:
            self.voice_combo.configure(values=WILGA_VOICES)
            self.voice_combo.set(WILGA_VOICES[0])
            self._on_voice_changed(WILGA_VOICES[0])
            self.speed_lbl.grid(row=5, column=0, sticky="w", padx=14, pady=6)
            self.speed_row.grid(row=5, column=1, columnspan=2, sticky="w", padx=(0, 14), pady=6)
            self.wilga_model_row.grid(row=8, column=0, columnspan=3, sticky="ew", padx=14, pady=(0, 6))
            self.wilga_info.grid(row=9, column=0, columnspan=3, sticky="w", padx=14, pady=(0, 10))
            self._refresh_wilga_model_row()
            self._show_wilga_status()
        else:
            self.speed_lbl.grid_remove()
            self.speed_row.grid_remove()
            self.wilga_model_row.grid_remove()
            self.wilga_info.grid_remove()
            self.voice_combo.configure(values=self.voice_names)
            found = next((v[0] for v in POPULAR_VOICES if v[1] == self.voice_id_stored), "Własny ID...")
            self.voice_combo.set(found)
            self._on_voice_changed(found)
            self.status_lbl.configure(text="Gotowy", text_color=TEXT_SECONDARY)

    def _toggle_debug(self):
        if self.debug_text.winfo_manager():
            self.debug_text.grid_remove()
        else:
            self.debug_text.grid()



    # ── Logika pomocnicza widoczności interfejsu ──────────────────────────────
    def _load_el_key(self):
        """Key from the system wallet; a legacy el-key.json is moved there."""
        legacy = ""
        try:
            if os.path.exists("el-key.json"):
                with open("el-key.json", "r", encoding="utf-8") as f:
                    import json
                    legacy = json.load(f).get("api_key", "") or ""
        except Exception:
            legacy = ""
        if not legacy:
            return credentials.read(credentials.ELEVENLABS_KEY)
        try:
            credentials.write(credentials.ELEVENLABS_KEY, legacy)
            os.remove("el-key.json")
        except (credentials.StoreError, OSError):
            pass  # no wallet: keep using the existing file, do not destroy it
        return legacy

    def _save_el_key_action(self):
        key = self.api_key_entry.get().strip()
        try:
            credentials.write(credentials.ELEVENLABS_KEY, key)
            if os.path.exists("el-key.json"):
                os.remove("el-key.json")
            self.status_lbl.configure(text="Klucz API zapisany w portfelu systemowym", text_color=ACCENT_GREEN)
        except credentials.StoreError as e:
            self.status_lbl.configure(text=f"Klucz nie został zapisany: {e} Wpisz go ponownie po uruchomieniu.", text_color=ACCENT_RED)
        except Exception as e:
            self.status_lbl.configure(text=f"Błąd zapisu klucza: {e}", text_color=ACCENT_RED)

    def _delete_el_key_action(self):
        try:
            if os.path.exists("el-key.json"):
                os.remove("el-key.json")
            self.api_key_entry.delete(0, 'end')
            if credentials.available():
                credentials.write(credentials.ELEVENLABS_KEY, "")
            self.status_lbl.configure(text="Klucz API usunięty", text_color=ACCENT_GREEN)
        except Exception as e:
            self.status_lbl.configure(text=f"Błąd usuwania klucza: {e}", text_color=ACCENT_RED)

    def _toggle_api_key_visibility(self):
        if self.api_key_entry.cget("show") == "*":
            self.api_key_entry.configure(show="")
            self.btn_toggle_key.configure(text="🔒")
        else:
            self.api_key_entry.configure(show="*")
            self.btn_toggle_key.configure(text="👁")

    def _on_voice_changed(self, choice):
        if choice == "Własny ID...":
            self.custom_voice_lbl.grid(row=3, column=0, sticky="w", padx=14, pady=6)
            self.custom_voice_entry.grid(row=3, column=1, columnspan=2, sticky="ew", padx=(0, 14), pady=6)
        else:
            self.custom_voice_lbl.grid_forget()
            self.custom_voice_entry.grid_forget()

    def get_voice_id(self):
        choice = self.voice_combo.get()
        if choice == "Własny ID...":
            return self.custom_voice_entry.get().strip()
        else:
            return next((v[1] for v in POPULAR_VOICES if v[0] == choice), "JBFqnCBsd6RMkjVDRZzb")

    def get_model_id(self):
        choice = self.model_combo.get()
        return next((m[1] for m in AVAILABLE_MODELS if m[0] == choice), "eleven_turbo_v2_5")

    def _log_debug(self, title, content):
        self.debug_text.delete("1.0", "end")
        self.debug_text.insert("1.0", f"=== {title} ===\n\n{content}")

    # ── Metoda Generowania TTS ──────────────────────────────────────────────
    def generate_tts(self):
        if self.engine_var.get() == ENGINE_WILGA:
            return self._generate_wilga()
        api_key = self.api_key_entry.get().strip()
        voice_id = self.get_voice_id()
        model_id = self.get_model_id()
        text = self.text_prompt.get("1.0", "end").strip()

        if not api_key:
            self.status_lbl.configure(text="Błąd: Podaj klucz API ElevenLabs!", text_color=ACCENT_RED)
            return
        if not voice_id:
            self.status_lbl.configure(text="Błąd: Podaj prawidłowy Voice ID!", text_color=ACCENT_RED)
            return
        if not text:
            self.status_lbl.configure(text="Błąd: Wpisz tekst do syntezy!", text_color=ACCENT_RED)
            return

        self.status_lbl.configure(text="Generowanie dźwięku w ElevenLabs...", text_color=ACCENT_ORANGE)
        self.btn_generate.configure(state="disabled")
        
        # Zapisanie ustawień
        settings.save(
            self.app.global_user_entry.get(),
            self.app.global_pass_entry.get(),
            self.app.global_target_entry.get(),
            elevenlabs_voice_id=voice_id
        )

        WorkerThread(
            target=self._generate_thread,
            args=(api_key, text, voice_id, model_id),
            daemon=True
        ).start()

    def _generate_wilga(self):
        text = self.text_prompt.get("1.0", "end").strip()
        if not text:
            self.status_lbl.configure(text="Błąd: Wpisz tekst do syntezy!", text_color=ACCENT_RED)
            return
        if not wilga_tts.model_installed():
            self._refresh_wilga_model_row()
            self.status_lbl.configure(
                text="Najpierw pobierz model: kliknij „Pobierz model Wilga”.", text_color=ACCENT_ORANGE)
            return
        label = self.voice_combo.get()
        voice = next((k for k, v in wilga_tts.VOICES_PL.items() if v == label), "dorota")
        self.status_lbl.configure(text="Generowanie dźwięku (Wilga)…", text_color=ACCENT_ORANGE)
        self.btn_generate.configure(state="disabled")
        speed = round(self.speed_slider.get(), 2)
        WorkerThread(target=self._wilga_thread, args=(text, voice, speed), daemon=True).start()

    def _wilga_thread(self, text, voice, speed):
        try:
            audio = wilga_tts.generate_mp3_bytes(text, voice=voice, speed=speed)
            self._post(self._on_wilga_generated, audio, voice, speed)
        except Exception as e:
            self._post(self._on_generate_error, str(e))

    def _on_wilga_generated(self, audio_bytes, voice, speed):
        self._on_generate_success(audio_bytes, voice)
        self._log_debug(
            "WILGA TTS SUCCESS",
            f"Głos: {voice}\nTempo: {speed}×\nRozmiar MP3: {len(audio_bytes)} bajtów\n"
            f"Format: MP3 64 kbps / 24000 Hz mono (lokalnie, offline)")

    def _generate_thread(self, api_key, text, voice_id, model_id):
        try:
            audio_bytes = self.api_client.generate_tts(api_key, text, voice_id, model_id=model_id)
            self.app.after(0, self._on_generate_success, audio_bytes, voice_id)
        except Exception as e:
            self.app.after(0, self._on_generate_error, str(e))

    def _on_generate_success(self, audio_bytes, voice_id):
        self.btn_generate.configure(state="normal")
        self.generated_audio = audio_bytes
        size_kb = len(audio_bytes) / 1024.0
        self.audio_status_lbl.configure(
            text=f"✅ Pobrano MP3: {size_kb:.1f} KB",
            text_color=ACCENT_GREEN
        )
        self.status_lbl.configure(text="Dźwięk wygenerowany pomyślnie.", text_color=ACCENT_GREEN)
        self.btn_play_audio.configure(state="normal", text_color=TEXT_PRIMARY)
        self.btn_save_audio.configure(state="normal", text_color=TEXT_PRIMARY)
        self._log_debug(
            "ELEVENLABS TTS SUCCESS",
            f"Voice ID: {voice_id}\n"
            f"Rozmiar MP3: {len(audio_bytes)} bajtów\n"
            f"Format: MP3 128 kbps / 44100 Hz\n\n"
            f"Pierwsze 100 bajtów (Base64):\n"
            f"{base64.b64encode(audio_bytes[:100]).decode()}"
        )

    def _on_generate_error(self, error_msg):
        self.btn_generate.configure(state="normal")
        self.status_lbl.configure(text="Błąd generowania TTS", text_color=ACCENT_RED)
        self._log_debug(("WILGA" if self.engine_var.get() == ENGINE_WILGA else "ELEVENLABS") + " TTS ERROR", error_msg)

    # ── Odsłuchiwanie dźwięku lokalnie ────────────────────────────────────────
    def play_audio(self):
        if not self.generated_audio or self._play_proc is not None:
            return
        self.btn_play_audio.configure(state="disabled", text="⏳")
        self.btn_stop_audio.configure(state="normal", text_color="#FFFFFF")
        WorkerThread(target=self._play_thread, daemon=True).start()

    def _play_thread(self):
        tmp_path = None
        try:
            with tempfile.NamedTemporaryFile(suffix=".mp3", delete=False) as tmp:
                tmp.write(self.generated_audio)
                tmp_path = tmp.name
            players = [
                ["ffplay", "-nodisp", "-autoexit", "-loglevel", "quiet", tmp_path],
                ["mpg123", "-q", tmp_path],
                ["cvlc", "--play-and-exit", "--quiet", tmp_path],
                ["mplayer", "-really-quiet", tmp_path],
            ]
            played = False
            if win_audio.available():
                # Windows: wbudowane MCI, bez ffmpeg.
                proc = win_audio.WinMp3Player(tmp_path)
                self._play_proc = proc
                proc.wait()
                played = True
                players = []
            for cmd in players:
                try:
                    proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    self._play_proc = proc
                    proc.wait()
                    played = True
                    break
                except FileNotFoundError:
                    continue
            if not played:
                self.app.after(0, lambda: self.status_lbl.configure(
                    text="Brak odtwarzacza MP3 (sudo apt install ffmpeg)",
                    text_color=ACCENT_ORANGE
                ))
        except Exception as e:
            err = str(e)
            self.app.after(0, lambda: self.status_lbl.configure(
                text=f"Błąd odtwarzania: {err[:60]}", text_color=ACCENT_RED
            ))
        finally:
            self._play_proc = None
            if tmp_path and os.path.exists(tmp_path):
                try:
                    os.remove(tmp_path)
                except Exception:
                    pass
            self.app.after(0, self._on_play_ended)

    def stop_audio(self):
        if self._play_proc and self._play_proc.poll() is None:
            self._play_proc.terminate()
            self._play_proc = None
        self._on_play_ended()

    def _on_play_ended(self):
        self.btn_play_audio.configure(state="normal", text="▶️")
        self.btn_stop_audio.configure(state="disabled", text_color=TEXT_MUTED)

    # ── Zapisywanie MP3 na dysk ───────────────────────────────────────────────
    def save_audio_file(self):
        if not self.generated_audio:
            return
        path = ctk.filedialog.asksaveasfilename(
            defaultextension=".mp3",
            filetypes=[("MP3 Audio files", "*.mp3"), ("All files", "*.*")],
            title="Zapisz zapowiedź jako MP3"
        )
        if path:
            try:
                with open(path, "wb") as f:
                    f.write(self.generated_audio)
                self.status_lbl.configure(text=f"Zapisano: {os.path.basename(path)}", text_color=ACCENT_GREEN)
            except Exception as e:
                self.status_lbl.configure(text=f"Błąd zapisu: {e}", text_color=ACCENT_RED)
