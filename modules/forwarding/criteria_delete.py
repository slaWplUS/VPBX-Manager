import customtkinter as ctk
from core.tasks import WorkerThread
import json
from tkinter import messagebox
from core.theme import *

class CriteriaDeleteView(ctk.CTkFrame):
    """Zakładka: Usuwanie kryteriów CallForwardingSelective"""

    def __init__(self, parent, app_instance, api_client):
        super().__init__(parent, fg_color="transparent")
        self.app = app_instance
        self.api_client = api_client
        self.criteria_names = []  # lista nazw do checkboxów
        self.check_vars = {}       # name -> BooleanVar

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        # Górna belka
        top_frame = ctk.CTkFrame(self, fg_color=BG_FRAME, corner_radius=8)
        top_frame.grid(row=0, column=0, sticky="ew", padx=12, pady=(12, 6))
        top_frame.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            top_frame, text="Usuwanie Kryteriów Przekierowania",
            font=ctk.CTkFont(size=18, weight="bold"), text_color=TEXT_PRIMARY
        ).grid(row=0, column=0, sticky="w", padx=14, pady=(14, 4))

        btn_frame = ctk.CTkFrame(top_frame, fg_color="transparent")
        btn_frame.grid(row=0, column=1, padx=10)

        self.btn_fetch = ctk.CTkButton(
            btn_frame, text="⟳  Pobierz Listę", width=140,
            fg_color=BTN_NEUTRAL, hover_color=BTN_NEUTRAL_H,
            text_color=TEXT_PRIMARY, command=self.load_criteria)
        self.btn_fetch.grid(row=0, column=0, padx=(0, 6))

        self.btn_select_all = ctk.CTkButton(
            btn_frame, text="☑  Zaznacz Wszystkie", width=170,
            fg_color="#1e3a5f", hover_color="#172d4a",
            text_color=TEXT_PRIMARY, command=self.select_all)
        self.btn_select_all.grid(row=0, column=1, padx=(0, 6))

        self.btn_deselect_all = ctk.CTkButton(
            btn_frame, text="☐  Odznacz Wszystkie", width=170,
            fg_color="#1e3a5f", hover_color="#172d4a",
            text_color=TEXT_PRIMARY, command=self.deselect_all)
        self.btn_deselect_all.grid(row=0, column=2, padx=(0, 6))

        self.btn_delete = ctk.CTkButton(
            btn_frame, text="🗑  Usuń Zaznaczone", width=170,
            fg_color=BTN_DANGER, hover_color=BTN_DANGER_H,
            text_color=TEXT_PRIMARY, command=self.delete_selected)
        self.btn_delete.grid(row=0, column=3)

        self.lbl_status = ctk.CTkLabel(
            top_frame, text="Kliknij 'Pobierz Listę' aby załadować kryteria.",
            text_color=TEXT_MUTED, font=ctk.CTkFont(size=11))
        self.lbl_status.grid(row=1, column=0, columnspan=2, sticky="w", padx=14, pady=(0, 10))

        # Obszar z checkboxami
        self.list_frame = ctk.CTkScrollableFrame(
            self, label_text="", fg_color=BG_APP, scrollbar_button_color=SEP_COLOR)
        self.list_frame.grid(row=1, column=0, sticky="nsew", padx=12, pady=(0, 12))
        self.list_frame.grid_columnconfigure(0, weight=1)

    def load_criteria(self):
        username, password = self.app.get_auth_data()
        target_user = self.app.get_target_user()
        if not username or not password or not target_user:
            self.lbl_status.configure(text="Uzupełnij dane autoryzacji w Ustawieniach konta!", text_color="red")
            return
        self.btn_fetch.configure(state="disabled", text="Pobieranie...")
        self.lbl_status.configure(text="Pobieranie listy kryteriów...", text_color="orange")
        WorkerThread(target=self._fetch_thread, args=(username, password, target_user), daemon=True).start()

    def _fetch_thread(self, username, password, target_user):
        try:
            raw = self.api_client.get_selective_forward_criteria(username, password, target_user)
            self.app.after(0, self._on_fetch_success, raw)
        except Exception as e:
            self.app.after(0, self._on_error, f"Pobieranie: {e}")

    def _on_fetch_success(self, raw_json):
        self.btn_fetch.configure(state="normal", text="Pobierz Listę")
        # Wyczyść listę
        for w in self.list_frame.winfo_children():
            w.destroy()
        self.check_vars.clear()
        self.criteria_names.clear()

        try:
            data = json.loads(raw_json)

            criteria_list = []

            def get_val(obj, key, default="—"):
                v = obj.get(key, {})
                return v.get("$", default) if isinstance(v, dict) else (str(v) if v else default)

            # Broadsoft: GET /services/CallForwardingSelective zwraca pełny obiekt usługi
            def extract_criteria(obj):
                if isinstance(obj, dict):
                    if "criteriaName" in obj:
                        criteria_list.append(obj)
                        return
                    for v in obj.values():
                        extract_criteria(v)
                elif isinstance(obj, list):
                    for item in obj:
                        extract_criteria(item)

            extract_criteria(data)

            if not criteria_list:
                ctk.CTkLabel(self.list_frame, text="Brak zdefiniowanych kryteriów.", text_color="gray").grid(row=0, column=0, pady=30)
                self.lbl_status.configure(text="Brak kryteriów do usunięcia.", text_color="orange")
                return

            for i, crit in enumerate(criteria_list):
                name = get_val(crit, "criteriaName")
                self.criteria_names.append(name)

                fwd_sel = get_val(crit, "forwardToNumberSelection", "")
                fwd_num = get_val(crit, "forwardToPhoneNumber", "")
                active = get_val(crit, "active", "false")

                subtitle_parts = [fwd_sel]
                if fwd_num and fwd_num != "—":
                    subtitle_parts.append(f"→ {fwd_num}")
                active_str = "✓ Aktywna" if active.lower() == "true" else "✗ Nieaktywna"
                subtitle_parts.append(active_str)
                subtitle = "  |  ".join(subtitle_parts)

                var = ctk.BooleanVar(value=False)
                self.check_vars[name] = var

                is_active = active.lower() == "true"
                active_text  = "✓ Aktywna"  if is_active else "✗ Nieaktywna"
                active_color = ACCENT_GREEN  if is_active else TEXT_MUTED

                # Subtitle tylko z info o przekierowaniu (bez statusu)
                fwd_parts = [p for p in [fwd_sel, f"→ {fwd_num}" if fwd_num and fwd_num != "—" else ""] if p]
                fwd_subtitle = "  ".join(fwd_parts)

                row_frame = ctk.CTkFrame(
                    self.list_frame,
                    fg_color=ROW_A if i % 2 == 0 else ROW_B,
                    corner_radius=4)
                row_frame.grid(row=i, column=0, sticky="ew", padx=4, pady=2)
                # col0=checkbox, col1=nazwa(auto), col2=status(auto), col3=fwd(stretch)
                row_frame.grid_columnconfigure(3, weight=1)

                # Mały checkbox — wyśrodkowany pionowo
                chk = ctk.CTkCheckBox(
                    row_frame, text="", variable=var,
                    checkbox_width=18, checkbox_height=18, width=18)
                chk.grid(row=0, column=0, padx=(12, 8), pady=10, sticky="ns")

                # Nazwa — w tej samej osi co checkbox
                ctk.CTkLabel(
                    row_frame, text=name,
                    font=ctk.CTkFont(size=13, weight="bold"), text_color=TEXT_PRIMARY,
                    anchor="w").grid(row=0, column=1, sticky="w", padx=(0, 0), pady=10)

                # Status — w następnej kolumnie po nazwie
                ctk.CTkLabel(
                    row_frame, text=active_text,
                    font=ctk.CTkFont(size=11), text_color=active_color,
                    anchor="w").grid(row=0, column=2, sticky="w", padx=(14, 0), pady=10)

                # Info o przekierowaniu — wypełnia resztę wiersza
                if fwd_subtitle:
                    ctk.CTkLabel(
                        row_frame, text=fwd_subtitle,
                        text_color=TEXT_MUTED, font=ctk.CTkFont(size=11),
                        anchor="w").grid(row=0, column=3, sticky="w", padx=(24, 12), pady=10)

            self.lbl_status.configure(
                text=f"Pobrano {len(criteria_list)} kryteriów. Zaznacz które chcesz usunąć.",
                text_color=ACCENT_GREEN)

        except Exception as e:
            self.lbl_status.configure(text=f"Błąd parsowania: {e}", text_color="red")

    def select_all(self):
        for var in self.check_vars.values():
            var.set(True)

    def deselect_all(self):
        for var in self.check_vars.values():
            var.set(False)

    def delete_selected(self):
        selected = [name for name, var in self.check_vars.items() if var.get()]
        if not selected:
            messagebox.showinfo("Brak zaznaczonych", "Nie zaznaczono żadnych kryteriów do usunięcia.")
            return

        confirm = messagebox.askyesno(
            "Potwierdzenie usunięcia",
            f"Czy na pewno chcesz usunąć {len(selected)} kryteriów?\n\n" + "\n".join(f"• {n}" for n in selected)
        )
        if not confirm:
            return

        username, password = self.app.get_auth_data()
        target_user = self.app.get_target_user()
        if not username or not password or not target_user:
            self.lbl_status.configure(text="Uzupełnij dane autoryzacji!", text_color="red")
            return

        self.btn_delete.configure(state="disabled", text=f"Usuwanie 0/{len(selected)}...")
        self.btn_fetch.configure(state="disabled")
        self.lbl_status.configure(text=f"Usuwanie {len(selected)} kryteriów...", text_color="orange")

        WorkerThread(
            target=self._delete_thread,
            args=(username, password, target_user, selected),
            daemon=True
        ).start()

    def _delete_thread(self, username, password, target_user, names):
        errors = []
        for i, name in enumerate(names):
            self.app.after(0, lambda i=i: self.btn_delete.configure(text=f"Usuwanie {i+1}/{len(names)}..."))
            try:
                self.api_client.delete_selective_forward_criterion(username, password, target_user, name)
            except Exception as e:
                errors.append(f"{name}: {e}")

        self.app.after(0, self._on_delete_done, len(names), errors)

    def _on_delete_done(self, total, errors):
        self.btn_delete.configure(state="normal", text="Usuń Zaznaczone")
        self.btn_fetch.configure(state="normal")
        deleted = total - len(errors)
        if not errors:
            self.lbl_status.configure(
                text=f"Pomyślnie usunięto {deleted} kryteriów.",
                text_color=ACCENT_GREEN)
        else:
            self.lbl_status.configure(
                text=f"Usunięto {deleted}/{total}. Błędy: {len(errors)}.",
                text_color=ACCENT_ORANGE)
            messagebox.showerror("Błędy podczas usuwania", "\n".join(errors))
        # Automatyczne odświeżenie listy
        self.load_criteria()

    def _on_error(self, err):
        self.btn_fetch.configure(state="normal", text="Pobierz Listę")
        self.lbl_status.configure(text=f"Błąd: {err}", text_color="red")
