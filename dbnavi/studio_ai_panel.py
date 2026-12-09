"""Tk AI read panel. All source/model work uses Studio's serialized worker."""
from __future__ import annotations
from .core import NaviError, bounded_int, MAX_TIMEOUT_MS
from .llm import DEFAULT_ENDPOINT
from .studio_ai import StudioAssistant
from .studio_client import MAX_ROWS, SAFE_IDENT, display_text, public_error


class AIQueryPanel:
    def __init__(self,app,parent):
        self.app=app
        self.tk,self.ttk=app.tk,app.ttk
        tk,ttk=self.tk,self.ttk
        self.assistant=StudioAssistant(app.client)
        self.names=()
        self.resetting=False
        self.endpoint=tk.StringVar(master=app.root,value=DEFAULT_ENDPOINT)
        self.model=tk.StringVar(master=app.root,value='')
        self.rows=tk.StringVar(master=app.root,value='100')
        self.timeout=tk.StringVar(master=app.root,value='1500')
        self.consent=tk.BooleanVar(master=app.root,value=False)
        self.status=tk.StringVar(master=app.root,value='Select tables and a local model. No data rows are sent to the model.')
        self.result_status=tk.StringVar(master=app.root,value='No AI read executed.')
        self.frame=ttk.Frame(parent,padding=10)
        p=self.frame
        p.columnconfigure(0,weight=1)
        p.rowconfigure(3,weight=3)
        p.rowconfigure(6,weight=2)
        setup=ttk.Frame(p)
        setup.grid(row=0,column=0,sticky='ew')
        setup.columnconfigure(1,weight=1)
        self.entries=[]
        for row,(label,var) in enumerate((('Local endpoint',self.endpoint),('Model name',self.model))):
            ttk.Label(setup,text=label).grid(row=row,column=0,sticky='w',padx=(0,8),pady=2)
            entry=ttk.Entry(setup,textvariable=var)
            entry.grid(row=row,column=1,sticky='ew',pady=2)
            self.entries.append(entry)
        limits=ttk.Frame(setup)
        limits.grid(row=2,column=0,columnspan=2,sticky='ew',pady=3)
        for label,var in (('Rows (1–200)',self.rows),('Timeout ms',self.timeout)):
            ttk.Label(limits,text=label).pack(side='left')
            entry=ttk.Entry(limits,textvariable=var,width=7)
            entry.pack(side='left',padx=(4,10))
            self.entries.append(entry)

        inputs=ttk.Frame(p)
        inputs.grid(row=1,column=0,sticky='ew',pady=(5,0))
        inputs.columnconfigure(0,weight=1)
        inputs.columnconfigure(1,weight=2)
        ttk.Label(inputs,text='Select 1–4 visible tables').grid(row=0,column=0,sticky='w')
        ttk.Label(inputs,text='Natural language question').grid(row=0,column=1,sticky='w',padx=(8,0))
        list_frame=ttk.Frame(inputs)
        list_frame.grid(row=1,column=0,sticky='nsew')
        list_frame.columnconfigure(0,weight=1)
        self.tables=tk.Listbox(list_frame,height=4,selectmode='extended',exportselection=False)
        self.tables.grid(row=0,column=0,sticky='nsew')
        sb=ttk.Scrollbar(list_frame,orient='vertical',command=self.tables.yview)
        sb.grid(row=0,column=1,sticky='ns')
        self.tables.configure(yscrollcommand=sb.set)
        self.question=tk.Text(inputs,height=4,wrap='word',undo=True)
        self.question.grid(row=1,column=1,sticky='nsew',padx=(8,0))
        self.question.bind('<<Modified>>',self._question_changed)
        self.tables.bind('<<ListboxSelect>>',self._changed)

        bar=ttk.Frame(p)
        bar.grid(row=2,column=0,sticky='ew',pady=5)
        self.consent_box=ttk.Checkbutton(bar,text='Send this question and selected metadata to the configured local model',variable=self.consent)
        self.consent_box.pack(anchor='w')
        ttk.Label(bar,text='Includes selected columns, types, comments and declared relationships. Verify model server forwarding/logging.',wraplength=740).pack(anchor='w',pady=(0,3))
        actions=ttk.Frame(bar)
        actions.pack(fill='x')
        self.generate_button=ttk.Button(actions,text='Generate proposal',command=self.generate)
        self.repair_button=ttk.Button(actions,text='Suggest correction once',command=self.repair)
        self.clear_button=ttk.Button(actions,text='Clear proposal',command=self.clear)
        for b in (self.generate_button,self.repair_button,self.clear_button):
            b.pack(side='left',padx=(0,5))

        review_frame=ttk.Frame(p)
        review_frame.grid(row=3,column=0,sticky='nsew')
        review_frame.rowconfigure(1,weight=1)
        review_frame.columnconfigure(0,weight=1)
        ttk.Label(review_frame,text='Review exact request (model rationale is untrusted)',style='Title.TLabel').grid(row=0,column=0,sticky='w')
        self.review=tk.Text(review_frame,wrap='none',height=7,state='disabled',font=('TkFixedFont',10))
        self.review.grid(row=1,column=0,sticky='nsew')
        sy=ttk.Scrollbar(review_frame,orient='vertical',command=self.review.yview)
        sx=ttk.Scrollbar(review_frame,orient='horizontal',command=self.review.xview)
        sy.grid(row=1,column=1,sticky='ns')
        sx.grid(row=2,column=0,sticky='ew')
        self.review.configure(yscrollcommand=sy.set,xscrollcommand=sx.set)
        action=ttk.Frame(p)
        action.grid(row=4,column=0,sticky='ew',pady=(4,2))
        self.run_button=ttk.Button(action,text='Run reviewed read',command=self.execute)
        self.run_button.pack(side='left')
        ttk.Label(action,textvariable=self.status,wraplength=500).pack(side='left',padx=(8,0))
        ttk.Label(p,textvariable=self.result_status).grid(row=5,column=0,sticky='ew')
        self.results=app._tree(p,(),(),(),6)
        self.results.configure(height=4)
        for var in (self.endpoint,self.model,self.rows,self.timeout):
            var.trace_add('write',self._changed)
        self.consent.trace_add('write',lambda *_:self.controls())

    def _review(self,value):
        self.review.configure(state='normal')
        self.review.delete('1.0','end')
        self.review.insert('1.0',value)
        self.review.configure(state='disabled')
        self.review.yview_moveto(0)

    def _clear_grid(self):
        self.app._clear(self.results)
        self.results.configure(columns=())
        self.result_status.set('No AI read executed.')

    def controls(self):
        if self.resetting or self.app.closed:
            return
        active=not self.app.busy and self.app.client is not None and self.app.client.dialect is not None
        for entry in self.entries:
            entry.configure(state='normal' if active else 'disabled')
        self.tables.configure(state='normal' if active else 'disabled')
        self.question.configure(state='normal' if active else 'disabled')
        self.consent_box.configure(state='normal' if active else 'disabled')
        self.generate_button.configure(state='normal' if active and self.names and self.consent.get() else 'disabled')
        self.repair_button.configure(state='normal' if active and self.consent.get() and self.assistant.can_repair else 'disabled')
        self.run_button.configure(state='normal' if active and self.assistant.can_run else 'disabled')
        self.clear_button.configure(state='normal' if active else 'disabled')

    def reset(self,objects):
        self.resetting=True
        try:
            self.assistant.clear()
            self.consent.set(False)
            self.names=tuple(o.name for o in objects if SAFE_IDENT.fullmatch(o.name))
            self.tables.configure(state='normal')
            self.tables.delete(0,'end')
            for n in self.names:self.tables.insert('end',display_text(n,80))
            self._review('')
            self._clear_grid()
            self.status.set('Select one to four visible tables and authorize each model call.')
        finally:
            self.resetting=False
        self.controls()

    def clear(self):
        if self.app.busy or self.app.closed:
            return
        self.assistant.clear()
        self._review('')
        self._clear_grid()
        self.consent.set(False)
        self.status.set('Proposal cleared. No read is authorized.')
        self.controls()

    def dispose(self):
        self.assistant.clear()
        self.assistant.client=None
        self.names=()

    def _changed(self,*_args):
        if self.resetting or self.app.busy or self.app.closed:
            return
        # Any edit to question, scope, model or limits invalidates the proposal.
        self.clear()

    def _question_changed(self,_event=None):
        if self.question.edit_modified():
            self.question.edit_modified(False)
            self._changed()

    def _inputs(self):
        try:
            rows=int(self.rows.get());ms=int(self.timeout.get())
        except ValueError:
            raise NaviError('INVALID_ARGUMENT','Enter integer limits') from None
        bounded_int(rows,'max_rows',1,MAX_ROWS)
        bounded_int(ms,'timeout_ms',1,MAX_TIMEOUT_MS)
        return (self.question.get('1.0','end-1c'),tuple(self.names[i] for i in self.tables.curselection()),
                self.endpoint.get(),self.model.get(),rows,ms)

    def _same_inputs(self):
        s=self.assistant.settings
        try:
            return s is not None and self._inputs()==(s.question,s.tables,s.endpoint,s.model,s.max_rows,s.timeout_ms)
        except NaviError:
            return False

    def _submit(self,message,work,done):
        def worker():
            try:
                return True,work()
            except Exception as exc:
                return False,public_error(exc)
        self.app._submit(message,worker,done)

    def generate(self):
        if self.app.busy or self.app.closed or not self.consent.get():
            return
        try:
            inputs=self._inputs()
        except NaviError as exc:
            self.clear()
            self.status.set(public_error(exc))
            return
        self.assistant.clear()
        self._review('')
        self._clear_grid()
        self.consent.set(False)
        self.status.set('Generating a metadata-only proposal…')
        self._submit('Generating local AI read proposal…',lambda:self.assistant.generate(*inputs,consent=True),self._proposal_done)

    def repair(self):
        if self.app.busy or self.app.closed or not self.consent.get() or not self.assistant.can_repair:
            return
        if not self._same_inputs():
            self.clear()
            self.status.set('Settings changed. Generate a new proposal instead.')
            return
        self._review('')
        self._clear_grid()
        self.consent.set(False)
        self.status.set('Generating one correction with fresh metadata…')
        self._submit('Generating one local AI correction…',lambda:self.assistant.replan(consent=True),self._proposal_done)

    def _proposal_done(self,outcome):
        ok,value=outcome
        self._review(self.assistant.review_text)
        if not ok:
            self.status.set(value)
        elif value=='proposed':
            self.status.set('Proposal only. Review the exact question, SQL, parameters and limits before running.')
        elif value=='clarification_required':
            self.status.set('Clarification required. No query is authorized.')
        else:
            self.status.set('No distinct correction. No query is authorized.')
        self.app.status.set(self.status.get())

    def execute(self):
        if self.app.busy or self.app.closed or not self.assistant.can_run:
            return
        if not self._same_inputs():
            self.clear()
            self.status.set('Settings changed. Generate a fresh proposal.')
            return
        shown=self.review.get('1.0','end-1c')
        if shown!=self.assistant.review_text:
            self.clear()
            self.status.set('Review text changed. Generate a fresh proposal.')
            return
        from tkinter import messagebox
        if not messagebox.askyesno('Execute reviewed read?',
                'Run the exact reviewed read request once on the current source? No model call or write is performed.',
                parent=self.app.root):
            self.status.set('Execution cancelled. No query was dispatched.')
            return
        self._clear_grid()
        self.status.set('Executing the reviewed read once…')
        self._submit('Executing reviewed AI read…',lambda:self.assistant.execute(shown,confirmed=True),self._execution_done)

    def _execution_done(self,outcome):
        ok,value=outcome
        if not ok:
            diagnostic=self.assistant.diagnostic()
            self.status.set(value+(' — '+diagnostic['hint'] if diagnostic else ''))
            self.result_status.set('No result: read failed.')
            self.app.status.set(value)
            return
        grid=value
        ids=tuple('c'+str(i) for i in range(len(grid.columns)))
        self.results.configure(columns=ids)
        for key,label in zip(ids,grid.columns):
            self.results.heading(key,text=label)
            self.results.column(key,width=150,minwidth=60,stretch=False)
        for row in grid.rows:self.results.insert('','end',values=row)
        self.result_status.set(str(grid.row_count)+' returned rows · '+str(grid.elapsed_ms)+' ms'+(' · truncated' if grid.truncated else ''))
        self.status.set('Read completed. Proposal consumed. Result is not sent to the model.')
        self.app.status.set('Reviewed AI read completed.')
