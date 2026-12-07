"""Date field with a calendar window.

Replaces tkcalendar.DateEntry, whose borderless drop-down did not close under
some Linux window managers, so every click opened another calendar. Here the
calendar is an ordinary dialog owned by the main window: at most one per field,
modal while open (nothing else can open a second one), closed by choosing a
day, Esc, "Anuluj" or the window's close button.

Typed text is accepted too; get() returns RRRR-MM-DD whenever the text is a
valid date ('2026-11-1' → '2026-11-01'), otherwise the text as typed.
"""
from datetime import date, datetime
from tkinter import TclError
import customtkinter as ctk
from tkcalendar import Calendar
from core.theme import *


def parse(text):
    return datetime.strptime(text.strip(), '%Y-%m-%d').date()


class DatePicker(ctk.CTkFrame):
    def __init__(self, master, value=None, mindate=None, maxdate=None, width=118, **entry_kw):
        super().__init__(master, fg_color='transparent')
        self.mindate, self.maxdate = mindate, maxdate
        self.entry = ctk.CTkEntry(self, width=width, placeholder_text='RRRR-MM-DD', **entry_kw)
        self.entry.pack(side='left')
        self.button = ctk.CTkButton(self, text='▾', width=30, fg_color=BTN_NEUTRAL, hover_color=BTN_NEUTRAL_H,
                                    text_color=TEXT_PRIMARY, font=ctk.CTkFont(family='DejaVu Sans', size=14),
                                    command=self.open)
        self.button.pack(side='left', padx=(3, 0))
        self.entry.bind('<FocusOut>', lambda _: self._normalize(), add='+')
        self.entry.bind('<Alt-Down>', lambda _: self.open(), add='+')
        self.popup = None
        if value is not None:
            self.set_date(value)

    # Entry-like interface used by the views and tests.
    def get(self):
        text = self.entry.get().strip()
        try:
            return parse(text).isoformat()
        except ValueError:
            return text

    def get_date(self):
        return parse(self.entry.get())

    def set_date(self, value):
        value = parse(value) if isinstance(value, str) else value
        self.entry.delete(0, 'end')
        self.entry.insert(0, value.isoformat())

    def delete(self, first, last=None):
        self.entry.delete(first, last)

    def insert(self, index, text):
        self.entry.insert(index, text)

    def configure(self, **kwargs):
        if 'state' in kwargs:
            state = kwargs.pop('state')
            self.entry.configure(state=state)
            self.button.configure(state=state)
        if kwargs:
            super().configure(**kwargs)

    def _normalize(self):
        text = self.entry.get().strip()
        try:
            normalized = parse(text).isoformat()
        except ValueError:
            return
        if normalized != text:
            self.set_date(normalized)

    # Calendar window.
    def open(self):
        if self.popup is not None and self.popup.winfo_exists():
            self.popup.deiconify(); self.popup.lift(); self.popup.focus_force()
            return
        try:
            current = self.get_date()
        except ValueError:
            current = None
        start = current or min(date.today(), self.maxdate or date.today())
        popup = self.popup = ctk.CTkToplevel(self)
        popup.withdraw()
        popup.title('Wybierz datę')
        popup.resizable(False, False)
        popup.transient(self.winfo_toplevel())
        popup.protocol('WM_DELETE_WINDOW', self.close)
        options = dict(selectmode='day', locale='pl_PL', firstweekday='monday', date_pattern='yyyy-mm-dd',
                       year=start.year, month=start.month, day=start.day,
                       background=BTN_PRIMARY, foreground='white', headersbackground=BG_INPUT,
                       selectbackground=BTN_PRIMARY, borderwidth=1)
        if self.mindate: options['mindate'] = self.mindate
        if self.maxdate: options['maxdate'] = self.maxdate
        self.calendar = Calendar(popup, **options)
        self.calendar.pack(padx=10, pady=(10, 6))
        if current is None:
            self.calendar.selection_clear()
        self.calendar.bind('<<CalendarSelected>>', lambda _: self._chosen())
        buttons = ctk.CTkFrame(popup, fg_color='transparent')
        buttons.pack(fill='x', padx=10, pady=(0, 10))
        today = date.today()
        if (not self.maxdate or today <= self.maxdate) and (not self.mindate or today >= self.mindate):
            ctk.CTkButton(buttons, text='Dzisiaj', width=90, command=lambda: self._chosen(today)).pack(side='left')
        ctk.CTkButton(buttons, text='Anuluj', width=90, fg_color=BTN_NEUTRAL, hover_color=BTN_NEUTRAL_H,
                      text_color=TEXT_PRIMARY, command=self.close).pack(side='right')
        popup.bind('<Escape>', lambda _: self.close())
        popup.update_idletasks()
        x = self.entry.winfo_rootx()
        y = self.entry.winfo_rooty() + self.entry.winfo_height() + 4
        width, height = popup.winfo_reqwidth(), popup.winfo_reqheight()
        x = max(0, min(x, popup.winfo_screenwidth() - width))
        if y + height > popup.winfo_screenheight():
            y = max(0, self.entry.winfo_rooty() - height - 4)
        popup.wm_geometry(f'+{x}+{y}')
        popup.deiconify()
        self._grab()

    def _grab(self, attempts=0):
        # Modal while open; some window managers accept a grab only once mapped.
        popup = self.popup
        if popup is None or not popup.winfo_exists():
            return
        try:
            if not popup.winfo_viewable():
                raise TclError('not viewable yet')
            popup.grab_set()
            popup.focus_force()
            self.calendar.focus_set()
        except TclError:
            if attempts < 20:
                popup.after(50, self._grab, attempts + 1)

    def _chosen(self, day=None):
        if day is None:
            try:
                day = self.calendar.selection_get()
            except Exception:
                day = None
        if day is not None:
            self.set_date(day)
        self.close()

    def close(self):
        popup, self.popup = self.popup, None
        if popup is None:
            return
        try:
            popup.grab_release()
        except TclError:
            pass
        try:
            popup.destroy()
        except TclError:
            pass
        try:
            self.entry.focus_set()
        except TclError:
            pass

    def destroy(self):
        self.close()
        super().destroy()
