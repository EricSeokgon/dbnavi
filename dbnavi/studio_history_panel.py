"""Local history views. Selection never replays a query or stages a change."""
from __future__ import annotations

import json
from pathlib import Path

from .studio_client import display_text, public_error
from .studio_history import StudioHistory
from .studio_layout import FlowRow


def _table(app, parent, columns, row):
    holder = app.ttk.Frame(parent)
    holder.grid(row=row, column=0, sticky='nsew')
    holder.columnconfigure(0, weight=1)
    holder.rowconfigure(0, weight=1)
    tree = app.ttk.Treeview(holder, columns=tuple(c[0] for c in columns),
                           show='headings', selectmode='browse', height=9,
                           style=getattr(app,'tree_style','Treeview'))
    tree.grid(row=0, column=0, sticky='nsew')
    for key, label, width in columns:
        tree.heading(key, text=label)
        tree.column(key, width=width, minwidth=55, stretch=False)
    sy = app.ttk.Scrollbar(holder, orient='vertical', command=tree.yview)
    sx = app.ttk.Scrollbar(holder, orient='horizontal', command=tree.xview)
    sy.grid(row=0, column=1, sticky='ns')
    sx.grid(row=1, column=0, sticky='ew')
    tree.configure(yscrollcommand=sy.set, xscrollcommand=sx.set)
    return tree


def _detail(app, parent, row):
    holder = app.ttk.Frame(parent)
    holder.grid(row=row, column=0, sticky='nsew')
    holder.columnconfigure(0, weight=1)
    holder.rowconfigure(0, weight=1)
    text = app.tk.Text(holder, wrap='word', height=7, state='disabled',
                       font=('TkFixedFont', 10))
    text.grid(row=0, column=0, sticky='nsew')
    sy = app.ttk.Scrollbar(holder, orient='vertical', command=text.yview)
    sy.grid(row=0, column=1, sticky='ns')
    text.configure(yscrollcommand=sy.set)
    return text


def _write(widget, value):
    widget.configure(state='normal')
    widget.delete('1.0', 'end')
    if value is not None:
        widget.insert('1.0', json.dumps(value, ensure_ascii=True, indent=2))
    widget.configure(state='disabled')
    widget.yview_moveto(0)


def _clear(tree):
    rows = tree.get_children()
    if rows:
        tree.delete(*rows)


def _cell(value):
    return '—' if value is None else display_text(str(value), 128)


class HistoryPanel:
    """Explicit local audit-file refresh and in-memory metadata filtering."""
    def __init__(self, app, parent):
        self.app = app
        self.controller = StudioHistory(app.client)
        self.snapshot = None
        self.rows = {}
        self.scroll_area = app._scroll_view(parent,padding=10)
        self.frame = self.scroll_area.frame
        p, tk, ttk = self.scroll_area.content, app.tk, app.ttk
        p.columnconfigure(0, weight=1)
        p.rowconfigure(3, weight=3)
        p.rowconfigure(5, weight=2)
        self.operation = tk.StringVar(master=app.root, value='All')
        self.state = tk.StringVar(master=app.root, value='All')
        self.status = tk.StringVar(master=app.root)
        ttk.Label(p, text='Local query history', style='Title.TLabel').grid(row=0, column=0, sticky='w')
        ttk.Label(p, text='Configured audit file · latest 100 stored events · may include other sources and transports.',
                  wraplength=760).grid(row=1, column=0, sticky='ew', pady=(4, 8))
        bar = ttk.Frame(p)
        bar.grid(row=2, column=0, sticky='ew', pady=(0, 7))
        self.refresh_button = ttk.Button(bar, text='Refresh local history', command=self.refresh)
        operation_group = ttk.Frame(bar)
        ttk.Label(operation_group, text='Operation').pack(side='left')
        self.operation_filter = ttk.Combobox(operation_group, textvariable=self.operation, width=18,
            values=('All', 'query.read', 'query.relational', 'query.explain'), state='readonly')
        self.operation_filter.pack(side='left', padx=(5, 12))
        state_group = ttk.Frame(bar)
        ttk.Label(state_group, text='Status').pack(side='left')
        self.state_filter = ttk.Combobox(state_group, textvariable=self.state, width=12,
            values=('All', 'started', 'succeeded', 'denied', 'failed', 'cancelled', 'unknown'), state='readonly')
        self.state_filter.pack(side='left', padx=(5, 0))
        FlowRow(bar, (self.refresh_button,operation_group,state_group), gap=5)
        self.events = _table(app, p, (
            ('seq', 'Sequence', 75), ('started_at', 'Started (UTC)', 195),
            ('operation', 'Operation', 135), ('status', 'Stored status', 100),
            ('output_count', 'Output count', 100), ('elapsed_ms', 'Host elapsed ms', 125),
            ('transport', 'Transport', 90)), 3)
        self.events.bind('<<TreeviewSelect>>', self._selected)
        ttk.Label(p, textvariable=self.status, wraplength=760).grid(row=4, column=0, sticky='ew', pady=6)
        self.detail = _detail(app, p, 5)
        ttk.Label(p, text='Selection shows stored metadata only. Host elapsed includes adapter and audit work; started or unknown is not proof of a completed query.',
                  wraplength=760).grid(row=6, column=0, sticky='ew', pady=(6, 0))
        self.operation.trace_add('write', self._filter)
        self.state.trace_add('write', self._filter)
        self.reset()

    def controls(self):
        if self.app.closed:
            return
        active = not self.app.busy
        self.refresh_button.configure(state='normal' if active and self.controller.enabled else 'disabled')
        for combo in (self.operation_filter, self.state_filter):
            combo.configure(state='readonly' if active and self.snapshot is not None else 'disabled')
        self.events.configure(selectmode='browse' if active else 'none')

    def reset(self):
        self.snapshot = None
        self.rows = {}
        _clear(self.events)
        _write(self.detail, None)
        self.operation.set('All')
        self.state.set('All')
        self.status.set('Refresh to read the configured local audit file. No source query is sent.'
                        if self.controller.enabled else
                        'No audit file is configured. Set Audit DB in the connection profile or use --audit-db for a direct session.')
        self.controls()

    def dispose(self):
        self.reset()
        self.controller.client = None

    def refresh(self):
        if self.app.busy or self.app.closed or not self.controller.enabled:
            return
        self.reset()
        self.status.set('Reading latest stored audit metadata…')
        def work():
            try:
                return True, self.controller.history()
            except Exception as exc:
                return False, public_error(exc)
        def done(outcome):
            ok, result = outcome
            if not ok:
                self.reset()
                self.status.set(result)
                self.app.status.set(result)
                return
            self.snapshot = result
            self._filter()
            self.app.status.set('Local history loaded from the configured audit file.')
        self.app._submit('Reading local query history…', work, done)

    def _filter(self, *_):
        if self.app.closed or self.app.busy:
            return
        self.rows = {}
        _clear(self.events)
        _write(self.detail, None)
        if self.snapshot is None:
            return
        operation, state = self.operation.get(), self.state.get()
        for index, event in enumerate(self.snapshot['events']):
            if operation != 'All' and event['operation'] != operation:
                continue
            if state != 'All' and event['status'] != state:
                continue
            iid = 'h' + str(index)
            self.rows[iid] = event
            self.events.insert('', 'end', iid=iid, values=tuple(_cell(event[k]) for k in (
                'seq', 'started_at', 'operation', 'status', 'output_count', 'elapsed_ms', 'transport')))
        self.status.set(str(len(self.rows)) + ' / ' + str(len(self.snapshot['events'])) +
                        ' stored events shown · configured audit file, not source-scoped · filtering is local')
        self.controls()

    def _selected(self, _event=None):
        if self.app.busy or self.app.closed:
            return
        selected = self.events.selection()
        event = self.rows.get(selected[0]) if selected else None
        _write(self.detail, event)


class ChangeHistoryPanel:
    """Stored bound-plan metadata and explicit receipt verification in isolation."""
    def __init__(self, app, parent):
        self.app = app
        self.snapshot = None
        self.rows = {}
        self.receipt = None
        self.frame = app.ttk.Frame(parent, padding=10)
        p, ttk = self.frame, app.ttk
        p.columnconfigure(0, weight=1)
        p.rowconfigure(3, weight=3)
        p.rowconfigure(5, weight=2)
        self.status = app.tk.StringVar(master=app.root)
        ttk.Label(p, text='Change history and commit evidence',
                  font=('TkDefaultFont', 12, 'bold')).grid(row=0, column=0, sticky='w')
        ttk.Label(p, text='Latest 100 records for this session source binding and write policy. Stored states are not live source verification.',
                  wraplength=700).grid(row=1, column=0, sticky='ew', pady=(4, 8))
        bar = ttk.Frame(p)
        bar.grid(row=2, column=0, sticky='ew', pady=(0, 7))
        self.refresh_button = ttk.Button(bar, text='Refresh bound history', command=self.refresh)
        self.verify_button = ttk.Button(bar, text='Verify selected receipt…', command=self.verify)
        self.refresh_button.pack(side='left', padx=(0, 7))
        self.verify_button.pack(side='left')
        self.events = _table(app, p, (
            ('created_at', 'Created (UTC)', 195), ('plan_id', 'Plan ID', 285),
            ('review_state', 'Stored review', 145), ('apply_state', 'Stored apply', 130),
            ('outcome_code', 'Stored outcome', 180)), 3)
        self.events.bind('<<TreeviewSelect>>', self._selected)
        ttk.Label(p, textvariable=self.status, wraplength=700).grid(row=4, column=0, sticky='ew', pady=6)
        self.detail = _detail(app, p, 5)
        ttk.Label(p, text='Receipt checking needs the exact original draft. A match may reconcile uncertain local status. Missing evidence does not establish rollback. The change is never replayed.',
                  wraplength=700).grid(row=6, column=0, sticky='ew', pady=(6, 0))
        self.reset()

    def selected(self):
        selected = self.events.selection()
        return self.rows.get(selected[0]) if selected else None

    def controls(self):
        if self.app.closed:
            return
        active = not self.app.busy
        self.refresh_button.configure(state='normal' if active else 'disabled')
        selected = self.selected()
        can_verify = selected is not None and selected['attempt_id'] is not None
        self.verify_button.configure(state='normal' if active and can_verify else 'disabled')
        self.events.configure(selectmode='browse' if active else 'none')

    def reset(self):
        self.snapshot = None
        self.rows = {}
        self.receipt = None
        _clear(self.events)
        _write(self.detail, None)
        self.status.set('Refresh stored history for the configured session binding. Selecting a record leaves the active draft unchanged.')
        self.controls()

    def dispose(self):
        self.reset()

    def _error(self, message):
        self.reset()
        self.status.set(message)

    def refresh(self):
        if self.app.busy or self.app.closed:
            return
        self.reset()
        self.status.set('Reading stored bound-plan metadata…')
        self.app.submit(self.app.controller.history, callback=self._show,
                        error_callback=self._error, history_action=True,
                        message='Reading local change history…')

    def _show(self, report):
        self.snapshot = report
        self.rows = {}
        _clear(self.events)
        for index, event in enumerate(report['events']):
            iid = 'h' + str(index)
            self.rows[iid] = event
            self.events.insert('', 'end', iid=iid, values=tuple(_cell(event[k]) for k in (
                'created_at', 'plan_id', 'review_state', 'apply_state', 'outcome_code')))
        self.status.set(str(len(self.rows)) +
            ' stored bound plans · session source binding + write policy · states not revalidated')
        self.controls()

    def _selected(self, _event=None):
        if self.app.busy or self.app.closed:
            return
        event = self.selected()
        if event is None and self.snapshot is None and self.receipt is not None:
            return
        self.receipt = None
        _write(self.detail, event)
        self.controls()

    def verify(self):
        if self.app.busy or self.app.closed:
            return
        selected = self.selected()
        if selected is None or selected['attempt_id'] is None:
            return
        event = dict(selected)
        self.receipt = None
        _write(self.detail, event)
        from tkinter import filedialog, messagebox
        path = filedialog.askopenfilename(parent=self.app.root,
            title='Select exact original draft for this history record',
            filetypes=[('JSON draft', '*.json'), ('All files', '*')])
        if not path:
            self.status.set('Receipt verification cancelled.')
            return
        if not messagebox.askyesno('Verify selected commit receipt?',
                'Read the source receipt for the selected registered plan? A matching receipt can reconcile an uncertain local status. The active draft stays unchanged.',
                parent=self.app.root):
            self.status.set('Receipt verification cancelled.')
            return
        self.status.set('Checking original draft and exact source receipt…')
        self.app.submit(lambda: self.app.controller.recover_history(event, Path(path)),
                        callback=self._show_receipt, error_callback=self._error,
                        history_action=True, message='Verifying selected source receipt…')

    def _show_receipt(self, result):
        # Reconciliation can change local states: do not keep the old list as
        # though it were a newly refreshed history snapshot.
        self.reset()
        self.receipt = result
        _write(self.detail, result)
        self.status.set('Evidence: ' + result['evidence'] + ' · local status reconciled: ' +
                        ('yes' if result['reconciled'] else 'no') +
                        ' · source writes: none · refresh history for latest stored states')
        self.controls()
