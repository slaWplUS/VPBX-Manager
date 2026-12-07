"""
Moduł: Import Harmonogramu z CSV
Odczytuje plik CSV z datami/godzinami, tworzy zdarzenia w wybranym harmonogramie
i ustawia kryterium selektywnego przekierowania.

Format CSV:
  numer selektywnego przekierownia;500600700;
  numer docelowy;500600701;
  data;godziny początek;godziny koniec
  11/05/2026;08:00;15:00
  12/05/2026;22:00;23:00
  ...
"""
import csv
from datetime import datetime
from core.validation import validate_event
from core.tasks import WorkerThread
import io
import os
import base64

import customtkinter as ctk
from tkinter import filedialog, messagebox

from core.theme import (
    BG_APP, BG_FRAME, BG_INPUT, SEP_COLOR,
    TEXT_PRIMARY, TEXT_SECONDARY, TEXT_MUTED,
    BTN_PRIMARY, BTN_PRIMARY_H, BTN_NEUTRAL, BTN_NEUTRAL_H,
    ACCENT_GREEN, ACCENT_RED, ACCENT_ORANGE,
)


def _make_auth_headers(username, password, content_type="application/json"):
    credentials = f"{username}:{password}"
    encoded = base64.b64encode(credentials.encode("utf-8")).decode("utf-8")
    return {
        "Content-Type": content_type,
        "Accept": "application/json",
        "Authorization": f"Basic {encoded}",
        "User-Agent": "PostmanRuntime/7.32.3",
    }


def _ensure_domain(value):
    if "@" not in value:
        return f"{value}@vpbx.plus.pl"
    return value


def parse_csv(filepath):
    """
    Parsuje plik CSV i zwraca słownik:
      {
        'src_number':  '500600700',
        'dst_number':  '500600701',
        'events': [
            {'date': '11/05/2026', 'start': '08:00', 'end': '15:00'},
            ...
        ]
      }
    Wiersze bez godzin (puste start/end) są pomijane.
    """
    src_numbers = []
    dst_number = ""
    events = []
    errors = []
    skipped = 0

    # Spróbuj różnych kodowań (Windows może generować cp1250)
    for enc in ("utf-8-sig", "cp1250", "latin-1"):
        try:
            with open(filepath, newline="", encoding=enc) as f:
                raw = f.read()
            break
        except UnicodeDecodeError:
            continue

    reader = csv.reader(io.StringIO(raw), delimiter=";")
    rows = list(reader)

    for line_number, row in enumerate(rows, 1):
        # Usuń puste komórki na końcu
        row = [c.strip() for c in row]
        while row and row[-1] == "":
            row.pop()

        if not row:
            continue

        first = row[0].lower()

        if "selektywn" in first and len(row) >= 2:
            for num in row[1:]:
                if num.strip():
                    src_numbers.append(num.strip())
            continue

        if "docelow" in first and len(row) >= 2:
            dst_number = row[1].strip()
            continue

        # Nagłówek kolumn – pomiń
        if first == "data":
            continue

        if len(row) < 3 or not row[1] or not row[2]:
            skipped += 1
            errors.append(f"Wiersz {line_number}: brakuje daty lub godzin.")
            continue
        try:
            converted = date_to_yyyymmdd(row[0])
            validate_event({"start_date": converted, "end_date": converted,
                            "start_time": row[1], "end_time": row[2]})
        except ValueError as exc:
            errors.append(f"Wiersz {line_number}: {exc}")
            continue
        events.append({"date": row[0], "start": row[1], "end": row[2]})

    return {"src_numbers": src_numbers, "dst_number": dst_number, "events": events,
            "errors": errors, "skipped": skipped}


def date_to_yyyymmdd(date_str):
    """Konwertuje DD/MM/YYYY → YYYY-MM-DD (format XSI API)."""
    try:
        return datetime.strptime(date_str.strip(), "%d/%m/%Y").date().isoformat()
    except ValueError:
        raise ValueError("Niepoprawna data; użyj formatu DD/MM/RRRR.") from None



class CsvImportView(ctk.CTkFrame):
    def __init__(self, parent, app, api_client):
        super().__init__(parent, fg_color=BG_APP, corner_radius=0)
        self.app        = app
        self.api_client = api_client
        self._csv_data  = None  # wynik parse_csv
        self.schedule_map = {}
        self.loaded_numbers = []

        self.grid_rowconfigure(0, weight=1)
        self.grid_columnconfigure(0, weight=1)
        self._build_ui()



    # ── Layout ────────────────────────────────────────────────────────────
    def _build_ui(self):
        scroll = ctk.CTkFrame(self, fg_color=BG_APP, corner_radius=0)
        scroll.grid(row=0, column=0, sticky="nsew")
        scroll.grid_columnconfigure(0, weight=1)

        lbl_kw = dict(text_color=TEXT_SECONDARY, font=ctk.CTkFont(size=12))
        ent_kw = dict(fg_color=BG_INPUT, border_color=SEP_COLOR,
                      text_color=TEXT_PRIMARY, font=ctk.CTkFont(size=12))

        # ── Tytuł ──────────────────────────────────────────────────────────
        ctk.CTkLabel(
            scroll, text="Import wydarzeń z CSV",
            font=ctk.CTkFont(size=20, weight="bold"),
            text_color=TEXT_PRIMARY
        ).grid(row=0, column=0, sticky="w", padx=24, pady=(24, 6))

        ctk.CTkLabel(
            scroll,
            text="Wczytaj plik CSV ze zdarzeniami, dodaj je do istniejącego harmonogramu i utwórz regułę.",
            text_color=TEXT_MUTED, font=ctk.CTkFont(size=11),
            justify="left", wraplength=650
        ).grid(row=1, column=0, sticky="w", padx=24, pady=(0, 16))

        # ==========================================
        # SEKCJA 1: WYBÓR HARMONOGRAMU
        # ==========================================
        sec1_card = ctk.CTkFrame(scroll, fg_color=BG_FRAME, corner_radius=8)
        sec1_card.grid(row=2, column=0, sticky="ew", padx=24, pady=8)
        sec1_card.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(
            sec1_card, text="1. Wybór harmonogramu",
            font=ctk.CTkFont(size=13, weight="bold"),
            text_color=TEXT_SECONDARY
        ).grid(row=0, column=0, columnspan=2, sticky="w", padx=14, pady=(12, 6))

        self._row_label(sec1_card, 1, "* Harmonogram docelowy:")
        
        sched_frame = ctk.CTkFrame(sec1_card, fg_color="transparent")
        sched_frame.grid(row=1, column=1, sticky="w", padx=8, pady=6)
        
        self.schedule_combo = ctk.CTkComboBox(
            sched_frame, values=["Brak danych"], width=200, **ent_kw
        )
        self.schedule_combo.grid(row=0, column=0, padx=(0, 8))
        
        self.btn_fetch_scheds = ctk.CTkButton(
            sched_frame, text="Pobierz", width=80,
            fg_color=BTN_NEUTRAL, hover_color=BTN_NEUTRAL_H,
            text_color=TEXT_PRIMARY, font=ctk.CTkFont(size=12),
            command=self._fetch_schedules
        )
        self.btn_fetch_scheds.grid(row=0, column=1)

        # ==========================================
        # SEKCJA 2: Wczytanie pliku CSV
        # ==========================================
        sec2_card = ctk.CTkFrame(scroll, fg_color=BG_FRAME, corner_radius=8)
        sec2_card.grid(row=3, column=0, sticky="ew", padx=24, pady=8)
        sec2_card.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(
            sec2_card, text="2. Wczytanie pliku CSV",
            font=ctk.CTkFont(size=13, weight="bold"),
            text_color=TEXT_SECONDARY
        ).grid(row=0, column=0, columnspan=2, sticky="w", padx=14, pady=(12, 6))

        self._row_label(sec2_card, 1, "Plik CSV:")
        file_frame = ctk.CTkFrame(sec2_card, fg_color="transparent")
        file_frame.grid(row=1, column=1, sticky="ew", padx=10, pady=6)
        file_frame.grid_columnconfigure(0, weight=1)

        self.lbl_file = ctk.CTkLabel(
            file_frame, text="Nie wybrano pliku",
            text_color=TEXT_MUTED, font=ctk.CTkFont(size=11), anchor="w"
        )
        self.lbl_file.grid(row=0, column=0, sticky="ew", padx=(0, 8))

        ctk.CTkButton(
            file_frame, text="Wybierz plik", width=150,
            fg_color=BTN_NEUTRAL, hover_color=BTN_NEUTRAL_H,
            text_color=TEXT_PRIMARY, font=ctk.CTkFont(size=12),
            command=self._pick_file
        ).grid(row=0, column=1)

        ctk.CTkLabel(sec2_card, text="Liczba zdarzeń:", **lbl_kw).grid(
            row=2, column=0, sticky="e", padx=(14, 8), pady=4)
        self.lbl_count = ctk.CTkLabel(sec2_card, text="—", text_color=TEXT_PRIMARY)
        self.lbl_count.grid(row=2, column=1, sticky="w", padx=8, pady=4)

        self.events_frame = ctk.CTkFrame(sec2_card, fg_color="transparent")
        self.events_frame.grid(row=3, column=0, columnspan=2, sticky="ew", padx=14, pady=(4, 12))

        # ==========================================
        # SEKCJA 3: Opcje przekierowania selektywnego
        # ==========================================
        sec3_card = ctk.CTkFrame(scroll, fg_color=BG_FRAME, corner_radius=8)
        sec3_card.grid(row=4, column=0, sticky="ew", padx=24, pady=8)
        sec3_card.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(
            sec3_card, text="3. Opcje przekierowania selektywnego",
            font=ctk.CTkFont(size=13, weight="bold"),
            text_color=TEXT_SECONDARY
        ).grid(row=0, column=0, columnspan=2, sticky="w", padx=14, pady=(12, 6))

        # Nazwa kryterium
        ctk.CTkLabel(sec3_card, text="* Nazwa kryterium:", **lbl_kw).grid(
            row=1, column=0, sticky="e", padx=(14, 8), pady=6)
        self.entry_criteria_name = ctk.CTkEntry(
            sec3_card, placeholder_text="np. Kryterium_Import",
            width=280, **ent_kw)
        self.entry_criteria_name.grid(row=1, column=1, sticky="w", padx=8, pady=6)

        # Przekieruj do
        ctk.CTkLabel(sec3_card, text="Przekieruj do:", **lbl_kw).grid(
            row=2, column=0, sticky="ne", padx=(14, 8), pady=12)
        
        fwd_frame = ctk.CTkFrame(sec3_card, fg_color="transparent")
        fwd_frame.grid(row=2, column=1, sticky="we", padx=8, pady=6)
        
        self.var_fwd = ctk.StringVar(value="Forward To Specified Number")
        ctk.CTkRadioButton(
            fwd_frame, text="Użyj domyślnego numeru", variable=self.var_fwd, 
            value="Forward To Default Number", text_color=TEXT_SECONDARY
        ).grid(row=0, column=0, columnspan=2, sticky="w", pady=4)
        
        ctk.CTkRadioButton(
            fwd_frame, text="Przekieruj na numer:", variable=self.var_fwd, 
            value="Forward To Specified Number", text_color=TEXT_SECONDARY
        ).grid(row=1, column=0, sticky="w", pady=4)
        
        self.entry_fwd_num = ctk.CTkEntry(
            fwd_frame, placeholder_text="Automatycznie z CSV lub wpisz", width=220, **ent_kw)
        self.entry_fwd_num.grid(row=1, column=1, sticky="w", padx=8, pady=4)
        
        ctk.CTkRadioButton(
            fwd_frame, text="Nie przekierowuj", variable=self.var_fwd, 
            value="Do Not Forward", text_color=TEXT_SECONDARY
        ).grid(row=2, column=0, columnspan=2, sticky="w", pady=4)

        # Połączenia z
        ctk.CTkLabel(sec3_card, text="Połączenia z:", **lbl_kw).grid(
            row=3, column=0, sticky="ne", padx=(14, 8), pady=12)
            
        from_frame = ctk.CTkFrame(sec3_card, fg_color="transparent")
        from_frame.grid(row=3, column=1, sticky="we", padx=8, pady=6)
        
        self.var_from = ctk.StringVar(value="Any")
        ctk.CTkRadioButton(
            from_frame, text="Dowolnego numeru telefonu", variable=self.var_from, 
            value="Any", text_color=TEXT_SECONDARY
        ).grid(row=0, column=0, sticky="w", pady=4)
        
        ctk.CTkRadioButton(
            from_frame, text="Następujących numerów (Z pliku CSV)", variable=self.var_from, 
            value="Specified Only", text_color=TEXT_SECONDARY
        ).grid(row=1, column=0, sticky="w", pady=4)

        self.btn_import_csv = ctk.CTkButton(
            from_frame, text="Wczytaj numery",
            command=self.import_numbers_csv, width=120,
            fg_color=BTN_NEUTRAL, hover_color=BTN_NEUTRAL_H, text_color=TEXT_PRIMARY
        )
        self.btn_import_csv.grid(row=1, column=1, padx=12, pady=4, sticky="w")
        
        self.lbl_import_status = ctk.CTkLabel(from_frame, text="", text_color=ACCENT_GREEN, font=ctk.CTkFont(size=11))
        self.lbl_import_status.grid(row=1, column=2, padx=(0, 12), pady=4, sticky="w")
        
        self.chk_anon = ctk.CTkCheckBox(from_frame, text="Dowolnego numeru zastrzeżonego", text_color=TEXT_SECONDARY)
        self.chk_anon.grid(row=2, column=0, sticky="w", padx=24, pady=4)
        self.chk_unavail = ctk.CTkCheckBox(from_frame, text="Dowolnego numeru niedostępnego", text_color=TEXT_SECONDARY)
        self.chk_unavail.grid(row=3, column=0, sticky="w", padx=24, pady=4)

        # ── Pasek postępu + log ───────────────────────────────────────────
        self.lbl_status = ctk.CTkLabel(
            scroll, text="", text_color=TEXT_SECONDARY,
            font=ctk.CTkFont(size=11), wraplength=700, justify="left"
        )
        self.lbl_status.grid(row=5, column=0, padx=24, pady=(8, 0), sticky="w")

        self.progressbar = ctk.CTkProgressBar(scroll, width=500)
        self.progressbar.grid(row=6, column=0, padx=24, pady=6, sticky="ew")
        self.progressbar.set(0)

        self.log_box = ctk.CTkTextbox(
            scroll, height=180,
            fg_color=BG_FRAME, text_color=TEXT_MUTED,
            font=ctk.CTkFont(family="Courier", size=11),
            state="disabled"
        )
        self.log_box.grid(row=7, column=0, sticky="ew", padx=24, pady=6)

        # ── Przycisk importu ──────────────────────────────────────────────
        self.btn_import = ctk.CTkButton(
            scroll, text="🚀  Importuj zdarzenia i kryterium",
            height=46, font=ctk.CTkFont(size=14, weight="bold"),
            fg_color=BTN_PRIMARY, hover_color=BTN_PRIMARY_H,
            text_color="#FFFFFF",
            command=self._start_import
        )
        self.btn_import.grid(row=8, column=0, pady=(14, 30))

    # ── Helpers ───────────────────────────────────────────────────────────
    def _row_label(self, parent, row, text):
        ctk.CTkLabel(
            parent, text=text,
            text_color=TEXT_SECONDARY, anchor="e"
        ).grid(row=row, column=0, sticky="e", padx=(24, 8), pady=6)

    def _status(self, text, color=TEXT_SECONDARY):
        self.lbl_status.configure(text=text, text_color=color)

    def _log(self, line):
        self.log_box.configure(state="normal")
        self.log_box.insert("end", line + "\n")
        self.log_box.see("end")
        self.log_box.configure(state="disabled")

    def _clear_log(self):
        self.log_box.configure(state="normal")
        self.log_box.delete("1.0", "end")
        self.log_box.configure(state="disabled")

    def import_numbers_csv(self):
        path = filedialog.askopenfilename(
            title="Wybierz plik z numerami",
            filetypes=[("Pliki CSV/TXT", "*.csv *.txt"), ("Wszystkie pliki", "*.*")]
        )
        if not path:
            return
            
        try:
            nums = []
            with open(path, 'r', encoding='utf-8') as f:
                for line in f:
                    cleaned = line.replace(',', '').replace(';', '').strip()
                    if cleaned.isdigit() or (cleaned.startswith('+') and cleaned[1:].isdigit()):
                        nums.append(cleaned)
            
            # Unikalne
            nums = list(dict.fromkeys(nums))
            self.loaded_numbers = nums
            self.lbl_import_status.configure(text=f"Pobrano {len(self.loaded_numbers)} numerów", text_color=ACCENT_GREEN)
            self.var_from.set("Specified Only")
        except Exception as e:
            messagebox.showerror("Błąd", f"Nie udało się zaimportować pliku z numerami:\n{e}")

    # ── Wybór pliku ze zdarzeniami ──────────────────────────────────────────
    def _pick_file(self):
        path = filedialog.askopenfilename(
            title="Wybierz plik CSV",
            filetypes=[("Pliki CSV", "*.csv"), ("Wszystkie pliki", "*.*")]
        )
        if not path:
            return

        try:
            data = parse_csv(path)
        except Exception as e:
            messagebox.showerror("Błąd odczytu CSV", str(e))
            return

        if data["errors"]:
            self._csv_data = None
            self.lbl_file.configure(text="Plik wymaga poprawienia", text_color=ACCENT_RED)
            messagebox.showerror("Błędy w CSV — import zablokowany", "\n".join(data["errors"][:20]))
            return
        self._csv_data = data
        filename = os.path.basename(path)
        self.lbl_file.configure(text=filename, text_color=ACCENT_GREEN)
        self.lbl_count.configure(text=str(len(data["events"])))

        # Wypełnij numer docelowy z CSV (jeśli pusty)
        if data.get("dst_number") and not self.entry_fwd_num.get().strip():
            self.entry_fwd_num.delete(0, "end")
            self.entry_fwd_num.insert(0, data["dst_number"])

        # Odśwież mini-tabelę
        for w in self.events_frame.winfo_children():
            w.destroy()

        headers = ["Data", "Od", "Do"]
        for col, h in enumerate(headers):
            ctk.CTkLabel(
                self.events_frame, text=h,
                font=ctk.CTkFont(size=11, weight="bold"),
                text_color=TEXT_SECONDARY, width=110, anchor="w"
            ).grid(row=0, column=col, padx=4, pady=2)

        for r, ev in enumerate(data["events"][:20], start=1):  # max 20 w podglądzie
            ctk.CTkLabel(self.events_frame, text=ev["date"],
                         text_color=TEXT_PRIMARY, font=ctk.CTkFont(size=11),
                         width=110, anchor="w"
                         ).grid(row=r, column=0, padx=4, pady=1)
            ctk.CTkLabel(self.events_frame, text=ev["start"],
                         text_color=TEXT_PRIMARY, font=ctk.CTkFont(size=11),
                         width=110, anchor="w"
                         ).grid(row=r, column=1, padx=4, pady=1)
            ctk.CTkLabel(self.events_frame, text=ev["end"],
                         text_color=TEXT_PRIMARY, font=ctk.CTkFont(size=11),
                         width=110, anchor="w"
                         ).grid(row=r, column=2, padx=4, pady=1)

        if len(data["events"]) > 20:
            ctk.CTkLabel(
                self.events_frame,
                text=f"... i {len(data['events']) - 20} więcej",
                text_color=TEXT_MUTED, font=ctk.CTkFont(size=10)
            ).grid(row=21, column=0, columnspan=3, sticky="w", padx=4)

    def _fetch_schedules(self):
        username, password = self.app.get_auth_data()
        target_user = self.app.get_target_user()

        if not username or not password or not target_user:
            self._status("Podaj najpierw dane logowania i numer w Ustawieniach konta!", ACCENT_RED)
            return

        self.btn_fetch_scheds.configure(state="disabled", text="Pobieranie...")
        self.schedule_combo.set("Pobieranie...")
        self._status("Pobieranie listy harmonogramów...", ACCENT_ORANGE)

        def fetch():
            try:
                raw_data = self.api_client.get_schedules(username, password, target_user)
                self.app.after(0, self._on_fetch_success, raw_data)
            except Exception as e:
                self.app.after(0, self._on_fetch_error, str(e))

        from core.tasks import WorkerThread
        WorkerThread(target=fetch, daemon=True).start()

    def _on_fetch_success(self, raw_data):
        self.btn_fetch_scheds.configure(state="normal", text="Pobierz")
        import json
        try:
            data = json.loads(raw_data)
            self.schedule_map.clear()
            schedules = []
            
            def get_val(item, key, default=""):
                val = item.get(key, {})
                return val.get("$", default) if isinstance(val, dict) else (val if val else default)
                
            def extract(obj):
                if isinstance(obj, dict):
                    for key in ["timeSchedule", "holidaySchedule"]:
                        if key in obj:
                            sched = obj[key]
                            if isinstance(sched, list):
                                for s in sched:
                                    if get_val(s, "level") == "User":
                                        name = get_val(s, "name")
                                        self.schedule_map[name] = "Time" if key == "timeSchedule" else "Holiday"
                                        schedules.append(name)
                            elif isinstance(sched, dict):
                                if get_val(sched, "level") == "User":
                                    name = get_val(sched, "name")
                                    self.schedule_map[name] = "Time" if key == "timeSchedule" else "Holiday"
                                    schedules.append(name)
                    for k, v in obj.items():
                        if isinstance(v, (dict, list)):
                            extract(v)
                elif isinstance(obj, list):
                    for item in obj:
                        extract(item)
                        
            extract(data)
            schedules = sorted(list(set(schedules)))

            if not schedules:
                self.schedule_combo.configure(values=["Brak harmonogramów User"])
                self.schedule_combo.set("Brak harmonogramów User")
                self._status("Pobrano, ale brak harmonogramów na poziomie User.", ACCENT_ORANGE)
            else:
                self.schedule_combo.configure(values=schedules)
                self.schedule_combo.set(schedules[0])
                self._status(f"Pobrano {len(schedules)} harmonogramów.", ACCENT_GREEN)

        except Exception as e:
            self._on_fetch_error(f"Błąd parsowania: {e}")

    def _on_fetch_error(self, err_msg):
        self.btn_fetch_scheds.configure(state="normal", text="Pobierz")
        self.schedule_combo.set("Brak danych")
        self._status(f"Błąd pobierania harmonogramów: {err_msg}", ACCENT_RED)

    # ── Import ────────────────────────────────────────────────────────────
    def _start_import(self):
        if not self._csv_data or not self._csv_data["events"]:
            self._status("Najpierw wczytaj plik CSV!", ACCENT_RED)
            return

        sched_name    = self.schedule_combo.get()
        criteria_name = self.entry_criteria_name.get().strip()
        
        # Opcje przekierowania
        fwd_sel = self.var_fwd.get()
        fwd_num = self.entry_fwd_num.get().strip()
        from_sel = self.var_from.get()
        anon = bool(self.chk_anon.get())
        unavail = bool(self.chk_unavail.get())

        if fwd_sel == "Forward To Specified Number" and not fwd_num:
            # Fallback do wartości z CSV jeśli puste
            if self._csv_data.get("dst_number"):
                fwd_num = self._csv_data.get("dst_number")
            else:
                self._status("Podaj docelowy numer przekierowania!", ACCENT_RED)
                return

        sched_type    = self.schedule_map.get(sched_name, "Holiday")

        if not sched_name or sched_name in ("Brak danych", "Brak harmonogramów User", "Pobieranie..."):
            self._status("Wybierz poprawny harmonogram z listy!", ACCENT_RED)
            return
        if not criteria_name:
            self._status("Podaj nazwę kryterium!", ACCENT_RED)
            return

        username, password = self.app.get_auth_data()
        target_user = self.app.get_target_user()
        if not username or not password or not target_user:
            self._status("Uzupełnij dane autoryzacji i numer w Ustawieniach konta!", ACCENT_RED)
            return

        if not messagebox.askyesno("Potwierdź import",
                f"Numer: {target_user}\nHarmonogram: {sched_name}\n"
                f"Zdarzenia: {len(self._csv_data['events'])}\nReguła: {criteria_name}\n"
                "Po dodaniu wszystkich zdarzeń zostaną utworzone reguły przekierowania. Kontynuować?"):
            return
        self._clear_log()
        self.progressbar.set(0)
        self.btn_import.configure(state="disabled", text="Importowanie…")
        self._status("Rozpoczynam import…", ACCENT_ORANGE)

        events = self._csv_data["events"]

        # Podział numerów z loaded_numbers na paczki po 12
        batches = []
        if from_sel == "Specified Only":
            if not self.loaded_numbers and not (anon or unavail):
                self._status("Brak numerów CSV (wgraj je w sekcji Opcje przekierowania)!", ACCENT_RED)
                self.btn_import.configure(state="normal", text="🚀  Importuj zdarzenia i kryterium")
                return

            nums = self.loaded_numbers.copy()
            while nums:
                batches.append(nums[:12])
                nums = nums[12:]
            if not batches:
                batches.append([])
        else:
            batches.append([])

        WorkerThread(
            target=self._import_thread,
            args=(username, password, target_user,
                  sched_name, sched_type, criteria_name,
                  fwd_sel, fwd_num, from_sel, anon, unavail, batches, events),
            daemon=True
        ).start()

    def _import_thread(self, username, password, target_user,
                       sched_name, sched_type, criteria_name,
                       fwd_sel, fwd_num, from_sel, anon, unavail, batches, events):
        total = len(events)
        errors = []
        import time

        self._ui(self._log, f"Harmonogram docelowy: '{sched_name}' ({sched_type})")
        self._ui(self._log, f"Liczba zdarzeń do dodania: {total}")

        # ── Krok 1: Dodawanie zdarzeń do harmonogramu ─────────
        added_count = 0
        for i, ev in enumerate(events, start=1):
            self._ui(self._log, f"[{i}/{total}] Dodawanie zdarzenia z datą {ev['date']}...")
            try:
                # przygotuj nazwe zdarzenia na podstawie daty i godziny
                ev_name = f"Zdarzenie_CSV_{i:02d}_{ev['date'].replace('/','-')}"
                ev_data = {
                    "name": ev_name,
                    "start_date": date_to_yyyymmdd(ev["date"]),
                    "end_date": date_to_yyyymmdd(ev["date"]),
                    "start_time": ev["start"],
                    "end_time": ev["end"],
                    "allday": False,
                    "recur_pattern": "Nigdy"
                }
                
                self.api_client.add_event_to_schedule(
                    username, password, target_user,
                    sched_name, sched_type, ev_data
                )
                added_count += 1
                self._ui(self._log, f"  ✅ Dodano pomyślnie")
            except Exception as e:
                err = str(e)
                errors.append(f"Zdarzenie {i}: {err}")
                self._ui(self._log, f"  ❌ Błąd dodawania: {err}")
            
            # Update progress
            self._ui(self.progressbar.set, 0.6 * (i / total))
            if i < total:
                time.sleep(0.5)

        if errors:
            self._ui(self._status,
                     f"Dodano {added_count}/{total} zdarzeń. Reguły nie zostały utworzone.", ACCENT_RED)
            self._ui(self._log, "Import zatrzymany. Przed ponowieniem sprawdź harmonogram w centrali: "
                     "błąd sieci nie przesądza, czy zapis został wykonany. Usuń z CSV już dodane zdarzenia.")
            self._ui(self._invalidate_import)
            return

        # ── Krok 2: Tworzenie kryterium sel. przekierowania ───────────────
        self._ui(self._log, f"---")
        self._ui(self._log, f"Tworzenie reguł selektywnego przekierowania ({len(batches)} sztuk)…")
        try:
            sched_level = "User"
            
            time_sched = sched_name if sched_type == "Time" else "Brak"
            hol_sched  = sched_name if sched_type == "Holiday" else "Brak"

            for idx, batch in enumerate(batches):
                crit_name = f"{criteria_name}_{idx+1:03d}" if len(batches) > 1 else criteria_name

                self._ui(self._log, f"Tworzenie reguły '{crit_name}' (numerów: {len(batch)})...")
                try:
                    self.api_client.add_selective_forward_criteria(
                        username=username,
                        password=password,
                        target_user=target_user,
                        criteria_name=crit_name,
                        time_schedule=time_sched,
                        holiday_schedule=hol_sched,
                        fwd_selection=fwd_sel,
                        fwd_number=fwd_num,
                        from_selection=from_sel,
                        anon_callers=anon,
                        unavail_callers=unavail,
                        phone_numbers=batch,
                        time_schedule_level=sched_level,
                        holiday_schedule_level=sched_level
                    )
                    self._ui(self._log, f"  ✅ Kryterium '{crit_name}' zapisane pomyślnie.")
                except Exception as e:
                    err = str(e)
                    errors.append(f"Kryterium {crit_name}: {err}")
                    self._ui(self._log, f"  ❌ Błąd kryterium '{crit_name}': {err}")

        except Exception as e:
            err = str(e)
            errors.append(f"Kryterium ogólny błąd: {err}")
            self._ui(self._log, f"  ❌ Błąd ogólny przy kryteriach: {err}")

        self._ui(self.progressbar.set, 1.0)

        if errors:
            self._ui(self._status, f"Import zakończony z błędami ({len(errors)})", ACCENT_RED)
        else:
            self._ui(self._status, f"✅ Import zakończony pomyślnie! Dodano {added_count} zdarzeń.", ACCENT_GREEN)

        # Require a fresh preview before another import to avoid accidental duplicate writes.
        self._ui(self._invalidate_import)

    def _invalidate_import(self):
        self._csv_data = None
        self.btn_import.configure(state="normal", text="Wczytaj CSV przed kolejnym importem")

    def _ui(self, fn, *args, **kwargs):
        """Wywołuje funkcję UI w głównym wątku."""
        self.app.after(0, lambda: fn(*args, **kwargs))
