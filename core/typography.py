"""Bounded font scaling; window geometry and OS DPI remain independent."""
import customtkinter as ctk
from tkinter import ttk


class ResponsiveTypography:
    def __init__(self, app):
        self.app = app
        self.pending = None
        app.bind('<Configure>', self._on_resize, add='+')
        app.bind('<Map>', lambda _: self.schedule(), add='+')

    def _on_resize(self, event):
        if event.widget is self.app:
            self.schedule()

    def schedule(self):
        if self.pending is not None:
            self.app.after_cancel(self.pending)
        self.pending = self.app.after(100, self.apply)

    def factor(self):
        # Compact at 1024px, full size at 1440px; do not grow indefinitely.
        width = self.app.winfo_width() / self.app._get_window_scaling()
        return max(.85, min(1., .85 + (width - 1024) / 416 * .15))

    def apply(self, root=None):
        """Scale fonts below ``root`` (default: whole window).

        Only values that actually differ are written. Re-applying an unchanged
        ttk font or style makes Tk recompute geometry and redraws every screen,
        including hidden ones, after each view switch.
        """
        if root is None:
            self.pending = None
        factor = self.factor()
        entry_font = ('DejaVu Sans', -max(10, round(13 * factor)))
        def visit(widget):
            if isinstance(widget, ctk.CTkBaseClass):
                try:
                    font = widget.cget('font')
                except (ValueError, AttributeError):
                    font = None
                if isinstance(font, ctk.CTkFont):
                    if not hasattr(font, '_vpbx_base_size'):
                        font._vpbx_base_size = font.cget('size')
                    base = font._vpbx_base_size
                    size = max(10, round(base * factor))
                    if font.cget('size') != size:
                        font.configure(size=size)
            if isinstance(widget, ttk.Entry) and getattr(widget, '_vpbx_font', None) != entry_font:
                widget.configure(font=entry_font)
                widget._vpbx_font = entry_font
            for child in widget.winfo_children():
                visit(child)
        visit(root or self.app)
        # ttk uses point sizes, unlike CTk's pixel sizes. Compare with the
        # style's current values, so a style changed elsewhere is corrected
        # while an unchanged one is not rewritten (that would redraw everything).
        style = ttk.Style(self.app)
        size = max(9, round(10 * factor))
        for name in ('VPBX.Treeview', 'CallCenter.Treeview'):
            wanted = {name: dict(font=('DejaVu Sans', size), rowheight=round(38 * factor)),
                      name + '.Heading': dict(font=('DejaVu Sans', size, 'bold'))}
            for target, options in wanted.items():
                current = {key: str(style.lookup(target, key)) for key in options}
                expected = {key: str(style.tk.call('concat', value)) if key == 'font' else str(value)
                            for key, value in options.items()}
                if current != expected:
                    style.configure(target, **options)
