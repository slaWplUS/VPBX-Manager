import customtkinter as ctk
from core.tasks import WorkerThread
import json
from core.api_client import VPBXClient
from core.theme import *

class SchedulesView(ctk.CTkFrame):
    def __init__(self, master, app, api_client: VPBXClient, **kwargs):
        super().__init__(master, fg_color=BG_APP, **kwargs)
        self.app = app
        self.api_client = api_client
        self.schedule_map = {}
        
        self.label = ctk.CTkLabel(
            self, text="Harmonogramy Lista",
            font=ctk.CTkFont(size=18, weight="bold"),
            text_color=TEXT_PRIMARY)
        self.label.pack(padx=20, pady=(16, 8))
        
        self.controls_frame = ctk.CTkFrame(
            self, fg_color=BG_FRAME, corner_radius=8)
        self.controls_frame.pack(pady=6, padx=12, fill="x")
        
        self.fetch_btn = ctk.CTkButton(
            self.controls_frame, text="Pobierz Listę",
            fg_color=BTN_NEUTRAL, hover_color=BTN_NEUTRAL_H,
            text_color=TEXT_PRIMARY, command=self.load_data)
        self.fetch_btn.pack(side="left", padx=12, pady=10)
        
        self.schedule_combo = ctk.CTkOptionMenu(
            self.controls_frame, values=["Brak danych"], width=300,
            fg_color=BG_INPUT, button_color=BTN_NEUTRAL,
            button_hover_color=BTN_NEUTRAL_H, text_color=TEXT_PRIMARY)
        self.schedule_combo.pack(side="left", padx=8, pady=10)
        
        self.details_btn = ctk.CTkButton(
            self.controls_frame, text="Pokaż Szczegóły",
            fg_color=BTN_PRIMARY, hover_color=BTN_PRIMARY_H,
            text_color="#FFFFFF", command=self.load_details)
        self.details_btn.pack(side="left", padx=8, pady=10)
        
        self.status_label = ctk.CTkLabel(
            self, text="", text_color=TEXT_SECONDARY,
            font=ctk.CTkFont(size=11))
        self.status_label.pack(pady=4)
        
        self.table_frame = ctk.CTkFrame(self, width=1, fg_color=BG_APP)
        self.table_frame.pack(padx=12, pady=8, fill="both", expand=True)
        
        # Konfiguracja kolumn
        self.table_frame.grid_columnconfigure(0, weight=3, uniform='schedule') # Nazwa
        self.table_frame.grid_columnconfigure(1, weight=7, uniform='schedule') # Pasek godzin
        self.table_frame.grid_columnconfigure(2, weight=3, uniform='schedule') # Powtarzanie
        
        self.table_frame.bind("<Configure>", self._wrap_columns)
        self._draw_table_headers()

    def _draw_table_headers(self):
        # Czyszczenie tabeli
        for widget in self.table_frame.winfo_children():
            widget.destroy()
            
        headers = ["Nazwa wydarzenia", "Oś Czasu (00:00 - 24:00)", "Powtarzanie"]
        for col, text in enumerate(headers):
            if col == 1:
                axis_frame = ctk.CTkFrame(self.table_frame, height=24, width=1, fg_color="transparent")
                axis_frame.grid(row=0, column=col, padx=10, pady=5, sticky="we")
                axis_frame.grid_propagate(False)
                self.axis_labels = []
                for h in range(25):
                    # Margines 4% z lewej i prawej, żeby napisy skrajne się nie ucinały
                    rel_x = 0.04 + (h / 24.0) * 0.92
                    lbl = ctk.CTkLabel(axis_frame, text=f"{h:02d}:00", font=ctk.CTkFont(size=10))
                    self.axis_labels.append(lbl)
                axis_frame.bind("<Configure>", self._resize_axis)
            else:
                lbl = ctk.CTkLabel(self.table_frame, text=text, width=1, font=ctk.CTkFont(size=12, weight="bold"))
                lbl.grid(row=0, column=col, padx=5, pady=5, sticky="ew")
            
        # Linia oddzielająca
        sep = ctk.CTkFrame(self.table_frame, height=2, fg_color="gray")
        sep.grid(row=1, column=0, columnspan=3, sticky="ew", pady=5)

    @staticmethod
    def _position_time(event, label, middle):
        margin = (label.winfo_reqwidth() / 2 + 6) / max(1, event.width)
        position = max(margin, min(1 - margin, middle)) if margin < .5 else .5
        label.place(relx=position, rely=.5, anchor='center')

    def _wrap_columns(self, event):
        width = max(60, int(self.table_frame.winfo_width() / self.table_frame._get_widget_scaling() * 3 / 13) - 18)
        for widget in self.table_frame.winfo_children():
            if isinstance(widget, ctk.CTkLabel) and int(widget.grid_info().get('column', -1)) in (0, 2):
                if widget.cget('wraplength') != width:
                    widget.configure(wraplength=width)

    def _resize_axis(self, event):
        # Reserve enough space for each HH:MM label, including the endpoints.
        step = next((step for step in (1, 2, 3, 4, 6, 12, 24)
                     if event.width * .92 / (24 / step) >= 48), 24)
        for hour, label in enumerate(self.axis_labels):
            if hour % step == 0:
                # Edge anchors keep 00:00 and 24:00 inside their own column.
                label.place(relx=.04 + hour / 24 * .92, rely=.5,
                            anchor='w' if hour == 0 else 'e' if hour == 24 else 'center')
            else:
                label.place_forget()

    def load_data(self):
        username, password = self.app.get_auth_data()
        target_user = self.app.get_target_user()
        
        if not username or not password or not target_user:
            self.status_label.configure(text="Podaj login, hasło i numer docelowy!", text_color=ACCENT_RED)
            return
            
        self.status_label.configure(text="Pobieranie listy... Proszę czekać", text_color=ACCENT_ORANGE)
        self.schedule_combo.configure(values=["Pobieranie..."])
        self.schedule_combo.set("Pobieranie...")
        self.fetch_btn.configure(state="disabled")
        self.details_btn.configure(state="disabled")
        
        def fetch():
            try:
                raw_data = self.api_client.get_schedules(username, password, target_user)
                self.app.after(0, self._on_success, raw_data)
            except Exception as e:
                self.app.after(0, self._on_error, str(e))
                
        WorkerThread(target=fetch, daemon=True).start()
        
    def _on_success(self, raw_data):
        self.fetch_btn.configure(state="normal")
        self.details_btn.configure(state="normal")
        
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
            
            if schedules:
                self.schedule_combo.configure(values=schedules)
                self.schedule_combo.set(schedules[0])
                self.status_label.configure(text=f"Pobrano listę. Znaleziono {len(schedules)} harmonogramów User.", text_color=ACCENT_GREEN)
            else:
                self.schedule_combo.configure(values=["Brak harmonogramów User"])
                self.schedule_combo.set("Brak harmonogramów User")
                self.status_label.configure(text="Pobrano, ale brak harmonogramów na poziomie User.", text_color=ACCENT_ORANGE)
                
        except Exception as e:
            self.status_label.configure(text=f"Błąd parsowania: {e}", text_color=ACCENT_RED)
        
    def load_details(self):
        sched_name = self.schedule_combo.get()
        if not sched_name or sched_name in ["Brak danych", "Brak harmonogramów User", "Pobieranie..."]:
            return
            
        username, password = self.app.get_auth_data()
        target_user = self.app.get_target_user()
        sched_type = self.schedule_map.get(sched_name, "Time")
        
        self.status_label.configure(text=f"Pobieranie szczegółów '{sched_name}'...", text_color=ACCENT_ORANGE)
        self.fetch_btn.configure(state="disabled")
        self.details_btn.configure(state="disabled")
        self._draw_table_headers() # Wyczyść tabelę
        
        def fetch_det():
            try:
                raw_det = self.api_client.get_schedule_details(username, password, target_user, sched_type, sched_name)
                self.app.after(0, self._on_details_success, raw_det)
            except Exception as e:
                self.app.after(0, self._on_error, str(e))
                
        WorkerThread(target=fetch_det, daemon=True).start()
        
    def _on_details_success(self, raw_data):
        self.fetch_btn.configure(state="normal")
        self.details_btn.configure(state="normal")
        self.status_label.configure(text="Pobrano szczegóły pomyślnie.", text_color=ACCENT_GREEN)
        
        try:
            data = json.loads(raw_data)
            events = []
            
            def get_val(item, key, default=""):
                val = item.get(key, {})
                return val.get("$", default) if isinstance(val, dict) else (val if val else default)
                
            def extract_events(obj):
                if isinstance(obj, dict):
                    if "eventDetail" in obj:
                        ev = obj["eventDetail"]
                        if isinstance(ev, list):
                            events.extend(ev)
                        else:
                            events.append(ev)
                    for k, v in obj.items():
                        if isinstance(v, (dict, list)):
                            extract_events(v)
                elif isinstance(obj, list):
                    for item in obj:
                        extract_events(item)
                        
            extract_events(data)
            
            row_idx = 2
            if not events:
                lbl = ctk.CTkLabel(self.table_frame, text="Brak wydarzeń w tym harmonogramie.", text_color=TEXT_MUTED)
                lbl.grid(row=row_idx, column=0, columnspan=3, pady=10)
                return
                
            for ev in events:
                name = get_val(ev, "eventName", "-")
                
                start_date_raw = get_val(ev, "startDate", "-")
                start_date = start_date_raw.split("+")[0].split("Z")[0] if start_date_raw != "-" else ""
                
                # Czas rozpoczęcia
                start_time = ev.get("startTime", {})
                sh = int(get_val(start_time, "hour", "0"))
                sm = int(get_val(start_time, "minute", "0"))
                
                # Czas zakończenia
                end_time = ev.get("endTime", {})
                eh = int(get_val(end_time, "hour", "0"))
                em = int(get_val(end_time, "minute", "0"))
                
                start_minutes = sh * 60 + sm
                end_minutes = eh * 60 + em
                
                if end_minutes <= start_minutes and end_minutes == 0:
                    end_minutes = 1440 # 24:00
                elif end_minutes < start_minutes:
                    end_minutes = 1440 # Jeśli mniejsze, rozciągnij do końca dnia
                    
                relx = start_minutes / 1440.0
                relwidth = (end_minutes - start_minutes) / 1440.0
                
                # Zbuduj informację o powtarzaniu (skrótowo)
                rec_str = "Brak"
                if "recurrence" in ev:
                    rec = ev["recurrence"]
                    if "recurWeekly" in rec:
                        days = []
                        wk = rec["recurWeekly"]
                        for d in ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]:
                            if str(get_val(wk, d, "false")).lower() == "true":
                                days.append(d[:3].capitalize())
                        rec_str = f"Co tydzień ({','.join(days)})"
                    elif "recurDaily" in rec:
                        rec_str = "Codziennie"
                    elif "recurMonthlyByDate" in rec:
                        rec_str = "Co miesiąc"
                    elif "recurMonthlyByDay" in rec:
                        rec_str = "Co miesiąc (dzień)"
                    elif "recurYearlyByDate" in rec:
                        rec_str = "Co rok"
                    elif "recurYearlyByDay" in rec:
                        rec_str = "Co rok (dzień)"
                    else:
                        rec_str = "Tak (Inne)"
                
                # 1. Nazwa i (opcjonalnie) data początkowa
                name_display = name
                if start_date and rec_str == "Brak":
                    name_display += f"\n({start_date})"
                
                lbl_name = ctk.CTkLabel(self.table_frame, text=name_display, justify="left", anchor="w", width=1)
                lbl_name.grid(row=row_idx, column=0, padx=5, pady=5, sticky="ew")
                
                # 2. Pasek godzin (Wykres)
                timeline_bg = ctk.CTkFrame(self.table_frame, height=36, width=1, fg_color=BTN_NEUTRAL, corner_radius=0)
                timeline_bg.grid(row=row_idx, column=1, padx=10, pady=5, sticky="we")
                timeline_bg.grid_propagate(False) # Zablokowanie zmiany rozmiaru przez dzieci
                
                # Pionowe linie siatki (co godzinę)
                for h in range(25):
                    rel_x = 0.04 + (h / 24.0) * 0.92
                    tick = ctk.CTkFrame(timeline_bg, width=2, fg_color=SEP_COLOR)
                    tick.place(relx=rel_x, rely=0.5, relheight=1.0, anchor="center")
                
                # Obliczenie relatywnej pozycji z uwzględnieniem marginesu 0.04 do 0.96
                bar_relx = 0.04 + (start_minutes / 1440.0) * 0.92
                bar_relwidth = ((end_minutes - start_minutes) / 1440.0) * 0.92
                
                # Kolorowy pasek wypełnienia
                bar = ctk.CTkFrame(timeline_bg, height=20, fg_color=BTN_PRIMARY, corner_radius=2)
                bar.place(relx=bar_relx, rely=0.5, relwidth=bar_relwidth, relheight=0.7, anchor="w")
                
                # Tekst z godzinami umieszczony na środku kolorowego paska
                time_text = f"{str(sh).zfill(2)}:{str(sm).zfill(2)} - {str(eh).zfill(2)}:{str(em).zfill(2)}"
                lbl_time = ctk.CTkLabel(timeline_bg, text=time_text, font=ctk.CTkFont(size=10, weight="bold"), text_color=TEXT_PRIMARY, fg_color=BG_FRAME)
                timeline_bg.bind('<Configure>', lambda event, label=lbl_time,
                    middle=bar_relx + bar_relwidth / 2: self._position_time(event, label, middle))
                
                # 3. Powtarzanie
                lbl_rec = ctk.CTkLabel(self.table_frame, text=rec_str, width=1, anchor="w", justify="left")
                lbl_rec.grid(row=row_idx, column=2, padx=5, pady=5, sticky="ew")
                
                row_idx += 1

            self.app.typography.schedule()
                
        except Exception as e:
            self.status_label.configure(text=f"Błąd parsowania szczegółów: {e}", text_color=ACCENT_RED)
            
    def _on_error(self, error_msg):
        self.fetch_btn.configure(state="normal")
        if hasattr(self, "details_btn"):
            self.details_btn.configure(state="normal")
        self.status_label.configure(text=f"Błąd: {error_msg}", text_color=ACCENT_RED)
