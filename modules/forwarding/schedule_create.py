"""Moduł: Tworzenie Harmonogramu (dwuetapowy) + Dodawanie Wydarzeń z wzorami powtarzania."""
from datetime import date
from core.tasks import WorkerThread
from core.validation import validate_event
import customtkinter as ctk
from tkinter import messagebox
from core.theme import *

DAYS_EN = ["Monday","Tuesday","Wednesday","Thursday","Friday","Saturday","Sunday"]
DAYS_PL = ["Poniedziałek","Wtorek","Środa","Czwartek","Piątek","Sobota","Niedziela"]
MONTHS_EN = ["January","February","March","April","May","June","July","August","September","October","November","December"]
MONTHS_PL = ["Styczeń","Luty","Marzec","Kwiecień","Maj","Czerwiec","Lipiec","Sierpień","Wrzesień","Październik","Listopad","Grudzień"]
WEEKS_EN = ["First","Second","Third","Fourth","Last"]
WEEKS_PL = ["Pierwsza","Druga","Trzecia","Czwarta","Ostatnia"]

def _lbl(parent, text, **kw): return ctk.CTkLabel(parent, text=text, text_color=TEXT_SECONDARY, **kw)
def _ent(parent, **kw): return ctk.CTkEntry(parent, fg_color=BG_INPUT, border_color=SEP_COLOR, text_color=TEXT_PRIMARY, **kw)

class ScheduleCreateView(ctk.CTkFrame):
    def __init__(self, parent, app, api_client):
        super().__init__(parent, fg_color=BG_APP, corner_radius=0)
        self.app = app; self.api_client = api_client
        self.schedule_map = {}  # nazwa -> typ (Time/Holiday)
        self.grid_rowconfigure(0, weight=1); self.grid_columnconfigure(0, weight=1)
        self._build()

    def _build(self):
        sc = ctk.CTkFrame(self, fg_color=BG_APP)
        sc.grid(row=0, column=0, sticky="nsew")
        sc.grid_columnconfigure(1, weight=1)
        self._sc = sc; self._r = 0
        ctk.CTkLabel(sc, text="Harmonogram i wydarzenia", font=ctk.CTkFont(size=20, weight="bold"),
                     text_color=TEXT_PRIMARY).grid(row=self._nr(), column=0, columnspan=2, sticky="w", padx=24, pady=(20,8))
        self._step1(); self._step2()

    def _nr(self): r=self._r; self._r+=1; return r
    def _sep(self, text):
        ctk.CTkFrame(self._sc, height=1, fg_color=SEP_COLOR).grid(row=self._nr(), column=0, columnspan=2, sticky="ew", padx=24, pady=(12,0))
        ctk.CTkLabel(self._sc, text=text, font=ctk.CTkFont(size=13, weight="bold"),
                     text_color=ACCENT_BLUE).grid(row=self._nr(), column=0, columnspan=2, sticky="w", padx=24, pady=(6,4))
    def _card(self):
        f=ctk.CTkFrame(self._sc, fg_color=BG_FRAME, corner_radius=8)
        f.grid(row=self._nr(), column=0, columnspan=2, sticky="ew", padx=24, pady=6)
        f.grid_columnconfigure(1, weight=1); return f

    def _step1(self):
        self._sep("Etap 1 — Utwórz harmonogram")
        c = self._card()
        _lbl(c,"Typ:").grid(row=0,column=0,sticky="w",padx=14,pady=10)
        tf=ctk.CTkFrame(c,fg_color="transparent"); tf.grid(row=0,column=1,sticky="w",padx=8,pady=10)
        self.var_type=ctk.StringVar(value="Time")
        ctk.CTkRadioButton(tf,text="Godziny pracy",variable=self.var_type,value="Time",text_color=TEXT_SECONDARY).pack(side="left",padx=8)
        ctk.CTkRadioButton(tf,text="Dni wolne",variable=self.var_type,value="Holiday",text_color=TEXT_SECONDARY).pack(side="left",padx=8)
        _lbl(c,"* Nazwa:").grid(row=1,column=0,sticky="w",padx=14,pady=10)
        self.e_sname=_ent(c,placeholder_text="np. Godziny_pracy",width=300); self.e_sname.grid(row=1,column=1,sticky="w",padx=8,pady=10)
        self.btn1=ctk.CTkButton(c,text="✚  Utwórz harmonogram",height=38,fg_color=BTN_PRIMARY,hover_color=BTN_PRIMARY_H,text_color="#FFFFFF",command=self._create_sched)
        self.btn1.grid(row=2,column=0,columnspan=2,pady=(6,6))
        self.lbl1=ctk.CTkLabel(c,text="",text_color=TEXT_MUTED,font=ctk.CTkFont(size=11)); self.lbl1.grid(row=3,column=0,columnspan=2,pady=(0,8))

    def _step2(self):
        self._sep("Etap 2 — Dodaj wydarzenie")
        c=self._card()
        # ── Wybór harmonogramu ───────────────────────────────────────────────
        _lbl(c,"Harmonogram:").grid(row=0,column=0,sticky="w",padx=14,pady=10)
        sched_row = ctk.CTkFrame(c, fg_color="transparent")
        sched_row.grid(row=0, column=1, sticky="w", padx=8, pady=10)
        self.combo_esched = ctk.CTkComboBox(
            sched_row, values=["— brak danych (kliknij Pobierz) —"],
            width=260, fg_color=BG_INPUT, border_color=SEP_COLOR,
            text_color=TEXT_PRIMARY, button_color=BTN_NEUTRAL,
            button_hover_color=BTN_NEUTRAL_H,
            command=self._on_sched_selected
        )
        self.combo_esched.grid(row=0, column=0, padx=(0,6))
        self.btn_fetch = ctk.CTkButton(
            sched_row, text="Pobierz", width=90, height=30,
            fg_color=BTN_NEUTRAL, hover_color=BTN_NEUTRAL_H,
            text_color=TEXT_PRIMARY, font=ctk.CTkFont(size=12),
            command=self._fetch_schedules_for_event
        )
        self.btn_fetch.grid(row=0, column=1)
        self.lbl_fetch = ctk.CTkLabel(sched_row, text="", text_color=TEXT_MUTED, font=ctk.CTkFont(size=10))
        self.lbl_fetch.grid(row=1, column=0, columnspan=2, sticky="w", padx=2)
        # ─────────────────────────────────────────────────────────────────
        _lbl(c,"* Nazwa wydarzenia:").grid(row=1,column=0,sticky="w",padx=14,pady=10)
        self.e_ename=_ent(c,placeholder_text="np. Praca 08-16",width=300); self.e_ename.grid(row=1,column=1,sticky="w",padx=8,pady=10)
        # Całodniowe
        _lbl(c,"").grid(row=2,column=0); 
        self.var_allday=ctk.BooleanVar(value=False)
        ctk.CTkSwitch(c,text="Wydarzenie całodniowe",variable=self.var_allday,text_color=TEXT_SECONDARY,command=self._tog_allday).grid(row=2,column=1,sticky="w",padx=8,pady=6)
        # Daty
        _lbl(c,"* Data początku:").grid(row=3,column=0,sticky="w",padx=14,pady=8)
        from modules.date_picker import DatePicker
        self.e_sd = DatePicker(c, value=date.today())
        self.e_ed = DatePicker(c, value=date.today())
        self.e_sd.grid(row=3,column=1,sticky="w",padx=8,pady=8)
        _lbl(c,"* Data końca:").grid(row=4,column=0,sticky="w",padx=14,pady=8)
        self.e_ed.grid(row=4,column=1,sticky="w",padx=8,pady=8)
        # Godziny
        self.lbl_sh=_lbl(c,"* Od (GG:MM):"); self.lbl_sh.grid(row=5,column=0,sticky="w",padx=14,pady=8)
        self.e_sh=_ent(c,placeholder_text="08:00",width=100); self.e_sh.grid(row=5,column=1,sticky="w",padx=8,pady=8)
        self.lbl_eh=_lbl(c,"* Do (GG:MM):"); self.lbl_eh.grid(row=6,column=0,sticky="w",padx=14,pady=8)
        self.e_eh=_ent(c,placeholder_text="17:00",width=100); self.e_eh.grid(row=6,column=1,sticky="w",padx=8,pady=8)
        # Wzór
        _lbl(c,"Wzór powtarzania:").grid(row=7,column=0,sticky="w",padx=14,pady=10)
        self.var_recur=ctk.StringVar(value="Nigdy")
        ctk.CTkOptionMenu(c,values=["Nigdy","Dziennie","Tygodniowo","Miesięcznie","Rocznie"],variable=self.var_recur,
            fg_color=BG_INPUT,button_color=BTN_NEUTRAL,button_hover_color=BTN_NEUTRAL_H,text_color=TEXT_PRIMARY,width=200,
            command=self._recur_changed).grid(row=7,column=1,sticky="w",padx=8,pady=10)
        # Stały kontener na panele powtarzania (nie przesuwa btn2)
        self._rpanel=None; self._rangepanel=None
        self._rcontainer=ctk.CTkFrame(self._sc,fg_color="transparent")
        self._rcontainer.grid(row=self._nr(),column=0,columnspan=2,sticky="ew",padx=0,pady=0)
        self._rcontainer.grid_columnconfigure(0,weight=1)
        # Przycisk i etykieta w stałych wierszach
        self.btn2=ctk.CTkButton(self._sc,text="Dodaj wydarzenie",height=42,fg_color=BTN_SUCCESS,hover_color=BTN_SUCCESS_H,text_color="#FFFFFF",command=self._add_event)
        self.btn2.grid(row=self._nr(),column=0,columnspan=2,pady=16)
        self.lbl2=ctk.CTkLabel(self._sc,text="",text_color=TEXT_MUTED,font=ctk.CTkFont(size=11))
        self.lbl2.grid(row=self._nr(),column=0,columnspan=2,pady=(0,4))
        self._build_debug_section()

    def _tog_allday(self):
        if self.var_allday.get():
            self.lbl_sh.grid_remove()
            self.e_sh.grid_remove()
            self.lbl_eh.grid_remove()
            self.e_eh.grid_remove()
        else:
            self.lbl_sh.grid()
            self.e_sh.grid()
            self.lbl_eh.grid()
            self.e_eh.grid()

    def _recur_changed(self,val):
        if self._rpanel: self._rpanel.destroy(); self._rpanel=None
        if self._rangepanel: self._rangepanel.destroy(); self._rangepanel=None
        if val=="Nigdy": return
        # Buduj wewnątrz stałego kontenera — btn2 i lbl2 nie są przesuwane
        self._rpanel=ctk.CTkFrame(self._rcontainer,fg_color=BG_FRAME,corner_radius=8)
        self._rpanel.grid(row=0,column=0,sticky="ew",padx=0,pady=(0,4))
        p=self._rpanel; p.grid_columnconfigure(1,weight=1)
        ctk.CTkLabel(p,text=f"Wzór powtarzania — {val}",font=ctk.CTkFont(size=13,weight="bold"),text_color=TEXT_SECONDARY).grid(row=0,column=0,columnspan=2,sticky="w",padx=14,pady=(10,6))
        self._build_recur_panel(p, val)
        self._build_range_panel()

    def _build_recur_panel(self,p,val):
        _lbl(p,"Co:").grid(row=1,column=0,sticky="w",padx=14,pady=8)
        self.e_rint=_ent(p,width=60); self.e_rint.insert(0,"1"); self.e_rint.grid(row=1,column=1,sticky="w",padx=8,pady=8)
        if val=="Dziennie":
            ctk.CTkLabel(p,text="dzień/dni",text_color=TEXT_MUTED).grid(row=1,column=1,sticky="w",padx=76)
        elif val=="Tygodniowo":
            ctk.CTkLabel(p,text="tydzień/tygodni",text_color=TEXT_MUTED).grid(row=1,column=1,sticky="w",padx=76)
            df=ctk.CTkFrame(p,fg_color="transparent"); df.grid(row=2,column=0,columnspan=2,sticky="w",padx=14,pady=6)
            self.day_vars={}
            for i,(en,pl) in enumerate(zip(DAYS_EN,DAYS_PL)):
                v=ctk.BooleanVar(value=False); self.day_vars[en]=v
                ctk.CTkCheckBox(df,text=pl,variable=v,text_color=TEXT_SECONDARY,width=110).grid(row=i//4,column=i%4,padx=4,pady=2)
        elif val=="Miesięcznie":
            ctk.CTkLabel(p,text="miesiąc/miesięcy",text_color=TEXT_MUTED).grid(row=1,column=1,sticky="w",padx=76)
            self.var_mmode=ctk.StringVar(value="day")
            rf=ctk.CTkFrame(p,fg_color="transparent"); rf.grid(row=2,column=0,columnspan=2,sticky="w",padx=14,pady=6)
            ctk.CTkRadioButton(rf,text="Dzień",variable=self.var_mmode,value="day",text_color=TEXT_SECONDARY).grid(row=0,column=0,padx=6)
            self.e_mday=_ent(rf,width=50); self.e_mday.insert(0,"1"); self.e_mday.grid(row=0,column=1,padx=4)
            ctk.CTkLabel(rf,text="miesiąca",text_color=TEXT_MUTED).grid(row=0,column=2,padx=4)
            ctk.CTkRadioButton(rf,text="",variable=self.var_mmode,value="week",text_color=TEXT_SECONDARY).grid(row=1,column=0,padx=6,pady=4)
            self.combo_mweek=ctk.CTkOptionMenu(rf,values=WEEKS_PL,fg_color=BG_INPUT,button_color=BTN_NEUTRAL,button_hover_color=BTN_NEUTRAL_H,text_color=TEXT_PRIMARY,width=110)
            self.combo_mweek.grid(row=1,column=1,padx=4)
            self.combo_mwday=ctk.CTkOptionMenu(rf,values=DAYS_PL,fg_color=BG_INPUT,button_color=BTN_NEUTRAL,button_hover_color=BTN_NEUTRAL_H,text_color=TEXT_PRIMARY,width=130)
            self.combo_mwday.grid(row=1,column=2,padx=4)
            ctk.CTkLabel(rf,text="miesiąca",text_color=TEXT_MUTED).grid(row=1,column=3,padx=4)
        elif val=="Rocznie":
            ctk.CTkLabel(p,text="rok/lat",text_color=TEXT_MUTED).grid(row=1,column=1,sticky="w",padx=76)
            self.var_ymode=ctk.StringVar(value="day")
            rf=ctk.CTkFrame(p,fg_color="transparent"); rf.grid(row=2,column=0,columnspan=2,sticky="w",padx=14,pady=6)
            ctk.CTkRadioButton(rf,text="Dzień",variable=self.var_ymode,value="day",text_color=TEXT_SECONDARY).grid(row=0,column=0,padx=6)
            self.e_yday=_ent(rf,width=50); self.e_yday.insert(0,"1"); self.e_yday.grid(row=0,column=1,padx=4)
            self.combo_ymonth=ctk.CTkOptionMenu(rf,values=MONTHS_PL,fg_color=BG_INPUT,button_color=BTN_NEUTRAL,button_hover_color=BTN_NEUTRAL_H,text_color=TEXT_PRIMARY,width=130)
            self.combo_ymonth.grid(row=0,column=2,padx=4)
            ctk.CTkRadioButton(rf,text="",variable=self.var_ymode,value="week",text_color=TEXT_SECONDARY).grid(row=1,column=0,padx=6,pady=4)
            self.combo_yweek=ctk.CTkOptionMenu(rf,values=WEEKS_PL,fg_color=BG_INPUT,button_color=BTN_NEUTRAL,button_hover_color=BTN_NEUTRAL_H,text_color=TEXT_PRIMARY,width=110)
            self.combo_yweek.grid(row=1,column=1,padx=4)
            self.combo_ywday=ctk.CTkOptionMenu(rf,values=DAYS_PL,fg_color=BG_INPUT,button_color=BTN_NEUTRAL,button_hover_color=BTN_NEUTRAL_H,text_color=TEXT_PRIMARY,width=130)
            self.combo_ywday.grid(row=1,column=2,padx=4)
            self.combo_ymonth2=ctk.CTkOptionMenu(rf,values=MONTHS_PL,fg_color=BG_INPUT,button_color=BTN_NEUTRAL,button_hover_color=BTN_NEUTRAL_H,text_color=TEXT_PRIMARY,width=130)
            self.combo_ymonth2.grid(row=1,column=3,padx=4)

    def _build_range_panel(self):
        self._rangepanel=ctk.CTkFrame(self._rcontainer,fg_color=BG_FRAME,corner_radius=8)
        self._rangepanel.grid(row=1,column=0,sticky="ew",padx=0,pady=(0,4))
        p=self._rangepanel; p.grid_columnconfigure(1,weight=1)
        ctk.CTkLabel(p,text="Zakres powtarzalności",font=ctk.CTkFont(size=13,weight="bold"),text_color=TEXT_SECONDARY).grid(row=0,column=0,columnspan=2,sticky="w",padx=14,pady=(10,6))
        _lbl(p,"Koniec:").grid(row=1,column=0,sticky="w",padx=14,pady=8)
        self.var_rend=ctk.StringVar(value="never")
        ef=ctk.CTkFrame(p,fg_color="transparent"); ef.grid(row=1,column=1,sticky="w",padx=8,pady=8)
        ctk.CTkRadioButton(ef,text="Nigdy",variable=self.var_rend,value="never",text_color=TEXT_SECONDARY).grid(row=0,column=0,padx=6,pady=3)
        fr2=ctk.CTkFrame(ef,fg_color="transparent"); fr2.grid(row=1,column=0,sticky="w")
        ctk.CTkRadioButton(fr2,text="Po",variable=self.var_rend,value="count",text_color=TEXT_SECONDARY).pack(side="left",padx=6)
        self.e_rcount=_ent(fr2,width=60); self.e_rcount.pack(side="left",padx=4)
        ctk.CTkLabel(fr2,text="wydarzeniach",text_color=TEXT_MUTED).pack(side="left",padx=4)
        fr3=ctk.CTkFrame(ef,fg_color="transparent"); fr3.grid(row=2,column=0,sticky="w")
        ctk.CTkRadioButton(fr3,text="Data",variable=self.var_rend,value="date",text_color=TEXT_SECONDARY).pack(side="left",padx=6)
        from modules.date_picker import DatePicker
        self.e_rdate = DatePicker(fr3, value=date.today())
        self.e_rdate.pack(side="left",padx=4)

    def _build_debug_section(self):
        """Sekcja RAW odpowiedzi serwera — do debugowania."""
        self._sep("Szczegóły operacji")
        ctk.CTkButton(self._sc, text="Pokaż / ukryj dane techniczne",
                      fg_color=BTN_NEUTRAL, hover_color=BTN_NEUTRAL_H, text_color=TEXT_PRIMARY,
                      command=self._toggle_debug).grid(row=self._nr(), column=0, columnspan=2, sticky="w", padx=24, pady=8)
        dbg_card = self._card()
        self._debug_card = dbg_card
        dbg_card.grid_columnconfigure(0, weight=1)
        # Nagłówek: ostatni wysłany XML
        ctk.CTkLabel(dbg_card, text="Wysłany XML:", font=ctk.CTkFont(size=11, weight="bold"),
                     text_color=TEXT_SECONDARY).grid(row=0, column=0, sticky="w", padx=14, pady=(10,2))
        self.txt_xml = ctk.CTkTextbox(dbg_card, height=120, fg_color=BG_INPUT, text_color=TEXT_SECONDARY,
                                      font=ctk.CTkFont(family="Courier", size=10), wrap="none")
        self.txt_xml.grid(row=1, column=0, sticky="ew", padx=14, pady=(0,6))
        self.txt_xml.insert("end", "— brak danych —")
        self.txt_xml.configure(state="disabled")
        # Nagłówek: odpowiedź serwera
        ctk.CTkLabel(dbg_card, text="Odpowiedź serwera:", font=ctk.CTkFont(size=11, weight="bold"),
                     text_color=TEXT_SECONDARY).grid(row=2, column=0, sticky="w", padx=14, pady=(6,2))
        self.txt_raw = ctk.CTkTextbox(dbg_card, height=100, fg_color=BG_INPUT, text_color=ACCENT_GREEN,
                                      font=ctk.CTkFont(family="Courier", size=10), wrap="none")
        self.txt_raw.grid(row=3, column=0, sticky="ew", padx=14, pady=(0,10))
        self.txt_raw.insert("end", "— brak danych —")
        self.txt_raw.configure(state="disabled")
        self._debug_card.grid_remove()

    def _toggle_debug(self):
        self._debug_card.grid_remove() if self._debug_card.winfo_manager() else self._debug_card.grid()

    def _update_debug(self, xml_sent="", raw_response="", status_code=None):
        """Aktualizuje pola debug (wywołuj z wątku głównego)."""
        for txt, content in [(self.txt_xml, xml_sent), (self.txt_raw, raw_response)]:
            txt.configure(state="normal")
            txt.delete("1.0", "end")
            txt.insert("end", content if content else "— pusta odpowiedź —")
            txt.configure(state="disabled")
        if status_code is not None:
            color = ACCENT_GREEN if status_code in (200, 201) else ACCENT_RED
            self.txt_raw.configure(text_color=color)

    # ── Akcje ─────────────────────────────────────────────────────────────────
    def _create_sched(self):
        name=self.e_sname.get().strip(); stype=self.var_type.get()
        if not name: self.lbl1.configure(text="Podaj nazwę harmonogramu!",text_color=ACCENT_RED); return
        u,p=self.app.get_auth_data(); t=self.app.get_target_user()
        if not u or not p or not t: self.lbl1.configure(text="Uzupełnij dane autoryzacji!",text_color=ACCENT_RED); return
        self.btn1.configure(state="disabled",text="Tworzenie...")
        self.lbl1.configure(text="Tworzenie harmonogramu...",text_color=ACCENT_ORANGE)
        WorkerThread(target=self._t_create,args=(u,p,t,stype,name),daemon=True).start()

    def _t_create(self,u,p,t,stype,name):
        try:
            self.api_client.create_schedule_only(u,p,t,stype,name)
            self.app.after(0,self._on_create_ok,name,stype)
        except Exception as ex:
            self.app.after(0,self._on_create_err,str(ex))

    def _on_create_ok(self, name, stype):
        self.btn1.configure(state="normal", text="✚  Utwórz harmonogram")
        self.lbl1.configure(text=f"✓ Harmonogram '{name}' utworzony!", text_color=ACCENT_GREEN)
        # Dodaj do ComboBox i zaznacz
        label = f"[U] {name}"
        self.schedule_map[label] = stype
        current = [v for v in self.combo_esched.cget("values") if not v.startswith("—")]
        if label not in current:
            current.insert(0, label)
        self.combo_esched.configure(values=current)
        self.combo_esched.set(label)
        self.lbl_fetch.configure(text=f"{len(current)} harmonogramów", text_color=ACCENT_GREEN)

    def _on_create_err(self, msg):
        self.btn1.configure(state="normal", text="✚  Utwórz harmonogram")
        self.lbl1.configure(text="Błąd tworzenia.", text_color=ACCENT_RED)
        messagebox.showerror("Błąd API", msg)

    # ── Pobieranie listy harmonogramów ──────────────────────────────────────────
    def _fetch_schedules_for_event(self):
        u, p = self.app.get_auth_data(); t = self.app.get_target_user()
        if not u or not p or not t:
            self.lbl_fetch.configure(text="Uzupełnij dane autoryzacji!", text_color=ACCENT_RED); return
        self.btn_fetch.configure(state="disabled", text="Pobieranie...")
        self.lbl_fetch.configure(text="Pobieranie...", text_color=ACCENT_ORANGE)
        WorkerThread(target=self._t_fetch, args=(u, p, t), daemon=True).start()

    def _t_fetch(self, u, p, t):
        try:
            raw = self.api_client.get_schedules(u, p, t)
            self.app.after(0, self._on_fetch_ok, raw)
        except Exception as ex:
            self.app.after(0, self._on_fetch_err, str(ex))

    def _on_fetch_ok(self, raw):
        import json
        self.btn_fetch.configure(state="normal", text="Pobierz")
        try:
            data = json.loads(raw)
            self.schedule_map.clear()
            names = []

            def get_val(item, key, default=""):
                val = item.get(key, {})
                return val.get("$", default) if isinstance(val, dict) else (val if val else default)

            def extract(obj):
                if isinstance(obj, dict):
                    for key in ["timeSchedule", "holidaySchedule"]:
                        if key in obj:
                            items = obj[key] if isinstance(obj[key], list) else [obj[key]]
                            for s in items:
                                lvl = get_val(s, "level")
                                nm = get_val(s, "name")
                                if nm:
                                    stype = "Time" if key == "timeSchedule" else "Holiday"
                                    prefix = "[U]" if lvl == "User" else "[G]"
                                    label = f"{prefix} {nm}"
                                    self.schedule_map[label] = stype
                                    names.append(label)
                    for v in obj.values():
                        if isinstance(v, (dict, list)):
                            extract(v)
                elif isinstance(obj, list):
                    for item in obj:
                        extract(item)

            extract(data)
            unique = sorted(list(dict.fromkeys(names)))
            if unique:
                self.combo_esched.configure(values=unique)
                self.combo_esched.set(unique[0])
                self._on_sched_selected(unique[0])
                self.lbl_fetch.configure(text=f"✓ {len(unique)} harmonogramów", text_color=ACCENT_GREEN)
            else:
                self.combo_esched.configure(values=["— brak harmonogramów —"])
                self.combo_esched.set("— brak harmonogramów —")
                self.lbl_fetch.configure(text="Brak harmonogramów", text_color=ACCENT_ORANGE)
        except Exception as e:
            self._on_fetch_err(f"Błąd parsowania: {e}")

    def _on_fetch_err(self, msg):
        self.btn_fetch.configure(state="normal", text="Pobierz")
        self.lbl_fetch.configure(text=f"Błąd: {msg[:70]}", text_color=ACCENT_RED)

    def _on_sched_selected(self, val):
        """Auto-ustaw typ harmonogramu po wyborze z listy."""
        stype = self.schedule_map.get(val)
        if stype:
            self.var_type.set(stype)


    def _add_event(self):
        label = self.combo_esched.get().strip()
        # Odfiltruj placeholder
        if label.startswith("—") or label in ("Pobieranie...",):
            self.lbl2.configure(text="Wybierz lub wpisz nazwę harmonogramu!", text_color=ACCENT_RED); return
        # Usuń prefix [U]/[G] — API przyjmuje czystą nazwę
        sched = label[4:] if label.startswith(("[U]", "[G]")) else label
        ename=self.e_ename.get().strip()
        sd=self.e_sd.get().strip(); ed=self.e_ed.get().strip() or sd
        allday=self.var_allday.get()
        sh=self.e_sh.get().strip() if not allday else "00:00"
        eh=self.e_eh.get().strip() if not allday else "23:59"
        if not sched: self.lbl2.configure(text="Podaj nazwę harmonogramu!",text_color=ACCENT_RED); return
        if not ename: self.lbl2.configure(text="Podaj nazwę wydarzenia!",text_color=ACCENT_RED); return
        if not sd: self.lbl2.configure(text="Podaj datę początku!",text_color=ACCENT_RED); return
        u,p=self.app.get_auth_data(); t=self.app.get_target_user()
        if not u or not p or not t: self.lbl2.configure(text="Uzupełnij dane autoryzacji!",text_color=ACCENT_RED); return
        # Typ harmonogramu — z mapy (kluczowanej labelem z prefiksem) lub z wyboru w Etapie 1
        stype = self.schedule_map.get(label, self.var_type.get())
        ev={"name":ename,"start_date":sd,"end_date":ed,"allday":allday,"start_time":sh,"end_time":eh,
            "recur_pattern":self.var_recur.get()}
        try:
            self._collect_recur(ev)
            validate_event(ev)
        except (ValueError, IndexError) as exc:
            self.lbl2.configure(text=f"Sprawdź formularz: {exc}", text_color=ACCENT_RED)
            return
        self.btn2.configure(state="disabled",text="Dodawanie...")
        self.lbl2.configure(text="Dodawanie wydarzenia...",text_color=ACCENT_ORANGE)
        WorkerThread(target=self._t_add,args=(u,p,t,sched,stype,ev),daemon=True).start()

    def _collect_recur(self,ev):
        pat=ev["recur_pattern"]
        if pat=="Nigdy": return
        try: ev["recur_interval"]=int(self.e_rint.get())
        except (ValueError, TypeError): raise ValueError("Podaj liczbę całkowitą w ustawieniach powtarzania.")
        if pat=="Tygodniowo":
            ev["recur_days"]=[d for d,v in self.day_vars.items() if v.get()]
        elif pat=="Miesięcznie":
            mode=self.var_mmode.get(); ev["monthly_mode"]=mode
            if mode=="day":
                try: ev["monthly_day"]=int(self.e_mday.get())
                except (ValueError, TypeError): raise ValueError("Podaj liczbę całkowitą w ustawieniach powtarzania.")
            else:
                wi=WEEKS_PL.index(self.combo_mweek.get()); ev["monthly_week"]=WEEKS_EN[wi]
                di=DAYS_PL.index(self.combo_mwday.get()); ev["monthly_weekday"]=DAYS_EN[di]
        elif pat=="Rocznie":
            mode=self.var_ymode.get(); ev["yearly_mode"]=mode
            if mode=="day":
                try: ev["yearly_day"]=int(self.e_yday.get())
                except (ValueError, TypeError): raise ValueError("Podaj liczbę całkowitą w ustawieniach powtarzania.")
                mi=MONTHS_PL.index(self.combo_ymonth.get()); ev["yearly_month"]=MONTHS_EN[mi]
            else:
                wi=WEEKS_PL.index(self.combo_yweek.get()); ev["yearly_week"]=WEEKS_EN[wi]
                di=DAYS_PL.index(self.combo_ywday.get()); ev["yearly_weekday"]=DAYS_EN[di]
                mi=MONTHS_PL.index(self.combo_ymonth2.get()); ev["yearly_month"]=MONTHS_EN[mi]
        if hasattr(self,"var_rend"):
            em=self.var_rend.get(); ev["recur_end_mode"]=em
            if em=="count":
                try: ev["recur_end_count"]=int(self.e_rcount.get())
                except (ValueError, TypeError): raise ValueError("Podaj liczbę całkowitą w ustawieniach powtarzania.")
            elif em=="date":
                ev["recur_end_date"]=self.e_rdate.get().strip()

    def _t_add(self,u,p,t,sched,stype,ev):
        try:
            result = self.api_client.add_event_to_schedule(u,p,t,sched,stype,ev)
            self.app.after(0, self._on_add_ok, result)
        except Exception as ex:
            msg = str(ex)
            # Wyciągnij wysłany XML z wiadomości wyjątku (dołączony przez api_client)
            xml_sent = "(nie dostępny)"
            server_raw = msg
            sep = "\n\n--- Wysłany XML ---\n"
            if sep in msg:
                server_raw, xml_sent = msg.split(sep, 1)
            self.app.after(0, self._on_add_err, server_raw, xml_sent)

    def _on_add_ok(self, result=None):
        self.btn2.configure(state="normal", text="Dodaj wydarzenie")
        self.lbl2.configure(text="✓ Wydarzenie dodane pomyślnie!", text_color=ACCENT_GREEN)
        # Czyść tylko nazwę wydarzenia; daty zostają do kolejnego wydarzenia
        self.e_ename.delete(0, "end")
        if isinstance(result, dict):
            self._update_debug(
                xml_sent=result.get("xml_sent", ""),
                raw_response=result.get("raw", "(pusta)") or "(pusta odpowiedź — sukces)",
                status_code=result.get("status")
            )

    def _on_add_err(self, msg, xml_sent="(nie dostępny)"):
        self.btn2.configure(state="normal", text="Dodaj wydarzenie")
        self.lbl2.configure(text="Błąd dodawania.", text_color=ACCENT_RED)
        # Pokaż szczegóły w panelu RAW — zarówno odpowiedź serwera jak i wysłany XML
        self._update_debug(
            xml_sent=xml_sent,
            raw_response=msg,
            status_code=0
        )
        messagebox.showerror("Błąd API", msg)
