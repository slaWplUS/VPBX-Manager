"""Entry for secrets (passwords, API keys) that is always masked.

CTkEntry implements its placeholder by putting the hint into the field as real
text and switching ``show`` off while the hint is displayed. If the field does
not get a focus event at the right moment (this depends on the window manager),
typing lands in that state: the secret is shown in clear text and ``get()``
does not return what was typed. A secret field therefore has no placeholder at
all, so ``show`` is never switched off behind the user's back.
"""
import customtkinter as ctk


class SecretEntry(ctk.CTkEntry):
    def __init__(self, *args, show='*', placeholder_text=None, **kwargs):
        super().__init__(*args, show=show, **kwargs)
