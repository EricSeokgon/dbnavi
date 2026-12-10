"""Tk AI read panel. All source/model work uses Studio's serialized worker."""
from __future__ import annotations
from .core import NaviError, bounded_int, MAX_TIMEOUT_MS
from .llm import (DEFAULT_ENDPOINT, DEFAULT_TIMEOUT_SECONDS, MAX_TIMEOUT_SECONDS,
                  MODEL_NAME, LocalChatModel, validate_model_controls)
from .studio_ai import StudioAssistant, MAX_SELECTION
from .studio_client import MAX_ROWS, SAFE_IDENT, display_text, public_error
from .studio_layout import FlowRow

SERVER_DEFAULT_EFFORT='Server default'
SELECT_TABLES_HINT='Select 1–4 tables in this AI list; Source explorer selection is separate.'
CONSENT_HINT='Authorize this question and the selected AI metadata to enable Generate.'


class AIInputError(NaviError):
    """Fixed guidance from local UI checks, never a backend/model error message."""
    def __init__(self,message):
        super().__init__('INVALID_ARGUMENT',message)


def _input_integer(variable,name,maximum,hint):
    try:
        return bounded_int(int(variable.get()),name,1,maximum)
    except (TypeError,ValueError,NaviError):
        raise AIInputError(hint) from None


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
        self.llm_timeout=tk.StringVar(master=app.root,value=str(DEFAULT_TIMEOUT_SECONDS))
        self.reasoning_effort=tk.StringVar(master=app.root,value=SERVER_DEFAULT_EFFORT)
        self.consent=tk.BooleanVar(master=app.root,value=False)
        self.readiness=tk.StringVar(master=app.root,value=SELECT_TABLES_HINT)
        self.status=tk.StringVar(master=app.root,value='Select tables and a local model. No data rows are sent to the model.')
        self.result_status=tk.StringVar(master=app.root,value='No AI read executed.')
        self.scroll_area=app._scroll_view(parent,padding=10)
        self.frame=self.scroll_area.frame
        p=self.scroll_area.content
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
        limit_groups=[]
        for label,var in (('Rows (1–200)',self.rows),('DB timeout (ms)',self.timeout)):
            group=ttk.Frame(limits)
            ttk.Label(group,text=label).pack(side='left')
            entry=ttk.Entry(group,textvariable=var,width=7)
            entry.pack(side='left',padx=(4,10))
            self.entries.append(entry)
            limit_groups.append(group)
        FlowRow(limits, limit_groups, gap=5)
        model_controls=ttk.Frame(setup)
        model_controls.grid(row=3,column=0,columnspan=2,sticky='ew',pady=3)
        model_timeout=ttk.Frame(model_controls)
        ttk.Label(model_timeout,text='Model timeout (s)').pack(side='left')
        self.llm_timeout_entry=ttk.Entry(model_timeout,textvariable=self.llm_timeout,width=7)
        self.llm_timeout_entry.pack(side='left',padx=(4,10))
        self.entries.append(self.llm_timeout_entry)
        reasoning=ttk.Frame(model_controls)
        ttk.Label(reasoning,text='Reasoning effort').pack(side='left')
        self.reasoning_effort_box=ttk.Combobox(reasoning,textvariable=self.reasoning_effort,
            values=(SERVER_DEFAULT_EFFORT,'none','off','low','medium','high','xhigh'),
            state='readonly',width=15)
        self.reasoning_effort_box.pack(side='left',padx=(4,10))
        FlowRow(model_controls, (model_timeout,reasoning), gap=5)

        inputs=ttk.Frame(p)
        inputs.grid(row=1,column=0,sticky='ew',pady=(5,0))
        inputs.columnconfigure(0,weight=1,uniform='ai_inputs')
        inputs.columnconfigure(1,weight=2,uniform='ai_inputs')
        ttk.Label(inputs,text='AI tables (1–4; separate from Source explorer)',wraplength=300).grid(row=0,column=0,sticky='w')
        ttk.Label(inputs,text='Natural language question').grid(row=0,column=1,sticky='w',padx=(8,0))
        list_frame=ttk.Frame(inputs)
        list_frame.grid(row=1,column=0,sticky='nsew')
        list_frame.columnconfigure(0,weight=1)
        self.tables=tk.Listbox(list_frame,height=4,selectmode='extended',exportselection=False)
        self.tables.grid(row=0,column=0,sticky='nsew')
        sb=ttk.Scrollbar(list_frame,orient='vertical',command=self.tables.yview)
        sb.grid(row=0,column=1,sticky='ns')
        self.tables.configure(yscrollcommand=sb.set)
        self.question=tk.Text(inputs,height=4,width=36,wrap='word',undo=True)
        self.question.grid(row=1,column=1,sticky='nsew',padx=(8,0))
        self.question.bind('<<Modified>>',self._question_changed)
        self.tables.bind('<<ListboxSelect>>',self._changed)

        bar=ttk.Frame(p)
        bar.grid(row=2,column=0,sticky='ew',pady=5)
        self.consent_box=ttk.Checkbutton(bar,text='Send this question and selected metadata',variable=self.consent)
        self.consent_box.pack(anchor='w')
        ttk.Label(bar,text='To the configured local model. Includes selected columns, types, comments and declared relationships. Verify model server forwarding/logging.',wraplength=740).pack(anchor='w',fill='x',pady=(0,3))
        actions=ttk.Frame(bar)
        actions.pack(fill='x')
        self.generate_button=ttk.Button(actions,text='Generate proposal',command=self.generate)
        self.repair_button=ttk.Button(actions,text='Suggest correction once',command=self.repair)
        self.clear_button=ttk.Button(actions,text='Clear proposal',command=self.clear)
        FlowRow(actions, (self.generate_button,self.repair_button,self.clear_button), gap=5)
        self.readiness_label=ttk.Label(bar,textvariable=self.readiness,wraplength=500)
        self.readiness_label.pack(anchor='w',pady=(3,0))

        review_frame=ttk.Frame(p)
        review_frame.grid(row=3,column=0,sticky='nsew')
        review_frame.rowconfigure(1,weight=1)
        review_frame.columnconfigure(0,weight=1)
        ttk.Label(review_frame,text='Review exact request (model rationale is untrusted)',
                  style='Title.TLabel',wraplength=740).grid(row=0,column=0,sticky='ew')
        self.review=tk.Text(review_frame,wrap='none',height=7,state='disabled',font=('TkFixedFont',10))
        self.review.grid(row=1,column=0,sticky='nsew')
        sy=ttk.Scrollbar(review_frame,orient='vertical',command=self.review.yview)
        sx=ttk.Scrollbar(review_frame,orient='horizontal',command=self.review.xview)
        sy.grid(row=1,column=1,sticky='ns')
        sx.grid(row=2,column=0,sticky='ew')
        self.review.configure(yscrollcommand=sy.set,xscrollcommand=sx.set)
        action=ttk.Frame(p)
        action.grid(row=4,column=0,sticky='ew',pady=(4,2))
        action.columnconfigure(0,weight=1)
        self.run_button=ttk.Button(action,text='Run reviewed read',command=self.execute)
        self.run_button.grid(row=0,column=0,sticky='w')
        ttk.Label(action,textvariable=self.status,wraplength=500).grid(row=1,column=0,sticky='ew',pady=(3,0))
        ttk.Label(p,textvariable=self.result_status).grid(row=5,column=0,sticky='ew')
        self.results=app._tree(p,(),(),(),6)
        self.results.configure(height=4)
        for var in (self.endpoint,self.model,self.rows,self.timeout,self.llm_timeout,self.reasoning_effort):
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
        self.reasoning_effort_box.configure(state='readonly' if active else 'disabled')
        self.tables.configure(state='normal' if active else 'disabled')
        self.question.configure(state='normal' if active else 'disabled')
        self.consent_box.configure(state='normal' if active else 'disabled')
        ready,hint=self._readiness()
        self.readiness.set(hint)
        self.generate_button.configure(state='normal' if ready else 'disabled')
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
        if self.app.client is None or self.app.client.dialect is None:
            raise AIInputError('Connect a source before preparing an AI query.')
        selected=self.tables.curselection()
        if not 1<=len(selected)<=MAX_SELECTION:
            raise AIInputError(SELECT_TABLES_HINT)
        if any(type(i) is not int or not 0<=i<len(self.names) for i in selected):
            raise AIInputError('Refresh the source and select visible tables in the AI list.')
        tables=tuple(self.names[i] for i in selected)
        if len(set(tables))!=len(tables) or any(not SAFE_IDENT.fullmatch(name) for name in tables):
            raise AIInputError('Select distinct visible tables in the AI list.')
        question=self.question.get('1.0','end-1c')
        if not question.strip() or len(question)>2000 or '\x00' in question:
            raise AIInputError('Enter a question of 1–2,000 characters without null characters.')
        try:
            question.encode('utf-8')
        except UnicodeError:
            raise AIInputError('Enter a question containing valid text characters.') from None
        model=self.model.get()
        if not MODEL_NAME.fullmatch(model):
            raise AIInputError('Enter a valid local model name without spaces (up to 128 characters).')
        endpoint=self.endpoint.get()
        if not endpoint.strip():
            raise AIInputError('Enter the local chat-completions endpoint.')
        rows=_input_integer(self.rows,'max_rows',MAX_ROWS,f'Rows must be an integer from 1 to {MAX_ROWS}.')
        ms=_input_integer(self.timeout,'timeout_ms',MAX_TIMEOUT_MS,
                          f'DB timeout must be an integer from 1 to {MAX_TIMEOUT_MS} ms.')
        llm_seconds=_input_integer(self.llm_timeout,'llm_timeout_seconds',MAX_TIMEOUT_SECONDS,
                                   f'Model timeout must be an integer from 1 to {MAX_TIMEOUT_SECONDS} seconds.')
        effort=self.reasoning_effort.get()
        effort=None if effort==SERVER_DEFAULT_EFFORT else effort
        try:
            validate_model_controls(llm_seconds,effort)
        except NaviError:
            raise AIInputError('Choose Server default or a listed reasoning effort.') from None
        try:
            # Reuse the existing endpoint policy. Construction validates only; no HTTP call.
            LocalChatModel(endpoint,model,timeout=llm_seconds,reasoning_effort=effort)
        except NaviError:
            raise AIInputError('Use an HTTP chat-completions URL with literal 127.0.0.1 or [::1].') from None
        return (question,tables,endpoint,model,rows,ms,llm_seconds,effort)

    def _readiness(self):
        if self.app.closed:
            return False,'The workspace is closed.'
        if self.app.busy:
            return False,'Wait for the current Studio operation to finish.'
        try:
            self._inputs()
        except AIInputError as exc:
            return False,exc.message
        if not self.consent.get():
            return False,CONSENT_HINT
        return True,'Inputs ready. Generate a proposal.'

    def _same_inputs(self):
        s=self.assistant.settings
        try:
            return s is not None and self._inputs()==(s.question,s.tables,s.endpoint,s.model,s.max_rows,s.timeout_ms,
                                                     s.llm_timeout_seconds,s.reasoning_effort)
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
        if self.app.busy or self.app.closed:
            return
        try:
            inputs=self._inputs()
        except AIInputError as exc:
            self.clear()
            self.status.set(exc.message)
            return
        if not self.consent.get():
            self.controls()
            return
        self.assistant.clear()
        self._review('')
        self._clear_grid()
        self.consent.set(False)
        self.status.set('Generating a metadata-only proposal…')
        self._submit('Generating local AI read proposal…',lambda:self.assistant.generate(*inputs[:6],consent=True,
            llm_timeout_seconds=inputs[6],reasoning_effort=inputs[7]),self._proposal_done)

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
