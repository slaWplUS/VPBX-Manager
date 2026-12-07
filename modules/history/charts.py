"""Responsive native Tk charts: zero baselines, exact values and keyboard access."""
import tkinter as tk
import customtkinter as ctk
from core.history_stats import summarize_calls
from core.theme import *

LABELS = [('placed', 'Wychodzące', ACCENT_GREEN), ('received', 'Przychodzące', ACCENT_BLUE),
          ('missed', 'Nieodebrane', ACCENT_RED)]


class HistoryCharts(ctk.CTkScrollableFrame):
    def __init__(self, parent):
        super().__init__(parent, fg_color=BG_APP)
        self.grid_columnconfigure(0, weight=1)
        self.stats = None
        self.selected = 0
        self.scope = ctk.CTkLabel(self, text='Pobierz historię, aby zobaczyć wykresy.', anchor='w', justify='left', wraplength=850)
        self.scope.grid(row=0, column=0, sticky='ew', padx=12, pady=12)
        self.totals = ctk.CTkLabel(self, text='', font=ctk.CTkFont(size=17, weight='bold'), anchor='w', wraplength=850)
        self.totals.grid(row=1, column=0, sticky='ew', padx=12, pady=8)
        self.trend_title = ctk.CTkLabel(self, text='Połączenia w czasie', anchor='w', font=ctk.CTkFont(size=16, weight='bold'))
        self.trend_title.grid(row=2, column=0, sticky='ew', padx=12, pady=(12, 4))
        self.trend = tk.Canvas(self, height=220, background=BG_FRAME, highlightthickness=1,
                               highlightbackground=SEP_COLOR, highlightcolor=ACCENT_BLUE, takefocus=True)
        self.trend.grid(row=3, column=0, sticky='ew', padx=12)
        self.detail = ctk.CTkLabel(self, text='Najedź na słupek lub użyj strzałek ← → po wybraniu wykresu.', anchor='w', wraplength=850)
        self.detail.grid(row=4, column=0, sticky='ew', padx=12, pady=6)
        ctk.CTkLabel(self, text='Rodzaje połączeń', anchor='w', font=ctk.CTkFont(size=16, weight='bold')).grid(row=5, column=0, sticky='ew', padx=12, pady=(12, 4))
        self.types = tk.Canvas(self, height=155, background=BG_FRAME, highlightthickness=0)
        self.types.grid(row=6, column=0, sticky='ew', padx=12, pady=(0, 12))
        self.trend.bind('<Configure>', lambda _: self.draw())
        self.types.bind('<Configure>', lambda _: self.draw())
        self.trend.bind('<Motion>', self._hover)
        self.trend.bind('<Button-1>', lambda _: self.trend.focus_set())
        self.trend.bind('<Left>', lambda _: self._move(-1))
        self.trend.bind('<Right>', lambda _: self._move(1))

    def set_data(self, records, date_range, filter_label):
        self.stats = summarize_calls(records, date_range)
        self.selected = 0
        span = f"{self.stats['start']} — {self.stats['end']}" if self.stats.get('start') else 'brak poprawnych dat'
        self.scope.configure(text=f'Zakres: {span} • Europe/Warsaw\nFiltry: {filter_label}\n'
            f'Wszystkie pobrane rekordy pasujące do filtrów, niezależnie od strony tabeli. API może ograniczać historię. '
            f'Bez poprawnej daty: {self.stats["undated"]} (pominięte tylko na osi czasu).\nSzczegóły czasu: najedź na słupek lub kliknij wykres i użyj strzałek ← →.')
        self.totals.configure(text=f"Razem: {self.stats['total']}     " + '     '.join(f'{label}: {self.stats["counts"][kind]}' for kind, label, _ in LABELS))
        step = self.stats['step']
        self.trend_title.configure(text='Połączenia w czasie — dziennie' if step == 1 else f'Połączenia w czasie — przedziały co {step} dni (ostatni może być krótszy)')
        self.draw()
        self._show_detail()

    def clear(self, message):
        self.stats = None
        self.scope.configure(text=message)
        self.totals.configure(text=''); self.detail.configure(text='')
        self.draw()

    def draw(self):
        self.trend.delete('all'); self.types.delete('all')
        if not self.stats:
            return
        bins = self.stats['bins']
        width = max(300, self.trend.winfo_width())
        for label in (self.scope, self.totals, self.detail):
            label.configure(wraplength=max(250, width - 24))
        left, right, top, bottom = 48, width - 20, 25, 175
        self.plot = (left, right)
        peak = max([b['total'] for b in bins] + [1])
        tick = max(1, (peak + 3) // 4)
        maximum = tick * 4
        for i in range(5):
            y = bottom - (bottom-top) * i / 4
            self.trend.create_line(left, y, right, y, fill=SEP_COLOR)
            self.trend.create_text(left-8, y, text=str(i*tick), anchor='e', fill=TEXT_SECONDARY)
        if bins:
            stride = max(1, (len(bins)+5)//6)
            for index, item in enumerate(bins):
                cell = (right-left)/len(bins)
                x = left + index*cell
                y = bottom - (bottom-top)*item['total']/maximum
                self.trend.create_rectangle(x+2, y, x+cell-2, bottom, fill=ACCENT_BLUE, outline=TEXT_PRIMARY if index == self.selected else '')
                if len(bins) <= 15:
                    self.trend.create_text(x+cell/2, y-9, text=str(item['total']), fill=TEXT_PRIMARY)
                if index % stride == 0:
                    self.trend.create_text(x+cell/2, bottom+18, text=item['start'][5:], fill=TEXT_SECONDARY)
            self.trend.create_text(right, 210, text='Data początku przedziału • liczba połączeń', anchor='e', fill=TEXT_SECONDARY)
        if not self.stats['total']:
            self.trend.create_text(width/2, 90, text='Brak połączeń dla wybranych filtrów', fill=TEXT_PRIMARY)
        elif not bins or self.stats['undated'] == self.stats['total']:
            self.trend.create_text(width/2, 90, text='Brak poprawnych dat — trend niedostępny', fill=TEXT_PRIMARY)
        width = max(300, self.types.winfo_width())
        maximum = max(list(self.stats['counts'].values()) + [1])
        for index, (kind, label, color) in enumerate(LABELS):
            count = self.stats['counts'][kind]; y=25+index*43
            x=150; end=x+max(0,width-285)*count/maximum
            self.types.create_text(12,y,text=label,anchor='w',fill=TEXT_PRIMARY)
            if count:
                self.types.create_rectangle(x,y-10,end,y+10,fill=color,outline='')
            percentage = f"{count/self.stats['total']:.0%}" if self.stats['total'] else '—'
            self.types.create_text(end+10,y,text=f'{count} ({percentage})',anchor='w',fill=TEXT_PRIMARY)

        # Native canvas text does not inherit the CTk font theme.
        pixels = max(10, min(12, round(self.trend.winfo_width() / 80)))
        for canvas in (self.trend, self.types):
            for item in canvas.find_all():
                if canvas.type(item) == 'text':
                    canvas.itemconfigure(item, font=('DejaVu Sans', -pixels))

    def _hover(self, event):
        if self.stats and self.stats['bins'] and hasattr(self, 'plot'):
            left, right = self.plot
            self.selected = min(len(self.stats['bins'])-1, max(0, int((event.x-left)/(right-left)*len(self.stats['bins']))))
            self._show_detail()

    def _move(self, delta):
        if self.stats and self.stats['bins']:
            self.selected = (self.selected + delta) % len(self.stats['bins'])
            self.draw(); self._show_detail()
        return 'break'

    def _show_detail(self):
        if not self.stats or not self.stats['bins']:
            self.detail.configure(text='Brak danych z poprawną datą.'); return
        item = self.stats['bins'][self.selected]
        self.detail.configure(text=f"{item['start']} — {item['end']} | Razem: {item['total']} | " +
            ' | '.join(f'{label}: {item["counts"][kind]}' for kind,label,_ in LABELS))
