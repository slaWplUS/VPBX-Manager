import customtkinter as ctk
from core.tasks import WorkerThread
from core.api_client import VPBXClient
from core.theme import (
    BG_APP, BG_FRAME, BG_INPUT,
    TEXT_PRIMARY, TEXT_SECONDARY, TEXT_MUTED,
    SEP_COLOR, BTN_SUCCESS, BTN_SUCCESS_H, ACCENT_GREEN, ACCENT_RED,
)


class CallsView(ctk.CTkFrame):
    """Widok modułu: Wywoływanie Połączeń (XSI Actions /calls/new)."""

    def __init__(self, master, app, api_client: VPBXClient, **kwargs):
        kwargs.setdefault("fg_color", BG_APP)
        super().__init__(master, **kwargs)
        self.app        = app
        self.api_client = api_client

        self.grid_rowconfigure(1, weight=1)
        self.grid_columnconfigure(0, weight=1)

        # ── Nagłówek ──────────────────────────────────────────────────────
        hdr = ctk.CTkFrame(self, fg_color="transparent")
        hdr.grid(row=0, column=0, sticky="ew", padx=20, pady=(20, 12))
        hdr.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            hdr, text="Połączenia",
            font=ctk.CTkFont(size=20, weight="bold"),
            text_color=TEXT_PRIMARY,
        ).grid(row=0, column=0, sticky="w", padx=20, pady=(16, 2))

        ctk.CTkLabel(
            hdr,
            text=f"Z numeru: {self.app.get_target_user() or chr(8212)}",
            font=ctk.CTkFont(size=12),
            text_color=TEXT_MUTED,
        ).grid(row=1, column=0, sticky="w", padx=20, pady=(0, 14))

        # ── Panel formularza ──────────────────────────────────────────────
        form = ctk.CTkFrame(self, fg_color=BG_FRAME, corner_radius=10)
        form.grid(row=1, column=0, sticky="nsew", padx=20, pady=(0, 20))
        form.grid_columnconfigure(1, weight=1)

        lbl_kw = dict(text_color=TEXT_SECONDARY, font=ctk.CTkFont(size=13))
        ent_kw = dict(
            fg_color=BG_INPUT, border_color=SEP_COLOR,
            text_color=TEXT_PRIMARY, font=ctk.CTkFont(size=14),
        )

        # Wiersz: numer docelowy
        ctk.CTkLabel(form, text="Do numeru:", **lbl_kw).grid(
            row=0, column=0, sticky="w", padx=(24, 12), pady=(28, 6))
        self.address_entry = ctk.CTkEntry(
            form, placeholder_text="np. 500600702 lub +48500600702",
            width=320, height=38, **ent_kw)
        self.address_entry.grid(row=0, column=1, sticky="w", padx=(0, 24), pady=(28, 6))

        # Podpowiedź
        ctk.CTkLabel(
            form,
            text="Telefon zarządzanego numeru zadzwoni najpierw do Ciebie,\n"
                 "a po odebraniu — połączy z podanym numerem docelowym.",
            font=ctk.CTkFont(size=11),
            text_color=TEXT_MUTED,
            justify="left",
        ).grid(row=1, column=0, columnspan=2, sticky="w", padx=24, pady=(0, 20))

        # Separator
        ctk.CTkFrame(form, height=1, fg_color=SEP_COLOR, corner_radius=0).grid(
            row=2, column=0, columnspan=2, sticky="ew", padx=20, pady=(0, 20))

        # Przycisk wywołania
        self.btn_call = ctk.CTkButton(
            form,
            text="Zadzwoń",
            width=200, height=44,
            font=ctk.CTkFont(size=14, weight="bold"),
            fg_color=BTN_SUCCESS, hover_color=BTN_SUCCESS_H,
            text_color="#FFFFFF",
            command=self._make_call,
        )
        self.btn_call.grid(row=3, column=0, columnspan=2, pady=(0, 24))

        # ── Panel statusu ─────────────────────────────────────────────────
        status_box = ctk.CTkFrame(form, fg_color=BG_APP, corner_radius=8, border_width=1,
                                  border_color=SEP_COLOR)
        status_box.grid(row=4, column=0, columnspan=2, sticky="ew",
                        padx=24, pady=(0, 24))
        status_box.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(status_box, text="Status:", font=ctk.CTkFont(size=11),
                     text_color=TEXT_MUTED).grid(
            row=0, column=0, sticky="w", padx=(12, 6), pady=(10, 2))
        self.lbl_status = ctk.CTkLabel(
            status_box, text="—", font=ctk.CTkFont(size=12),
            text_color=TEXT_SECONDARY, anchor="w")
        self.lbl_status.grid(row=0, column=1, sticky="w", pady=(10, 2))

        ctk.CTkLabel(status_box, text="Kod HTTP:", font=ctk.CTkFont(size=11),
                     text_color=TEXT_MUTED).grid(
            row=1, column=0, sticky="w", padx=(12, 6), pady=2)
        self.lbl_http = ctk.CTkLabel(
            status_box, text="—", font=ctk.CTkFont(size=12),
            text_color=TEXT_SECONDARY, anchor="w")
        self.lbl_http.grid(row=1, column=1, sticky="w", pady=2)

        ctk.CTkLabel(status_box, text="Odpowiedź:", font=ctk.CTkFont(size=11),
                     text_color=TEXT_MUTED).grid(
            row=2, column=0, sticky="nw", padx=(12, 6), pady=(2, 10))
        self.lbl_resp = ctk.CTkLabel(
            status_box, text="—", font=ctk.CTkFont(size=11),
            text_color=TEXT_MUTED, anchor="w", wraplength=500, justify="left")
        self.lbl_resp.grid(row=2, column=1, sticky="w", pady=(2, 10))

    # ── Logika ────────────────────────────────────────────────────────────

    def _make_call(self):
        username, password = self.app.get_auth_data()
        caller             = self.app.get_target_user()
        address            = self.address_entry.get().strip()

        # Walidacja
        if not username or not password:
            self._set_status("❌  Brak danych logowania (Ustawienia konta).", "red")
            return
        if not caller:
            self._set_status('❌  Wybierz zarządzany numer w Ustawieniach konta i kliknij Zastosuj.', "red")
            return
        if not address:
            self._set_status("❌  Podaj numer docelowy.", "red")
            return

        self.btn_call.configure(state="disabled", text="⏳  Łączenie…")
        WorkerThread(target=self._call_worker,
                     args=(username, password, caller, address), daemon=True).start()

    def _call_worker(self, username, password, caller, address):
        try:
            result = self.api_client.make_call(username, password, caller, address)
        except Exception as exc:
            result = {"ok": False, "status": None, "text": str(exc)}
        self.app.after(0, self._call_done, result, caller, address)

    def _call_done(self, result, caller, address):

        self.btn_call.configure(state="normal", text="Zadzwoń")

        if result["ok"]:
            self._set_status(
                f"✅  Połączenie zainicjowane z {caller} → {address}",
                ACCENT_GREEN,
                http_code=result["status"],
                response=result["text"] or "(brak treści — to normalne)",
            )
        else:
            self._set_status(
                f"❌  Błąd połączenia z API",
                ACCENT_RED,
                http_code=result["status"],
                response=result["text"],
            )

    def _set_status(self, msg: str, color: str, http_code: int = None, response: str = None):
        self.lbl_status.configure(text=msg, text_color=color)
        self.lbl_http.configure(
            text=str(http_code) if http_code else "—",
            text_color=color,
        )
        self.lbl_resp.configure(
            text=(response[:400] + "…") if response and len(response) > 400 else (response or "—")
        )
