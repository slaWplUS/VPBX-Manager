"""Load and update one existing forwarding rule using its original XML."""
import json
import re
import xml.etree.ElementTree as ET
import customtkinter as ctk
from tkinter import messagebox
from core.forwarding import read_criterion, update_criterion_xml, parse_activations, service_notice
from core.tasks import WorkerThread
from core.theme import *
from core import status as state_colors
from modules.forwarding.ui import SelectiveForwardingView
from modules.forwarding.criteria_list import criterion_names


class CriteriaEditView(SelectiveForwardingView):
    def __init__(self, parent, app_instance, api_client):
        super().__init__(parent, app_instance, api_client)
        self.original_xml = None
        self.original_name = None
        self.active_state = None
        self.service_active = None
        self.busy = False
        self._sched_time_map = {}
        self._sched_holiday_map = {}
        self.grid_rowconfigure(0, weight=0)
        self.grid_rowconfigure(1, weight=1)
        self.scroll_frame.grid(row=1, column=0)
        top = ctk.CTkFrame(self, fg_color=BG_FRAME)
        top.grid(row=0, column=0, sticky='ew', padx=12, pady=8)
        top.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(top, text='Edytuj regułę').grid(row=0, column=0, padx=12, pady=12)
        self.rule_menu = ctk.CTkComboBox(top, values=[''], width=280)
        self.rule_menu.grid(row=0, column=1, sticky='ew', padx=8)
        self.btn_list = ctk.CTkButton(top, text='Pobierz listę', width=110, command=self.load_rules)
        self.btn_list.grid(row=0, column=2, padx=8)
        self.btn_load = ctk.CTkButton(top, text='Wczytaj regułę', width=120, command=self.load_rule)
        self.btn_load.grid(row=0, column=3, padx=8)
        self.active_switch = ctk.CTkSwitch(top, text='Wczytaj regułę, aby zmienić jej stan',
                                          state='disabled', command=self.change_active)
        self.active_switch.grid(row=1, column=0, columnspan=4, sticky='w', padx=12, pady=(0, 10))
        self.entry_name.configure(state='disabled')
        self.btn_save.configure(text='Zapisz zmiany reguły', state='disabled')
        self.numbers_text = ctk.CTkTextbox(self.btn_import.master, height=90)
        self.numbers_text.grid(row=6, column=0, sticky='ew', padx=30, pady=8)
        ctk.CTkLabel(self.btn_import.master, text='Numery źródłowe: jeden w wierszu, maksymalnie 12.',
                     text_color=TEXT_MUTED).grid(row=7, column=0, sticky='w', padx=30, pady=4)
        self.lbl_status.configure(wraplength=850, text='Wybierz i wczytaj regułę. Przełącznik stanu zapisuje zmianę od razu; pozostałe pola przyciskiem Zapisz.')

    def _set_busy(self, busy):
        self.busy = busy
        for button in (self.btn_list, self.btn_load, self.btn_fetch, self.btn_import):
            button.configure(state='disabled' if busy else 'normal')
        self.btn_save.configure(state='normal' if self.original_xml and not busy else 'disabled')
        self.active_switch.configure(state='normal' if self.original_xml and self.active_state is not None and not busy else 'disabled')

    def load_rules(self):
        if self.busy:
            return
        u, p = self.app.get_auth_data(); target = self.app.get_target_user()
        if not all((u, p, target)):
            self._edit_error('Uzupełnij i zastosuj dane konta.'); return
        self._set_busy(True)
        def fetch():
            try:
                names = criterion_names(json.loads(self.api_client.get_selective_forward_criteria(u, p, target)))
                self.app.after(0, self._rules_loaded, names)
            except Exception as exc:
                self.app.after(0, self._edit_error, str(exc))
        WorkerThread(target=fetch, daemon=True).start()

    def _rules_loaded(self, names):
        self.rule_menu.configure(values=names or [''])
        self.rule_menu.set(names[0] if names else '')
        self._set_busy(False)
        self.lbl_status.configure(text=f'Pobrano {len(names)} reguł. Wybierz regułę i kliknij Wczytaj.', text_color=TEXT_SECONDARY)

    def load_rule(self, name=None):
        if self.busy:
            return
        name = name or self.rule_menu.get().strip()
        if not name:
            return
        if self.original_xml and not messagebox.askyesno('Wczytaj regułę', 'Wczytanie zastąpi niezapisane zmiany formularza. Kontynuować?'):
            return
        u, p = self.app.get_auth_data(); target = self.app.get_target_user()
        self.original_xml = None
        self._set_busy(True)
        self.lbl_status.configure(text='Pobieranie reguły i harmonogramów…', text_color=TEXT_SECONDARY)
        def fetch():
            try:
                xml = self.api_client.get_criterion_xml(u, p, target, name)
                values = read_criterion(xml)
                if values['name'] != name:
                    raise ValueError('Odpowiedź dotyczy innej reguły.')
                schedules = self.api_client.get_schedules(u, p, target)
                service, states = parse_activations(self.api_client.get_selective_forward_criteria(u, p, target))
                self.app.after(0, self._rule_loaded, name, xml, values, schedules, service, states.get(name))
            except Exception as exc:
                self.app.after(0, self._edit_error, str(exc))
        WorkerThread(target=fetch, daemon=True).start()

    def _rule_loaded(self, name, xml, values, schedules, service=None, active=None):
        self._on_fetch_success(schedules)
        self.original_xml, self.original_name = xml, name
        self.service_active, self.active_state = service, active
        self._display_active()
        self.rule_menu.set(name)
        self.entry_name.configure(state='normal')
        self.entry_name.delete(0, 'end'); self.entry_name.insert(0, name)
        self.entry_name.configure(state='disabled')
        self.var_fwd.set('Do Not Forward' if values['forwarding'] == 'Do not forward' else values['forwarding'])
        self.entry_fwd_num.delete(0, 'end'); self.entry_fwd_num.insert(0, values['number'])
        self.var_from.set(values['source'])
        for widget, checked in ((self.chk_anon, values['anonymous']), (self.chk_unavail, values['unavailable'])):
            widget.select() if checked else widget.deselect()
        self.loaded_numbers = values['numbers']
        self._show_numbers()
        for field, menu, mapping in (('time', self.combo_time, self._sched_time_map),
                                     ('holiday', self.combo_holiday, self._sched_holiday_map)):
            selection = values[field]
            if selection:
                level, sched_name = selection
                prefix = 'G' if level == 'Group' else 'U'
                label = f'[{prefix}] {sched_name}'
                mapping[label] = (prefix, sched_name)
                menu.configure(values=['Brak'] + sorted(mapping))
                menu.set(label)
            else:
                menu.set('Brak')
        self._set_busy(False)
        self.lbl_status.configure(text=f'Edytujesz: {name}. Zapis dotyczy numeru {self.app.get_target_user()}.', text_color=TEXT_SECONDARY)

    def _display_active(self):
        self.active_switch.select() if self.active_state is True else self.active_switch.deselect()
        text = {True: 'Reguła włączona', False: 'Reguła wyłączona', None: 'Stan nieznany — wczytaj regułę ponownie'}[self.active_state]
        self.active_switch.configure(text=text + ' (zmiana zapisywana od razu)', text_color=state_colors.color(self.active_state))

    def change_active(self):
        if self.busy or not self.original_xml or self.active_state is None:
            self._display_active()
            return
        desired = bool(self.active_switch.get())
        name = self.original_name
        target = self.app.get_target_user()
        verb = 'Włączyć' if desired else 'Wyłączyć'
        if not messagebox.askyesno('Stan reguły', f'{verb} regułę {name} dla numeru {target}?\nPozostałe pola formularza nie zostaną zapisane.'):
            self._display_active()
            return
        self._set_busy(True)
        u, p = self.app.get_auth_data()
        def update():
            try:
                self.api_client.set_criteria_active(u, p, target, [name], desired)
                raw = self.api_client.get_selective_forward_criteria(u, p, target)
                service, states = parse_activations(raw)
                self.app.after(0, self._active_done, service, states.get(name), desired)
            except Exception as exc:
                self.app.after(0, self._active_error, str(exc))
        WorkerThread(target=update, daemon=True).start()

    def _active_done(self, service, actual, expected):
        self.service_active, self.active_state = service, actual
        self._display_active(); self._set_busy(False)
        self.lbl_status.configure(text=('Stan reguły potwierdzony.' if actual is expected else 'Nie potwierdzono oczekiwanego stanu reguły.')
                                  + service_notice(service), text_color=ACCENT_GREEN if actual is expected and service is not False else ACCENT_ORANGE)
        self.app.invalidate_rule_list()

    def _active_error(self, error):
        self.active_state = None
        self._display_active(); self._set_busy(False)
        self.app.invalidate_rule_list()
        messagebox.showerror('Stan reguły niepewny', error + '\nWczytaj regułę ponownie przed kolejną zmianą stanu.')

    def _show_numbers(self):
        self.numbers_text.delete('1.0', 'end')
        self.numbers_text.insert('1.0', '\n'.join(self.loaded_numbers))
        self.lbl_import_status.configure(text=f'Numery: {len(self.loaded_numbers)}')

    def import_csv(self):
        super().import_csv()
        self._show_numbers()

    def load_schedules(self):
        if not self.busy:
            if not all((*self.app.get_auth_data(), self.app.get_target_user())):
                self._edit_error('Uzupełnij i zastosuj dane konta.')
                return
            self._set_busy(True)
            super().load_schedules()

    def _on_fetch_success(self, raw):
        retained = [(self.combo_time, dict(getattr(self, '_sched_time_map', {})), self.combo_time.get()),
                    (self.combo_holiday, dict(getattr(self, '_sched_holiday_map', {})), self.combo_holiday.get())]
        super()._on_fetch_success(raw)
        for (menu, previous, selected), mapping in zip(retained, (self._sched_time_map, self._sched_holiday_map)):
            if selected in previous and selected not in mapping:
                mapping[selected] = previous[selected]
                menu.configure(values=['Brak'] + sorted(mapping))
                menu.set(selected)
        self._set_busy(False)

    def _on_fetch_error(self, error):
        self._set_busy(False)
        super()._on_fetch_error(error)

    def add_criteria(self):
        if self.busy or not self.original_xml:
            return
        def schedule(menu, mapping):
            label = menu.get()
            if label == 'Brak':
                return None
            prefix, name = mapping[label]
            return ('Group' if prefix == 'G' else 'User', name)
        try:
            values = dict(forwarding=self.var_fwd.get().replace('Do Not Forward', 'Do not forward'),
                number=self.entry_fwd_num.get().strip(), source=self.var_from.get(),
                anonymous=bool(self.chk_anon.get()), unavailable=bool(self.chk_unavail.get()),
                numbers=re.split(r'[\n;,]+', self.numbers_text.get('1.0', 'end')),
                time=schedule(self.combo_time, self._sched_time_map),
                holiday=schedule(self.combo_holiday, self._sched_holiday_map))
            update_criterion_xml(self.original_xml, values)
        except (ValueError, KeyError) as exc:
            messagebox.showerror('Sprawdź formularz', str(exc)); return
        name, original = self.original_name, self.original_xml
        target = self.app.get_target_user()
        if not messagebox.askyesno('Zapisz zmiany', f'Numer: {target}\nReguła: {name}\nZapisać zmiany tej reguły?'):
            return
        self._set_busy(True)
        u, p = self.app.get_auth_data()
        def save():
            try:
                current = self.api_client.get_criterion_xml(u, p, target, name)
                if ET.canonicalize(current, strip_text=True) != ET.canonicalize(original, strip_text=True):
                    raise ValueError('Reguła została zmieniona w centrali. Wczytaj ją ponownie przed zapisem.')
                self.api_client.update_selective_forward_criterion(u, p, target, name, original, values)
                self.app.after(0, self._saved)
            except Exception as exc:
                self.app.after(0, self._save_error, str(exc))
        WorkerThread(target=save, daemon=True).start()

    def _saved(self):
        self.original_xml = None
        self._set_busy(False)
        self.lbl_status.configure(text='Zmiany zapisane. Wczytaj regułę ponownie, aby kontynuować edycję.', text_color=ACCENT_GREEN)
        self.app.invalidate_rule_list()

    def _save_error(self, error):
        self.original_xml = None
        self._edit_error(error + '\nPrzed kolejnym zapisem wczytaj aktualną regułę z centrali.')

    def _edit_error(self, error):
        self._set_busy(False)
        self.lbl_status.configure(text='Operacja nie powiodła się. Sprawdź szczegóły i ponów odczyt.', text_color=ACCENT_RED)
        messagebox.showerror('Edycja reguły', error)
