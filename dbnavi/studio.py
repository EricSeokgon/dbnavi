"""Runnable Tk desktop workspace for the read-only DBNavi contract.

Tk is imported only when launching the optional desktop app. No network server
or model, file export, credential persistence or source-write controls.
"""
from __future__ import annotations

import queue
import threading

from . import display_version
from .core import NaviError
from .studio_client import StudioClient, display_text, public_error


def launch(service):
    try:
        import tkinter as tk
        from tkinter import ttk
    except ImportError:
        raise NaviError('SOURCE_UNAVAILABLE', 'Tkinter is required for Studio') from None
    try:
        root = tk.Tk()
    except tk.TclError:
        raise NaviError('SOURCE_UNAVAILABLE', 'Studio requires a desktop display') from None
    StudioApp(root, StudioClient(service), tk, ttk)
    root.mainloop()
    return 0


class StudioApp:
    """One worker at a time. Worker threads never call Tk APIs."""
    def __init__(self, root, client, tk, ttk, *, on_close=None, profile_name=None):
        self.root, self.client, self.tk, self.ttk = root, client, tk, ttk
        self.on_close = on_close
        self.profile_name = profile_name
        self.busy = False
        self.closed = False
        self.selected = None
        self.table = None
        self.names = {}
        self.completions = queue.Queue()
        self.pending_callback = None
        self.poll_id = None
        self.status = tk.StringVar(master=root, value='Ready. Refresh the configured source to begin.')
        self.connection = tk.StringVar(master=root, value='Not connected')
        self.result_status = tk.StringVar(master=root, value='No query executed.')
        self.table_title = tk.StringVar(master=root, value='Select a visible table, then choose Describe.')
        self.max_rows = tk.StringVar(master=root, value='100')
        self.timeout = tk.StringVar(master=root, value='1500')
        self.parameters = tk.StringVar(master=root, value='[]')
        root.title('DBNavi Studio — ' + (display_text(profile_name,80) + ' — ' if profile_name else '') + display_version())
        root.geometry('1180x780')
        root.minsize(900, 620)
        root.protocol('WM_DELETE_WINDOW', self.close)
        self._build()
        self._controls()
        if client.dialect is None:
            self.refresh()
        else:
            self._show_source((client.dialect,client.objects))

    def _build(self):
        tk, ttk = self.tk, self.ttk
        style = ttk.Style(self.root)
        if 'clam' in style.theme_names():
            style.theme_use('clam')
        style.configure('Treeview', rowheight=25, font=('TkDefaultFont', 10))
        style.configure('Treeview.Heading', font=('TkDefaultFont', 10, 'bold'))
        style.configure('Title.TLabel', font=('TkDefaultFont', 12, 'bold'))
        style.configure('Action.TButton', padding=(10, 5))
        self.root.columnconfigure(0, weight=1)
        self.root.rowconfigure(1, weight=1)

        header = tk.Frame(self.root, bg='#182b42', padx=16, pady=12)
        header.grid(row=0, column=0, sticky='ew')
        tk.Label(header, text='DBNavi Studio', bg='#182b42', fg='white',
                 font=('TkDefaultFont', 18, 'bold')).pack(side='left')
        if self.on_close is not None:
            ttk.Button(header,text='Disconnect / Profiles',command=self.close).pack(side='right',padx=(12,0))
        tk.Label(header, text='READ ONLY  |  ' + display_version(), bg='#182b42', fg='#bbd5ed',
                 font=('TkDefaultFont', 10, 'bold')).pack(side='right')
        main = ttk.Panedwindow(self.root, orient='horizontal')
        main.grid(row=1, column=0, sticky='nsew', padx=10, pady=10)
        sidebar = ttk.Frame(main, padding=10, width=250)
        workspace = ttk.Frame(main, padding=(8, 4))
        main.add(sidebar, weight=0)
        main.add(workspace, weight=1)
        sidebar.columnconfigure(0, weight=1)
        sidebar.rowconfigure(3, weight=1)
        ttk.Label(sidebar, text='Source explorer', style='Title.TLabel').grid(row=0, column=0, sticky='w')
        ttk.Label(sidebar, textvariable=self.connection, wraplength=235).grid(row=1, column=0, sticky='ew', pady=(5, 8))
        self.refresh_button = ttk.Button(sidebar, text='Refresh source', command=self.refresh)
        self.refresh_button.grid(row=2, column=0, sticky='ew', pady=(0, 6))
        self.objects = self._tree(sidebar, ('schema', 'name'), ('Schema', 'Table'), (75, 150), 3)
        self.objects.bind('<<TreeviewSelect>>', self._selected)
        self.objects.bind('<Double-1>', lambda _: self.describe())
        self.objects.bind('<Return>', lambda _: self.describe())
        self.describe_button = ttk.Button(sidebar, text='Describe table', command=self.describe)
        self.describe_button.grid(row=4, column=0, sticky='ew', pady=(8, 0))
        ttk.Label(sidebar, text='Only objects visible to the configured read service are listed.',
                  wraplength=235).grid(row=5, column=0, sticky='ew', pady=(8, 0))

        workspace.columnconfigure(0, weight=1)
        workspace.rowconfigure(0, weight=1)
        self.tabs = ttk.Notebook(workspace)
        self.tabs.grid(row=0, column=0, sticky='nsew')
        self.details = ttk.Frame(self.tabs, padding=12)
        self.query_tab = ttk.Frame(self.tabs, padding=12)
        self.tabs.add(self.details, text='Table details')
        self.tabs.add(self.query_tab, text='SQL workspace')
        d = self.details
        d.columnconfigure(0, weight=1)
        d.rowconfigure(2, weight=3)
        d.rowconfigure(4, weight=2)
        ttk.Label(d, textvariable=self.table_title, style='Title.TLabel').grid(row=0, column=0, sticky='w')
        self.template_button = ttk.Button(d, text='Insert SELECT template', command=self.template)
        self.template_button.grid(row=1, column=0, sticky='w', pady=(8, 8))
        self.columns = self._tree(d, ('name','type','null','pk','comment'),
                                  ('Column','Native type','Nullable','PK','Description'),
                                  (145,125,75,55,200), 2)
        ttk.Label(d, text='Visible declared foreign keys', style='Title.TLabel').grid(row=3, column=0, sticky='w', pady=(12, 4))
        self.foreign = self._tree(d, ('id','pos','from','table','to'),
                                  ('Constraint','Position','From column','To table','To column'),
                                  (90,70,130,130,130), 4)

        q = self.query_tab
        q.columnconfigure(0, weight=1)
        q.rowconfigure(1, weight=2)
        q.rowconfigure(5, weight=3)
        ttk.Label(q, text='Read query', style='Title.TLabel').grid(row=0, column=0, sticky='w', pady=(0, 6))
        editor = ttk.Frame(q)
        editor.grid(row=1, column=0, sticky='nsew')
        editor.columnconfigure(0, weight=1)
        editor.rowconfigure(0, weight=1)
        self.sql = tk.Text(editor, wrap='none', height=6, undo=True, font=('TkFixedFont', 11),
                           padx=8, pady=7, background='#ffffff', foreground='#172b42')
        self.sql.grid(row=0, column=0, sticky='nsew')
        sy = ttk.Scrollbar(editor, orient='vertical', command=self.sql.yview)
        sx = ttk.Scrollbar(editor, orient='horizontal', command=self.sql.xview)
        sy.grid(row=0, column=1, sticky='ns')
        sx.grid(row=1, column=0, sticky='ew')
        self.sql.configure(yscrollcommand=sy.set, xscrollcommand=sx.set)
        bind = ttk.Frame(q)
        bind.grid(row=2, column=0, sticky='ew', pady=(8, 4))
        bind.columnconfigure(1, weight=1)
        ttk.Label(bind, text='Bind values (JSON array)').grid(row=0, column=0, sticky='w', padx=(0, 8))
        self.params_entry = ttk.Entry(bind, textvariable=self.parameters)
        self.params_entry.grid(row=0, column=1, sticky='ew')
        bar = ttk.Frame(q)
        bar.grid(row=3, column=0, sticky='ew', pady=(4, 8))
        ttk.Label(bar, text='Rows (1–200)').pack(side='left')
        self.rows_entry = ttk.Entry(bar, width=6, textvariable=self.max_rows)
        self.rows_entry.pack(side='left', padx=(5, 12))
        ttk.Label(bar, text='Timeout (ms)').pack(side='left')
        self.timeout_entry = ttk.Entry(bar, width=8, textvariable=self.timeout)
        self.timeout_entry.pack(side='left', padx=(5, 12))
        self.run_button = ttk.Button(bar, text='Run read query', style='Action.TButton', command=self.run)
        self.run_button.pack(side='left')
        self.sql.bind('<Control-Return>', self._run_shortcut)
        ttk.Label(q, textvariable=self.result_status, wraplength=780).grid(row=4, column=0, sticky='ew', pady=(0, 5))
        self.results = self._tree(q, (), (), (), 5)
        ttk.Label(q, text='Display only: values use JSON notation; long cells are marked clipped. No export or edits.',
                  wraplength=780).grid(row=6, column=0, sticky='ew', pady=(6, 0))
        footer = ttk.Label(self.root, textvariable=self.status, anchor='w', padding=(14, 7))
        footer.grid(row=2, column=0, sticky='ew')

    def _tree(self, parent, keys, labels, widths, row):
        ttk = self.ttk
        frame = ttk.Frame(parent)
        frame.grid(row=row, column=0, sticky='nsew')
        frame.columnconfigure(0, weight=1)
        frame.rowconfigure(0, weight=1)
        tree = ttk.Treeview(frame, columns=keys, show='headings', selectmode='browse', height=6)
        tree.grid(row=0, column=0, sticky='nsew')
        y = ttk.Scrollbar(frame, orient='vertical', command=tree.yview)
        x = ttk.Scrollbar(frame, orient='horizontal', command=tree.xview)
        y.grid(row=0, column=1, sticky='ns')
        x.grid(row=1, column=0, sticky='ew')
        tree.configure(yscrollcommand=y.set, xscrollcommand=x.set)
        for key, label, width in zip(keys, labels, widths):
            tree.heading(key, text=label)
            tree.column(key, width=width, minwidth=45, stretch=False)
        return tree

    @staticmethod
    def _clear(tree):
        children = tree.get_children()
        if children:
            tree.delete(*children)

    def _controls(self):
        connected = self.client.dialect is not None
        for widget, active in (
                (self.refresh_button, not self.busy),
                (self.describe_button, not self.busy and self.selected is not None and connected),
                (self.template_button, not self.busy and self.table is not None and connected),
                (self.run_button, not self.busy and connected),
                (self.params_entry, not self.busy),
                (self.rows_entry, not self.busy),
                (self.timeout_entry, not self.busy)):
            widget.configure(state='normal' if active else 'disabled')
        self.sql.configure(state='disabled' if self.busy else 'normal')
        # Do not inspect or change controller state while its worker is running.
        self.objects.configure(selectmode='none' if self.busy else 'browse')

    def _submit(self, message, work, callback):
        if self.busy or self.closed:
            return
        self.busy = True
        self.status.set(message)
        self.pending_callback = callback
        self._controls()
        def worker():
            try:
                self.completions.put((True, work()))
            except Exception as exc:
                self.completions.put((False, public_error(exc)))
        threading.Thread(target=worker, daemon=True).start()
        self.poll_id = self.root.after(40, self._poll)

    def _poll(self):
        self.poll_id = None
        if self.closed:
            return
        try:
            ok, value = self.completions.get_nowait()
        except queue.Empty:
            self.poll_id = self.root.after(40, self._poll)
            return
        self.busy = False
        callback, self.pending_callback = self.pending_callback, None
        try:
            if ok:
                callback(value)
            else:
                self.status.set(value)
                if self.result_status.get()=='Running read query…':
                    self.result_status.set('No result: read failed.')
                if self.client.dialect is None:
                    self.connection.set('Not connected')
        except Exception as exc:
            self.status.set(public_error(exc))
        finally:
            self._controls()

    def _clear_details(self):
        self.table = None
        self._clear(self.columns)
        self._clear(self.foreign)
        self.table_title.set('Select a visible table, then choose Describe.')

    def _clear_results(self):
        self._clear(self.results)
        self.results.configure(columns=())
        self.result_status.set('No result to display.')

    def refresh(self):
        if self.busy or self.closed:
            return
        self._clear(self.objects)
        self.names = {}
        self.selected = None
        self._clear_details()
        self._clear_results()
        self.connection.set('Checking configured read source…')
        self._submit('Discovering capabilities and visible tables…', self.client.refresh, self._show_source)

    def _show_source(self, result):
        dialect, objects = result
        self.connection.set(dialect + ' · read only · ' + str(len(objects)) + ' visible tables')
        for i, obj in enumerate(objects):
            iid = 'o' + str(i)
            self.names[iid] = obj.name
            self.objects.insert('', 'end', iid=iid, values=(display_text(obj.schema or '—', 128),
                                                           display_text(obj.name, 128)))
        self.status.set('Source ready. Select a table or use the SQL workspace.')

    def _selected(self, _event=None):
        if self.busy or self.closed:
            return
        selected = self.objects.selection()
        name = self.names.get(selected[0]) if selected else None
        if name != self.selected:
            self.selected = name
            self._clear_details()
        self._controls()

    def describe(self):
        if self.busy or self.selected is None:
            return
        name = self.selected
        self._clear_details()
        self._submit('Reading table metadata…', lambda: self.client.describe(name), self._show_table)

    def _show_table(self, table):
        self.table = table
        self.table_title.set(display_text(table.object.name, 128) + ' · ' + str(len(table.columns)) + ' columns')
        for col in table.columns:
            nullable = 'unknown' if col.nullable is None else 'yes' if col.nullable else 'no'
            self.columns.insert('', 'end', values=(display_text(col.name), display_text(col.native_type),
                                nullable, col.pk_position or '', display_text(col.description) if col.description else ''))
        for cid, pos, a, t, b in table.foreign_keys:
            self.foreign.insert('', 'end', values=(cid, pos, display_text(a), display_text(t), display_text(b)))
        self.tabs.select(self.details)
        self.status.set('Table metadata loaded. No source rows were read.')

    def template(self):
        if self.busy or self.table is None:
            return
        try:
            sql = self.client.select_template(self.table)
            # An explicit editor replacement is required if text already exists.
            if self.sql.get('1.0', 'end-1c').strip():
                from tkinter import messagebox
                if not messagebox.askyesno('Replace editor?', 'Replace the current SQL and bind values with the SELECT template?', parent=self.root):
                    return
            self.sql.delete('1.0', 'end')
            self.sql.insert('1.0', sql)
            self.parameters.set('[]')
            self.tabs.select(self.query_tab)
            self.sql.focus_set()
            self.status.set('SELECT template inserted. Run it only after review.')
        except NaviError as exc:
            self.status.set(public_error(exc))

    def _run_shortcut(self, _event):
        self.run()
        return 'break'

    def run(self):
        if self.busy or self.closed or self.client.dialect is None:
            return
        self._clear_results()
        try:
            rows = int(self.max_rows.get())
            timeout = int(self.timeout.get())
        except ValueError:
            self.status.set('INVALID_ARGUMENT — Enter integer row and timeout limits.')
            return
        sql = self.sql.get('1.0', 'end-1c')
        params = self.parameters.get()
        self.result_status.set('Running read query…')
        self._submit('Running through the configured read-only service…',
                     lambda: self.client.query(sql, params, rows, timeout), self._show_grid)

    def _show_grid(self, grid):
        ids = tuple('c' + str(i) for i in range(len(grid.columns)))
        self.results.configure(columns=ids)
        for key, label in zip(ids, grid.columns):
            self.results.heading(key, text=label)
            self.results.column(key, width=150, minwidth=60, stretch=False)
        for row in grid.rows:
            self.results.insert('', 'end', values=row)
        suffix = ' · result truncated by service' if grid.truncated else ''
        self.result_status.set(str(grid.row_count) + ' returned rows · ' + str(grid.elapsed_ms) + ' ms' + suffix)
        self.status.set('Read complete. Values are displayed locally only.')

    def close(self):
        if self.busy:
            self.status.set('A bounded operation is still running. Close after it finishes.')
            return
        self.closed = True
        if self.poll_id is not None:
            self.root.after_cancel(self.poll_id)
        callback=self.on_close
        self.root.destroy()
        self.client=None
        self.on_close=None
        if callback is not None:
            callback()
