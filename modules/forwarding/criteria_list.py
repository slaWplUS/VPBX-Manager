"""One searchable list for inspecting and deleting forwarding rules."""
import json
from core.forwarding import parse_activations, service_notice
import customtkinter as ctk
from tkinter import ttk, messagebox
from core.tasks import WorkerThread
from core.theme import *
from core import status as state_colors
from core import assigned as package


def criterion_names(data):
    names = []
    def walk(obj):
        if isinstance(obj, dict):
            value = obj.get('criteriaName')
            if isinstance(value, dict):
                value = value.get('$')
            if isinstance(value, str) and value:
                names.append(value)
            for value in obj.values():
                walk(value)
        elif isinstance(obj, list):
            for value in obj:
                walk(value)
    walk(data)
    return sorted(set(names))


def value(obj, key, default='—'):
    result = obj.get(key, default) if isinstance(obj, dict) else default
    return result.get('$', default) if isinstance(result, dict) else result


class CriteriaListView(ctk.CTkFrame):
    def __init__(self, parent, app_instance, api_client):
        super().__init__(parent, fg_color=BG_APP)
        self.app, self.api_client = app_instance, api_client
        self.names, self.details = [], {}
        self.busy = False
        self.states = {}
        self.service_active = None
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(3, weight=1)
        top = ctk.CTkFrame(self, fg_color='transparent')
        top.grid(row=0, column=0, sticky='ew', padx=24, pady=(22, 16))
        top.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(top, text='Reguły przekierowania', font=ctk.CTkFont(size=26, weight='bold')).grid(row=0, column=0, sticky='w')
        ctk.CTkLabel(top, text='Ustal, dokąd i kiedy mają trafiać połączenia.', text_color=TEXT_SECONDARY).grid(row=1, column=0, sticky='w', pady=(4, 0))
        self.btn_add = ctk.CTkButton(top, text='+ Dodaj regułę', height=38, command=self.app.show_forwarding)
        self.btn_add.grid(row=0, column=1, rowspan=2, padx=(12, 0))
        service = ctk.CTkFrame(self, fg_color=BG_FRAME, border_width=1, border_color=SEP_COLOR)
        service.grid(row=1, column=0, sticky='ew', padx=24, pady=(0, 16))
        service.grid_columnconfigure(0, weight=1)
        self.service_label = ctk.CTkLabel(service, text='Przekierowania selektywne: stan nieznany', anchor='w')
        self.service_label.grid(row=0, column=0, sticky='w', padx=16, pady=(14, 4))
        self.service_switch = ctk.CTkSwitch(service, text='Usługa selektywna', state='disabled', command=self.change_service_active)
        self.service_switch.grid(row=0, column=1, padx=16, pady=(14, 4))
        ctk.CTkLabel(service, text='Steruje regułami poniżej. Przekierowania standardowe mają własne ustawienia.',
                     text_color=TEXT_SECONDARY, wraplength=620, justify='left').grid(row=1, column=0, columnspan=2, sticky='w', padx=16, pady=(0, 14))
        toolbar = ctk.CTkFrame(self, fg_color='transparent')
        toolbar.grid(row=2, column=0, sticky='ew', padx=24, pady=(0, 12))
        toolbar.grid_columnconfigure(0, weight=1)
        self.search = ctk.CTkEntry(toolbar, placeholder_text='Szukaj reguły po nazwie…', height=38)
        self.search.grid(row=0, column=0, sticky='ew', padx=(0, 10))
        self.search.bind('<KeyRelease>', lambda _: self._filter())
        self.status_filter = ctk.CTkOptionMenu(toolbar, values=['Wszystkie stany', 'Włączone', 'Wyłączone', 'Nieznane'],
                                              height=38, width=155, command=lambda _: self._filter())
        self.status_filter.grid(row=0, column=1, padx=(0, 10))
        self.btn_fetch = ctk.CTkButton(toolbar, text='Odśwież', width=100, height=38, fg_color=BTN_NEUTRAL,
                                        hover_color=BTN_NEUTRAL_H, text_color=TEXT_PRIMARY, command=self.load_criteria)
        self.btn_fetch.grid(row=0, column=2)
        # Table fonts and row height are shared by every table and set in
        # core.theme / core.typography; overriding them here would enlarge the
        # tables of all other windows (e.g. the directory picker).
        ttk.Style(self).configure('VPBX.Treeview', lightcolor=BG_FRAME, darkcolor=BG_FRAME)
        self.workspace = ctk.CTkFrame(self, fg_color='transparent')
        self.workspace.grid(row=3, column=0, sticky='nsew', padx=24)
        self.workspace.grid_columnconfigure(0, weight=1)
        self.workspace.grid_rowconfigure(0, weight=1)
        frame = ctk.CTkFrame(self.workspace, fg_color=BG_FRAME, border_width=1, border_color=SEP_COLOR)
        frame.grid(row=0, column=0, sticky='nsew')
        frame.grid_columnconfigure(0, weight=1); frame.grid_rowconfigure(0, weight=1)
        self.table = ttk.Treeview(frame, columns=('active',), show='tree headings', selectmode='extended', height=7, style='VPBX.Treeview')
        self.table.heading('#0', text='Nazwa reguły', anchor='w')
        self.table.heading('active', text='Stan reguły', anchor='w')
        self.table.column('#0', width=260, minwidth=180)
        self.table.column('active', width=130, stretch=False)
        self.table.tag_configure('even', background=ROW_A)
        self.table.tag_configure('odd', background=ROW_B)
        state_colors.setup(self.table)
        self.table.grid(row=0, column=0, sticky='nsew', padx=(1, 0), pady=1)
        scroll = ttk.Scrollbar(frame, orient='vertical', command=self.table.yview)
        scroll.grid(row=0, column=1, sticky='ns'); self.table.configure(yscrollcommand=scroll.set)
        self.table.bind('<Double-1>', lambda _: self.show_details())
        self.detail_panel = ctk.CTkFrame(self.workspace, fg_color=BG_FRAME, border_width=1, border_color=SEP_COLOR)
        self.detail_panel.grid(row=1, column=0, sticky='ew', pady=(12, 0))
        self.detail_panel.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(self.detail_panel, text='Szczegóły reguły', font=ctk.CTkFont(size=16, weight='bold')).grid(row=0, column=0, sticky='w', padx=18, pady=(16, 8))
        self.detail_label = ctk.CTkLabel(self.detail_panel, text='Zaznacz regułę i kliknij „Szczegóły” lub dwukrotnie kliknij jej nazwę.',
                                       justify='left', anchor='nw', wraplength=600, text_color=TEXT_SECONDARY)
        self.detail_label.grid(row=1, column=0, sticky='new', padx=18, pady=(0, 18))
        self._wide_details = None
        self.bind('<Configure>', self._layout_details, add='+')
        actions = ctk.CTkFrame(self, fg_color='transparent')
        actions.grid(row=4, column=0, sticky='ew', padx=24, pady=14)
        actions.grid_columnconfigure(5, weight=1)
        def action(text, command, column, danger=False):
            button = ctk.CTkButton(actions, text=text, width=96, height=36, command=command,
                                  fg_color=BG_FRAME, hover_color=BTN_NEUTRAL_H, border_width=1,
                                  border_color=SEP_COLOR, text_color=ACCENT_RED if danger else TEXT_PRIMARY)
            button.grid(row=0, column=column, padx=(0, 8))
            return button
        self.btn_details = action('Szczegóły', self.show_details, 0)
        self.btn_edit = action('Edytuj', self.edit_selected, 1)
        self.btn_enable = action('Włącz', lambda: self.set_selected_active(True), 2)
        self.btn_disable = action('Wyłącz', lambda: self.set_selected_active(False), 3)
        self.btn_delete = action('Usuń', self.delete_selected, 4, danger=True)
        self.lbl_status = ctk.CTkLabel(self, text='Kliknij Odśwież, aby pobrać reguły.', text_color=TEXT_MUTED, wraplength=700, justify='left')
        self.lbl_status.grid(row=6, column=0, sticky='w', padx=24, pady=(0, 16))

    def _layout_details(self, event=None):
        wide = self.winfo_width() >= 1050
        if wide == self._wide_details:
            return
        self._wide_details = wide
        self.detail_panel.grid_forget()
        self.detail_panel.grid(row=0 if wide else 1, column=1 if wide else 0,
                               sticky='nsew' if wide else 'ew', padx=(16, 0) if wide else 0,
                               pady=0 if wide else (12, 0))
        self.detail_panel.configure(width=300 if wide else 200)
        self.detail_label.configure(wraplength=260 if wide else 620)

    def _busy(self, busy):
        self.busy = busy
        for button in (self.btn_add, self.btn_fetch, self.btn_details, self.btn_delete, self.btn_edit, self.btn_enable, self.btn_disable):
            button.configure(state='disabled' if busy else 'normal')
        self._display_service()

    def _display_service(self):
        if getattr(self, 'not_in_package', False):
            self.service_switch.deselect()
            self.service_label.configure(text='Przekierowania selektywne: niedostępne w pakiecie abonenta', text_color=ACCENT_ORANGE)
            self.service_switch.configure(state='disabled')
            return
        self.service_switch.select() if self.service_active is True else self.service_switch.deselect()
        status = {True: 'włączone', False: 'wyłączone', None: 'stan nieznany — odśwież listę'}[self.service_active]
        self.service_label.configure(text=f'Przekierowania selektywne: {status}',
            text_color=state_colors.color(self.service_active))
        self.service_switch.configure(state='normal' if self.service_active is not None and not self.busy else 'disabled')

    def change_service_active(self):
        if self.busy or self.service_active is None:
            self._display_service(); return
        desired = bool(self.service_switch.get())
        verb = 'Włączyć' if desired else 'Wyłączyć'
        target = self.app.get_target_user()
        if not messagebox.askyesno('Usługa przekierowań selektywnych',
                f'{verb} usługę przekierowań selektywnych dla numeru {target}?\nStany poszczególnych reguł pozostaną bez zmian.'):
            self._display_service(); return
        self._busy(True)
        u, p = self.app.get_auth_data()
        def update():
            try:
                self.api_client.set_forwarding_service_active(u, p, target, desired)
                raw = self.api_client.get_selective_forward_criteria(u, p, target)
                self.app.after(0, self._service_done, desired, raw)
            except Exception as exc:
                self.app.after(0, self._service_error, str(exc))
        WorkerThread(target=update, daemon=True).start()

    def _service_done(self, expected, raw):
        self._loaded(criterion_names(json.loads(raw)), *parse_activations(raw))
        self.lbl_status.configure(text=('Stan usługi przekierowań selektywnych potwierdzony.' if self.service_active is expected
            else 'Nie potwierdzono zmiany — sprawdź stan usługi nad listą.') + service_notice(self.service_active))
        self.app.invalidate_rule_editor_state()

    def _service_error(self, error):
        self.service_active = None
        self._display_service()
        self.app.invalidate_rule_editor_state()
        self._error(error + '\nOdśwież listę, aby sprawdzić aktualny stan usługi przekierowań selektywnych.')

    def _filter(self):
        if self.table.get_children():
            self.table.delete(*self.table.get_children())
        query = self.search.get().casefold()
        selected_state = self.status_filter.get()
        desired = {'Włączone': True, 'Wyłączone': False, 'Nieznane': None}
        for index, name in enumerate(self.names):
            matches_state = selected_state == 'Wszystkie stany' or self.states.get(name) is desired.get(selected_state)
            if query in name.casefold() and matches_state:
                self.table.insert('', 'end', iid=str(index), text=name, values=(self._state_label(name),),
                                  tags=('even' if len(self.table.get_children()) % 2 == 0 else 'odd',))
                state_colors.paint(self.table, str(index), {'active': self.states.get(name)})

    def _selected(self):
        return [self.names[int(item)] for item in self.table.selection()]

    def load_criteria(self):
        if self.busy:
            return
        username, password = self.app.get_auth_data()
        target = self.app.get_target_user()
        if not all((username, password, target)):
            self.lbl_status.configure(text='Uzupełnij dane w Ustawieniach konta i kliknij Zastosuj.', text_color=ACCENT_ORANGE)
            return
        self._busy(True)
        self.lbl_status.configure(text='Pobieranie reguł…', text_color=TEXT_SECONDARY)
        def fetch():
            try:
                try:
                    assigned = self.api_client.get_assigned_services(username, password, target, refresh=True)
                except Exception:
                    assigned = None  # list unreadable: behave as before
                if not package.has(assigned, 'CallForwardingSelective'):
                    self.app.after(0, self._not_in_package); return
                raw = self.api_client.get_selective_forward_criteria(username, password, target)
                self.app.after(0, self._loaded, criterion_names(json.loads(raw)), *parse_activations(raw))
            except Exception as exc:
                self.app.after(0, self._error, str(exc))
        WorkerThread(target=fetch, daemon=True).start()

    def _loaded(self, names, service_active=None, states=None):
        self.not_in_package = False
        self.service_active, self.states = service_active, states or {}
        self.names, self.details = names, {}
        self._filter(); self._busy(False)
        self.detail_label.configure(text='Wybierz regułę, aby sprawdzić jej szczegóły.')
        self.lbl_status.configure(text=(f'Pobrano {len(names)} reguł.' if names else 'Brak reguł. Kliknij Dodaj regułę, aby utworzyć pierwszą.') + service_notice(self.service_active), text_color=TEXT_SECONDARY)

    def _not_in_package(self):
        self.service_active, self.states, self.names, self.details = None, {}, [], {}
        self.not_in_package = True
        self._filter(); self._busy(False)
        self.lbl_status.configure(text='Usługa przekierowań selektywnych nie jest przypisana w pakiecie abonenta.', text_color=ACCENT_ORANGE)

    def show_details(self):
        names = self._selected()
        if self.busy or len(names) != 1:
            return
        name = names[0]
        if name in self.details:
            self._details_loaded(name, self.details[name]); return
        self._busy(True)
        self.lbl_status.configure(text='Pobieranie szczegółów…')
        username, password = self.app.get_auth_data()
        target = self.app.get_target_user()
        def fetch():
            try:
                detail = self.api_client.get_single_criterion(username, password, target, name)
                self.app.after(0, self._details_loaded, name, detail)
            except Exception as exc:
                self.app.after(0, self._error, str(exc))
        WorkerThread(target=fetch, daemon=True).start()

    def _details_loaded(self, name, detail):
        self.details[name] = detail
        root = detail.get('CallForwardingSelectiveCriteria', detail.get('criteria', detail))
        inner = root.get('criteria', root)
        destination = {'Forward To Default Number': 'Numer domyślny',
                       'Forward To Specified Number': value(root, 'forwardToPhoneNumber'),
                       'Do not forward': 'Nie przekierowuj'}.get(value(root, 'forwardToNumberSelection'), '—')
        active = self._state_label(name)
        callers = {'Any': 'Dowolne numery', 'Specified Only': 'Wybrane numery'}.get(
            value(inner.get('criteriaFromDn', {}), 'fromDnCriteriaSelection'), '—')
        self.detail_label.configure(text=f"{name}\nAktywna: {active}   •   Przekierowanie: {destination}\nPołączenia od: {callers}\nGodziny pracy: {value(inner.get('timeSchedule', {}), 'name')}\nDni wolne: {value(inner.get('holidaySchedule', {}), 'name')}")
        self._busy(False); self.lbl_status.configure(text='Szczegóły pobrane.', text_color=TEXT_SECONDARY)

    def _state_label(self, name):
        return {True: 'Włączona', False: 'Wyłączona', None: 'Nieznany'}.get(self.states.get(name), 'Nieznany')

    def set_selected_active(self, active):
        names = self._selected()
        if self.busy or not names:
            return
        target = self.app.get_target_user()
        verb = 'Włączyć' if active else 'Wyłączyć'
        if not messagebox.askyesno('Stan reguł', f'{verb} {len(names)} reguł dla numeru {target}?'):
            return
        self._busy(True)
        u, p = self.app.get_auth_data()
        def update():
            try:
                self.api_client.set_criteria_active(u, p, target, names, active)
                raw = self.api_client.get_selective_forward_criteria(u, p, target)
                self.app.after(0, self._activation_done, names, active, raw)
            except Exception as exc:
                self.app.after(0, self._activation_error, names, str(exc))
        WorkerThread(target=update, daemon=True).start()

    def _activation_done(self, names, expected, raw):
        self._loaded(criterion_names(json.loads(raw)), *parse_activations(raw))
        missing = [name for name in names if self.states.get(name) is not expected]
        self.lbl_status.configure(text=('Nie potwierdzono stanu części reguł. Sprawdź kolumnę Stan reguły.' if missing
            else f'Potwierdzono zmianę stanu {len(names)} reguł.') + service_notice(self.service_active),
            text_color=ACCENT_ORANGE if missing or self.service_active is False else ACCENT_GREEN)
        self.app.invalidate_rule_editor_state()

    def _activation_error(self, names, error):
        for name in names:
            self.states[name] = None
        self.details.clear()
        self._filter()
        self.app.invalidate_rule_editor_state()
        self.detail_label.configure(text='Stan reguł niepewny — odśwież listę.')
        self._error(error + '\nStan jest niepewny. Odśwież listę przed kolejną zmianą.')

    def edit_selected(self):
        names = self._selected()
        if not self.busy and len(names) == 1:
            self.app.open_rule_editor(names[0])
        elif not self.busy:
            messagebox.showinfo('Wybierz regułę', 'Zaznacz jedną regułę do edycji.')

    def delete_selected(self):
        names = self._selected()
        if self.busy or not names:
            return
        target = self.app.get_target_user()
        if not messagebox.askyesno('Usuń reguły', f'Numer: {target}\nUsunąć {len(names)} reguł?\n\n' + '\n'.join(names[:15])):
            return
        self._busy(True)
        username, password = self.app.get_auth_data()
        def delete():
            deleted, errors = [], []
            for index, name in enumerate(names, 1):
                self.app.after(0, lambda i=index: self.lbl_status.configure(text=f'Usuwanie {i}/{len(names)}…'))
                try:
                    self.api_client.delete_selective_forward_criterion(username, password, target, name)
                    deleted.append(name)
                except Exception as exc:
                    errors.append(f'{name}: {exc}')
            self.app.after(0, self._deleted, deleted, errors)
        WorkerThread(target=delete, daemon=True).start()

    def _deleted(self, deleted, errors):
        self.names = [name for name in self.names if name not in deleted]
        for name in deleted:
            self.details.pop(name, None)
        self._filter(); self._busy(False)
        self.detail_label.configure(text='Wybierz regułę, aby sprawdzić jej szczegóły.')
        self.lbl_status.configure(text=f'Usunięto {len(deleted)} reguł. Błędy: {len(errors)}.', text_color=ACCENT_ORANGE if errors else ACCENT_GREEN)
        if errors:
            messagebox.showerror('Nie usunięto części reguł', '\n'.join(errors))

    def _error(self, error):
        self.service_active = None
        self._busy(False)
        self.lbl_status.configure(text='Operacja nie powiodła się. Spróbuj ponownie.', text_color=ACCENT_RED)
        messagebox.showerror('Szczegóły błędu', error)
