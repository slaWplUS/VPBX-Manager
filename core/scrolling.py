"""Resizable page viewport and wheel routing for nested desktop forms."""
import tkinter as tk
from tkinter import ttk
import customtkinter as ctk


class PageViewport(ctk.CTkFrame):
    def __init__(self, master, color):
        super().__init__(master, fg_color=color, corner_radius=0)
        self.grid_rowconfigure(0, weight=1)
        self.grid_columnconfigure(0, weight=1)
        self.canvas = tk.Canvas(self, bg=color, highlightthickness=0, width=1, height=1,
                                yscrollincrement=24)
        self.canvas.grid(row=0, column=0, sticky='nsew')
        self.scrollbar = ctk.CTkScrollbar(self, command=self.canvas.yview)
        self.scrollbar.grid(row=0, column=1, sticky='ns')
        self.canvas.configure(yscrollcommand=self.scrollbar.set)
        self.content = ctk.CTkFrame(self.canvas, fg_color=color, corner_radius=0)
        self.window = self.canvas.create_window(0, 0, anchor='nw', window=self.content)
        self.canvas.bind('<Configure>', self._resize)
        self.content.bind('<Configure>', self._resize, add='+')
        self._pending_resize = None
        self._size = None
        master.bind('<Configure>', self._schedule_resize, add='+')

    def _schedule_resize(self, event=None):
        # Child layouts can change the requested height without resizing content.
        if self._pending_resize is None:
            self._pending_resize = self.after_idle(self._resize)

    def _resize(self, event=None):
        if self._pending_resize is not None:
            self.after_cancel(self._pending_resize)
            self._pending_resize = None
        width = self.canvas.winfo_width()
        height = max(self.canvas.winfo_height(), self.content.winfo_reqheight())
        if self._size == (width, height):
            return
        self._size = (width, height)
        self.canvas.itemconfigure(self.window, width=width, height=height)
        self.canvas.configure(scrollregion=(0, 0, width, height))

    def reset(self):
        self.canvas.yview_moveto(0)


def install_wheel_routing(app, viewport):
    # Run before widget/class handlers: one gesture must scroll only one surface.
    tag = f'PageWheel{id(viewport)}'

    def attach(widget):
        if tag not in widget.bindtags():
            widget.bindtags((tag,) + widget.bindtags())

    def route(event):
        widget = app.winfo_containing(event.x_root, event.y_root)
        ancestors = []
        while widget is not None:
            ancestors.append(widget)
            widget = widget.master
        if viewport not in ancestors:
            return None
        delta = (1 if event.num == 4 else -1) if event.num in (4, 5) else event.delta
        if not delta:
            return 'break'
        steps = -max(1, int(abs(delta) / 120)) if delta > 0 else max(1, int(abs(delta) / 120))
        for widget in ancestors:
            if isinstance(widget, (tk.Canvas, tk.Text, tk.Listbox, ttk.Treeview)):
                if isinstance(widget, tk.Canvas) and not widget.cget('scrollregion'):
                    continue
                first, last = widget.yview()
                if (steps < 0 and first > 0) or (steps > 0 and last < 1):
                    widget.yview_scroll(steps, 'units')
                    break
        return 'break'

    for sequence in ('<MouseWheel>', '<Button-4>', '<Button-5>'):
        app.bind_class(tag, sequence, route)
    app.bind('<Map>', lambda event: attach(event.widget), add='+')

    def attach_existing(widget):
        attach(widget)
        for child in widget.winfo_children():
            attach_existing(child)
    attach_existing(app)
