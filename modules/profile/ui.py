import customtkinter as ctk
import json
from core.tasks import WorkerThread
from core.api_client import VPBXClient
from core.theme import *


# Mapowanie kluczy JSON → czytelne etykiety i sekcje
PROFILE_SECTIONS = [
    ("Dane podstawowe", [
        ("details.userId",        "ID użytkownika"),
        ("details.firstName",     "Imię"),
        ("details.lastName",      "Nazwisko"),
        ("details.number",        "Numer"),
        ("details.extension",     "Wewnętrzny"),
        ("details.groupId",       "Grupa"),
        ("details.serviceProvider","Service Provider"),
    ]),
    ("Kontakt", [
        ("additionalDetails.emailAddress", "E-mail"),
        ("additionalDetails.title",        "Stanowisko"),
        ("additionalDetails.location",     "Lokalizacja"),
        ("additionalDetails.impId",        "IMP ID"),
    ]),
    ("Strefa czasowa", [
        ("timeZone",            "Strefa czasowa"),
        ("timeZoneDisplayName", "Strefa (opis)"),
        ("countryCode",         "Kod kraju"),
    ]),
    ("Bezpieczeństwo", [
        ("passwordExpiresDays", "Ważność hasła (dni)"),
    ]),
]


def _extract_flat(data: dict) -> dict:
    """Spłaszcza zagnieżdżony JSON Broadsoft do płaskiego słownika ścieżka→wartość."""
    result = {}

    def _walk(obj, prefix=""):
        if isinstance(obj, dict):
            if "$" in obj and len(obj) <= 2:  # liść {$: wartość, @attr: ...}
                result[prefix.rstrip(".")] = obj["$"]
                return
            for k, v in obj.items():
                if k.startswith("@"):
                    continue
                _walk(v, f"{prefix}{k}.")
        elif isinstance(obj, list):
            result[prefix.rstrip(".")] = ", ".join(
                (i.get("$", str(i)) if isinstance(i, dict) else str(i)) for i in obj
            )
        else:
            result[prefix.rstrip(".")] = str(obj) if obj is not None else ""

    # Główny klucz to np. "Profile" – pomijamy go
    for top_key, top_val in data.items():
        if top_key.startswith("@"):
            continue
        _walk(top_val)
    return result


class ProfileView(ctk.CTkFrame):
    def __init__(self, master, app, api_client: VPBXClient, **kwargs):
        super().__init__(master, fg_color=BG_APP, **kwargs)
        self.app = app
        self.api_client = api_client
        self.last_data = None

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        # ── Górna belka ───────────────────────────────────────────────────
        top = ctk.CTkFrame(self, fg_color=BG_FRAME, corner_radius=8)
        top.grid(row=0, column=0, sticky="ew", padx=12, pady=(12, 6))
        top.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            top, text="Profil użytkownika",
            font=ctk.CTkFont(size=20, weight="bold"),
            text_color=TEXT_PRIMARY
        ).grid(row=0, column=0, sticky="w", padx=14, pady=(14, 4))

        btn_row = ctk.CTkFrame(top, fg_color="transparent")
        btn_row.grid(row=0, column=1, padx=10)

        self.fetch_btn = ctk.CTkButton(
            btn_row, text="Pobierz Profil", width=160,
            fg_color=BTN_NEUTRAL, hover_color=BTN_NEUTRAL_H,
            text_color=TEXT_PRIMARY, command=self.load_profile
        )
        self.fetch_btn.grid(row=0, column=0, padx=6)

        self.btn_export_json = ctk.CTkButton(
            btn_row, text="JSON", width=90, state="disabled",
            fg_color=BTN_NEUTRAL, hover_color=BTN_NEUTRAL_H,
            text_color=TEXT_MUTED, command=self.save_json
        )
        self.btn_export_json.grid(row=0, column=1, padx=6)

        self.btn_export_csv = ctk.CTkButton(
            btn_row, text="CSV", width=90, state="disabled",
            fg_color=BTN_NEUTRAL, hover_color=BTN_NEUTRAL_H,
            text_color=TEXT_MUTED, command=self.save_csv
        )
        self.btn_export_csv.grid(row=0, column=2, padx=6)

        self.status_label = ctk.CTkLabel(
            top, text="", text_color=TEXT_SECONDARY,
            font=ctk.CTkFont(size=11)
        )
        self.status_label.grid(row=1, column=0, columnspan=2, sticky="w",
                               padx=14, pady=(0, 10))

        # ── Główna zawartość (tabela + JSON) ─────────────────────────────
        content = ctk.CTkFrame(self, fg_color="transparent")
        content.grid(row=1, column=0, sticky="nsew", padx=12, pady=(0, 12))
        content.grid_columnconfigure(0, weight=1)
        content.grid_columnconfigure(1, weight=0)
        content.grid_rowconfigure(0, weight=1)

        # Lewa strona – tabela sekcji
        self.table_scroll = ctk.CTkScrollableFrame(
            content, label_text="", fg_color=BG_APP,
            scrollbar_button_color=SEP_COLOR
        )
        self.table_scroll.grid(row=0, column=0, sticky="nsew", padx=(0, 6))
        self.table_scroll.grid_columnconfigure(0, weight=1)

        self._placeholder = ctk.CTkLabel(
            self.table_scroll,
            text="Kliknij 'Pobierz Profil' aby załadować dane.",
            text_color=TEXT_MUTED
        )
        self._placeholder.grid(row=0, column=0, pady=40)

        # Prawa strona – surowy JSON
        json_frame = ctk.CTkFrame(content, fg_color=BG_FRAME, corner_radius=8)
        json_frame.grid(row=1, column=0, sticky="ew", pady=(12, 0))
        json_frame.grid_columnconfigure(0, weight=1)
        json_frame.grid_rowconfigure(1, weight=1)

        ctk.CTkLabel(
            json_frame, text="Raw JSON",
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color=TEXT_SECONDARY
        ).grid(row=0, column=0, sticky="w", padx=10, pady=(8, 2))

        self.result_text = ctk.CTkTextbox(
            json_frame, fg_color=BG_APP, text_color=TEXT_SECONDARY,
            font=ctk.CTkFont(family="Courier New", size=11),
            border_color=SEP_COLOR, border_width=1
        )
        self.result_text.grid(row=1, column=0, sticky="nsew", padx=8, pady=(0, 8))

        self.json_frame = json_frame
        json_frame.grid_remove()
        ctk.CTkButton(self, text="Pokaż / ukryj dane techniczne", command=self._toggle_raw).grid(
            row=2, column=0, sticky="e", padx=12, pady=8)

    def _toggle_raw(self):
        visible = bool(self.json_frame.winfo_manager())
        self.json_frame.master.grid_columnconfigure(1, weight=0)
        if visible:
            self.json_frame.grid_remove()
        else:
            self.json_frame.grid()

    # ── Pobieranie ────────────────────────────────────────────────────────
    def load_profile(self):
        username, password = self.app.get_auth_data()
        target_user = self.app.get_target_user()

        if not username or not password:
            self.status_label.configure(
                text="Błąd: Podaj login i hasło!", text_color=ACCENT_RED)
            return
        if not target_user:
            self.status_label.configure(
                text="Błąd: Podaj numer użytkownika!", text_color=ACCENT_RED)
            return

        self.status_label.configure(
            text="Pobieranie...", text_color=ACCENT_ORANGE)
        self.result_text.delete("1.0", "end")
        self.fetch_btn.configure(state="disabled")
        self._clear_table()

        WorkerThread(
            target=self._fetch_thread,
            args=(username, password, target_user), daemon=True
        ).start()

    def _fetch_thread(self, username, password, target_user):
        try:
            raw = self.api_client.get_user_profile(username, password, target_user)
            self.app.after(0, self._on_success, raw)
        except Exception as e:
            self.app.after(0, self._on_error, str(e))

    def _on_success(self, raw_output):
        self.fetch_btn.configure(state="normal")
        self.status_label.configure(
            text="Pobrano pomyślnie.", text_color=ACCENT_GREEN)

        # Raw JSON po prawej
        self.result_text.delete("1.0", "end")
        self.result_text.insert("1.0", raw_output)

        try:
            self.last_data = json.loads(raw_output)
            self._render_table(self.last_data)
            self.btn_export_json.configure(
                state="normal", fg_color=BTN_NEUTRAL, text_color=TEXT_PRIMARY)
            self.btn_export_csv.configure(
                state="normal", fg_color=BTN_NEUTRAL, text_color=TEXT_PRIMARY)
        except json.JSONDecodeError:
            self.status_label.configure(
                text="Pobrano, ale odpowiedź nie jest prawidłowym JSON.",
                text_color=ACCENT_ORANGE)

    def _on_error(self, error_msg):
        self.fetch_btn.configure(state="normal")
        self.status_label.configure(
            text=f"Błąd: {error_msg[:120]}", text_color=ACCENT_RED)

    # ── Renderowanie tabeli ───────────────────────────────────────────────
    def _clear_table(self):
        for w in self.table_scroll.winfo_children():
            w.destroy()

    def _render_table(self, data: dict):
        self._clear_table()
        flat = _extract_flat(data)
        row_idx = 0

        for section_title, fields in PROFILE_SECTIONS:
            # Nagłówek sekcji
            sec_lbl = ctk.CTkLabel(
                self.table_scroll,
                text=section_title,
                font=ctk.CTkFont(size=13, weight="bold"),
                text_color=TEXT_PRIMARY,
                fg_color=BG_FRAME, corner_radius=6, anchor="w"
            )
            sec_lbl.grid(
                row=row_idx, column=0, sticky="ew",
                padx=4, pady=(12 if row_idx > 0 else 4, 2)
            )
            row_idx += 1

            has_any = False
            for path, label in fields:
                # Próbuj dokładnej ścieżki lub z prefiksem Profile.
                value = flat.get(path) or flat.get(f"Profile.{path}")
                if not value:
                    continue

                has_any = True
                bg = ROW_A if row_idx % 2 == 0 else ROW_B
                row_frame = ctk.CTkFrame(
                    self.table_scroll, fg_color=bg, corner_radius=4)
                row_frame.grid(
                    row=row_idx, column=0, sticky="ew", padx=4, pady=1)
                row_frame.grid_columnconfigure(1, weight=1)

                ctk.CTkLabel(
                    row_frame, text=label,
                    font=ctk.CTkFont(size=12),
                    text_color=TEXT_SECONDARY,
                    anchor="w", width=180
                ).grid(row=0, column=0, sticky="w", padx=(10, 4), pady=6)

                ctk.CTkLabel(
                    row_frame, text=str(value), width=1, wraplength=350, justify="left",
                    font=ctk.CTkFont(size=12),
                    text_color=TEXT_PRIMARY,
                    anchor="w"
                ).grid(row=0, column=1, sticky="ew", padx=(4, 10), pady=6)

                row_idx += 1

            if not has_any:
                ctk.CTkLabel(
                    self.table_scroll,
                    text="  (brak danych)",
                    text_color=TEXT_MUTED,
                    font=ctk.CTkFont(size=11)
                ).grid(row=row_idx, column=0, sticky="w", padx=10, pady=2)
                row_idx += 1

        # Sekcja „Pozostałe" – wszystko czego nie było w mapowaniu
        mapped_paths = {p for _, fields in PROFILE_SECTIONS for p, _ in fields}
        mapped_full = mapped_paths | {f"Profile.{p}" for p in mapped_paths}
        extras = {k: v for k, v in flat.items() if k not in mapped_full and v}

        if extras:
            sec_lbl = ctk.CTkLabel(
                self.table_scroll, text="Pozostałe",
                font=ctk.CTkFont(size=13, weight="bold"),
                text_color=TEXT_PRIMARY,
                fg_color=BG_FRAME, corner_radius=6, anchor="w"
            )
            sec_lbl.grid(
                row=row_idx, column=0, sticky="ew", padx=4, pady=(12, 2))
            row_idx += 1

            for k, v in extras.items():
                bg = ROW_A if row_idx % 2 == 0 else ROW_B
                row_frame = ctk.CTkFrame(
                    self.table_scroll, fg_color=bg, corner_radius=4)
                row_frame.grid(
                    row=row_idx, column=0, sticky="ew", padx=4, pady=1)
                row_frame.grid_columnconfigure(1, weight=1)

                # Skróć klucz – usuń prefix "Profile."
                display_key = k.replace("Profile.", "")
                ctk.CTkLabel(
                    row_frame, text=display_key, wraplength=180, justify="left",
                    font=ctk.CTkFont(size=11),
                    text_color=TEXT_SECONDARY, anchor="w", width=180
                ).grid(row=0, column=0, sticky="w", padx=(10, 4), pady=4)
                ctk.CTkLabel(
                    row_frame, text=str(v), width=1, wraplength=350, justify="left",
                    font=ctk.CTkFont(size=11),
                    text_color=TEXT_MUTED, anchor="w"
                ).grid(row=0, column=1, sticky="ew", padx=(4, 10), pady=4)
                row_idx += 1

    # ── Eksport ───────────────────────────────────────────────────────────
    def save_json(self):
        if not self.last_data:
            return
        path = ctk.filedialog.asksaveasfilename(
            defaultextension=".json",
            filetypes=[("JSON files", "*.json"), ("All files", "*.*")],
            title="Zapisz profil jako JSON"
        )
        if path:
            try:
                with open(path, "w", encoding="utf-8") as f:
                    json.dump(self.last_data, f, indent=4, ensure_ascii=False)
                self.status_label.configure(
                    text=f"Zapisano: {path}", text_color=ACCENT_GREEN)
            except Exception as e:
                self.status_label.configure(
                    text=f"Błąd zapisu JSON: {e}", text_color=ACCENT_RED)

    def save_csv(self):
        import csv
        if not self.last_data:
            return
        path = ctk.filedialog.asksaveasfilename(
            defaultextension=".csv",
            filetypes=[("CSV files", "*.csv"), ("All files", "*.*")],
            title="Zapisz profil jako CSV"
        )
        if path:
            try:
                flat = _extract_flat(self.last_data)
                with open(path, "w", newline="", encoding="utf-8-sig") as f:
                    writer = csv.writer(f, delimiter=";")
                    writer.writerow(["Atrybut", "Wartość"])
                    for k, v in flat.items():
                        writer.writerow([k.replace("Profile.", ""), v])
                self.status_label.configure(
                    text=f"Zapisano: {path}", text_color=ACCENT_GREEN)
            except Exception as e:
                self.status_label.configure(
                    text=f"Błąd zapisu CSV: {e}", text_color=ACCENT_RED)
