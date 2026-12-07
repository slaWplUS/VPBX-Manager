import customtkinter as ctk
from core.tasks import WorkerThread
from core.forwarding import parse_schedules
from tkinter import filedialog, messagebox
from core.theme import *

class SelectiveForwardingView(ctk.CTkFrame):
    def __init__(self, parent, app_instance, api_client):
        super().__init__(parent, fg_color=BG_APP)
        self.app = app_instance
        self.api_client = api_client
        self.schedules_time = ["Brak"]
        self.schedules_holiday = ["Brak"]
        self.loaded_numbers = []
        
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(0, weight=1)
        
        self.scroll_frame = ctk.CTkFrame(self, fg_color=BG_APP)
        self.scroll_frame.grid(row=0, column=0, padx=12, pady=12, sticky="nsew")
        self.scroll_frame.grid_columnconfigure(1, weight=1)
        
        lbl_title = ctk.CTkLabel(
            self.scroll_frame, text="Ustawienia reguły",
            font=ctk.CTkFont(size=24, weight="bold"), text_color=TEXT_PRIMARY)
        lbl_title.grid(row=0, column=0, columnspan=2, pady=(10, 16), sticky="w", padx=4)
        
        # Przycisk pobierania harmonogramów
        self.btn_fetch = ctk.CTkButton(
            self.scroll_frame, text="Odśwież harmonogramy",
            fg_color=BTN_NEUTRAL, hover_color=BTN_NEUTRAL_H,
            text_color=TEXT_PRIMARY, command=self.load_schedules)
        self.btn_fetch.grid(row=1, column=0, columnspan=2, pady=(0, 16))
        
        # Opis (Nazwa bazowa)
        ctk.CTkLabel(
            self.scroll_frame, text="* Opis (Nazwa reguły):",
            text_color=TEXT_SECONDARY
        ).grid(row=2, column=0, sticky="w", padx=10, pady=5)
        self.entry_name = ctk.CTkEntry(
            self.scroll_frame, placeholder_text="np. Po godzinach pracy",
            fg_color=BG_INPUT, border_color=SEP_COLOR, text_color=TEXT_PRIMARY)
        self.entry_name.grid(row=2, column=1, sticky="we", padx=10, pady=5)
        
        # Harmonogramy
        ctk.CTkLabel(
            self.scroll_frame, text="Harmonogram godzinowy:",
            text_color=TEXT_SECONDARY
        ).grid(row=3, column=0, sticky="w", padx=10, pady=5)
        self.combo_time = ctk.CTkOptionMenu(
            self.scroll_frame, values=self.schedules_time,
            fg_color=BG_INPUT, button_color=BTN_NEUTRAL,
            button_hover_color=BTN_NEUTRAL_H, text_color=TEXT_PRIMARY)
        self.combo_time.grid(row=3, column=1, sticky="we", padx=10, pady=5)
        
        ctk.CTkLabel(
            self.scroll_frame, text="Harmonogram dni wolnych:",
            text_color=TEXT_SECONDARY
        ).grid(row=4, column=0, sticky="w", padx=10, pady=5)
        self.combo_holiday = ctk.CTkOptionMenu(
            self.scroll_frame, values=self.schedules_holiday,
            fg_color=BG_INPUT, button_color=BTN_NEUTRAL,
            button_hover_color=BTN_NEUTRAL_H, text_color=TEXT_PRIMARY)
        self.combo_holiday.grid(row=4, column=1, sticky="we", padx=10, pady=5)
        
        # Przekieruj do
        ctk.CTkLabel(
            self.scroll_frame, text="Przekieruj do:",
            text_color=TEXT_SECONDARY
        ).grid(row=5, column=0, sticky="nw", padx=10, pady=20)
        
        fwd_frame = ctk.CTkFrame(
            self.scroll_frame, fg_color=BG_FRAME, corner_radius=8)
        fwd_frame.grid(row=5, column=1, sticky="we", padx=10, pady=10)
        fwd_frame.grid_columnconfigure(1, weight=1)
        
        self.var_fwd = ctk.StringVar(value="Forward To Specified Number")
        
        rad_fwd_default = ctk.CTkRadioButton(
            fwd_frame, text="Użyj domyślnego numeru",
            variable=self.var_fwd, value="Forward To Default Number",
            text_color=TEXT_SECONDARY)
        rad_fwd_default.grid(row=0, column=0, columnspan=2, sticky="w", padx=10, pady=6)
        
        rad_fwd_spec = ctk.CTkRadioButton(
            fwd_frame, text="Przekieruj na numer:",
            variable=self.var_fwd, value="Forward To Specified Number",
            text_color=TEXT_SECONDARY)
        rad_fwd_spec.grid(row=1, column=0, sticky="w", padx=10, pady=5)
        self.entry_fwd_num = ctk.CTkEntry(
            fwd_frame, placeholder_text="Numer docelowy",
            fg_color=BG_INPUT, border_color=SEP_COLOR, text_color=TEXT_PRIMARY)
        self.entry_fwd_num.grid(row=1, column=1, sticky="we", padx=10, pady=5)
        
        rad_fwd_none = ctk.CTkRadioButton(
            fwd_frame, text="Nie przekierowuj",
            variable=self.var_fwd, value="Do Not Forward",
            text_color=TEXT_SECONDARY)
        rad_fwd_none.grid(row=2, column=0, columnspan=2, sticky="w", padx=10, pady=6)
        
        # Połączenia z
        ctk.CTkLabel(
            self.scroll_frame, text="Połączenia z:",
            text_color=TEXT_SECONDARY
        ).grid(row=6, column=0, sticky="nw", padx=10, pady=20)
        
        from_frame = ctk.CTkFrame(
            self.scroll_frame, fg_color=BG_FRAME, corner_radius=8)
        from_frame.grid(row=6, column=1, sticky="we", padx=10, pady=10)
        
        self.var_from = ctk.StringVar(value="Any")
        
        rad_from_any = ctk.CTkRadioButton(
            from_frame, text="Dowolnego numeru telefonu",
            variable=self.var_from, value="Any", text_color=TEXT_SECONDARY)
        rad_from_any.grid(row=0, column=0, sticky="w", padx=10, pady=6)
        
        rad_from_spec = ctk.CTkRadioButton(
            from_frame, text="Następujących numerów (Z pliku CSV)",
            variable=self.var_from, value="Specified Only", text_color=TEXT_SECONDARY)
        rad_from_spec.grid(row=1, column=0, sticky="w", padx=10, pady=5)
        
        self.chk_anon = ctk.CTkCheckBox(
            from_frame, text="Dowolnego numeru zastrzeżonego",
            text_color=TEXT_SECONDARY)
        self.chk_anon.grid(row=2, column=0, sticky="w", padx=30, pady=2)
        
        self.chk_unavail = ctk.CTkCheckBox(
            from_frame, text="Dowolnego numeru niedostępnego",
            text_color=TEXT_SECONDARY)
        self.chk_unavail.grid(row=3, column=0, sticky="w", padx=30, pady=2)
        
        self.btn_import = ctk.CTkButton(
            from_frame, text="Importuj CSV",
            command=self.import_csv,
            fg_color=BTN_NEUTRAL, hover_color=BTN_NEUTRAL_H,
            text_color=TEXT_PRIMARY)
        self.btn_import.grid(row=4, column=0, sticky="w", padx=30, pady=(12, 5))
        
        self.lbl_import_status = ctk.CTkLabel(
            from_frame, text="Pobranych: 0 numerów",
            text_color=TEXT_MUTED, font=ctk.CTkFont(size=11))
        self.lbl_import_status.grid(row=5, column=0, sticky="w", padx=30, pady=2)
        
        # Dodaj
        self.btn_save = ctk.CTkButton(
            self.scroll_frame, text="Dodaj regułę",
            command=self.add_criteria, height=42,
            fg_color=BTN_PRIMARY, hover_color=BTN_PRIMARY_H,
            text_color="#FFFFFF")
        self.btn_save.grid(row=7, column=0, columnspan=2, pady=24)
        
        self.lbl_status = ctk.CTkLabel(
            self.scroll_frame, text="", text_color=TEXT_SECONDARY,
            font=ctk.CTkFont(size=11))
        self.lbl_status.grid(row=8, column=0, columnspan=2, pady=(0, 16))

    def import_csv(self):
        file_path = filedialog.askopenfilename(filetypes=[("CSV Files", "*.csv"), ("Text Files", "*.txt"), ("All Files", "*.*")])
        if not file_path:
            return
            
        try:
            nums = []
            with open(file_path, 'r', encoding='utf-8') as f:
                for line in f:
                    cleaned = line.replace(',', '').strip()
                    if cleaned.isdigit() or (cleaned.startswith('+') and cleaned[1:].isdigit()):
                        nums.append(cleaned)
            
            # Unikalne
            nums = list(dict.fromkeys(nums))
            self.loaded_numbers = nums
            self.lbl_import_status.configure(text=f"Pobranych: {len(self.loaded_numbers)} unikalnych numerów", text_color=TEXT_PRIMARY)
            self.var_from.set("Specified Only")
        except Exception as e:
            messagebox.showerror("Błąd", f"Nie udało się zaimportować pliku:\n{e}")

    def load_schedules(self):
        username, password = self.app.get_auth_data()
        target_user = self.app.get_target_user()
        
        if not username or not password or not target_user:
            self.lbl_status.configure(text="Uzupełnij dane autoryzacji i numer w Ustawieniach konta!", text_color="red")
            return
            
        self.btn_fetch.configure(state="disabled", text="Pobieranie...")
        self.lbl_status.configure(text="", text_color="green")
        
        WorkerThread(target=self._fetch_schedules_thread, args=(username, password, target_user), daemon=True).start()

    def _fetch_schedules_thread(self, username, password, target_user):
        """Pobiera harmonogramy jednym zapytaniem (bez scheduleLevel – API zwraca User+Group)."""
        try:
            raw = self.api_client.get_schedules(username, password, target_user)
            self.app.after(0, self._on_fetch_success, raw)
        except Exception as e:
            self.app.after(0, self._on_fetch_error, str(e))

    def _on_fetch_success(self, raw: str):
        self.btn_fetch.configure(state="normal", text="Odśwież harmonogramy")
        try:
            schedules_t, schedules_h = [], []
            for kind, level, name in parse_schedules(raw):
                prefix = "G" if level == "Group" else "U"
                entry = (f"[{prefix}] {name}", prefix, name)
                (schedules_t if kind == "Time" else schedules_h).append(entry)

            # Słowniki display → (prefix, name)
            self._sched_time_map    = {d: (p, n) for d, p, n in schedules_t}
            self._sched_holiday_map = {d: (p, n) for d, p, n in schedules_h}

            time_labels    = ["Brak"] + sorted(self._sched_time_map.keys())
            holiday_labels = ["Brak"] + sorted(self._sched_holiday_map.keys())

            self.combo_time.configure(values=time_labels)
            if self.combo_time.get() not in time_labels:
                self.combo_time.set(time_labels[0])
            self.combo_holiday.configure(values=holiday_labels)
            if self.combo_holiday.get() not in holiday_labels:
                self.combo_holiday.set(holiday_labels[0])

            u_t = sum(1 for _, p, _ in schedules_t if p == "U")
            g_t = sum(1 for _, p, _ in schedules_t if p == "G")
            u_h = sum(1 for _, p, _ in schedules_h if p == "U")
            g_h = sum(1 for _, p, _ in schedules_h if p == "G")
            self.lbl_status.configure(
                text=(f"Godzinowe: {len(schedules_t)} (U:{u_t} G:{g_t}),  "
                      f"Dni wolne: {len(schedules_h)} (U:{u_h} G:{g_h})"),
                text_color=ACCENT_GREEN)

        except Exception as e:
            self.lbl_status.configure(
                text=f"Błąd parsowania: {e}", text_color=ACCENT_RED)



    def _on_fetch_error(self, error_msg):
        self.btn_fetch.configure(state="normal", text="Odśwież harmonogramy")
        self.lbl_status.configure(
            text="Błąd pobierania harmonogramów.", text_color=ACCENT_RED)
        messagebox.showerror("Błąd pobierania harmonogramów", error_msg)

    def add_criteria(self):
        base_name = self.entry_name.get().strip()
        fwd_sel   = self.var_fwd.get()
        fwd_num   = self.entry_fwd_num.get().strip()
        from_sel  = self.var_from.get()

        time_sched_display = self.combo_time.get()
        hol_sched_display  = self.combo_holiday.get()

        # Wyciągamy prawdziwą nazwę i poziom harmonogramu (bez prefiksu [U]/[G])
        time_sched_name  = ""
        time_sched_level = "User"
        hol_sched_name   = ""
        hol_sched_level  = "User"
        if time_sched_display != "Brak" and hasattr(self, '_sched_time_map'):
            prefix, name = self._sched_time_map.get(time_sched_display, ("U", time_sched_display))
            time_sched_name  = name
            time_sched_level = "Group" if prefix == "G" else "User"
        if hol_sched_display != "Brak" and hasattr(self, '_sched_holiday_map'):
            prefix, name = self._sched_holiday_map.get(hol_sched_display, ("U", hol_sched_display))
            hol_sched_name  = name
            hol_sched_level = "Group" if prefix == "G" else "User"

        anon    = bool(self.chk_anon.get())
        unavail = bool(self.chk_unavail.get())

        if not base_name:
            self.lbl_status.configure(text="Podaj Opis (Nazwę reguły)!", text_color=ACCENT_RED)
            return
        if fwd_sel == "Forward To Specified Number" and not fwd_num:
            self.lbl_status.configure(text="Podaj docelowy numer telefonu!", text_color=ACCENT_RED)
            return

        username, password = self.app.get_auth_data()
        target_user = self.app.get_target_user()
        if not username or not password or not target_user:
            self.lbl_status.configure(
                text="Uzupełnij dane autoryzacji i numer w Ustawieniach konta!",
                text_color=ACCENT_RED)
            return

        batches = []
        if from_sel == "Specified Only":
            if not self.loaded_numbers and not (anon or unavail):
                self.lbl_status.configure(
                    text="Brak numerów CSV i nie wybrano zastrzeżonych/niedostępnych!",
                    text_color=ACCENT_RED)
                return
            nums = self.loaded_numbers.copy()
            while nums:
                batches.append(nums[:12])
                nums = nums[12:]
            if not batches:
                batches.append([])
        else:
            batches.append([])

        destination = {"Forward To Default Number": "numer domyślny",
                       "Forward To Specified Number": fwd_num,
                       "Do not forward": "brak przekierowania"}.get(fwd_sel, fwd_sel)
        if not messagebox.askyesno("Zapisz reguły przekierowania",
                f"Zarządzany numer: {target_user}\nCel: {destination}\n"
                f"Godziny pracy: {time_sched_display}\nDni wolne: {hol_sched_display}\n"
                f"Liczba reguł: {len(batches)}\nZapisać?"):
            return
        self.btn_save.configure(state="disabled", text="Wysyłanie...")
        self.lbl_status.configure(
            text=f"Tworzenie {len(batches)} reguł. Proszę czekać...",
            text_color=ACCENT_ORANGE)

        WorkerThread(
            target=self._add_criteria_thread,
            args=(username, password, target_user, base_name,
                  time_sched_name, time_sched_level,
                  hol_sched_name,  hol_sched_level,
                  fwd_sel, fwd_num, from_sel, anon, unavail, batches),
            daemon=True
        ).start()

    def _add_criteria_thread(self, username, password, target_user, base_name,
                              time_sched, time_sched_level,
                              hol_sched,  hol_sched_level,
                              fwd_sel, fwd_num, from_sel, anon, unavail, batches):
        errors = []
        try:
            for i, batch in enumerate(batches):
                crit_name = f"{base_name}_{i+1:03d}"
                try:
                    self.api_client.add_selective_forward_criteria(
                        username, password, target_user,
                        crit_name, time_sched, hol_sched,
                        fwd_sel, fwd_num, from_sel, anon, unavail, batch,
                        time_schedule_level=time_sched_level,
                        holiday_schedule_level=hol_sched_level
                    )
                except Exception as ex:
                    errors.append(f"{crit_name}: {ex}")

            if not errors:
                self.app.after(0, self._on_add_success, len(batches))
            else:
                self.app.after(0, self._on_add_error, "\n".join(errors))
        except Exception as e:
            self.app.after(0, self._on_add_error, str(e))

    def _on_add_success(self, count):
        self.btn_save.configure(state="normal", text="Dodaj Kryterium Przekierowania")
        self.lbl_status.configure(text=f"Sukces! Dodano {count} kryteriów (podzielono z powodu limitu 12 numerów).", text_color="green")
        self.entry_name.delete(0, 'end')

    def _on_add_error(self, err_text):
        self.btn_save.configure(state="normal", text="Dodaj Kryterium Przekierowania")
        self.lbl_status.configure(text=f"Błąd podczas tworzenia kryteriów.", text_color="red")
        messagebox.showerror("Błąd API", f"Szczegóły błędu:\n{err_text}")
        print(err_text)
