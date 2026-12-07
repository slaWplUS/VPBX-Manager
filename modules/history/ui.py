import customtkinter as ctk
import json
import csv
from copy import deepcopy
from tkinter import filedialog, messagebox
from core.tasks import WorkerThread
from datetime import datetime, timedelta
from modules.date_picker import DatePicker
from zoneinfo import ZoneInfo
from modules.history.charts import HistoryCharts
from core.api_client import VPBXClient
from core.theme import *

CATEGORIES = [
    ("placed",    "Wychodzące",   ACCENT_GREEN),
    ("received",  "Przychodzące", ACCENT_BLUE),
    ("missed",    "Nieodebrane",  ACCENT_RED),
]

# Kolumny: (nagłówek, minimalna szerokość, waga rozciągania)
COL_DEFS = [
    ("Nazwa / Numer",   180, 2),
    ("Data / Godzina",  155, 0),
    ("Czas trwania",     95, 0),
    ("Przekierowane",   120, 0),
    ("Typ",              80, 0),
]


def _get(item, key, default=""):
    val = item.get(key, {})
    return val.get("$", default) if isinstance(val, dict) else (val if val else default)


def _fmt_date(ts):
    if not ts:
        return ""
    try:
        return datetime.fromtimestamp(int(ts) / 1000, ZoneInfo("Europe/Warsaw")).strftime("%Y-%m-%d  %H:%M:%S")
    except (ValueError, TypeError, OverflowError, OSError):
        try:
            parsed = datetime.fromisoformat(str(ts).replace("Z", "+00:00"))
            if parsed.tzinfo is None:
                parsed = parsed.replace(tzinfo=ZoneInfo("Europe/Warsaw"))
            return parsed.astimezone(ZoneInfo("Europe/Warsaw")).strftime("%Y-%m-%d  %H:%M:%S")
        except ValueError:
            return str(ts)


def _fmt_dur(answer_raw, release_raw, start_raw):
    ms = 0
    try:
        if answer_raw and release_raw:
            ms = int(release_raw) - int(answer_raw)
        elif start_raw and release_raw:
            ms = int(release_raw) - int(start_raw)
    except (ValueError, TypeError):
        pass
    if ms <= 0:
        return ""
    s = ms / 1000.0
    h = int(s // 3600)
    m = int((s % 3600) // 60)
    sec = s % 60
    return f"{h:02d}:{m:02d}:{sec:04.1f}"


def _strip_48(num):
    if num and num.startswith("+48"):
        return num[3:]
    return num or ""


def _parse_calls(data: dict) -> dict:
    result = {"placed": [], "received": [], "missed": []}
    enhanced = data.get("EnhancedCallLogs", {})
    for cat_key, _, _ in CATEGORIES:
        cat_data = enhanced.get(cat_key, {})
        entries  = cat_data.get("enhancedCallLogsExtendedEntry", [])
        if isinstance(entries, dict):
            entries = [entries]
        for call in entries:
            if not isinstance(call, dict):
                continue
            start   = _get(call, "startTime")
            answer  = _get(call, "answerTime")
            release = _get(call, "releaseTime")

            if cat_key == "placed":
                number = _strip_48(_get(call, "dialedNumber") or _get(call, "calledNumber"))
                date   = _fmt_date(start)
            elif cat_key == "missed":
                number = _strip_48(_get(call, "callingPresentationNumber"))
                date   = _fmt_date(release)
            else:
                number = _strip_48(_get(call, "callingPresentationNumber"))
                date   = _fmt_date(answer)

            date = _fmt_date(start or answer or release)
            name       = _get(call, "callingPresentationName") or "—"
            duration   = "" if cat_key == "missed" else _fmt_dur(answer, release, start)
            redirect   = _strip_48(_get(call, "redirectingNumber"))
            redir_type = _get(call, "redirectingReason") or _get(call, "redirectionType") or ""

            result[cat_key].append({
                "name":      name,
                "number":    number,
                "date":      date,
                "duration":  duration,
                "redirect":  redirect,
                "redir_type": redir_type,
            })
    return result


class HistoryView(ctk.CTkFrame):
    def __init__(self, master, app, api_client: VPBXClient, **kwargs):
        super().__init__(master, fg_color=BG_APP, **kwargs)
        self.app = app
        self.api_client = api_client
        self.last_data  = None
        self._page = 0
        self._parsed_source = None
        self._parsed_calls = {}
        self.loaded_range = None
        self._exporting_pdf = False

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        # ── Górna belka ───────────────────────────────────────────────────
        top = ctk.CTkFrame(self, fg_color=BG_FRAME, corner_radius=8)
        top.grid(row=0, column=0, sticky="ew", padx=12, pady=(12, 6))
        # Kolumna 3 jest elastycznym separatorem – przyciski zawsze z prawej
        top.grid_columnconfigure(7, weight=1)

        lbl_kw = dict(text_color=TEXT_SECONDARY, font=ctk.CTkFont(size=12))

        # Tytuł (col 0)
        ctk.CTkLabel(
            top, text="Historia połączeń",
            font=ctk.CTkFont(size=20, weight="bold"),
            text_color=TEXT_PRIMARY
        ).grid(row=0, column=0, sticky="w", padx=14, pady=12)

        # Od: (col 1 + 2)
        ctk.CTkLabel(top, text="Od:", **lbl_kw).grid(
            row=0, column=1, padx=(16, 4), pady=12)
        today = datetime.now(ZoneInfo("Europe/Warsaw")).date()
        # Calendar fields: the picker always yields RRRR-MM-DD; typed text is
        # still checked and normalised in _selected_range() before a request.
        self.date_from_entry = DatePicker(top, value=today - timedelta(days=7), maxdate=today)
        self.date_from_entry.grid(row=0, column=2, padx=(0, 4), pady=12)

        # -- col 3 elastyczny separator --

        # Do: (col 4 + 5)
        ctk.CTkLabel(top, text="Do:", **lbl_kw).grid(
            row=0, column=4, padx=(4, 4), pady=12)
        self.date_to_entry = DatePicker(top, value=today, maxdate=today)
        self.date_to_entry.grid(row=0, column=5, padx=(0, 16), pady=12)

        # Przyciski (col 6 = Pobierz, col 7 = ramka JSON+CSV pionowo)
        self.fetch_btn = ctk.CTkButton(
            top, text="Pobierz", width=110,
            fg_color=BTN_NEUTRAL, hover_color=BTN_NEUTRAL_H,
            text_color=TEXT_PRIMARY, command=self.load_history)
        self.fetch_btn.grid(row=0, column=6, padx=(4, 6), pady=8, sticky="ns")

        # Ramka z przyciskami eksportu (pionowo)
        export_btn_frame = ctk.CTkFrame(top, fg_color="transparent")
        export_btn_frame.grid(row=0, column=7, padx=(0, 14), pady=6, sticky="ns")

        self.btn_export_json = ctk.CTkButton(
            export_btn_frame, text="JSON", width=85, height=26, state="disabled",
            fg_color=BTN_NEUTRAL, hover_color=BTN_NEUTRAL_H,
            text_color=TEXT_MUTED, font=ctk.CTkFont(size=11),
            command=self.save_json)
        self.btn_export_json.pack(side="top", pady=(0, 3))

        self.btn_export_csv = ctk.CTkButton(
            export_btn_frame, text="CSV", width=85, height=26, state="disabled",
            fg_color=BTN_NEUTRAL, hover_color=BTN_NEUTRAL_H,
            text_color=TEXT_MUTED, font=ctk.CTkFont(size=11),
            command=self.save_csv)
        self.btn_export_csv.pack(side="top", pady=(3, 0))

        self.status_label = ctk.CTkLabel(
            top, text="", text_color=TEXT_SECONDARY,
            font=ctk.CTkFont(size=11))
        self.status_label.grid(row=1, column=0, columnspan=8, sticky="w",
                               padx=14, pady=(0, 8))

        for widget in top.grid_slaves(row=0):
            column = int(widget.grid_info()['column'])
            if column == 0:
                widget.grid_configure(row=0, columnspan=8)
            else:
                widget.grid_configure(row=1, column=column - 1)
        self.status_label.grid_configure(row=2)

        # ── Główna zawartość (tabela | JSON) ─────────────────────────────
        content = ctk.CTkFrame(self, fg_color="transparent")
        self.content = content
        content.grid(row=1, column=0, sticky="nsew", padx=12, pady=(0, 12))
        content.grid_columnconfigure(0, weight=3)   # tabela – 3/5 szerokości
        content.grid_columnconfigure(1, weight=0)   # JSON   – 2/5 szerokości
        content.grid_rowconfigure(0, weight=1)

        # ── Tabela połączeń ───────────────────────────────────────────────
        self.table_scroll = ctk.CTkScrollableFrame(
            content, label_text="", fg_color=BG_APP,
            scrollbar_button_color=SEP_COLOR)
        self.table_scroll.grid(row=0, column=0, sticky="nsew", padx=(0, 6))

        # Stałe szerokości kolumn – ustawione RAZ na kontenerze
        for col_idx, (_, minsize, weight) in enumerate(COL_DEFS):
            self.table_scroll.grid_columnconfigure(
                col_idx, minsize=minsize, weight=weight)

        self._placeholder = ctk.CTkLabel(
            self.table_scroll,
            text="Wybierz zakres dat i kliknij 'Pobierz'.",
            text_color=TEXT_MUTED)
        self._placeholder.grid(row=0, column=0, columnspan=len(COL_DEFS), pady=40)

        # ── Raw JSON ──────────────────────────────────────────────────────
        json_frame = ctk.CTkFrame(content, fg_color=BG_FRAME, corner_radius=8)
        json_frame.grid(row=1, column=0, sticky="ew", pady=(12, 0))
        json_frame.grid_columnconfigure(0, weight=1)
        json_frame.grid_rowconfigure(1, weight=1)

        ctk.CTkLabel(
            json_frame, text="Raw JSON",
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color=TEXT_SECONDARY
        ).grid(row=0, column=0, sticky="w", padx=10, pady=(8, 2))

        self.result_text = ctk.CTkTextbox(
            json_frame, fg_color=BG_APP, text_color=TEXT_SECONDARY,
            font=ctk.CTkFont(family="Courier New", size=10),
            border_color=SEP_COLOR, border_width=1, wrap="none")
        self.result_text.grid(row=1, column=0, sticky="nsew", padx=8, pady=(0, 8))

        # Keep diagnostics available without taking space from the call list.
        self.json_frame = json_frame
        json_frame.grid_remove()
        pager = ctk.CTkFrame(self, fg_color="transparent")
        pager.grid(row=2, column=0, sticky="ew", padx=12, pady=8)
        self.search_entry = ctk.CTkEntry(pager, placeholder_text="Szukaj numeru lub nazwy", width=220)
        self.search_entry.pack(side="left", padx=4)
        self.search_entry.bind("<Return>", lambda _: self._change_page(0, reset=True))
        ctk.CTkButton(pager, text="Szukaj", width=70,
                      command=lambda: self._change_page(0, reset=True)).pack(side="left", padx=4)
        self.category_menu = ctk.CTkOptionMenu(pager, values=["Wszystkie"] + [label for _, label, _ in CATEGORIES],
                      command=lambda _: self._change_page(0, reset=True), width=150)
        self.category_menu.pack(side="left", padx=4)
        self.prev_page = ctk.CTkButton(pager, text="Poprzednia", width=90, command=lambda: self._change_page(-1))
        self.prev_page.pack(side="left", padx=4)
        self.page_label = ctk.CTkLabel(pager, text="1 / 1")
        self.page_label.pack(side="left", padx=4)
        self.next_page = ctk.CTkButton(pager, text="Następna", width=90, command=lambda: self._change_page(1))
        self.next_page.pack(side="left", padx=4)
        ctk.CTkButton(pager, text="Dane techniczne", width=120, command=self._toggle_raw).pack(side="right", padx=4)

        pager_items = list(pager.winfo_children())
        for widget in pager_items:
            widget.pack_forget()
        pager.grid_columnconfigure(0, weight=1)
        for column, widget in enumerate(pager_items[:3]):
            widget.grid(row=0, column=column, sticky='ew', padx=4, pady=4)
        for column, widget in enumerate(pager_items[3:]):
            widget.grid(row=1, column=column, sticky='w', padx=4, pady=4)

        self.charts = HistoryCharts(self)
        self.charts.grid(row=1, column=0, sticky="nsew", padx=12, pady=(0, 12))
        self.charts.grid_remove()
        self.view_mode = ctk.CTkSegmentedButton(top, values=["Lista połączeń", "Wykresy"], command=self._switch_view)
        self.view_mode.set("Lista połączeń")
        self.view_mode.grid(row=3, column=0, columnspan=5, sticky="w", padx=14, pady=(0, 8))

        self.btn_export_pdf = ctk.CTkButton(top, text="Eksportuj PDF", state="disabled", command=self.save_pdf)
        self.btn_export_pdf.grid(row=3, column=6, columnspan=2, sticky="e", padx=14, pady=(0, 8))

    def _filtered_records(self):
        if self.last_data is not self._parsed_source:
            self._parsed_calls = _parse_calls(self.last_data)
            self._parsed_source = self.last_data
        query = self.search_entry.get().strip()
        category = self.category_menu.get()
        records = [(key, record) for key, label, _ in CATEGORIES
                   if category in ("Wszystkie", label)
                   for record in self._parsed_calls.get(key, [])
                   if query.casefold() in (record["name"] + " " + record["number"]).casefold()]
        return records, category, query

    def save_pdf(self):
        if self.last_data is None or self._exporting_pdf:
            return
        selected = self._selected_range()
        if not self.loaded_range or selected != self.loaded_range:
            messagebox.showinfo("Odśwież historię", "Zakres dat został zmieniony. Kliknij Pobierz, aby raport zawierał dane z wybranego zakresu.")
            return
        self._render_table(self.last_data)  # Apply a search typed but not yet submitted.
        records, category, query = self._filtered_records()
        snapshot = deepcopy(records)
        category = next((label.split('  ', 1)[-1] for _, label, _ in CATEGORIES if category == label), category)
        target = self.app.get_target_user()
        path = filedialog.asksaveasfilename(title="Eksportuj historię do PDF", defaultextension=".pdf",
            initialfile=f"historia_{selected[0]}_{selected[1]}.pdf", filetypes=[("Raport PDF", "*.pdf")])
        if not path:
            return
        self._exporting_pdf = True
        self.btn_export_pdf.configure(state="disabled", text="Zapisywanie PDF…")
        def generate():
            try:
                from core.history_pdf import export_history_pdf
                export_history_pdf(path, snapshot, selected, target, category, query)
                self.app.after(0, self._pdf_done, path, None)
            except Exception as exc:
                self.app.after(0, self._pdf_done, path, str(exc))
        WorkerThread(target=generate, daemon=True).start()

    def _pdf_done(self, path, error):
        self._exporting_pdf = False
        self.btn_export_pdf.configure(state="normal" if self.last_data is not None else "disabled", text="Eksportuj PDF")
        if error:
            messagebox.showerror("Nie zapisano PDF", error)
        else:
            messagebox.showinfo("Raport zapisany", f"Zapisano wykresy i podsumowanie:\n{path}")

    def _switch_view(self, mode):
        if mode == "Wykresy":
            self.content.grid_remove(); self.charts.grid()
        else:
            self.charts.grid_remove(); self.content.grid()

    def _toggle_raw(self):
        if self.json_frame.winfo_manager():
            self.json_frame.grid_remove()
            self.json_frame.master.grid_columnconfigure(1, weight=0)
        else:
            self.json_frame.grid()
            self.json_frame.master.grid_columnconfigure(1, weight=0)

    def _change_page(self, delta, reset=False):
        self._page = 0 if reset else max(0, self._page + delta)
        if self.last_data is not None:
            self._render_table(self.last_data)

    # ── Pobieranie ────────────────────────────────────────────────────────
    def _selected_range(self):
        """Both dates as RRRR-MM-DD, or None when invalid.

        '2026-11-1' is accepted by strptime but rejected by the PBX (HTTP 400),
        so dates are always sent in normalised form; the fields are updated too.
        """
        days = []
        for entry in (self.date_from_entry, self.date_to_entry):
            try:
                day = entry.get_date()
            except ValueError:
                return None
            entry.set_date(day)
            days.append(day)
        if days[0] > days[1]:
            return None
        return days[0].isoformat(), days[1].isoformat()

    def load_history(self):
        username, password = self.app.get_auth_data()
        target_user = self.app.get_target_user()

        if not username or not password:
            self.status_label.configure(
                text="Błąd: Podaj login i hasło API!", text_color=ACCENT_RED)
            return
        if not target_user:
            self.status_label.configure(
                text="Błąd: Podaj użytkownika!", text_color=ACCENT_RED)
            return

        selected = self._selected_range()
        if selected is None:
            self.status_label.configure(text="Wybierz daty z kalendarza (RRRR-MM-DD); początek nie może być po końcu.", text_color=ACCENT_RED)
            return
        date_from, date_to = selected
        self.last_data = None
        self.btn_export_pdf.configure(state="disabled")
        self.charts.clear("Pobieranie historii…")
        self.status_label.configure(
            text="Pobieranie... Proszę czekać", text_color=ACCENT_ORANGE)
        self.result_text.delete("1.0", "end")
        self.btn_export_json.configure(state="disabled", text_color=TEXT_MUTED)
        self.btn_export_csv.configure(state="disabled",  text_color=TEXT_MUTED)
        self.fetch_btn.configure(state="disabled")
        self._clear_table()

        WorkerThread(
            target=self._fetch_thread,
            args=(username, password, target_user, date_from, date_to),
            daemon=True
        ).start()

    def _fetch_thread(self, username, password, target_user, date_from, date_to):
        try:
            raw = self.api_client.get_call_history_raw(
                username, password, target_user, date_from, date_to)
            self.app.after(0, self._on_success, raw, (date_from, date_to))
        except Exception as e:
            self.app.after(0, self._on_error, str(e))

    def _on_success(self, history_raw, date_range=None):
        self.fetch_btn.configure(state="normal")
        self.result_text.delete("1.0", "end")
        self.result_text.insert("1.0", history_raw)

        try:
            self.last_data = json.loads(history_raw)
            self.loaded_range = date_range
            self._page = 0
            self.btn_export_json.configure(
                state="normal", fg_color=BTN_NEUTRAL, text_color=TEXT_PRIMARY)
            self.btn_export_csv.configure(
                state="normal", fg_color=BTN_NEUTRAL, text_color=TEXT_PRIMARY)
            self._render_table(self.last_data)
            self.btn_export_pdf.configure(state="disabled" if self._exporting_pdf else "normal")
        except json.JSONDecodeError:
            self.charts.clear("Odpowiedź serwera nie zawiera poprawnej historii. Ponów pobieranie.")
            self.status_label.configure(
                text="Pobrano, ale serwer nie zwrócił poprawnego JSON.",
                text_color=ACCENT_ORANGE)

    def _on_error(self, error_msg):
        self.charts.clear("Nie udało się pobrać historii. Ponów pobieranie.")
        self.fetch_btn.configure(state="normal")
        self.status_label.configure(
            text=f"Błąd komunikacji: {error_msg[:120]}", text_color=ACCENT_RED)

    # ── Renderowanie tabeli (płaski grid w table_scroll) ─────────────────
    def _clear_table(self):
        for w in self.table_scroll.winfo_children():
            w.destroy()

    def _render_table(self, data: dict):
        self._clear_table()
        # The same filter function feeds the table, charts and PDF report.
        filtered, category, query = self._filtered_records()
        self.charts.set_data(filtered, self.loaded_range, f"{category}; szukaj: {query or chr(8212)}")
        count = len(filtered)
        pages = max(1, (count + 99) // 100)
        self._page = min(self._page, pages - 1)
        calls_by_cat = {key: [] for key, _, _ in CATEGORIES}
        for key, record in filtered[self._page * 100:(self._page + 1) * 100]:
            calls_by_cat[key].append(record)
        self.page_label.configure(text=f"{self._page + 1} / {pages}")
        self.prev_page.configure(state="normal" if self._page else "disabled")
        self.next_page.configure(state="normal" if self._page + 1 < pages else "disabled")
        r = 0          # globalny indeks wiersza w table_scroll
        total = 0
        num_cols = len(COL_DEFS)

        for cat_key, cat_label, cat_color in CATEGORIES:
            records = calls_by_cat.get(cat_key, [])
            total  += len(records)

            # ── Nagłówek sekcji ──────────────────────────────────────────
            sec = ctk.CTkFrame(
                self.table_scroll, fg_color=BG_FRAME, corner_radius=6)
            sec.grid(row=r, column=0, columnspan=num_cols,
                     sticky="ew", padx=2, pady=(12 if r > 0 else 2, 2))
            sec.grid_columnconfigure(0, weight=1)

            ctk.CTkLabel(
                sec, text=cat_label,
                font=ctk.CTkFont(size=12, weight="bold"),
                text_color=cat_color, anchor="w"
            ).grid(row=0, column=0, sticky="w", padx=12, pady=5)
            ctk.CTkLabel(
                sec, text=f"{len(records)} rekordów",
                font=ctk.CTkFont(size=11), text_color=TEXT_MUTED
            ).grid(row=0, column=1, sticky="e", padx=12, pady=5)
            r += 1

            if not records:
                ctk.CTkLabel(
                    self.table_scroll, text="  Brak rekordów.",
                    text_color=TEXT_MUTED, font=ctk.CTkFont(size=11)
                ).grid(row=r, column=0, columnspan=num_cols,
                       sticky="w", padx=16, pady=4)
                r += 1
                continue

            # ── Nagłówki kolumn ──────────────────────────────────────────
            hdr = ctk.CTkFrame(
                self.table_scroll, fg_color=BTN_NEUTRAL, corner_radius=0)
            hdr.grid(row=r, column=0, columnspan=num_cols,
                     sticky="ew", padx=2, pady=(0, 0))
            for ci, (htext, minsize, weight) in enumerate(COL_DEFS):
                hdr.grid_columnconfigure(ci, minsize=minsize, weight=weight)
                ctk.CTkLabel(
                    hdr, text=htext,
                    font=ctk.CTkFont(size=11, weight="bold"),
                    text_color=TEXT_SECONDARY, anchor="w"
                ).grid(row=0, column=ci,
                       padx=(10 if ci == 0 else 4, 4),
                       pady=5, sticky="w")
            r += 1

            # ── Wiersze danych ────────────────────────────────────────────
            for i, rec in enumerate(records):
                bg = ROW_A if i % 2 == 0 else ROW_B

                # Jeden Frame per wiersz, z TYMI SAMYMI minsize co hdr
                row_f = ctk.CTkFrame(
                    self.table_scroll, fg_color=bg, corner_radius=0)
                row_f.grid(row=r, column=0, columnspan=num_cols,
                           sticky="ew", padx=2, pady=0)
                for ci, (_, minsize, weight) in enumerate(COL_DEFS):
                    row_f.grid_columnconfigure(ci, minsize=minsize, weight=weight)

                # Col 0 – Nazwa + numer (dwuwierszowo)
                cell0 = ctk.CTkFrame(row_f, fg_color="transparent")
                cell0.grid(row=0, column=0, sticky="w",
                           padx=(10, 4), pady=(3, 3))
                ctk.CTkLabel(
                    cell0,
                    text=(rec["name"] if rec["name"] != "—" else rec["number"]), width=160, wraplength=160, justify="left",
                    font=ctk.CTkFont(size=12),
                    text_color=TEXT_PRIMARY, anchor="w"
                ).pack(fill="x", side="top")
                if rec["name"] != "—" and rec["number"]:
                    ctk.CTkLabel(
                        cell0, text=rec["number"],
                        font=ctk.CTkFont(size=10),
                        text_color=TEXT_SECONDARY, anchor="w"
                    ).pack(fill="x", side="top")

                # Col 1 – Data
                ctk.CTkLabel(
                    row_f, text=rec["date"],
                    font=ctk.CTkFont(size=11),
                    text_color=TEXT_SECONDARY, anchor="w"
                ).grid(row=0, column=1, padx=4, pady=6, sticky="w")

                # Col 2 – Czas trwania
                dur_color = ACCENT_GREEN if rec["duration"] else TEXT_MUTED
                ctk.CTkLabel(
                    row_f,
                    text=rec["duration"] if rec["duration"] else "—",
                    font=ctk.CTkFont(size=11),
                    text_color=dur_color, anchor="center"
                ).grid(row=0, column=2, padx=4, pady=6, sticky="w")

                # Col 3 – Przekierowane
                ctk.CTkLabel(
                    row_f,
                    text=rec["redirect"] if rec["redirect"] else "—", width=100, wraplength=100, justify="left",
                    font=ctk.CTkFont(size=11),
                    text_color=TEXT_SECONDARY if rec["redirect"] else TEXT_MUTED,
                    anchor="w"
                ).grid(row=0, column=3, padx=4, pady=6, sticky="w")

                # Col 4 – Typ
                ctk.CTkLabel(
                    row_f,
                    text=rec["redir_type"] if rec["redir_type"] else "—", width=70, wraplength=70, justify="left",
                    font=ctk.CTkFont(size=10),
                    text_color=TEXT_MUTED, anchor="w"
                ).grid(row=0, column=4, padx=4, pady=6, sticky="w")

                r += 1

        self.status_label.configure(
            text=f"Wyświetlono {total} z {count} pasujących połączeń. Eksport obejmuje cały pobrany zakres.",
            text_color=ACCENT_GREEN)

    # ── Eksport JSON (niezmieniony) ───────────────────────────────────────
    def save_json(self):
        if not self.last_data:
            return
        file_path = ctk.filedialog.asksaveasfilename(
            defaultextension=".json",
            filetypes=[("JSON files", "*.json"), ("All files", "*.*")],
            title="Zapisz historię jako JSON"
        )
        if file_path:
            try:
                with open(file_path, "w", encoding="utf-8") as f:
                    json.dump(self.last_data, f, indent=4, ensure_ascii=False)
                self.status_label.configure(
                    text=f"Zapisano do {file_path}", text_color=ACCENT_GREEN)
            except Exception as e:
                self.status_label.configure(
                    text=f"Błąd zapisu JSON: {e}", text_color=ACCENT_RED)

    # ── Eksport CSV (niezmieniony) ────────────────────────────────────────
    def save_csv(self):
        if not self.last_data:
            return
        file_path = ctk.filedialog.asksaveasfilename(
            defaultextension=".csv",
            filetypes=[("CSV files", "*.csv"), ("All files", "*.*")],
            title="Zapisz historię jako CSV"
        )
        if file_path:
            try:
                calls = []
                enhanced_logs = self.last_data.get("EnhancedCallLogs", {})
                categories = {
                    "placed":   "Wychodzące",
                    "received": "Przychodzące",
                    "missed":   "Nieodebrane"
                }
                for cat_key, cat_pl in categories.items():
                    cat_data = enhanced_logs.get(cat_key, {})
                    entries  = cat_data.get("enhancedCallLogsExtendedEntry", [])
                    if isinstance(entries, dict):
                        entries = [entries]
                    for call in entries:
                        if not isinstance(call, dict):
                            continue

                        start   = _get(call, "startTime")
                        answer  = _get(call, "answerTime")
                        release = _get(call, "releaseTime")

                        if cat_key == "placed":
                            number = _strip_48(_get(call, "dialedNumber") or _get(call, "calledNumber"))
                            date   = _fmt_date(start)
                        elif cat_key == "missed":
                            number = _strip_48(_get(call, "callingPresentationNumber"))
                            date   = _fmt_date(release)
                        else:
                            number = _strip_48(_get(call, "callingPresentationNumber"))
                            date   = _fmt_date(answer)

                        name     = _get(call, "callingPresentationName") or "-"
                        duration = "" if cat_key == "missed" else _fmt_dur(answer, release, start)
                        redirect = _strip_48(_get(call, "redirectingNumber"))

                        calls.append({
                            "Kategoria":            cat_pl,
                            "Nazwa":                name,
                            "Numer telefonu":       number,
                            "Data":                 date,
                            "Czas trwania":         duration,
                            "Wychodzące DNIS":      "",
                            "Przekierowane na":     redirect,
                            "Typ przekierowania":   "",
                            "Klasa przekierowania": ""
                        })

                calls.sort(key=lambda x: x["Data"], reverse=True)

                with open(file_path, "w", newline="", encoding="utf-8-sig") as f:
                    if not calls:
                        f.write("Brak połączeń\n")
                    else:
                        writer = csv.DictWriter(
                            f, fieldnames=calls[0].keys(), delimiter=";")
                        writer.writeheader()
                        writer.writerows(calls)

                self.status_label.configure(
                    text=f"Zapisano do {file_path}", text_color=ACCENT_GREEN)
            except Exception as e:
                self.status_label.configure(
                    text=f"Błąd zapisu CSV: {e}", text_color=ACCENT_RED)
