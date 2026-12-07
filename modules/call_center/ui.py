"""Call Center configuration and individual agents; no call monitoring."""
from datetime import datetime
from tkinter import ttk, messagebox
import customtkinter as ctk
from core.call_center import STATES
from core.call_center_client import CallCenterClient
from core.directory import normalize
from core.tasks import WorkerThread
from core.theme import *
from core import status as state_colors


class CallCenterView(ctk.CTkFrame):
    def __init__(self, parent, app, api_client):
        super().__init__(parent, fg_color=BG_APP)
        self.app = app
        self.client = CallCenterClient(api_client.base_url, *app.get_auth_data(), app.get_target_user())
        self.busy = False
        self.revision = 0
        self.rows = []
        self.queue_map = {}
        self.selected_queue = None
        self.agent_map = {}
        self.selected_agent = None
        self.agent_data = None
        self.codes = None
        self.code_map = {}
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)
        top = ctk.CTkFrame(self, fg_color=BG_FRAME)
        top.grid(row=0, column=0, sticky='ew', padx=12, pady=10)
        top.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(top, text='Call Center — kolejki i agenci', font=ctk.CTkFont(size=20, weight='bold')).grid(row=0,column=0,sticky='w',padx=12,pady=8)
        self.check = ctk.CTkButton(top,text='Sprawdź dostęp / kolejki',command=self.discover)
        self.check.grid(row=0,column=1,padx=12,pady=8)
        self.scope = ctk.CTkSegmentedButton(top, values=['Kolejki grupy', 'Kolejki abonenta'], command=self.change_scope)
        self.scope.grid(row=1,column=0,columnspan=2,sticky='ew',padx=12,pady=6)
        self.scope.set('Kolejki grupy')
        self.search = ctk.CTkEntry(top,placeholder_text='Szukaj kolejki po nazwie lub numerze')
        self.search.grid(row=2,column=0,sticky='ew',padx=12,pady=6)
        self.search.bind('<KeyRelease>',lambda _: self.filter_queues())
        self.selector = ctk.CTkComboBox(top,values=['Najpierw sprawdź dostęp'],state='disabled',command=self.select_queue,width=370)
        self.selector.grid(row=3,column=0,sticky='ew',padx=12,pady=6)
        self.profile_label = ctk.CTkLabel(top,text='Wybór kolejki nie zmienia zarządzanego abonenta.',wraplength=700,justify='left')
        self.profile_label.grid(row=4,column=0,columnspan=2,sticky='w',padx=12,pady=8)
        self.status = ctk.CTkLabel(self,text='Kliknij Sprawdź dostęp. Odczyt nie zmienia ustawień centrali.',wraplength=750,justify='left',text_color=TEXT_SECONDARY)
        self.status.grid(row=1,column=0,sticky='w',padx=18,pady=4)
        tabs = ctk.CTkTabview(self)
        tabs.grid(row=2,column=0,sticky='nsew',padx=12,pady=8)
        agents_tab = tabs.add('Agenci')
        agents = ctk.CTkFrame(agents_tab, fg_color=BG_APP)
        agents.pack(fill='both', expand=True)
        access = tabs.add('Dostęp')
        self.access = ctk.CTkTextbox(access,wrap='word')
        self.access.pack(fill='both',expand=True)
        self._access_text('Nie sprawdzono dostępu. Kolejki grupy są rozpoznawane z katalogu przy użyciu bieżącego konta API. Zarządzany abonent pozostaje bez zmian.')
        self.agents_summary = ctk.CTkLabel(agents,text='Lista agentów nieodczytana.',wraplength=700,justify='left')
        self.agents_summary.pack(fill='x',padx=8,pady=4)
        self.refresh_agents = ctk.CTkButton(agents,text='Odśwież listę agentów',command=self.load_agents,state='disabled')
        self.refresh_agents.pack(anchor='w',padx=8,pady=4)
        self.agents_table = self._table(agents,[('name','Agent',160),('number','Numer',110),('id','Identyfikator',190),('state','Stan ACD',150),('joined','Udział w kolejce',130)],height=5)
        self.agents_table.bind('<<TreeviewSelect>>',self.select_agent)
        self.agents_table.bind('<Button-1>',lambda _: 'break' if self.busy else None)
        self.agents_table.bind('<KeyPress>',lambda _: 'break' if self.busy else None)
        editor = ctk.CTkFrame(agents,fg_color=BG_FRAME)
        editor.pack(fill='x',padx=6,pady=8)
        editor.grid_columnconfigure(1,weight=1)
        self.agent_status = ctk.CTkLabel(editor,text='Wybierz agenta z listy. Stan i udział odczytasz przyciskiem poniżej.',wraplength=700,justify='left')
        self.agent_status.grid(row=0,column=0,columnspan=3,sticky='w',padx=10,pady=8)
        self.read_agent = ctk.CTkButton(editor,text='Odczytaj / odśwież agenta',command=self.load_agent,state='disabled')
        self.read_agent.grid(row=1,column=0,padx=10,pady=6)
        self.state_selector = ctk.CTkComboBox(editor,values=list(STATES.values()),state='disabled',command=lambda _:self._controls())
        self.state_selector.grid(row=1,column=1,sticky='ew',padx=10,pady=6)
        self.save_state = ctk.CTkButton(editor,text='Zmień stan ACD',command=self.change_state,state='disabled')
        self.save_state.grid(row=1,column=2,padx=10,pady=6)
        ctk.CTkLabel(editor,text='Kod niedostępności:').grid(row=2,column=0,padx=10,sticky='w')
        self.code_selector = ctk.CTkComboBox(editor,values=['Bez kodu'],state='disabled')
        self.code_selector.grid(row=2,column=1,sticky='ew',padx=10,pady=6)
        self.membership = ctk.CTkButton(editor,text='Dołącz / opuść kolejkę',command=self.change_membership,state='disabled')
        self.membership.grid(row=2,column=2,padx=10,pady=6)
        ctk.CTkLabel(editor,text='Stan ACD dotyczy agenta we wszystkich kolejkach. Dołącz / opuść dotyczy tylko wybranej, już przypisanej kolejki.',wraplength=700,text_color=TEXT_SECONDARY).grid(row=3,column=0,columnspan=3,padx=10,pady=8)
        ctk.CTkLabel(agents,text='Kolejki agenta — wszystkie przypisane, także te, do których można dołączyć',font=ctk.CTkFont(size=14,weight='bold')).pack(anchor='w',padx=8,pady=(8,0))
        self.queues_table = self._table(agents,[('name','Kolejka',200),('id','Identyfikator',220),('joined','Udział',130),('leave','Opuszczenie',150)],height=4)
        self.queues_table.bind('<<TreeviewSelect>>',lambda _: self._controls())
        self.queues_table.bind('<Button-1>',lambda _: 'break' if self.busy else None)
        self.queues_table.bind('<KeyPress>',lambda _: 'break' if self.busy else None)
        self.queue_membership = ctk.CTkButton(agents,text='Dołącz do zaznaczonej kolejki',command=lambda: self.change_membership(self._agent_queue()),state='disabled')
        self.queue_membership.pack(anchor='w',padx=8,pady=(4,10))

    def _table(self, parent, columns, height=9):
        frame = ctk.CTkFrame(parent,fg_color=BG_FRAME)
        frame.pack(fill='both',expand=True,padx=6,pady=4)
        frame.grid_columnconfigure(0,weight=1)
        frame.grid_rowconfigure(0,weight=1)
        tree = ttk.Treeview(frame,columns=[c[0] for c in columns],show='headings',selectmode='browse',height=height,style='CallCenter.Treeview')
        state_colors.setup(tree)
        for key,title,width in columns:
            tree.heading(key,text=title); tree.column(key,width=width,minwidth=70)
        tree.grid(row=0,column=0,sticky='nsew')
        scroll = ttk.Scrollbar(frame,orient='vertical',command=tree.yview)
        scroll.grid(row=0,column=1,sticky='ns'); tree.configure(yscrollcommand=scroll.set)
        horizontal = ttk.Scrollbar(frame, orient='horizontal', command=tree.xview)
        horizontal.grid(row=1, column=0, sticky='ew')
        tree.configure(xscrollcommand=horizontal.set)
        return tree

    def _access_text(self, value):
        self.access.configure(state='normal'); self.access.delete('1.0','end')
        self.access.insert('1.0',value); self.access.configure(state='disabled')

    @staticmethod
    def _clear(tree):
        if tree.get_children(): tree.delete(*tree.get_children())

    def _controls(self):
        idle = not self.busy
        self.check.configure(state='normal' if idle else 'disabled')
        self.scope.configure(state='normal' if idle else 'disabled')
        self.search.configure(state='normal' if idle else 'disabled')
        self.selector.configure(state='readonly' if idle and self.queue_map else 'disabled')
        self.refresh_agents.configure(state='normal' if idle and self.selected_queue else 'disabled')
        self.read_agent.configure(state='normal' if idle and self.selected_agent else 'disabled')
        ready = (idle and self.agent_data is not None and self.selected_queue is not None
                 and self.selected_queue['id'] in self.agent_data['memberships'])
        self.state_selector.configure(state='readonly' if ready else 'disabled')
        unavailable = self.state_selector.get() == STATES['Unavailable']
        self.code_selector.configure(state='readonly' if ready and unavailable and self.codes and self.codes['enabled'] else 'disabled')
        self.save_state.configure(state='normal' if ready and (not unavailable or self.codes is not None) else 'disabled')
        member = self.agent_data['memberships'].get(self.selected_queue['id']) if ready and self.selected_queue else None
        can_change = member and member['joined'] is not None and (not member['joined'] or member['can_leave'] is True)
        self.membership.configure(state='normal' if can_change else 'disabled',text='Opuść kolejkę' if member and member['joined'] else 'Dołącz do kolejki')
        other = self.agent_data['memberships'].get(self._agent_queue()) if idle and self.agent_data else None
        can_change = other and other['joined'] is not None and (not other['joined'] or other['can_leave'] is True)
        self.queue_membership.configure(state='normal' if can_change else 'disabled',
                                        text='Opuść zaznaczoną kolejkę' if other and other['joined'] else 'Dołącz do zaznaczonej kolejki')

    def _agent_queue(self):
        selected = self.queues_table.selection()
        return self.queues_table.item(selected[0],'values')[1] if selected else None

    def _show_agent_queues(self):
        # Every assignment from services/CallCenter, so a queue the agent has
        # left can be joined without switching the queue selector.
        keep = self._agent_queue()
        self._clear(self.queues_table)
        names = {row['id']: row.get('name','') for row in self.rows}
        for i,(qid,member) in enumerate(sorted(self.agent_data['memberships'].items(),
                                               key=lambda item:(names.get(item[0],'').casefold(),item[0]))):
            joined = {True:'Dołączony',False:'Poza kolejką',None:'Nie odczytano'}[member['joined']]
            leave = {True:'Dozwolone',False:'Zablokowane',None:'Nie odczytano'}[member['can_leave']]
            self.queues_table.insert('', 'end',iid=str(i),values=(names.get(qid) or '—',qid,joined,leave))
            state_colors.paint(self.queues_table,str(i),{'joined':member['joined'],'leave':member['can_leave']})
            if qid == keep: self.queues_table.selection_set(str(i))

    def _run(self, operation, callback, failure=None):
        if self.busy: return
        self.busy = True; self.revision += 1
        version = self.revision
        self.status.configure(text='Pobieranie / wykonywanie operacji…',text_color=TEXT_SECONDARY)
        self._controls()
        def work():
            try: result, error = operation(), None
            except Exception as exc: result, error = None, str(exc)
            self.app.after(0,self._finish,version,callback,failure,result,error)
        WorkerThread(target=work,daemon=True).start()

    def _finish(self, version, callback, failure, result, error):
        if not self.winfo_exists() or version != self.revision: return
        self.busy = False
        if error:
            if failure: failure()
            self.status.configure(text=error,text_color=ACCENT_RED)
        else:
            self.status.configure(text='Odczyt: ' + datetime.now().strftime('%H:%M:%S'),text_color=TEXT_SECONDARY)
            callback(result)
        self._controls()

    def change_scope(self, _=None):
        if self.busy: return
        self.revision += 1
        self.rows = []; self.queue_map = {}; self.selected_queue = None
        self._reset_data()
        self.selector.configure(values=['Najpierw sprawdź dostęp'])
        self.selector.set('Najpierw sprawdź dostęp')
        self.profile_label.configure(text='Zakres zmieniony. Kliknij Sprawdź dostęp / kolejki. Zarządzany abonent pozostaje bez zmian.')
        self.status.configure(text='Lista wymaga odświeżenia.',text_color=TEXT_SECONDARY)
        self._controls()

    def discover(self):
        if self.busy: return
        if not all((*self.app.get_auth_data(),self.app.get_target_user())):
            messagebox.showinfo('Dane konta','Uzupełnij konto i wybierz abonenta w ustawieniach.'); return
        self.selected_queue = None; self.rows = []; self.queue_map = {}
        self._reset_data()
        self.selector.set('Pobieranie…')
        scope = 'group' if self.scope.get() == 'Kolejki grupy' else 'assigned'
        self.profile_label.configure(text='Pobieranie katalogu grupy i rozpoznawanie kolejek…' if scope == 'group' else 'Sprawdzanie powiązań bieżącego abonenta…')
        self._run(lambda: self.client.discover(scope),self._discovered)

    def _discovered(self, result):
        self.rows, checks = result
        self._access_text('\n'.join(checks) + '\n\n' + '\n'.join(
            (r.get('name') or r['id']) + ': profil ' + (r.get('profile_error') or 'dostępny') for r in self.rows)
            + '\n\nOdczyt nie potwierdza prawa zapisu. Lista grupowa nie nadaje relacji agenta lub supervisora.')
        self.filter_queues()
        if not self.rows:
            self.profile_label.configure(text='Nie rozpoznano kolejek w wybranym zakresie. Sprawdź szczegóły w zakładce Dostęp.')
        else:
            self.profile_label.configure(text=f'Znaleziono kolejek: {len(self.rows)}. Wybierz kolejkę z listy.')

    def filter_queues(self):
        if self.busy: return
        tokens = normalize(self.search.get()).split()
        self.queue_map = {}
        for row in self.rows:
            if all(t in normalize(' '.join([row.get('name',''),row.get('number',''),row['id']])) for t in tokens):
                label = f"{row.get('name') or row['id']} | {row.get('type') or 'typ nieodczytany'} | {row.get('number') or '—'} | {row['id']}"
                if row.get('joined') is False: label += ' | poza kolejką'
                self.queue_map[label] = row
        self.selector.configure(values=list(self.queue_map) or ['Brak wyników'])
        current = next((label for label,row in self.queue_map.items() if self.selected_queue and row['id']==self.selected_queue['id']), None)
        self.selector.set(current or ('Wybierz kolejkę' if self.queue_map else 'Brak wyników'))
        self._controls()

    def _paint_agent(self, iid, row):
        # On Tk 8.6 the whole row follows the ACD state.
        state_colors.paint(self.agents_table,iid,{'state':row.get('state'),'joined':row.get('joined')})

    def _reset_agent(self):
        self.agent_data = None; self.codes = None; self.code_map = {}
        self._clear(self.queues_table)
        self.agent_status.configure(text='Stan agenta nieodczytany. Wybierz agenta i kliknij Odczytaj / odśwież.',text_color=TEXT_PRIMARY)
        self.code_selector.set('Bez kodu')

    def _reset_data(self):
        self._clear(self.agents_table)
        self.agent_map = {}; self.selected_agent = None
        self._reset_agent()
        self.agents_summary.configure(text='Lista agentów nieodczytana.')

    def select_queue(self, label):
        if self.busy or label not in self.queue_map: return
        self.selected_queue = self.queue_map[label]
        self._reset_data()
        row = self.selected_queue
        self.profile_label.configure(text=f"Kolejka: {row.get('name') or row['id']} | Typ: {row.get('type') or 'nieznany'} | Pojemność: {row.get('capacity') or '—'}\n"
                                     f"Relacja abonenta: {', '.join(row['roles']) or 'brak przypisania'}{' (poza kolejką — możliwe dołączenie)' if row.get('joined') is False else ''} | Routing: {row.get('routing') or '—'} / {row.get('policy') or '—'}")
        self.load_agents()

    def load_agents(self):
        if self.busy or not self.selected_queue: return
        self._run(lambda row=self.selected_queue:self.client.list_agents(row),self._agents_loaded)

    @staticmethod
    def _agent_row(row):
        state = STATES.get(row.get('state'),row.get('state') or 'Nie odczytano')
        joined = {True:'Dołączony',False:'Poza kolejką',None:'Nie odczytano'}.get(row.get('joined'))
        return row['name'],row['number'],row['id'],state,joined

    def _agents_loaded(self, result):
        # Agent list refresh invalidates the editor; it must be explicitly read
        # again rather than silently retaining an outdated write snapshot.
        old_id = self.selected_agent
        self.selected_agent = None
        self._reset_agent()
        self._clear(self.agents_table)
        rows = result.get('agents')
        self.agent_map = {row['id']:row for row in rows or []}
        for i,row in enumerate(rows or []):
            self.agents_table.insert('', 'end',iid=str(i),values=self._agent_row(row))
            self._paint_agent(str(i),row)
            if row['id'] == old_id:
                self.selected_agent = old_id
                self.agents_table.selection_set(str(i))
        note = f"Agenci odczytani: {len(rows or [])} | Odczyt: {datetime.now():%H:%M:%S}. "
        note += 'Pokazano przypisanych agentów z widocznego katalogu grupy, także poza kolejką.' if self.selected_queue.get('source')=='group' else 'Lista według relacji bieżącego abonenta.'
        errors = result.get('errors',[])
        if rows is None:
            note = 'Lista agentów niedostępna. Odśwież przed wyborem agenta.'
        if errors:
            self.status.configure(text=' | '.join(errors),text_color=ACCENT_ORANGE)
            note += '\n' + ' | '.join(errors)
        self.agents_summary.configure(text=note,text_color=ACCENT_ORANGE if errors else TEXT_SECONDARY)
        if rows == []:
            self.agent_status.configure(text='Nie znaleziono przypisanych agentów w odczytanych danych. Sprawdź komunikat kompletności listy.',text_color=TEXT_PRIMARY)

    def select_agent(self, _=None):
        if self.busy: return
        selected = self.agents_table.selection()
        uid = self.agents_table.item(selected[0],'values')[2] if selected else None
        if uid != self.selected_agent:
            self.selected_agent = uid; self._reset_agent()
        self._controls()

    def load_agent(self):
        if self.busy or not self.selected_agent: return
        self._reset_agent()
        self._run(lambda uid=self.selected_agent: self.client.agent_details(uid),self._agent_loaded,self._reset_agent)

    def _agent_loaded(self, result):
        self.agent_data,self.codes,error = result
        self.code_map = {'Bez kodu': ''}
        if self.codes and self.codes['enabled']:
            self.code_map.update({f'{code} — {label}':code for code,label in self.codes['codes'].items()})
        self.code_selector.configure(values=list(self.code_map))
        self.code_selector.set(next((label for label,code in self.code_map.items() if code==self.agent_data['code']), 'Bez kodu'))
        self.state_selector.set(STATES.get(self.agent_data['state'],self.agent_data['state'] or 'Nieznany'))
        self._show_agent_queues()
        member = self.agent_data['memberships'].get(self.selected_queue['id'])
        if self.selected_agent in self.agent_map:
            row = self.agent_map[self.selected_agent]
            row.update(state=self.agent_data['state'],joined=member['joined'] if member else None)
            for iid in self.agents_table.get_children():
                if self.agents_table.item(iid,'values')[2] == self.selected_agent:
                    self.agents_table.item(iid,values=self._agent_row(row))
                    self._paint_agent(iid,row)
        joined = {True:'dołączony',False:'poza kolejką',None:'nieznany'}.get(member['joined']) if member else 'brak przypisania'
        self.agent_status.configure(text_color=state_colors.color(self.agent_data['state']))
        self.agent_status.configure(text=f"Agent: {self.selected_agent}\nStan ACD: {STATES.get(self.agent_data['state'],self.agent_data['state'])} | Udział: {joined} | Kod: {self.agent_data['code'] or '—'} | Odczyt: {datetime.now():%H:%M:%S}"
                                    + (f'\nKody niedostępności: {error}. Zmiana na Niedostępny zablokowana.' if error else ''))

    def _write_failed(self):
        self._reset_agent()
        self.agent_status.configure(text='Wynik zmiany niepotwierdzony. Odczytaj agenta ponownie przed kolejną operacją.',text_color=ACCENT_ORANGE)

    def change_state(self):
        if self.busy or not self.agent_data or not self.selected_agent: return
        state = next((key for key,label in STATES.items() if label==self.state_selector.get()),None)
        if not state: return
        code = self.code_map.get(self.code_selector.get(),'') if state=='Unavailable' else ''
        if state=='Unavailable' and (self.codes is None or (self.codes['required'] and not code)):
            messagebox.showinfo('Kod niedostępności','Pobierz zasady i wybierz wymagany kod.'); return
        uid, expected = self.selected_agent, self.agent_data
        qid = self.selected_queue['id']
        if qid not in expected['memberships']: return
        if not messagebox.askyesno('Zmiana stanu ACD',f'Agent: {uid}\nNowy stan: {STATES[state]}\nZmiana dotyczy agenta we wszystkich kolejkach. Kontynuować?'): return
        self._run(lambda:self.client.update_state(uid,expected,state,code,queue_id=qid),
                  lambda data:self._written(data,'state',(state,code)),self._write_failed)

    def change_membership(self, qid=None):
        if self.busy or not self.agent_data or not self.selected_agent: return
        qid = qid or self.selected_queue['id']
        member = self.agent_data['memberships'].get(qid)
        if not member or member['joined'] is None: return
        joined = not member['joined']
        if not joined and member['can_leave'] is not True: return
        uid,expected = self.selected_agent,self.agent_data
        if not messagebox.askyesno('Udział w kolejce',f'Agent: {uid}\nKolejka: {qid}\n'+('Dołączyć do przypisanej kolejki?' if joined else 'Opuścić kolejkę?')): return
        self._run(lambda:self.client.update_membership(uid,qid,expected,joined),
                  lambda data:self._written(data,'membership',(qid,joined)),self._write_failed)

    def _written(self, data, kind, expected):
        if kind=='state':
            confirmed = data['state']==expected[0] and (expected[0]!='Unavailable' or data['code']==expected[1])
        else: confirmed = data['memberships'].get(expected[0],{}).get('joined') == expected[1]
        self._agent_loaded((data,self.codes,'' if self.codes is not None else 'Brak odczytu zasad'))
        self.status.configure(text='Zmiana potwierdzona odczytem.' if confirmed else 'Centrala zwróciła inny stan niż żądany. Pokazano aktualny odczyt.',text_color=ACCENT_GREEN if confirmed else ACCENT_ORANGE)

    def destroy(self):
        self.revision += 1
        super().destroy()
