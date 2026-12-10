"""Studio's read-only performance panel; no SQL execution or tuning actions."""
from __future__ import annotations

import json
from .core import NaviError
from .studio_client import public_error
from .studio_performance import StudioPerformance,count_template
from .studio_layout import FlowRow


class PerformancePanel:
    def __init__(self,app,parent):
        self.app=app
        self.controller=StudioPerformance(app.client)
        tk,ttk=app.tk,app.ttk
        self.scroll_area=app._scroll_view(parent,padding=10)
        self.frame=self.scroll_area.frame
        p=self.scroll_area.content
        p.columnconfigure(0,weight=1)
        p.rowconfigure(2,weight=2)
        p.rowconfigure(4,weight=3)
        p.rowconfigure(6,weight=2)
        self.status=tk.StringVar(master=app.root,value='Explain disabled by default.')
        self.baseline_label=tk.StringVar(master=app.root,value='No pinned baseline.')
        ttk.Label(p,text='Non-executing structured query explain',style='Title.TLabel',
                  wraplength=740).grid(row=0,column=0,sticky='ew')
        ttk.Label(p,text='Structured relational parameters only. No raw SQL or ANALYZE. Plan text may contain identifiers and filter values.',
                  wraplength=740).grid(row=1,column=0,sticky='ew',pady=(4,6))
        inp=ttk.Frame(p)
        inp.grid(row=2,column=0,sticky='nsew')
        inp.columnconfigure(0,weight=1)
        inp.rowconfigure(1,weight=1)
        bar=ttk.Frame(inp)
        bar.grid(row=0,column=0,sticky='ew',pady=(0,4))
        self.count_button=ttk.Button(bar,text='Selected table COUNT template',command=self.count)
        self.fk_button=ttk.Button(bar,text='Selected ERD FK COUNT template',command=self.fk)
        self.explain_button=ttk.Button(bar,text='Explain only',command=self.explain)
        FlowRow(bar, (self.count_button,self.fk_button,self.explain_button), gap=5)
        self.request=tk.Text(inp,wrap='none',height=7,undo=True,font=('TkFixedFont',10))
        self.request.grid(row=1,column=0,sticky='nsew')
        y=ttk.Scrollbar(inp,orient='vertical',command=self.request.yview)
        x=ttk.Scrollbar(inp,orient='horizontal',command=self.request.xview)
        y.grid(row=1,column=1,sticky='ns');x.grid(row=2,column=0,sticky='ew')
        self.request.configure(yscrollcommand=y.set,xscrollcommand=x.set)
        ttk.Label(p,textvariable=self.status,wraplength=740).grid(row=3,column=0,sticky='ew',pady=5)
        holder=ttk.Frame(p)
        holder.grid(row=4,column=0,sticky='nsew')
        holder.columnconfigure(0,weight=1);holder.rowconfigure(0,weight=1)
        self.plan=ttk.Treeview(holder,columns=('line',),show='tree headings',height=6,style=app.tree_style)
        self.plan.heading('#0',text='Plan hierarchy / line')
        self.plan.column('#0',width=165,minwidth=110,stretch=False)
        self.plan.heading('line',text='Native plan detail (local display)')
        self.plan.column('line',width=900,minwidth=200,stretch=False)
        self.plan.grid(row=0,column=0,sticky='nsew')
        y=ttk.Scrollbar(holder,orient='vertical',command=self.plan.yview)
        x=ttk.Scrollbar(holder,orient='horizontal',command=self.plan.xview)
        y.grid(row=0,column=1,sticky='ns');x.grid(row=1,column=0,sticky='ew')
        self.plan.configure(yscrollcommand=y.set,xscrollcommand=x.set)
        tools=ttk.Frame(p)
        tools.grid(row=5,column=0,sticky='ew',pady=5)
        tools.columnconfigure(0,weight=1)
        baseline_actions=ttk.Frame(tools)
        baseline_actions.grid(row=0,column=0,sticky='ew')
        self.pin_button=ttk.Button(baseline_actions,text='Pin baseline',command=self.pin)
        self.compare_button=ttk.Button(baseline_actions,text='Compare plans',command=self.compare)
        self.stats_button=ttk.Button(baseline_actions,text='Local audit statistics',command=self.statistics)
        FlowRow(baseline_actions, (self.pin_button,self.compare_button,self.stats_button), gap=5)
        ttk.Label(tools,textvariable=self.baseline_label,wraplength=740).grid(row=1,column=0,sticky='ew',pady=(3,0))
        out=ttk.Frame(p)
        out.grid(row=6,column=0,sticky='nsew')
        out.rowconfigure(0,weight=1);out.columnconfigure(0,weight=1)
        self.output=tk.Text(out,wrap='word',height=7,state='disabled',font=('TkFixedFont',10))
        self.output.grid(row=0,column=0,sticky='nsew')
        y=ttk.Scrollbar(out,orient='vertical',command=self.output.yview)
        y.grid(row=0,column=1,sticky='ns');self.output.configure(yscrollcommand=y.set)
        ttk.Label(p,text='Node hints and plan comparison are heuristic, not actual runtime. Audit timings cover the configured file, not necessarily this source.',
                  wraplength=740).grid(row=7,column=0,sticky='ew',pady=(5,0))

    def _write(self,value):
        self.output.configure(state='normal')
        self.output.delete('1.0','end')
        if value:
            self.output.insert('1.0',json.dumps(value,ensure_ascii=True,indent=2))
        self.output.configure(state='disabled')
        self.output.yview_moveto(0)

    def _clear_plan(self):
        self.app._clear(self.plan)
        self._write(None)

    def reset(self):
        self.controller.reset()
        self._clear_plan()
        self.request.configure(state='normal')
        self.request.delete('1.0','end')
        self.request.edit_reset()
        self.baseline_label.set('No pinned baseline.')
        self.status.set('Select a table or ERD FK and prepare structured parameters.' if self.controller.enabled else
                        'Explain is off. Use operator opt-in; refresh the source after configuration.')
        self.controls()

    def dispose(self):
        self.controller.reset()
        self.controller.client=None

    def controls(self):
        if self.app.closed:
            return
        active=not self.app.busy
        c=self.controller
        available=active and c.enabled
        self.request.configure(state='normal' if available else 'disabled')
        # FK selection can change while the main tab is visible; validate again
        # when invoked, rather than making selection events a write authority.
        for b,enable in ((self.count_button,available),
                         (self.fk_button,available),
                         (self.explain_button,available),
                         (self.pin_button,available and c.current is not None),
                         (self.compare_button,available and c.current is not None and c.baseline is not None),
                         (self.stats_button,active and c.has_audit)):
            b.configure(state='normal' if enable else 'disabled')

    def _template(self,params):
        from tkinter import messagebox
        if self.request.get('1.0','end-1c').strip() and not messagebox.askyesno(
                'Replace structured request?','Replace the current explain parameters only?',parent=self.app.root):
            return
        self.request.delete('1.0','end')
        self.request.insert('1.0',json.dumps(params,ensure_ascii=True,indent=2))
        self.status.set('Template prepared. Explain only will not execute the underlying SELECT.')

    def count(self):
        if self.app.busy or not self.controller.enabled:return
        try:
            name=self.app.selected
            if name is None or name not in {o.name for o in self.app.visible_objects}:
                raise NaviError('INVALID_ARGUMENT','Select a visible table first')
            self._template(count_template(name))
        except NaviError:
            self.status.set('Select a supported visible table in Source explorer.')

    def fk(self):
        if self.app.busy or not self.controller.enabled:return
        graph=self.app.diagram
        selected=self.app.relations.selection()
        if graph is None or not selected:
            self.status.set('Build an ERD, then select a declared FK constraint first.')
            return
        try:
            relation=graph.relationships[int(selected[0][1:])]
            self._template(count_template(relation.source,relation))
        except (NaviError,ValueError,IndexError):
            self.status.set('Only a declared non-self FK with all explicit column pairs is supported.')

    def _submit(self,message,work,done):
        def worker():
            try:return True,work()
            except Exception as exc:return False,public_error(exc)
        def complete(outcome):
            ok,value=outcome
            if ok:done(value)
            else:
                self.status.set(value)
                self.app.status.set(value)
        self.app._submit(message,worker,complete)

    def explain(self):
        if self.app.busy or not self.controller.enabled:return
        text=self.request.get('1.0','end-1c')
        self.controller.current=None
        self._clear_plan()
        self.status.set('Collecting and validating metadata; planning only…')
        self._submit('Collecting non-executing plan…',lambda:self.controller.explain(text),self._show)

    def _show(self,snapshot):
        native=snapshot.native
        nodes={n.index:n for n in snapshot.lines}
        inserted=set()
        def insert(i):
            if i in inserted:return
            line=nodes[i]
            parent=''
            if line.parent is not None:
                insert(line.parent)
                parent='p'+str(line.parent)
            self.plan.insert(parent,'end',iid='p'+str(i),text='Line '+str(i+1),
                             values=(line.text,),open=True)
            inserted.add(i)
        for i in nodes:insert(i)
        self.status.set(str(native['row_count'])+' plan lines · '+str(native['elapsed_ms'])+
            ' ms planning/metadata · underlying SELECT not executed'+
            (' · TRUNCATED' if native['truncated'] else '')+' · '+snapshot.hierarchy)
        self._write({'diagnostics':snapshot.diagnostics,'actual_query_runtime_measured':False})
        self.app.status.set('Explain completed without executing the underlying query.')

    def pin(self):
        if self.app.busy or self.controller.current is None:return
        self.controller.pin()
        self.baseline_label.set(str(self.controller.baseline.native['row_count'])+' baseline lines pinned.')
        self.controls()

    def compare(self):
        if self.app.busy:return
        try:
            self._write(self.controller.comparison())
            self.status.set('Comparing returned plan structures only; no runtime winner.')
        except NaviError as exc:self.status.set(public_error(exc))

    def statistics(self):
        if self.app.busy or not self.controller.has_audit:return
        self._submit('Reading configured local audit window…',self.controller.statistics,self._show_stats)

    def _show_stats(self,result):
        self._write(result)
        self.status.set('Latest '+str(result['window_event_count'])+
                        ' stored events · read and explain separated · host elapsed, not engine runtime.')
        self.app.status.set('Local audit statistics loaded.')
