"""Independent on/off controls for simple subscriber services."""
import customtkinter as ctk
from tkinter import messagebox
from datetime import datetime
from zoneinfo import ZoneInfo
from core.tasks import WorkerThread
from core.user_services import SERVICES, OPTIONS, read_service, service_xml
from core.theme import *
from core import status as state_colors
from modules.package_gate import PackageGate


class UserServicesView(PackageGate, ctk.CTkFrame):
    def __init__(self, parent, app, api_client):
        super().__init__(parent, fg_color=BG_APP)
        self.app, self.api_client = app, api_client
        self.cards = {}
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)
        top = ctk.CTkFrame(self, fg_color='transparent')
        top.grid(row=0, column=0, sticky='ew', padx=24, pady=16)
        top.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(top, text='Usługi abonenta', font=ctk.CTkFont(size=26, weight='bold')).grid(row=0, column=0, sticky='w', padx=14, pady=12)
        self.refresh = ctk.CTkButton(top, text='Odśwież wszystkie', command=self.load_all)
        self.refresh.grid(row=0, column=1, padx=14, pady=12)
        ctk.CTkLabel(top, text=f'Numer: {app.get_target_user() or "nie wybrano"}. Zmiany w formularzu wymagają przycisku Zapisz.\nWidoczne są tylko usługi przypisane w pakiecie abonenta.',
                     justify='left', wraplength=800, text_color=TEXT_SECONDARY).grid(row=1, column=0, columnspan=2, sticky='w', padx=14, pady=(0,12))
        self.package_note = ctk.CTkLabel(top, text='', justify='left', wraplength=800, text_color=TEXT_SECONDARY)
        self.package_note.grid(row=2, column=0, columnspan=2, sticky='w', padx=14, pady=(0,8))
        content = ctk.CTkFrame(self, fg_color=BG_APP)
        content.grid(row=1, column=0, sticky='nsew', padx=24, pady=(0,12))
        content.grid_columnconfigure(0, weight=1)
        for index, (service, (title, description, field, placeholder)) in enumerate(SERVICES.items()):
            frame = ctk.CTkFrame(content, fg_color=BG_FRAME, border_width=1, border_color=SEP_COLOR)
            frame.grid(row=index, column=0, sticky='ew', pady=(0,12))
            frame.grid_columnconfigure(1, weight=1)
            ctk.CTkLabel(frame, text=title, font=ctk.CTkFont(size=17, weight='bold')).grid(row=0,column=0,columnspan=3,sticky='w',padx=14,pady=(12,4))
            ctk.CTkLabel(frame,text=description,text_color=TEXT_SECONDARY,wraplength=750).grid(row=1,column=0,columnspan=3,sticky='w',padx=14)
            current = ctk.CTkLabel(frame,text='Stan w centrali: nieznany. Kliknij Odśwież.',text_color=ACCENT_ORANGE,wraplength=750,justify='left')
            current.grid(row=2,column=0,columnspan=3,sticky='w',padx=14,pady=8)
            switch = ctk.CTkSwitch(frame,text='Włączone po zapisaniu',state='disabled')
            switch.grid(row=3,column=0,sticky='w',padx=14,pady=8)
            entry = None
            if field:
                entry = ctk.CTkEntry(frame,placeholder_text=placeholder,state='disabled')
                entry.grid(row=3,column=1,columnspan=2,sticky='ew',padx=14,pady=8)
            options = {}
            for offset, (name, label) in enumerate(OPTIONS.get(service, [])):
                options[name] = ctk.CTkCheckBox(frame,text=label,state='disabled')
                options[name].grid(row=4+offset,column=0,columnspan=3,sticky='w',padx=14,pady=(0,8))
            row = 4 + len(options)
            save = ctk.CTkButton(frame,text='Zapisz zmiany',height=36,state='disabled',command=lambda key=service:self.save(key))
            save.grid(row=row,column=1,sticky='e',padx=8,pady=10)
            fetch = ctk.CTkButton(frame,text='Odśwież',height=36,fg_color=BTN_NEUTRAL,hover_color=BTN_NEUTRAL_H,text_color=TEXT_PRIMARY,command=lambda key=service:self.load(key))
            fetch.grid(row=row,column=2,sticky='e',padx=14,pady=10)
            status = ctk.CTkLabel(frame,text='',wraplength=750,justify='left',text_color=TEXT_SECONDARY)
            status.grid(row=row+1,column=0,columnspan=3,sticky='w',padx=14,pady=(0,10))
            self.cards[service] = dict(frame=frame,title=title,xml=None,busy=False,current=current,switch=switch,entry=entry,options=options,save=save,fetch=fetch,status=status)
        self.check_package()

    def _busy(self, service, busy):
        card=self.cards[service]; card['busy']=busy
        state='normal' if card['xml'] and not busy else 'disabled'
        for key in ('switch','entry','save'):
            if card[key] is not None: card[key].configure(state=state)
        for box in card['options'].values(): box.configure(state=state)
        card['fetch'].configure(state='disabled' if busy else 'normal')
        self.refresh.configure(state='disabled' if any(c['busy'] for c in self.cards.values()) else 'normal')

    def _form(self, service):
        card=self.cards[service]
        return bool(card['switch'].get()), card['entry'].get().strip() if card['entry'] is not None else ''

    def _option_values(self, service):
        return {name: bool(box.get()) for name, box in self.cards[service]['options'].items()}

    def _dirty(self, service):
        card=self.cards[service]
        if not card['xml']: return False
        values=read_service(service,card['xml'])
        return (self._form(service) != (values['active'],values['number'])
                or any(values['options'].get(name) is not value for name, value in self._option_values(service).items()))

    def _credentials(self):
        u,p=self.app.get_auth_data(); target=self.app.get_target_user()
        if not all((u,p,target)):
            messagebox.showinfo('Dane konta','Uzupełnij dane konta i zarządzany numer, a następnie kliknij Zastosuj.')
            return None
        return u,p,target

    def load_all(self):
        if any(c['busy'] for c in self.cards.values()): return
        credentials=self._credentials()
        if not credentials: return
        if any(self._dirty(key) for key in self.cards) and not messagebox.askyesno('Odśwież ustawienia','Odświeżenie zastąpi niezapisane zmiany. Kontynuować?'): return
        self.refresh.configure(state='disabled')
        def load_available():
            self.refresh.configure(state='normal')
            for key in self.available_services(): self._start_load(key,credentials)
        self.check_package(then=load_available, refresh=True)

    def load(self, service):
        if self.cards[service]['busy']: return
        credentials=self._credentials()
        if not credentials: return
        if self._dirty(service) and not messagebox.askyesno('Odśwież ustawienia','Odświeżenie zastąpi niezapisane zmiany tej usługi. Kontynuować?'): return
        self._start_load(service,credentials)

    def _start_load(self, service, credentials):
        self._busy(service,True)
        self.cards[service]['status'].configure(text='Pobieranie ustawień…',text_color=TEXT_SECONDARY)
        def fetch():
            try:
                xml=self.api_client.get_user_service(*credentials,service)
                self.app.after(0,self._loaded,service,xml)
            except Exception as exc:
                self.app.after(0,self._error,service,str(exc))
        WorkerThread(target=fetch,daemon=True).start()

    def _loaded(self, service, xml, expected=None):
        card=self.cards[service]; values=read_service(service,xml)
        card['xml']=xml
        self._busy(service,False)
        if card['entry'] is not None:
            card['entry'].delete(0,'end'); card['entry'].insert(0,values['number'])
        card['switch'].select() if values['active'] else card['switch'].deselect()
        for name, box in card['options'].items():
            box.select() if values['options'].get(name) else box.deselect()
        state='WŁĄCZONE' if values['active'] else 'WYŁĄCZONE'
        extra=f" | Numer: {values['number'] or 'nie ustawiono'}" if card['entry'] is not None else ''
        if card['options']:
            labels=dict(OPTIONS[service])
            extra+=''.join(f" | {labels[name]}: {'tak' if value else 'nie' if value is False else 'nieznane'}" for name, value in values['options'].items())
        now=datetime.now(ZoneInfo('Europe/Warsaw')).strftime('%H:%M:%S')
        card['current'].configure(text=f"Stan w centrali: {state}{extra}\nOdczyt: {now}",text_color=state_colors.color(values['active']))
        confirmed=expected is None or (expected[:2] == (values['active'],values['number'])
                    and all(values['options'].get(name) is value for name, value in (expected[2] if len(expected) > 2 else {}).items()))
        card['status'].configure(text=('Ustawienia pobrane.' if expected is None else 'Zmiany zapisane i potwierdzone odczytem.') if confirmed
                                 else 'Serwer zwrócił inne ustawienia niż żądane. Powyżej pokazano aktualny odczyt.',text_color=TEXT_SECONDARY if confirmed else ACCENT_ORANGE)

    def save(self, service):
        card=self.cards[service]
        if card['busy'] or not card['xml']: return
        active,number=self._form(service)
        options=self._option_values(service)
        original=card['xml']
        try:
            service_xml(service,original,active,number,options)
        except ValueError as exc:
            messagebox.showerror('Sprawdź formularz',str(exc)); return
        if not self._dirty(service):
            card['status'].configure(text='Brak zmian do zapisania.'); return
        credentials=self._credentials()
        if not credentials: return
        detail=f"\nNumer: {number or 'nie ustawiono'}" if card['entry'] is not None else ''
        labels=dict(OPTIONS.get(service, []))
        detail+=''.join(f"\n{labels[name]}: {'tak' if value else 'nie'}" for name, value in options.items())
        if not messagebox.askyesno('Zapisz usługę',f"Numer zarządzany: {credentials[2]}\nUsługa: {SERVICES[service][0]}\nStan: {'włączona' if active else 'wyłączona'}{detail}\nZapisać?"): return
        self._busy(service,True)
        card['status'].configure(text='Zapisywanie i weryfikacja…',text_color=TEXT_SECONDARY)
        def update():
            try:
                xml=self.api_client.update_user_service(*credentials,service,original,active,number,options)
                self.app.after(0,self._loaded,service,xml,(active,number,options))
            except Exception as exc:
                self.app.after(0,self._error,service,str(exc))
        WorkerThread(target=update,daemon=True).start()

    def _error(self, service, error):
        card=self.cards[service]; card['xml']=None
        self._busy(service,False)
        card['current'].configure(text='Stan w centrali: nieznany — odśwież przed kolejną zmianą.',text_color=ACCENT_ORANGE)
        card['status'].configure(text=f'Nie udało się potwierdzić ustawień: {error}',text_color=ACCENT_RED)
