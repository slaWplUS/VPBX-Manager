"""Independent controls for always, busy, no-answer and not-reachable forwarding."""
import customtkinter as ctk
from tkinter import messagebox
from datetime import datetime
from zoneinfo import ZoneInfo
from core.tasks import WorkerThread
from core.basic_forwarding import SERVICES, read_forwarding, forwarding_xml
from core.theme import *
from core import status as state_colors
from modules.package_gate import PackageGate


class BasicForwardingView(PackageGate, ctk.CTkFrame):
    def __init__(self, parent, app, api_client):
        super().__init__(parent, fg_color=BG_APP)
        self.app, self.api_client = app, api_client
        self.cards = {}
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)
        top = ctk.CTkFrame(self, fg_color='transparent')
        top.grid(row=0, column=0, sticky='ew', padx=24, pady=16)
        top.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(top, text='Przekierowania standardowe', font=ctk.CTkFont(size=26, weight='bold')).grid(row=0, column=0, sticky='w', padx=14, pady=12)
        self.refresh = ctk.CTkButton(top, text='Odśwież wszystkie', command=self.load_all)
        self.refresh.grid(row=0, column=1, padx=14, pady=12)
        ctk.CTkLabel(top, text=f'Numer: {app.get_target_user() or "nie wybrano"}. Zmiany w formularzu wymagają przycisku Zapisz.\nReguły selektywne znajdują się w osobnych zakładkach.',
                     justify='left', wraplength=800, text_color=TEXT_SECONDARY).grid(row=1, column=0, columnspan=2, sticky='w', padx=14, pady=(0,12))
        self.package_note = ctk.CTkLabel(top, text='', justify='left', wraplength=800, text_color=TEXT_SECONDARY)
        self.package_note.grid(row=2, column=0, columnspan=2, sticky='w', padx=14, pady=(0,8))
        content = ctk.CTkFrame(self, fg_color=BG_APP)
        content.grid(row=1, column=0, sticky='nsew', padx=24, pady=(0,12))
        content.grid_columnconfigure(0, weight=1)
        for index, (service, (title, description)) in enumerate(SERVICES.items()):
            frame = ctk.CTkFrame(content, fg_color=BG_FRAME, border_width=1, border_color=SEP_COLOR)
            frame.grid(row=index, column=0, sticky='ew', pady=(0,12))
            frame.grid_columnconfigure(1, weight=1)
            ctk.CTkLabel(frame, text=title, font=ctk.CTkFont(size=17, weight='bold')).grid(row=0,column=0,columnspan=3,sticky='w',padx=14,pady=(12,4))
            ctk.CTkLabel(frame,text=description,text_color=TEXT_SECONDARY,wraplength=750).grid(row=1,column=0,columnspan=3,sticky='w',padx=14)
            current = ctk.CTkLabel(frame,text='Stan w centrali: nieznany. Kliknij Odśwież.',text_color=ACCENT_ORANGE,wraplength=750,justify='left')
            current.grid(row=2,column=0,columnspan=3,sticky='w',padx=14,pady=8)
            switch = ctk.CTkSwitch(frame,text='Włączone po zapisaniu',state='disabled')
            switch.grid(row=3,column=0,sticky='w',padx=14,pady=8)
            entry = ctk.CTkEntry(frame,placeholder_text='Numer docelowy, np. +48123456789',state='disabled')
            entry.grid(row=3,column=1,columnspan=2,sticky='ew',padx=14,pady=8)
            rings = None
            if service == 'CallForwardingNoAnswer':
                ctk.CTkLabel(frame, text='Liczba dzwonków przed przekierowaniem:').grid(row=4,column=0,columnspan=2,sticky='w',padx=14,pady=8)
                rings = ctk.CTkEntry(frame, width=100, placeholder_text='np. 5', state='disabled')
                rings.grid(row=4,column=2,sticky='e',padx=14,pady=8)
            save = ctk.CTkButton(frame,text='Zapisz zmiany',height=36,state='disabled',command=lambda key=service:self.save(key))
            save.grid(row=5,column=1,sticky='e',padx=8,pady=10)
            fetch = ctk.CTkButton(frame,text='Odśwież',height=36,fg_color=BTN_NEUTRAL,hover_color=BTN_NEUTRAL_H,text_color=TEXT_PRIMARY,command=lambda key=service:self.load(key))
            fetch.grid(row=5,column=2,sticky='e',padx=14,pady=10)
            status = ctk.CTkLabel(frame,text='',wraplength=750,justify='left',text_color=TEXT_SECONDARY)
            status.grid(row=6,column=0,columnspan=3,sticky='w',padx=14,pady=(0,10))
            self.cards[service] = dict(frame=frame,title=title,xml=None,busy=False,current=current,switch=switch,entry=entry,rings=rings,save=save,fetch=fetch,status=status)
        self.check_package()

    def _busy(self, service, busy):
        card=self.cards[service]; card['busy']=busy
        state='normal' if card['xml'] and not busy else 'disabled'
        for key in ('switch','entry','save'): card[key].configure(state=state)
        card['fetch'].configure(state='disabled' if busy else 'normal')
        if card['rings'] is not None: card['rings'].configure(state=state)
        self.refresh.configure(state='disabled' if any(c['busy'] for c in self.cards.values()) else 'normal')

    def _dirty(self, service):
        card=self.cards[service]
        if not card['xml']: return False
        values=read_forwarding(service,card['xml'])
        return ((bool(card['switch'].get()),card['entry'].get().strip()) != (values['active'],values['number'])
                or (card['rings'] is not None and card['rings'].get().strip() != values['rings']))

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
        if self._dirty(service) and not messagebox.askyesno('Odśwież ustawienia','Odświeżenie zastąpi niezapisane zmiany tego przekierowania. Kontynuować?'): return
        self._start_load(service,credentials)

    def _start_load(self, service, credentials):
        self._busy(service,True)
        self.cards[service]['status'].configure(text='Pobieranie ustawień…',text_color=TEXT_SECONDARY)
        def fetch():
            try:
                xml=self.api_client.get_basic_forwarding(*credentials,service)
                self.app.after(0,self._loaded,service,xml)
            except Exception as exc:
                self.app.after(0,self._error,service,str(exc))
        WorkerThread(target=fetch,daemon=True).start()

    def _loaded(self, service, xml, expected=None):
        card=self.cards[service]; values=read_forwarding(service,xml)
        card['xml']=xml
        self._busy(service,False)
        card['entry'].delete(0,'end'); card['entry'].insert(0,values['number'])
        if card['rings'] is not None:
            card['rings'].delete(0,'end'); card['rings'].insert(0,values['rings'])
        card['switch'].select() if values['active'] else card['switch'].deselect()
        state='WŁĄCZONE' if values['active'] else 'WYŁĄCZONE'
        extra=f" | Liczba dzwonków: {values['rings']}" if values['rings'] else ''
        now=datetime.now(ZoneInfo('Europe/Warsaw')).strftime('%H:%M:%S')
        card['current'].configure(text=f"Stan w centrali: {state} | Numer: {values['number'] or 'nie ustawiono'}{extra}\nOdczyt: {now}",text_color=state_colors.color(values['active']))
        confirmed=expected is None or (expected[:2] == (values['active'],values['number'])
                    and (len(expected) < 3 or expected[2] is None or str(expected[2]) == values['rings']))
        card['status'].configure(text=('Ustawienia pobrane.' if expected is None else 'Zmiany zapisane i potwierdzone odczytem.') if confirmed
                                 else 'Serwer zwrócił inne ustawienia niż żądane. Powyżej pokazano aktualny odczyt.',text_color=TEXT_SECONDARY if confirmed else ACCENT_ORANGE)

    def save(self, service):
        card=self.cards[service]
        if card['busy'] or not card['xml']: return
        active=bool(card['switch'].get()); number=card['entry'].get().strip()
        original=card['xml']
        rings = card['rings'].get().strip() if card['rings'] is not None else None
        if rings == '' and not read_forwarding(service, original)['rings']:
            rings = None
        try:
            forwarding_xml(service,original,active,number,rings)
            if rings is not None: rings = int(rings)
        except ValueError as exc:
            messagebox.showerror('Sprawdź formularz',str(exc)); return
        if not self._dirty(service):
            card['status'].configure(text='Brak zmian do zapisania.'); return
        credentials=self._credentials()
        if not credentials: return
        if not messagebox.askyesno('Zapisz przekierowanie',f"Numer zarządzany: {credentials[2]}\nRodzaj: {SERVICES[service][0]}\nStan: {'włączone' if active else 'wyłączone'}\nNumer docelowy: {number or 'nie ustawiono'}\nLiczba dzwonków: {rings if rings is not None else 'bez zmian'}\nZapisać?"): return
        self._busy(service,True)
        card['status'].configure(text='Zapisywanie i weryfikacja…',text_color=TEXT_SECONDARY)
        def update():
            try:
                xml=self.api_client.update_basic_forwarding(*credentials,service,original,active,number,rings=rings)
                self.app.after(0,self._loaded,service,xml,(active,number,rings))
            except Exception as exc:
                self.app.after(0,self._error,service,str(exc))
        WorkerThread(target=update,daemon=True).start()

    def _error(self, service, error):
        card=self.cards[service]; card['xml']=None
        self._busy(service,False)
        card['current'].configure(text='Stan w centrali: nieznany — odśwież przed kolejną zmianą.',text_color=ACCENT_ORANGE)
        card['status'].configure(text=f'Nie udało się potwierdzić ustawień: {error}',text_color=ACCENT_RED)
