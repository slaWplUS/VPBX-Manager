import customtkinter as ctk
from core.config import APP_TITLE, APP_GEOMETRY
from core.api_client import VPBXClient
from core.theme import *
from core.typography import ResponsiveTypography
import core.settings as settings
from core import credentials
from core import clipboard
from core.secret_entry import SecretEntry
import queue
from tkinter import messagebox
from core.tasks import ViewContext, has_active_tasks
from core.scrolling import PageViewport, install_wheel_routing
from core.directory import directory_label
from core.windows import place_over, bring_forward
from modules.directory_picker import GroupDirectoryDialog

# Importujemy widoki modułów
from modules.schedules.ui import SchedulesView
from modules.calls.ui import CallsView
from modules.call_center.ui import CallCenterView
from modules.history.ui import HistoryView
from modules.profile.ui import ProfileView
from modules.forwarding.ui import SelectiveForwardingView
from modules.forwarding.criteria_list import CriteriaListView
from modules.forwarding.criteria_edit import CriteriaEditView
from modules.forwarding.basic_ui import BasicForwardingView
from modules.forwarding.premium_ui import RingFilterView
from modules.forwarding.schedule_create import ScheduleCreateView
from modules.forwarding.csv_import import CsvImportView
from modules.tts.ui import TtsModuleView
from modules.services.ui import UserServicesView


class App(ctk.CTk):
    def __init__(self):
        configure_theme()
        super().__init__()

        self.title(APP_TITLE)
        self.geometry(APP_GEOMETRY)
        self.minsize(1024, 600)   # minimum – elementy się nie nakładają


        # Ustawiamy kolor tła okna głównego
        self.configure(fg_color=BG_APP)

        configure_tables(self)
        clipboard.install(self)
        self.api_client = VPBXClient()
        self.generation = 0
        self.ui_queue = queue.Queue()
        self.typography = ResponsiveTypography(self)
        self.setup_main_app()
        self.after(40, self._drain_ui)
        self.protocol("WM_DELETE_WINDOW", self._close)
        install_wheel_routing(self, self.page_viewport)

    def setup_main_app(self):
        self.grid_rowconfigure(1, weight=1)
        self.grid_columnconfigure(0, weight=0)
        self.grid_columnconfigure(1, weight=1)

        # ── Sidebar nawigacyjny ───────────────────────────────────────────
        self.navigation_frame = ctk.CTkFrame(self, corner_radius=0, fg_color=BG_NAV)
        self.navigation_frame.grid(row=0, column=0, rowspan=2, sticky="nsew")
        self.navigation_frame.configure(width=216)
        self.navigation_frame.grid_propagate(False)
        self.navigation_frame.grid_rowconfigure(10, weight=1)

        # Logo / tytuł w sidebarze
        logo_frame = ctk.CTkFrame(self.navigation_frame, fg_color=BG_NAV, corner_radius=0)
        logo_frame.grid(row=0, column=0, sticky="ew", pady=(0, 4))

        ctk.CTkLabel(
            logo_frame, text="VPBX", fg_color="transparent",
            font=ctk.CTkFont(family="DejaVu Sans", size=26, weight="bold"),
            text_color="#FFFFFF"
        ).pack(padx=20, pady=(22, 0))
        ctk.CTkLabel(
            logo_frame, text="Manager centrali", fg_color="transparent",
            font=ctk.CTkFont(size=12), text_color=NAV_TEXT
        ).pack(padx=20, pady=(0, 16))

        # Separator po tytule
        ctk.CTkFrame(self.navigation_frame, height=1, fg_color=SEP_COLOR, corner_radius=0).grid(
            row=1, column=0, sticky="ew")

        # Definicja przycisków nawigacyjnych (row, text, command)
        nav_items = [
            (2, "Przekierowania", self.show_criteria_list),
            (3, "Harmonogramy", self.show_schedules),
            (4, "Połączenia", self.show_calls),
            (5, "Historia", self.show_history),
            (6, "Komunikaty głosowe", self.show_tts),
            (7, "Profil użytkownika", self.show_profile),
            (8, "Call Center", lambda: self._show_view("call_center")),
            (9, "Usługi abonenta", lambda: self._show_view("services")),
            (11, "Ustawienia konta", self.show_settings),
        ]


        self._nav_buttons = {}
        for nav_row, text, cmd in nav_items:
            btn = ctk.CTkButton(
                self.navigation_frame,
                corner_radius=8,
                height=44,
                border_spacing=12,
                text=text,
                anchor="w",
                fg_color="transparent",
                hover_color=NAV_ACTIVE,
                text_color=NAV_TEXT,
                font=ctk.CTkFont(size=13),
                command=lambda c=cmd, b=text: self._nav_click(c, b)
            )
            btn.grid(row=nav_row, column=0, sticky="ew", padx=10, pady=3)
            self._nav_buttons[text] = btn

        self.navigation_frame.grid_rowconfigure(10, weight=1)


        # ── Prawa strona ──────────────────────────────────────────────────
        self.page_viewport = PageViewport(self, BG_APP)
        self.page_viewport.grid(row=1, column=1, sticky="nsew")
        self.right_container = self.page_viewport.content
        self.right_container.grid_columnconfigure(0, weight=1)
        self.right_container.grid_rowconfigure(2, weight=1)

        context_bar = ctk.CTkFrame(self, fg_color=BG_HEADER_BAR, corner_radius=0)
        context_bar.grid(row=0, column=1, sticky="ew")
        context_bar.grid_columnconfigure(0, weight=1)
        self.context_label = ctk.CTkLabel(context_bar, text="", font=ctk.CTkFont(size=14, weight="bold"))
        self.context_label.grid(row=0, column=0, sticky="w", padx=24, pady=20)
        ctk.CTkButton(context_bar, text="Zmień numer / konto", height=36, fg_color=BTN_NEUTRAL, text_color=TEXT_PRIMARY, hover_color=BTN_NEUTRAL_H, command=self.show_settings).grid(
            row=0, column=1, padx=12, pady=10)

        # ── Górna belka autoryzacji ───────────────────────────────────────
        self.settings_window = ctk.CTkToplevel(self)
        self.settings_window.withdraw()
        # A transient window always stays above the main window instead of
        # disappearing behind it when the main window is clicked.
        self.settings_window.transient(self)
        self.settings_window.title("Ustawienia konta · VPBX")
        self.settings_window.geometry("840x560")
        self.settings_window.resizable(False, False)
        self.settings_window.protocol("WM_DELETE_WINDOW", self.settings_window.withdraw)
        self.settings_window.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(self.settings_window, text="Ustawienia konta",
                     font=ctk.CTkFont(size=22, weight="bold")).grid(row=0, column=0, sticky="w", padx=24, pady=(20, 16))
        ctk.CTkButton(self.settings_window, text="Zamknij", height=36,
                      fg_color=BTN_NEUTRAL, hover_color=BTN_NEUTRAL_H, text_color=TEXT_PRIMARY,
                      command=self.settings_window.withdraw).grid(row=2, column=0, sticky="e", padx=24, pady=16)
        # Trzy oddzielne kroki: konto → numer do zarządzania → (opcjonalnie) katalog.
        self.global_auth_frame = ctk.CTkFrame(self.settings_window, fg_color="transparent")
        self.global_auth_frame.grid(row=1, column=0, sticky="ew", padx=12, pady=(0, 4))
        self.global_auth_frame.grid_columnconfigure(0, weight=1)

        lbl_kw = dict(text_color=TEXT_SECONDARY, font=ctk.CTkFont(size=12))
        ent_kw = dict(fg_color=BG_INPUT, border_color=SEP_COLOR,
                      text_color=TEXT_PRIMARY, font=ctk.CTkFont(size=12))
        head_kw = dict(font=ctk.CTkFont(size=14, weight="bold"), text_color=TEXT_PRIMARY, anchor="w")

        def card(row):
            frame = ctk.CTkFrame(self.global_auth_frame, fg_color=BG_FRAME, corner_radius=8)
            frame.grid(row=row, column=0, sticky="ew", pady=(0, 8))
            return frame

        # 1. Konto administratora
        account = card(0)
        ctk.CTkLabel(account, text="1.  Konto administratora (login i hasło API)", **head_kw).grid(
            row=0, column=0, columnspan=5, sticky="w", padx=14, pady=(10, 2))
        ctk.CTkLabel(account, text="Login API:", **lbl_kw).grid(row=1, column=0, padx=(14, 4), pady=6)
        self.global_user_entry = ctk.CTkEntry(account, placeholder_text="Użytkownik", width=150, **ent_kw)
        self.global_user_entry.grid(row=1, column=1, padx=4, pady=6)
        ctk.CTkLabel(account, text="Hasło API:", **lbl_kw).grid(row=1, column=2, padx=(16, 4), pady=6)
        self.global_pass_entry = SecretEntry(account, placeholder_text="Hasło", show="*", width=150, **ent_kw)
        self.global_pass_entry.grid(row=1, column=3, padx=4, pady=6)
        self.btn_clear_password = ctk.CTkButton(
            account, text="Wyczyść hasło", width=110,
            fg_color=BTN_NEUTRAL, hover_color=BTN_NEUTRAL_H,
            text_color=TEXT_PRIMARY, font=ctk.CTkFont(size=12),
            command=self._clear_password)
        self.btn_clear_password.grid(row=1, column=4, padx=(8, 14), pady=6)
        self.storage_note = ctk.CTkLabel(account, text="", font=ctk.CTkFont(size=10))
        self.storage_note.grid(row=2, column=0, columnspan=5, sticky="w", padx=14, pady=(0, 8))
        self._update_storage_note()

        # 2. Numer do zarządzania — wpisywany ręcznie, jest też punktem startu katalogu grupy.
        number = card(1)
        ctk.CTkLabel(number, text="2.  Numer do zarządzania", **head_kw).grid(
            row=0, column=0, columnspan=2, sticky="w", padx=14, pady=(10, 2))
        ctk.CTkLabel(number, text="Najpierw WPISZ numer abonenta z zarządzanej centrali (np. 500600700). "
                                  "Program będzie zarządzał ustawieniami tego numeru.",
                     wraplength=780, justify="left", text_color=TEXT_PRIMARY,
                     font=ctk.CTkFont(size=12)).grid(row=1, column=0, columnspan=2, sticky="w", padx=14, pady=(0, 4))
        ctk.CTkLabel(number, text="Numer:", **lbl_kw).grid(row=2, column=0, padx=(14, 4), pady=6, sticky="w")
        self.global_target_entry = ctk.CTkEntry(number, placeholder_text="np. 500600700", width=200, **ent_kw)
        self.global_target_entry.grid(row=2, column=1, padx=4, pady=6, sticky="w")
        self.global_target_entry.bind("<KeyRelease>", lambda _e: self._target_edited())
        self.selected_target_label = ctk.CTkLabel(number, text="", wraplength=780, justify="left",
                                                  text_color=TEXT_SECONDARY, font=ctk.CTkFont(size=12))
        self.selected_target_label.grid(row=3, column=0, columnspan=2, sticky="w", padx=14, pady=(0, 4))
        actions = ctk.CTkFrame(number, fg_color="transparent")
        actions.grid(row=4, column=0, columnspan=2, sticky="ew", padx=10, pady=(0, 10))
        actions.grid_columnconfigure(2, weight=1)
        self.btn_apply = ctk.CTkButton(actions, text="Zastosuj", width=120, command=self._apply_context)
        self.btn_apply.grid(row=0, column=0, padx=4)
        self.btn_save_settings = ctk.CTkButton(
            actions, text="Zapisz dane", width=120,
            fg_color=BTN_SUCCESS, hover_color=BTN_SUCCESS_H,
            text_color="#FFFFFF", font=ctk.CTkFont(size=12),
            command=self._save_settings)
        self.btn_save_settings.grid(row=0, column=1, padx=4)
        ctk.CTkLabel(actions, text="Zastosuj — użyj konta i numeru teraz.  Zapisz dane — zapamiętaj je na kolejny start.",
                     text_color=TEXT_MUTED, font=ctk.CTkFont(size=11)).grid(row=0, column=2, sticky="w", padx=10)
        number.grid_columnconfigure(1, weight=1)

        # 3. Katalog — tylko pomoc w wyborze innego numeru, niezależna od logowania.
        directory = card(2)
        ctk.CTkLabel(directory, text="3.  Wybór numeru z katalogu grupy (opcjonalnie)", **head_kw).grid(
            row=0, column=0, sticky="w", padx=14, pady=(10, 2))
        ctk.CTkLabel(directory, text="Gdy nie pamiętasz numeru, wybierz abonenta z listy grupy. "
                                     "Najpierw wpisz numer i kliknij „Zastosuj” w kroku 2 — od tego numeru pobierany jest katalog.",
                     wraplength=560, justify="left", text_color=TEXT_SECONDARY,
                     font=ctk.CTkFont(size=12)).grid(row=1, column=0, sticky="w", padx=14, pady=(0, 10))
        ctk.CTkButton(directory, text="Wybierz z katalogu…", width=170,
                      command=self.open_directory).grid(row=0, column=1, rowspan=2, padx=14, pady=10)
        directory.grid_columnconfigure(0, weight=1)
        self._directory_dialog = None
        self._directory_selection = None


        # ── Główna ramka widoków ──────────────────────────────────────────
        self.main_frame = ctk.CTkFrame(
            self.right_container, corner_radius=0, fg_color=BG_APP)
        self.main_frame.grid(row=2, column=0, sticky="nsew", padx=0, pady=0)
        self.main_frame.grid_rowconfigure(0, weight=1)
        self.main_frame.grid_columnconfigure(0, weight=1)
        self.right_container.grid_rowconfigure(2, weight=1)

        # Wczytaj zapisane ustawienia i wypełnij pola
        self._load_settings()

        self.active_context = self._read_context()
        self._update_context_label()
        self.view_factories = {
            "schedules": SchedulesView, "schedule_create": ScheduleCreateView,
            "csv_import": CsvImportView, "forwarding": SelectiveForwardingView,
            "basic_forwarding": BasicForwardingView, "criteria_list": CriteriaListView, "criteria_edit": CriteriaEditView, "calls": CallsView,
            "history": HistoryView, "profile": ProfileView, "tts": TtsModuleView,
            "call_center": CallCenterView, "services": UserServicesView, "ring_filter": RingFilterView,
        }
        self.views = {}
        self.section_bar = ctk.CTkFrame(self.main_frame, fg_color="transparent")
        self.section_bar.grid(row=0, column=0, sticky="ew", padx=12)
        self.main_frame.grid_rowconfigure(0, weight=0)
        self.main_frame.grid_rowconfigure(1, weight=1)
        self._current_view = "criteria_list"
        self.global_auth_frame.grid_remove()
        self.show_criteria_list()
        if not all(self.active_context):
            self.show_settings()

    def _read_context(self):
        return (self.global_user_entry.get().strip(), self.global_pass_entry.get(),
                self._typed_target())

    def _typed_target(self):
        """Numer z pola bez spacji i myślników (500 600 700 -> 500600700)."""
        return "".join(self.global_target_entry.get().split()).replace("-", "")

    def _target_edited(self):
        """Ręczna zmiana numeru unieważnia wybór z katalogu i jego opis."""
        selection = self._directory_selection
        if selection and selection[0]["user_id"] != self._typed_target():
            self._directory_selection = None
        if not self._directory_selection:
            self.selected_target_label.configure(text="")

    def _update_context_label(self):
        selection = self._directory_selection
        if selection and selection[1] == self.active_context[:2] and selection[0]['user_id'] == self.active_context[2]:
            self._active_target_display = directory_label(selection[0])
        elif getattr(self, '_active_display_context', None) != self.active_context:
            self._active_target_display = self.active_context[2] or 'nie wybrano'
        self._active_display_context = self.active_context
        self.context_label.configure(text=f"Zarządzany numer: {self._active_target_display}", wraplength=520)

    def open_directory(self):
        credentials = (self.global_user_entry.get().strip(), self.global_pass_entry.get())
        owner = self._dialog_parent()
        if not all(credentials):
            messagebox.showinfo("Dane konta", "Podaj login i hasło administratora, aby pobrać katalog grupy.", parent=owner)
            return
        if self._directory_dialog is not None and self._directory_dialog.winfo_exists():
            bring_forward(self._directory_dialog)
            return
        # The directory is read "as seen by" a subscriber: the active one, else the
        # one already chosen in this window, else the login itself.
        if credentials == self.active_context[:2] and self.active_context[2]:
            anchor = self.active_context[2]
        else:
            anchor = self._typed_target() or settings.get_anchor(credentials[0])
            if not anchor:
                messagebox.showinfo("Najpierw wpisz numer",
                    "Najpierw wpisz w kroku 2 numer abonenta z zarządzanej centrali. "
                    "Od tego numeru program pobiera katalog grupy.", parent=owner)
                self.global_target_entry.focus_set()
                return
        # Owned by the settings window: it opens above it and returns focus to it.
        self._directory_dialog = GroupDirectoryDialog(self, credentials, anchor, self._select_directory_entry, owner=owner)

    def _dialog_parent(self):
        """Window that message boxes and pickers should stay above."""
        return self.settings_window if self.settings_window.winfo_viewable() else self

    def _select_directory_entry(self, entry, credentials):
        self._directory_selection = (entry, credentials)
        self.global_target_entry.delete(0, "end")
        self.global_target_entry.insert(0, entry['user_id'])
        self.selected_target_label.configure(text=f"Wybrano: {directory_label(entry)}")


    def show_settings(self):
        self.page_viewport.reset()
        self.global_auth_frame.grid()
        if self._directory_dialog is not None and self._directory_dialog.winfo_exists():
            # The picker is modal; show it instead of a window that cannot be used.
            bring_forward(self._directory_dialog)
            return
        if not self.settings_window.winfo_viewable():
            place_over(self.settings_window, self)
        bring_forward(self.settings_window)

    def _apply_context(self):
        context = self._read_context()
        selection = getattr(self, '_directory_selection', None)
        if selection and selection[1] != context[:2]:
            messagebox.showinfo("Wybierz abonenta ponownie", "Dane konta zmieniły się. Wybierz numer z katalogu aktualnego konta przed zastosowaniem.", parent=self._dialog_parent())
            return False
        if context == self.active_context:
            self._applied_note()
            return True
        if has_active_tasks():
            messagebox.showinfo("Operacja w toku", "Poczekaj na zakończenie operacji przed zmianą konta lub numeru.", parent=self._dialog_parent())
            return False
        if self.views and not messagebox.askyesno("Zmiana konta lub numeru",
                "Zmiana wyczyści pobrane dane i niezapisane formularze. Kontynuować?", parent=self._dialog_parent()):
            return False
        self.generation += 1
        self.active_context = context
        for view in self.views.values():
            view.destroy()
        self.views.clear()
        self._update_context_label()
        self._show_view(self._current_view)
        self._applied_note()
        return True

    def _applied_note(self):
        """Okno zostaje otwarte: po Zastosuj można od razu wybrać numer z katalogu."""
        target = self.active_context[2]
        self.selected_target_label.configure(
            text=f"✓ Zastosowano. Zarządzany numer: {target}" if target else "Zastosowano. Nie podano numeru do zarządzania.")

    def _drain_ui(self):
        for _ in range(200):
            try:
                generation, delay, callback, args = self.ui_queue.get_nowait()
            except queue.Empty:
                break
            if generation == self.generation:
                def deliver(g=generation, cb=callback, values=args):
                    if g == self.generation:
                        cb(*values)
                self.after(delay, deliver)
        self.after(40, self._drain_ui)

    def _close(self):
        if has_active_tasks():
            messagebox.showinfo("Operacja w toku", "Poczekaj na zakończenie operacji. Odtwarzanie możesz zatrzymać przyciskiem Stop.")
            return
        self.destroy()

    def open_rule_editor(self, name):
        self._show_view("criteria_edit")
        self.views["criteria_edit"].load_rule(name)

    def invalidate_rule_editor_state(self):
        view = self.views.get("criteria_edit")
        if view is not None:
            view.active_state = None
            view.active_switch.configure(state="disabled", text="Stan zmieniony poza formularzem — wczytaj regułę ponownie")

    def invalidate_rule_list(self):
        view = self.views.get("criteria_list")
        if view is not None:
            view.details.clear()
            view.states.clear()
            view._filter()
            view.lbl_status.configure(text="Reguła zmieniona. Odśwież listę, aby pobrać aktualne dane.")

    _VIEW_GROUPS = {
        "Call Center": [("Call Center", "call_center")], "Usługi abonenta": [("Usługi abonenta", "services")],
        "Przekierowania": [("Standardowe", "basic_forwarding"), ("Reguły selektywne", "criteria_list"), ("Dodaj regułę", "forwarding"), ("Edytuj regułę", "criteria_edit"), ("Dzwonienie i filtrowanie", "ring_filter")],
        "Harmonogramy": [("Lista", "schedules"), ("Dodaj harmonogram / wydarzenie", "schedule_create"), ("Import CSV", "csv_import")],
        "Połączenia": [("Połączenia", "calls")], "Historia": [("Historia", "history")],
        "Komunikaty głosowe": [("Komunikaty głosowe", "tts")], "Profil użytkownika": [("Profil", "profile")],
    }

    def _highlight_nav(self, label):
        # Reconfiguring a CTk button redraws it even when nothing changes.
        if getattr(self, "_active_nav", None) == label:
            return
        for nav_label in (getattr(self, "_active_nav", None), label):
            button = self._nav_buttons.get(nav_label)
            if button is not None:
                active = nav_label == label
                button.configure(fg_color=NAV_ACTIVE if active else "transparent",
                                 text_color="#FFFFFF" if active else NAV_TEXT)
        self._active_nav = label

    def _show_sections(self, label, entries, key):
        """Section buttons are built once per group and only recoloured later."""
        if not hasattr(self, "_section_buttons"):
            self._section_buttons, self._section_group, self._section_active = {}, None, None
        if len(entries) < 2:
            label = None
        if label != self._section_group:
            for _, button in self._section_buttons.get(self._section_group, []):
                button.pack_forget()
            if label is not None and label not in self._section_buttons:
                self._section_buttons[label] = [(target, ctk.CTkButton(
                    self.section_bar, text=title, height=38, width=130, text_color=TEXT_SECONDARY,
                    fg_color=BG_APP, hover_color=BTN_NEUTRAL,
                    command=lambda target=target: self._show_view(target))) for title, target in entries]
                self.typography.apply(self.section_bar)
            for _, button in self._section_buttons.get(label, []):
                button.pack(side="left", padx=4, pady=6)
            self.section_bar.grid() if label is not None else self.section_bar.grid_remove()
            self._section_group = label
        if key != self._section_active:
            for target, button in self._section_buttons.get(label, []):
                if target in (key, self._section_active):
                    active = target == key
                    button.configure(text_color="#FFFFFF" if active else TEXT_SECONDARY,
                                     fg_color=BTN_PRIMARY if active else BG_APP,
                                     hover_color=BTN_PRIMARY_H if active else BTN_NEUTRAL)
            # A button left active in a group that is now hidden.
            for group, buttons in self._section_buttons.items():
                if group != label:
                    for target, button in buttons:
                        if target == self._section_active:
                            button.configure(text_color=TEXT_SECONDARY, fg_color=BG_APP, hover_color=BTN_NEUTRAL)
            self._section_active = key

    def _show_view(self, key):
        self._current_view = key
        for label, entries in self._VIEW_GROUPS.items():
            if key in [k for _, k in entries]:
                self._highlight_nav(label)
                self._show_sections(label, entries, key)
                break
        view = self.views.get(key)
        if view is None:
            view = self.views[key] = self.view_factories[key](self.main_frame, ViewContext(self), self.api_client)
            # Scale fonts before the first paint instead of reflowing 100 ms later.
            self.typography.apply(view)
        for other in self.views.values():
            if other is not view and other.winfo_manager():
                other.grid_forget()
        if not view.winfo_manager():
            view.grid(row=1, column=0, sticky="nsew")
        self.page_viewport.reset()

    # ── Helpers nawigacji ─────────────────────────────────────────────────
    def _nav_click(self, cmd, label):
        """Podświetla aktywny przycisk nav i wywołuje komendę"""
        self._highlight_nav(label)
        cmd()

    def _update_storage_note(self):
        ok, text = credentials.status()
        self.storage_note.configure(text=text, text_color=TEXT_MUTED if ok else ACCENT_ORANGE)

    def _load_settings(self):
        """Wczytuje zapisane dane i wypełnia pola autoryzacji."""
        s = settings.load()
        if s["username"]:
            self.global_user_entry.insert(0, s["username"])
        if s["password"]:
            self.global_pass_entry.insert(0, s["password"])
        if s["target_user"]:
            self.global_target_entry.insert(0, s["target_user"])

    def _save_settings(self):
        """Zapisuje login i numer do pliku, a hasło do portfela systemowego."""
        u, p, t = self._read_context()
        stored = settings.save(u, p, t)
        self._update_storage_note()
        if stored is False:
            messagebox.showwarning("Hasło nie zostało zapamiętane",
                "Login i numer zostały zapisane. Portfel systemowy jest niedostępny, więc hasło "
                "nie zostało zapamiętane i nie trafiło do pliku. Wpisz je ponownie po uruchomieniu aplikacji.",
                parent=self._dialog_parent())
        # Krótki feedback na przycisku
        self.btn_save_settings.configure(text="✓  Zapisano", fg_color="#1e6b3a")
        self.after(2000, lambda: self.btn_save_settings.configure(
            text="Zapisz dane", fg_color=BTN_SUCCESS))

    def _clear_password(self):
        """Czyści pole hasła w UI i usuwa je z portfela systemowego."""
        if has_active_tasks():
            messagebox.showinfo("Operacja w toku", "Poczekaj na zakończenie operacji przed wyczyszczeniem hasła.", parent=self._dialog_parent())
            return
        self.global_pass_entry.delete(0, "end")
        self.generation += 1
        self.active_context = (self.active_context[0], "", self.active_context[2])
        for view in self.views.values():
            view.destroy()
        self.views.clear()
        self._show_view(self._current_view)
        u = self.global_user_entry.get()
        t = self._typed_target()
        settings.save(u, "", t)
        # Krótki feedback na przycisku
        self.btn_clear_password.configure(text="✓", fg_color="#1e6b3a")
        self.after(2000, lambda: self.btn_clear_password.configure(
            text="Wyczyść", fg_color=BTN_NEUTRAL))

    def get_auth_data(self):
        return self.active_context[:2]

    def get_target_user(self):
        return self.active_context[2]

    def show_schedules(self):
        self._show_view("schedules")

    def show_schedule_create(self):
        self._show_view("schedule_create")

    def show_csv_import(self):
        self._show_view("csv_import")

    def show_forwarding(self):
        self._show_view("forwarding")

    def show_criteria_list(self):
        self._show_view("criteria_list")

    def show_calls(self):
        self._show_view("calls")

    def show_history(self):
        self._show_view("history")

    def show_profile(self):
        self._show_view("profile")

    def show_tts(self):
        self._show_view("tts")

if __name__ == "__main__":
    app = App()
    app.mainloop()
