"""Ringing and call filtering: simultaneous and sequential ring, selective
acceptance and rejection. Only services in the subscriber's package are shown."""
import customtkinter as ctk
from tkinter import messagebox
from datetime import datetime
from zoneinfo import ZoneInfo
from core.tasks import WorkerThread
from core.premium import SERVICES, INCOMING, MAX_SIMRING, SEQ_LOCATIONS, read, build
from core.theme import *
from core import status as state_colors
from modules.package_gate import PackageGate

SIM = 'SimultaneousRingPersonal'
SEQ = 'SequentialRing'
INCOMING_LABELS = {label: value for value, label in INCOMING.items()}


def _normalized(service, values):
    """Comparable form of read()/form values."""
    result = {'criteria': dict(values.get('criteria') or {})}
    if service == SIM:
        result.update(active=values['active'], incoming=values['incoming'],
                      locations=[(n, bool(c)) for n, c in values['locations']])
    elif service == SEQ:
        result.update({key: values[key] for key in ('base_first', 'continue_if_busy', 'caller_may_stop')},
                      base_rings=str(values['base_rings']).strip(),
                      locations=[(n.strip(), str(r).strip(), bool(c)) if n.strip() else ('', '', False)
                                 for n, r, c in values['locations']])
    return result


class RingFilterView(PackageGate, ctk.CTkFrame):
    def __init__(self, parent, app, api_client):
        super().__init__(parent, fg_color=BG_APP)
        self.app, self.api_client = app, api_client
        self.cards = {}
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)
        top = ctk.CTkFrame(self, fg_color='transparent')
        top.grid(row=0, column=0, sticky='ew', padx=24, pady=16)
        top.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(top, text='Dzwonienie i filtrowanie', font=ctk.CTkFont(size=26, weight='bold')).grid(row=0, column=0, sticky='w', padx=14, pady=12)
        self.refresh = ctk.CTkButton(top, text='Odśwież wszystkie', command=self.load_all)
        self.refresh.grid(row=0, column=1, padx=14, pady=12)
        ctk.CTkLabel(top, text=f'Numer: {app.get_target_user() or "nie wybrano"}. Zmiany w formularzu wymagają przycisku Zapisz.\n'
                               'Kryteria (godziny, numery dzwoniących) tworzy się w portalu operatora; tutaj można je włączać i wyłączać.',
                     justify='left', wraplength=800, text_color=TEXT_SECONDARY).grid(row=1, column=0, columnspan=2, sticky='w', padx=14, pady=(0, 6))
        self.package_note = ctk.CTkLabel(top, text='', justify='left', wraplength=800, text_color=TEXT_SECONDARY)
        self.package_note.grid(row=2, column=0, columnspan=2, sticky='w', padx=14, pady=(0, 8))
        content = ctk.CTkFrame(self, fg_color=BG_APP)
        content.grid(row=1, column=0, sticky='nsew', padx=24, pady=(0, 12))
        content.grid_columnconfigure(0, weight=1)
        for index, (service, (title, description)) in enumerate(SERVICES.items()):
            self.cards[service] = self._card(content, index, service, title, description)
        self.check_package()

    # ── Layout ───────────────────────────────────────────────────────────
    def _card(self, content, index, service, title, description):
        frame = ctk.CTkFrame(content, fg_color=BG_FRAME, border_width=1, border_color=SEP_COLOR)
        frame.grid(row=index, column=0, sticky='ew', pady=(0, 12))
        frame.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(frame, text=title, font=ctk.CTkFont(size=17, weight='bold')).grid(row=0, column=0, columnspan=3, sticky='w', padx=14, pady=(12, 4))
        ctk.CTkLabel(frame, text=description, text_color=TEXT_SECONDARY, wraplength=750, justify='left').grid(row=1, column=0, columnspan=3, sticky='w', padx=14)
        current = ctk.CTkLabel(frame, text='Stan w centrali: nieznany. Kliknij Odśwież.', text_color=ACCENT_ORANGE, wraplength=750, justify='left')
        current.grid(row=2, column=0, columnspan=3, sticky='w', padx=14, pady=8)
        body = ctk.CTkFrame(frame, fg_color='transparent')
        body.grid(row=3, column=0, columnspan=3, sticky='ew', padx=14)
        body.grid_columnconfigure(1, weight=1)
        card = dict(frame=frame, title=title, xml=None, busy=False, current=current, inputs=[], confirm_loaded=None)
        if service == SIM:
            card['active'] = ctk.CTkSwitch(body, text='Włączone po zapisaniu')
            card['active'].grid(row=0, column=0, sticky='w', pady=6)
            ctk.CTkLabel(body, text='Podczas rozmowy abonenta:').grid(row=1, column=0, sticky='w', pady=6)
            card['incoming'] = ctk.CTkOptionMenu(body, values=list(INCOMING_LABELS), width=320)
            card['incoming'].grid(row=1, column=1, sticky='w', padx=8, pady=6)
            ctk.CTkLabel(body, text=f'Dodatkowe numery (jeden w wierszu, maks. {MAX_SIMRING}):').grid(row=2, column=0, sticky='nw', pady=6)
            card['numbers'] = ctk.CTkTextbox(body, height=110)
            card['numbers'].grid(row=2, column=1, sticky='ew', padx=8, pady=6)
            card['confirm'] = ctk.CTkCheckBox(body, text='Wymagaj potwierdzenia odebrania na dodatkowych numerach')
            card['confirm'].grid(row=3, column=0, columnspan=2, sticky='w', pady=6)
            card['confirm_note'] = ctk.CTkLabel(body, text='', text_color=TEXT_SECONDARY, wraplength=700, justify='left')
            card['confirm_note'].grid(row=4, column=0, columnspan=2, sticky='w')
            card['inputs'] += [card['active'], card['incoming'], card['numbers'], card['confirm']]
        elif service == SEQ:
            card['base_first'] = ctk.CTkSwitch(body, text='Najpierw dzwoń na numerze abonenta')
            card['base_first'].grid(row=0, column=0, sticky='w', pady=6)
            ctk.CTkLabel(body, text='Liczba dzwonków na numerze abonenta:').grid(row=0, column=1, sticky='e', padx=8)
            card['base_rings'] = ctk.CTkEntry(body, width=70)
            card['base_rings'].grid(row=0, column=2, sticky='w', pady=6)
            card['continue_if_busy'] = ctk.CTkSwitch(body, text='Kontynuuj, gdy numer abonenta jest zajęty')
            card['continue_if_busy'].grid(row=1, column=0, columnspan=3, sticky='w', pady=6)
            card['caller_may_stop'] = ctk.CTkSwitch(body, text='Dzwoniący może przerwać wyszukiwanie')
            card['caller_may_stop'].grid(row=2, column=0, columnspan=3, sticky='w', pady=6)
            ctk.CTkLabel(body, text='Kolejne numery (puste pole = nieużywany):').grid(row=3, column=0, columnspan=3, sticky='w', pady=(10, 2))
            card['locations'] = []
            for i in range(SEQ_LOCATIONS):
                number = ctk.CTkEntry(body, placeholder_text=f'Numer {i + 1}')
                number.grid(row=4 + i, column=0, columnspan=2, sticky='ew', pady=3)
                rings = ctk.CTkEntry(body, width=70, placeholder_text='dzwonki')
                rings.grid(row=4 + i, column=2, sticky='w', padx=8, pady=3)
                confirm = ctk.CTkCheckBox(body, text='potwierdzenie odebrania')
                confirm.grid(row=4 + i, column=3, sticky='w', pady=3)
                card['locations'].append((number, rings, confirm))
                card['inputs'] += [number, rings, confirm]
            card['inputs'] += [card['base_first'], card['base_rings'], card['continue_if_busy'], card['caller_may_stop']]
        card['criteria_frame'] = ctk.CTkFrame(frame, fg_color='transparent')
        card['criteria_frame'].grid(row=4, column=0, columnspan=3, sticky='ew', padx=14, pady=(6, 0))
        card['criteria'] = {}
        card['save'] = ctk.CTkButton(frame, text='Zapisz zmiany', height=36, command=lambda key=service: self.save(key))
        card['save'].grid(row=5, column=1, sticky='e', padx=8, pady=10)
        card['fetch'] = ctk.CTkButton(frame, text='Odśwież', height=36, fg_color=BTN_NEUTRAL, hover_color=BTN_NEUTRAL_H,
                                      text_color=TEXT_PRIMARY, command=lambda key=service: self.load(key))
        card['fetch'].grid(row=5, column=2, sticky='e', padx=14, pady=10)
        card['status'] = ctk.CTkLabel(frame, text='', wraplength=750, justify='left', text_color=TEXT_SECONDARY)
        card['status'].grid(row=6, column=0, columnspan=3, sticky='w', padx=14, pady=(0, 10))
        self._set_state(card)
        return card

    def _set_state(self, card):
        state = 'normal' if card['xml'] and not card['busy'] else 'disabled'
        for widget in card['inputs'] + list(card['criteria'].values()) + [card['save']]:
            widget.configure(state=state)
        card['fetch'].configure(state='disabled' if card['busy'] else 'normal')

    def _busy(self, service, busy):
        card = self.cards[service]
        card['busy'] = busy
        self._set_state(card)
        self.refresh.configure(state='disabled' if any(c['busy'] for c in self.cards.values()) else 'normal')

    # ── Form ↔ values ────────────────────────────────────────────────────
    def _form(self, service):
        card = self.cards[service]
        values = {'criteria': {name: bool(switch.get()) for name, switch in card['criteria'].items()}}
        if service == SIM:
            previous = dict(read(service, card['xml'])['locations']) if card['xml'] else {}
            confirm = bool(card['confirm'].get())
            unchanged = confirm == card['confirm_loaded']
            numbers = [line.strip() for line in card['numbers'].get('1.0', 'end').splitlines() if line.strip()]
            # An untouched checkbox keeps each existing number's own setting.
            values.update(active=bool(card['active'].get()),
                          incoming=INCOMING_LABELS.get(card['incoming'].get(), card['incoming'].get()),
                          locations=[(n, previous[n] if unchanged and n in previous else confirm) for n in numbers])
        elif service == SEQ:
            values.update(base_first=bool(card['base_first'].get()), base_rings=card['base_rings'].get().strip(),
                          continue_if_busy=bool(card['continue_if_busy'].get()),
                          caller_may_stop=bool(card['caller_may_stop'].get()),
                          locations=[(n.get().strip(), r.get().strip(), bool(c.get())) for n, r, c in card['locations']])
        return values

    def _dirty(self, service):
        card = self.cards[service]
        if not card['xml']:
            return False
        return _normalized(service, self._form(service)) != _normalized(service, read(service, card['xml']))

    def _fill(self, service, values):
        card = self.cards[service]
        for child in card['criteria_frame'].winfo_children():
            child.destroy()
        card['criteria'] = {}
        if values['criteria']:
            ctk.CTkLabel(card['criteria_frame'], text='Kryteria:', font=ctk.CTkFont(weight='bold')).pack(anchor='w')
            for name, active in values['criteria']:
                switch = ctk.CTkSwitch(card['criteria_frame'], text=name, text_color=state_colors.color(active))
                switch.configure(command=lambda s=switch: s.configure(text_color=state_colors.color(bool(s.get()))))
                switch.select() if active else switch.deselect()
                switch.pack(anchor='w', pady=2)
                card['criteria'][name] = switch
        elif service != SIM:
            ctk.CTkLabel(card['criteria_frame'], text='Brak kryteriów. Utwórz je w portalu operatora, aby usługa zaczęła działać.',
                         text_color=ACCENT_ORANGE).pack(anchor='w')
        if service == SIM:
            card['active'].select() if values['active'] else card['active'].deselect()
            card['incoming'].set(INCOMING.get(values['incoming'], values['incoming'] or list(INCOMING_LABELS)[0]))
            card['numbers'].configure(state='normal')
            card['numbers'].delete('1.0', 'end')
            card['numbers'].insert('1.0', '\n'.join(n for n, _ in values['locations']))
            flags = {c for _, c in values['locations']}
            card['confirm_loaded'] = flags == {True}
            card['confirm'].select() if card['confirm_loaded'] else card['confirm'].deselect()
            card['confirm_note'].configure(text='Numery mają różne ustawienia potwierdzenia; zmiana pola ujednolici je.' if len(flags) > 1 else '')
        elif service == SEQ:
            for switch in ('base_first', 'continue_if_busy', 'caller_may_stop'):
                card[switch].select() if values[switch] else card[switch].deselect()
            for widget, text in ((card['base_rings'], values['base_rings']),):
                widget.configure(state='normal'); widget.delete(0, 'end'); widget.insert(0, text)
            for (number, rings, confirm), (n, r, c) in zip(card['locations'], values['locations']):
                for widget, text in ((number, n), (rings, r if n else '')):
                    widget.configure(state='normal'); widget.delete(0, 'end'); widget.insert(0, text)
                confirm.select() if c else confirm.deselect()

    def _summary(self, service, values):
        active_criteria = [name for name, active in values['criteria'] if active]
        criteria = (f"aktywne kryteria: {', '.join(active_criteria)}" if active_criteria
                    else ('brak aktywnych kryteriów' if values['criteria'] else 'brak kryteriów'))
        if service == SIM:
            state = 'WŁĄCZONE' if values['active'] else 'WYŁĄCZONE'
            numbers = ', '.join(n for n, _ in values['locations']) or 'brak'
            return f'Stan w centrali: {state} | Numery: {numbers} | {criteria}', values['active']
        if service == SEQ:
            numbers = ', '.join(n for n, _, _ in values['locations'] if n) or 'brak'
            return f'Stan w centrali: {criteria} | Numery: {numbers}', bool(active_criteria) if values['criteria'] else None
        return f'Stan w centrali: {criteria}', bool(active_criteria) if values['criteria'] else None

    # ── Load and save ────────────────────────────────────────────────────
    def _credentials(self):
        u, p = self.app.get_auth_data(); target = self.app.get_target_user()
        if not all((u, p, target)):
            messagebox.showinfo('Dane konta', 'Uzupełnij dane konta i zarządzany numer, a następnie kliknij Zastosuj.')
            return None
        return u, p, target

    def load_all(self):
        if any(c['busy'] for c in self.cards.values()): return
        credentials = self._credentials()
        if not credentials: return
        if any(self._dirty(key) for key in self.cards) and not messagebox.askyesno('Odśwież ustawienia', 'Odświeżenie zastąpi niezapisane zmiany. Kontynuować?'): return
        self.refresh.configure(state='disabled')

        def load_available():
            self.refresh.configure(state='normal')
            for key in self.available_services(): self._start_load(key, credentials)
        self.check_package(then=load_available, refresh=True)

    def load(self, service):
        if self.cards[service]['busy']: return
        credentials = self._credentials()
        if not credentials: return
        if self._dirty(service) and not messagebox.askyesno('Odśwież ustawienia', 'Odświeżenie zastąpi niezapisane zmiany tej usługi. Kontynuować?'): return
        self._start_load(service, credentials)

    def _start_load(self, service, credentials):
        self._busy(service, True)
        self.cards[service]['status'].configure(text='Pobieranie ustawień…', text_color=TEXT_SECONDARY)

        def fetch():
            try:
                xml = self.api_client.get_premium_service(*credentials, service)
                self.app.after(0, self._loaded, service, xml)
            except Exception as exc:
                self.app.after(0, self._error, service, str(exc))
        WorkerThread(target=fetch, daemon=True).start()

    def _loaded(self, service, xml, expected=None):
        card = self.cards[service]
        values = read(service, xml)
        card['xml'] = xml
        self._fill(service, values)
        self._busy(service, False)
        text, state = self._summary(service, values)
        now = datetime.now(ZoneInfo('Europe/Warsaw')).strftime('%H:%M:%S')
        card['current'].configure(text=f'{text}\nOdczyt: {now}', text_color=state_colors.color(state))
        confirmed = expected is None or _normalized(service, expected) == _normalized(service, values)
        card['status'].configure(text=('Ustawienia pobrane.' if expected is None else 'Zmiany zapisane i potwierdzone odczytem.') if confirmed
                                 else 'Serwer zwrócił inne ustawienia niż żądane. Powyżej pokazano aktualny odczyt.',
                                 text_color=TEXT_SECONDARY if confirmed else ACCENT_ORANGE)

    def save(self, service):
        card = self.cards[service]
        if card['busy'] or not card['xml']: return
        values = self._form(service)
        original = card['xml']
        try:
            build(service, original, values)
        except ValueError as exc:
            if not self._dirty(service):
                card['status'].configure(text='Brak zmian do zapisania.'); return
            messagebox.showerror('Sprawdź formularz', str(exc)); return
        if not self._dirty(service):
            card['status'].configure(text='Brak zmian do zapisania.'); return
        credentials = self._credentials()
        if not credentials: return
        preview = {**values, 'criteria': list(values['criteria'].items())}
        text, _ = self._summary(service, preview)
        if not messagebox.askyesno('Zapisz usługę', f"Numer zarządzany: {credentials[2]}\nUsługa: {card['title']}\n"
                                                    f"{text.replace('Stan w centrali: ', 'Po zapisie: ')}\nZapisać?"):
            return
        self._busy(service, True)
        card['status'].configure(text='Zapisywanie i weryfikacja…', text_color=TEXT_SECONDARY)

        def update():
            try:
                xml = self.api_client.update_premium_service(*credentials, service, original, values)
                self.app.after(0, self._loaded, service, xml, values)
            except Exception as exc:
                self.app.after(0, self._error, service, str(exc))
        WorkerThread(target=update, daemon=True).start()

    def _error(self, service, error):
        card = self.cards[service]
        card['xml'] = None
        self._busy(service, False)
        card['current'].configure(text='Stan w centrali: nieznany — odśwież przed kolejną zmianą.', text_color=ACCENT_ORANGE)
        card['status'].configure(text=f'Nie udało się potwierdzić ustawień: {error}', text_color=ACCENT_RED)
