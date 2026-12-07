"""Searchable group subscriber picker. No changes are sent to the PBX."""
import customtkinter as ctk
from tkinter import ttk, messagebox, TclError
from core.directory import search_directory
from core.tasks import WorkerThread, ViewContext
from core.theme import *
from core.windows import place_over, bring_forward
import core.settings as settings


class GroupDirectoryDialog(ctk.CTkToplevel):
    def __init__(self, app, credentials, anchor_user, on_select, owner=None):
        super().__init__(app)
        self.app=app; self.dispatch=ViewContext(app)
        # The window this picker was opened from: it stays above it and gives
        # focus back to it, so neither ends up behind the main window.
        self.owner=owner if owner is not None else app
        self.credentials=credentials; self.anchor_user=anchor_user; self.on_select=on_select
        self.entries=[]; self.visible=[]; self.busy=False
        self.title('Wybierz zarządzany numer z katalogu grupy')
        self.geometry('880x560'); self.minsize(640,420)
        self.transient(self.owner)
        place_over(self,self.owner)
        self.grid_columnconfigure(0,weight=1); self.grid_rowconfigure(2,weight=1)
        ctk.CTkLabel(self,text='Wybierz abonenta z katalogu grupy',font=ctk.CTkFont(size=20,weight='bold')).grid(row=0,column=0,sticky='w',padx=18,pady=12)
        self.search=ctk.CTkEntry(self,placeholder_text='Szukaj po numerze, nazwie lub numerze wewnętrznym')
        self.search.grid(row=1,column=0,sticky='ew',padx=18,pady=8)
        self.search.bind('<KeyRelease>',lambda _:self.filter())
        frame=ctk.CTkFrame(self,fg_color=BG_FRAME)
        frame.grid(row=2,column=0,sticky='nsew',padx=18,pady=8)
        frame.grid_columnconfigure(0,weight=1); frame.grid_rowconfigure(0,weight=1)
        self.table=ttk.Treeview(frame,columns=('number','name','extension','user'),show='headings',selectmode='browse',style='VPBX.Treeview')
        for key,title,width in [('number','Numer',150),('name','Nazwa użytkownika',220),('extension','Wewnętrzny',100),('user','Identyfikator użytkownika',220)]:
            self.table.heading(key,text=title); self.table.column(key,width=width,minwidth=70)
        self.table.grid(row=0,column=0,sticky='nsew')
        scrollbar=ttk.Scrollbar(frame,command=self.table.yview); scrollbar.grid(row=0,column=1,sticky='ns')
        self.table.configure(yscrollcommand=scrollbar.set)
        self.table.bind('<<TreeviewSelect>>',lambda _:self._selection_state())
        self.table.bind('<Double-1>',lambda _:self.choose())
        self.table.bind('<Return>',lambda _:self.choose())
        self.status=ctk.CTkLabel(self,text='',wraplength=800,justify='left')
        self.status.grid(row=3,column=0,sticky='w',padx=18,pady=8)
        # Shown only when the directory cannot be read through the login itself:
        # the directory is always read "as seen by" some subscriber of the group.
        self.login_anchor=anchor_user==credentials[0]
        self.anchor_row=ctk.CTkFrame(self,fg_color='transparent')
        ctk.CTkLabel(self.anchor_row,text='Numer z tej centrali:',text_color=TEXT_SECONDARY).pack(side='left')
        self.anchor_entry=ctk.CTkEntry(self.anchor_row,width=200)
        self.anchor_entry.pack(side='left',padx=8)
        self.anchor_entry.bind('<Return>',lambda _:self.load())
        ctk.CTkButton(self.anchor_row,text='Pobierz katalog',width=130,command=self.load).pack(side='left')
        buttons=ctk.CTkFrame(self,fg_color='transparent'); buttons.grid(row=5,column=0,sticky='ew',padx=18,pady=12)
        self.refresh=ctk.CTkButton(buttons,text='Odśwież katalog',command=self.load); self.refresh.pack(side='left')
        self.select=ctk.CTkButton(buttons,text='Wybierz abonenta',state='disabled',command=self.choose); self.select.pack(side='right')
        ctk.CTkButton(buttons,text='Anuluj',command=self.destroy,fg_color=BTN_NEUTRAL,hover_color=BTN_NEUTRAL_H,text_color=TEXT_PRIMARY).pack(side='right',padx=8)
        self.after_idle(self._activate_modal)
        self.load()

    def _activate_modal(self, attempts=0):
        # Some window managers reject grabs until the new window is mapped.
        # Never let that interrupt construction or fetching the directory.
        if not self.winfo_exists(): return
        try:
            if not self.winfo_viewable():
                raise TclError('Window is not visible yet')
            self.lift()
            self.grab_set()
            self.search.focus_set()
        except TclError:
            if attempts < 20:
                self.after(50, self._activate_modal, attempts + 1)

    def destroy(self):
        owner=self.owner
        super().destroy()
        try:
            if owner is not self.app and owner.winfo_viewable():
                bring_forward(owner)
        except TclError:
            pass

    def load(self):
        if self.busy: return
        self.busy=True; self.entries=[]; self.filter()
        self.refresh.configure(state='disabled'); self.select.configure(state='disabled')
        self.status.configure(text='Pobieranie wszystkich stron katalogu…',text_color=TEXT_SECONDARY)
        typed=self.anchor_entry.get().strip().replace(' ','')
        anchor=typed or self.anchor_user
        self._used_anchor=anchor
        def fetch():
            try:
                entries=self.app.api_client.get_group_directory(*self.credentials,anchor)
                self.dispatch.after(0,self._loaded,entries)
            except Exception as exc:
                self.dispatch.after(0,self._error,str(exc))
        WorkerThread(target=fetch,daemon=True).start()

    def _loaded(self,entries):
        if not self.winfo_exists(): return
        self.entries=entries; self.busy=False; self.refresh.configure(state='normal'); self.filter()
        used=getattr(self,'_used_anchor','')
        if used and used!=self.credentials[0]:
            # Worked: remember it for this login, so the question is not asked again.
            try: settings.set_anchor(self.credentials[0],used)
            except OSError: pass

    def _error(self,error):
        if not self.winfo_exists(): return
        self.busy=False; self.refresh.configure(state='normal')
        if self.login_anchor and any(code in error for code in ('HTTP 401','HTTP 403','HTTP 404')):
            # No subscriber is selected yet, so the login was used as the starting
            # point; an administrator account that is not a subscriber is refused.
            error+=('\nKonto administratora nie jest abonentem. Podaj raz dowolny numer z tej centrali '
                    '— program go zapamięta.')
            if not self.anchor_row.winfo_manager():
                self.anchor_row.grid(row=4,column=0,sticky='w',padx=18,pady=(0,4))
                self.anchor_entry.focus_set()
        self.status.configure(text=error,text_color=ACCENT_RED)

    def filter(self):
        children=self.table.get_children()
        if children: self.table.delete(*children)
        self.visible=search_directory(self.entries,self.search.get())
        for index,entry in enumerate(self.visible):
            self.table.insert('', 'end',iid=str(index),values=(entry['number'] or '—',entry['name'] or '—',entry['extension'] or '—',entry['user_id']))
        if not self.busy:
            if not self.entries:
                status = 'Katalog grupy nie zawiera abonentów dostępnych do wyboru. Sprawdź konto i uprawnienia lub odśwież katalog.'
            elif not self.visible:
                status = 'Brak wyników wyszukiwania. Zmień lub wyczyść wpisaną frazę.'
            else:
                status = f'Widoczne: {len(self.visible)} z {len(self.entries)} abonentów. Wybór przygotuje zmianę; zatwierdź ją przyciskiem Zastosuj.'
            self.status.configure(text=status,text_color=TEXT_SECONDARY)
        self._selection_state()

    def _selection_state(self):
        self.select.configure(state='normal' if not self.busy and self.table.selection() else 'disabled')

    def choose(self):
        selected=self.table.selection()
        if self.busy or not selected: return
        entry=self.visible[int(selected[0])]
        current=(self.app.global_user_entry.get().strip(),self.app.global_pass_entry.get())
        if current != self.credentials:
            messagebox.showinfo('Dane konta zmienione','Otwórz katalog ponownie dla aktualnego konta.',parent=self)
            return
        self.on_select(entry,self.credentials)
        self.destroy()
