"""Runnable Tk desktop workspace for the read-only DBNavi contract.

Tk is imported only when launching the optional desktop app. Explicit local SQL
files contain editor text only; source reads still require a separate action.
"""
from __future__ import annotations

import queue
import threading
from pathlib import Path

from . import display_version
from .core import NaviError
from .studio_client import StudioClient, QueryGrid, display_text, public_error
from .studio_erd import filter_objects, build_diagram, layout_diagram, MAX_TABLES
from .studio_editor import (EditorTabs, MAX_TABS, lex, normalize_keywords, completion_options,
                            validate_input, visible_rows)
from .studio_sql_files import SqlFileError, read_sql_file, save_sql_file
from .studio_csv import CsvExportError, build_csv_export, inspect_csv_target, write_csv_file
from .studio_keyboard import StudioKeyboard
from .studio_find import SqlFindBar
from .studio_layout import FlowRow, configure_tree_style, fit_window, pixels, wrap_label
from .studio_scroll import ScrollArea


def launch(service, *, protected_paths=()):
    try:
        import tkinter as tk
        from tkinter import ttk
    except ImportError:
        raise NaviError('SOURCE_UNAVAILABLE', 'Tkinter is required for Studio') from None
    try:
        root = tk.Tk()
    except tk.TclError:
        raise NaviError('SOURCE_UNAVAILABLE', 'Studio requires a desktop display') from None
    StudioApp(root, StudioClient(service,protected_paths=protected_paths), tk, ttk)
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
        self.scroll_areas = []
        self.selected = None
        self.table = None
        self.names = {}
        self.visible_objects = ()
        self.diagram = None
        self.diagram_nodes = {}
        self.diagram_edges = {}
        self.search = tk.StringVar(master=root, value='')
        self.erd_status = tk.StringVar(master=root, value='Filter visible tables and build a diagram (1–12 tables).')
        self.relation_detail = tk.StringVar(master=root, value='Select a relationship to inspect its ordered column pairs.')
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
        self.editor_tabs=EditorTabs()
        self.active_editor=self.editor_tabs.tabs[0]
        self.editor_frames={}
        self.loading_editor=False
        self.sql_file_status=tk.StringVar(master=root,value='Unsaved query. Only SQL text is saved to a file.')
        self.result_search=tk.StringVar(master=root,value='')
        self.filtered_count=tk.StringVar(master=root,value='')
        root.title('DBNavi Studio — ' + (display_text(profile_name,80) + ' — ' if profile_name else '') + display_version())
        root.protocol('WM_DELETE_WINDOW', self.close)
        self._build()
        for area in self.scroll_areas:
            area.bind_focus()
        self.keyboard = StudioKeyboard(self)
        fit_window(root, preferred=(1180, 780), minimum=(900, 620))
        self._controls()
        if client.dialect is None:
            self.refresh()
        else:
            self._show_source((client.dialect,client.objects))
        self.search_entry.focus_set()

    def _build(self):
        tk, ttk = self.tk, self.ttk
        style = ttk.Style(self.root)
        if 'clam' in style.theme_names():
            style.theme_use('clam')
        self.tree_style = configure_tree_style(self.root, ttk)
        style.configure('Title.TLabel', font=('TkDefaultFont', 12, 'bold'))
        style.configure('Action.TButton', padding=(10, 5))
        self.root.columnconfigure(0, weight=1)
        self.root.rowconfigure(1, weight=1)

        header = tk.Frame(self.root, bg='#182b42', padx=16, pady=12)
        header.grid(row=0, column=0, sticky='ew')
        header.columnconfigure(0, weight=1)
        tk.Label(header, text='DBNavi Studio', bg='#182b42', fg='white',
                 font=('TkDefaultFont', 18, 'bold')).grid(row=0, column=0, rowspan=2, sticky='w')
        if self.on_close is not None:
            ttk.Button(header,text='Disconnect / Profiles',command=self.close).grid(
                row=0, column=2, sticky='e', padx=(12,0))
        tk.Label(header, text='READ ONLY  |  ' + display_version(), bg='#182b42', fg='#bbd5ed',
                 font=('TkDefaultFont', 10, 'bold')).grid(
                     row=1, column=1, columnspan=2, sticky='e', pady=(3,0))
        ttk.Button(header, text='Keyboard (F1)',
                   command=lambda: self.keyboard.show_help()).grid(
                       row=0, column=1, sticky='e', padx=(12,0))
        main = ttk.Panedwindow(self.root, orient='horizontal')
        main.grid(row=1, column=0, sticky='nsew', padx=10, pady=10)
        sidebar = ttk.Frame(main, padding=10, width=250)
        workspace = ttk.Frame(main, padding=(8, 4))
        main.add(sidebar, weight=0)
        main.add(workspace, weight=1)
        sidebar.columnconfigure(0, weight=1)
        sidebar.rowconfigure(4, weight=1)
        ttk.Label(sidebar, text='Source explorer', style='Title.TLabel').grid(row=0, column=0, sticky='w')
        ttk.Label(sidebar, textvariable=self.connection, wraplength=235).grid(row=1, column=0, sticky='ew', pady=(5, 8))
        self.refresh_button = ttk.Button(sidebar, text='Refresh source', command=self.refresh)
        self.refresh_button.grid(row=2, column=0, sticky='ew', pady=(0, 6))
        search_frame=ttk.Frame(sidebar)
        search_frame.grid(row=3,column=0,sticky='ew',pady=(0,6))
        search_frame.columnconfigure(0,weight=1)
        ttk.Label(search_frame,text='Search table / schema').grid(row=0,column=0,sticky='w')
        self.search_entry = ttk.Entry(search_frame, textvariable=self.search)
        self.search_entry.grid(row=1,column=0,sticky='ew',pady=(2,0))
        self.search.trace_add('write', self._filter_changed)
        self.objects = self._tree(sidebar, ('schema', 'name'), ('Schema', 'Table'), (75, 150), 4)
        self.objects.bind('<<TreeviewSelect>>', self._selected)
        self.objects.bind('<Double-1>', lambda _: self.describe())
        self.objects.bind('<Return>', lambda _: self.describe())
        self.describe_button = ttk.Button(sidebar, text='Describe table', command=self.describe)
        self.describe_button.grid(row=5, column=0, sticky='ew', pady=(8, 0))
        self.erd_button=ttk.Button(sidebar,text='Build ERD for filtered tables',command=self.build_erd)
        self.erd_button.grid(row=6,column=0,sticky='ew',pady=(6,0))
        ttk.Label(sidebar, text='Only objects visible to the configured read service are listed.',
                  wraplength=235).grid(row=7, column=0, sticky='ew', pady=(8, 0))

        workspace.columnconfigure(0, weight=1)
        workspace.rowconfigure(0, weight=1)
        self.tabs = ttk.Notebook(workspace)
        self.tabs.grid(row=0, column=0, sticky='nsew')
        self.details_area = self._scroll_view(self.tabs, padding=12)
        self.query_area = self._scroll_view(self.tabs, padding=12)
        self.details = self.details_area.frame
        self.query_tab = self.query_area.frame
        self.tabs.add(self.details, text='Table details')
        self.tabs.add(self.query_tab, text='SQL workspace')
        self.erd_area=self._scroll_view(self.tabs,padding=12)
        self.erd_tab=self.erd_area.frame
        self.tabs.add(self.erd_tab,text='ERD')
        self._build_erd()
        from .studio_ai_panel import AIQueryPanel
        self.ai_panel=AIQueryPanel(self,self.tabs)
        self.tabs.add(self.ai_panel.frame,text='AI query')
        from .studio_performance_panel import PerformancePanel
        self.performance=PerformancePanel(self,self.tabs)
        self.tabs.add(self.performance.frame,text='Performance')
        from .studio_history_panel import HistoryPanel
        self.history=HistoryPanel(self,self.tabs)
        self.tabs.add(self.history.frame,text='History')
        d = self.details_area.content
        d.columnconfigure(0, weight=1)
        d.rowconfigure(2, weight=3)
        d.rowconfigure(4, weight=2)
        ttk.Label(d, textvariable=self.table_title, style='Title.TLabel',
                  wraplength=740).grid(row=0, column=0, sticky='ew')
        self.template_button = ttk.Button(d, text='Insert SELECT template', command=self.template)
        self.template_button.grid(row=1, column=0, sticky='w', pady=(8, 8))
        self.columns = self._tree(d, ('name','type','null','pk','comment'),
                                  ('Column','Native type','Nullable','PK','Description'),
                                  (145,125,75,55,200), 2)
        ttk.Label(d, text='Visible declared foreign keys', style='Title.TLabel',
                  wraplength=740).grid(row=3, column=0, sticky='ew', pady=(12, 4))
        self.foreign = self._tree(d, ('id','pos','from','table','to'),
                                  ('Constraint','Position','From column','To table','To column'),
                                  (90,70,130,130,130), 4)

        q = self.query_area.content
        q.columnconfigure(0, weight=1)
        q.rowconfigure(1, weight=2)
        q.rowconfigure(5, weight=3)
        tools=ttk.Frame(q)
        tools.grid(row=0,column=0,sticky='ew',pady=(0,6))
        tools.columnconfigure(0,weight=1)
        self.query_tabs=ttk.Notebook(tools,height=1)
        self.query_tabs.grid(row=0,column=0,columnspan=3,sticky='ew')
        self._add_editor_frame(self.active_editor)
        self.query_tabs.bind('<<NotebookTabChanged>>',self._switch_editor)
        actions=ttk.Frame(tools)
        actions.grid(row=1,column=0,columnspan=3,sticky='ew',pady=(5,0))
        self.new_query_button=ttk.Button(actions,text='New query',command=self.new_query)
        self.close_query_button=ttk.Button(actions,text='Close query',command=self.close_query)
        self.format_button=ttk.Button(actions,text='Format keywords',command=self.format_query)
        self.complete_button=ttk.Button(actions,text='Complete (Ctrl+Space)',command=self.complete_query)
        self.validate_button=ttk.Button(actions,text='Check inputs',command=self.check_inputs)
        FlowRow(actions, (self.new_query_button,self.close_query_button,self.format_button,
                          self.complete_button,self.validate_button), gap=5)
        files=ttk.Frame(tools)
        files.grid(row=2,column=0,columnspan=3,sticky='ew',pady=(5,0))
        self.open_sql_button=ttk.Button(files,text='Open SQL',command=self.open_sql_file)
        self.save_sql_button=ttk.Button(files,text='Save SQL',command=self.save_sql_file)
        self.save_sql_as_button=ttk.Button(files,text='Save SQL as',command=self.save_sql_file_as)
        ttk.Label(tools,textvariable=self.sql_file_status,wraplength=700).grid(
            row=3,column=0,columnspan=3,sticky='w',pady=(3,0))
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
        for tag,color in (('keyword','#235fa7'),('string','#2f7656'),('identifier','#684a96'),('number','#a35c18'),('comment','#78828d'),('parameter','#8c3d73')):
            self.sql.tag_configure(tag,foreground=color)
        self.sql.bind('<<Modified>>',self._editor_modified)
        self.sql.bind('<Control-space>',self._complete_shortcut)
        self.sql.bind('<Control-o>',self._open_sql_shortcut)
        self.sql.bind('<Control-s>',self._save_sql_shortcut)
        self.sql.bind('<Control-Shift-S>',self._save_sql_as_shortcut)
        self.sql_find = SqlFindBar(self, tools, files)
        FlowRow(files, (self.open_sql_button, self.save_sql_button, self.save_sql_as_button,
                        self.sql_find.button), gap=5)
        bind = ttk.Frame(q)
        bind.grid(row=2, column=0, sticky='ew', pady=(8, 4))
        bind.columnconfigure(1, weight=1)
        ttk.Label(bind, text='Bind values (JSON array)').grid(row=0, column=0, sticky='w', padx=(0, 8))
        self.params_entry = ttk.Entry(bind, textvariable=self.parameters)
        self.params_entry.grid(row=0, column=1, sticky='ew')
        bar = ttk.Frame(q)
        bar.grid(row=3, column=0, sticky='ew', pady=(4, 8))
        row_limit = ttk.Frame(bar)
        ttk.Label(row_limit, text='Rows (1–200)').pack(side='left')
        self.rows_entry = ttk.Entry(row_limit, width=6, textvariable=self.max_rows)
        self.rows_entry.pack(side='left', padx=(5, 12))
        time_limit = ttk.Frame(bar)
        ttk.Label(time_limit, text='Timeout (ms)').pack(side='left')
        self.timeout_entry = ttk.Entry(time_limit, width=8, textvariable=self.timeout)
        self.timeout_entry.pack(side='left', padx=(5, 12))
        self.run_button = ttk.Button(bar, text='Run read query', style='Action.TButton', command=self.run)
        FlowRow(bar, (row_limit, time_limit, self.run_button), gap=5)
        self.sql.bind('<Control-Return>', self._run_shortcut)
        result_bar=ttk.Frame(q)
        result_bar.grid(row=4,column=0,sticky='ew',pady=(0,5))
        result_bar.columnconfigure(1,weight=1)
        ttk.Label(result_bar,textvariable=self.result_status,wraplength=760).grid(row=0,column=0,columnspan=3,sticky='w')
        ttk.Label(result_bar,text='Search returned cells').grid(row=1,column=0,sticky='w',padx=(0,6))
        self.result_search_entry=ttk.Entry(result_bar,textvariable=self.result_search)
        self.result_search_entry.grid(row=1,column=1,sticky='ew',padx=(0,8))
        ttk.Label(result_bar,textvariable=self.filtered_count).grid(row=1,column=2,sticky='e')
        self.export_csv_button=ttk.Button(result_bar,text='Export displayed CSV',command=self.export_csv)
        self.export_csv_button.grid(row=2,column=0,sticky='w',pady=(5,0))
        ttk.Label(result_bar,text='Current filtered and sorted display rows',wraplength=400).grid(
            row=2,column=1,columnspan=2,sticky='w',padx=(0,8),pady=(5,0))
        self.result_search.trace_add('write',self._filter_grid)
        self.results = self._tree(q, (), (), (), 5)
        ttk.Label(q, text='Last executed read per tab. Search, sort and CSV use returned display cells only. No result editing.',
                  wraplength=780).grid(row=6, column=0, sticky='ew', pady=(6, 0))
        footer = ttk.Label(self.root, textvariable=self.status, anchor='w', padding=(14, 7))
        footer.grid(row=2, column=0, sticky='ew')
        # Labels follow their allocated width; only presentation is changed.
        pending = list(self.root.winfo_children())
        while pending:
            widget = pending.pop()
            pending.extend(widget.winfo_children())
            if (widget.winfo_class() in ('TLabel', 'Label')
                    and widget.winfo_pixels(widget.cget('wraplength') or 0) > 0):
                if widget.winfo_manager() == 'grid':
                    widget.grid_configure(sticky='ew')
                    wrap_label(widget, padding=0)
                elif (widget.winfo_manager() == 'pack'
                      and widget.pack_info().get('side') in ('top', 'bottom')):
                    widget.pack_configure(fill='x')
                    wrap_label(widget, padding=0)

    def _scroll_view(self, parent, *, padding=10):
        # Let forms follow a constrained physical viewport even when fonts are
        # large. Scaling this floor would stretch entries wider than that view;
        # controls already measure their fonts and action rows wrap separately.
        area = ScrollArea(parent, self.tk, self.ttk, padding=padding,
                          min_width=480)
        self.scroll_areas.append(area)
        return area

    def _tree(self, parent, keys, labels, widths, row):
        ttk = self.ttk
        frame = ttk.Frame(parent)
        frame.grid(row=row, column=0, sticky='nsew')
        frame.columnconfigure(0, weight=1)
        frame.rowconfigure(0, weight=1)
        tree = ttk.Treeview(frame, columns=keys, show='headings', selectmode='browse', height=6,
                           style=self.tree_style)
        tree.grid(row=0, column=0, sticky='nsew')
        y = ttk.Scrollbar(frame, orient='vertical', command=tree.yview)
        x = ttk.Scrollbar(frame, orient='horizontal', command=tree.xview)
        y.grid(row=0, column=1, sticky='ns')
        x.grid(row=1, column=0, sticky='ew')
        tree.configure(yscrollcommand=y.set, xscrollcommand=x.set)
        for key, label, width in zip(keys, labels, widths):
            tree.heading(key, text=label)
            tree.column(key, width=pixels(self.root,width), minwidth=pixels(self.root,45), stretch=False)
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
                (self.new_query_button, not self.busy and len(self.editor_tabs.tabs)<MAX_TABS),
                (self.close_query_button, not self.busy and len(self.editor_tabs.tabs)>1),
                (self.open_sql_button, not self.busy and not self.closed),
                (self.save_sql_button, not self.busy and not self.closed),
                (self.save_sql_as_button, not self.busy and not self.closed),
                (self.format_button, not self.busy),
                (self.complete_button, not self.busy and connected),
                (self.validate_button, not self.busy),
                (self.result_search_entry, not self.busy and self.active_editor.grid is not None),
                (self.export_csv_button, self._csv_export_ready()),
                (self.search_entry, not self.busy),
                (self.erd_button, not self.busy and connected and 1<=len(self.names)<=MAX_TABLES),
                (self.describe_button, not self.busy and self.selected is not None and connected),
                (self.template_button, not self.busy and self.table is not None and connected),
                (self.run_button, not self.busy and connected),
                (self.params_entry, not self.busy),
                (self.rows_entry, not self.busy),
                (self.timeout_entry, not self.busy)):
            widget.configure(state='normal' if active else 'disabled')
        self.sql.configure(state='disabled' if self.busy else 'normal')
        self.sql_find.controls()
        for state,frame in self.editor_frames.items():
            self.query_tabs.tab(frame,state='disabled' if self.busy and state is not self.active_editor else 'normal')
        # Do not inspect or change controller state while its worker is running.
        self.objects.configure(selectmode='none' if self.busy else 'browse')
        self.ai_panel.controls()
        self.performance.controls()
        self.history.controls()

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
                if self.erd_status.get()=='Collecting declared table metadata…':
                    self._clear_erd()
                    self.erd_status.set('No diagram: metadata collection failed. Refresh and narrow the scope.')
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
        self.active_editor.clear_result()
        self._clear(self.results)
        self.results.configure(columns=())
        self.result_status.set('No result to display.')
        self.result_search.set('')
        self.filtered_count.set('')
        self._csv_controls()

    def refresh(self):
        if self.busy or self.closed:
            return
        self.visible_objects=()
        self._clear(self.objects)
        self.names = {}
        self.selected = None
        self._clear_erd()
        self._clear_details()
        self.editor_tabs.clear_results()
        self._clear_results()
        self.ai_panel.reset(())
        self.performance.reset()
        self.history.reset()
        self.connection.set('Checking configured read source…')
        self._submit('Discovering capabilities and visible tables…', self.client.refresh, self._show_source)

    def _show_source(self, result):
        dialect, objects = result
        self.connection.set(dialect + ' · read only · ' + str(len(objects)) + ' visible tables')
        self.visible_objects=objects
        self.ai_panel.reset(objects)
        self.performance.reset()
        self.history.reset()
        self._render_filtered()
        self.status.set('Source ready. Search tables, describe a table or build an ERD.')

    def _render_filtered(self):
        self._clear(self.objects)
        self.names={}
        self.selected=None
        self._clear_details()
        self._clear_erd()
        try:
            objects=filter_objects(self.visible_objects,self.search.get())
        except NaviError as exc:
            self.status.set(public_error(exc))
            return
        for i,obj in enumerate(objects):
            iid='o'+str(i)
            self.names[iid]=obj.name
            self.objects.insert('','end',iid=iid,values=(display_text(obj.schema or '—',128),display_text(obj.name,128)))
        self.erd_status.set(str(len(objects))+' filtered tables. Build ERD for 1–12 tables.')

    def _filter_changed(self,*_args):
        if self.busy or self.closed:
            return
        self._render_filtered()
        self._controls()

    def _build_erd(self):
        tk,ttk=self.tk,self.ttk
        tab=self.erd_area.content
        tab.columnconfigure(0,weight=1)
        tab.rowconfigure(1,weight=4)
        tab.rowconfigure(3,weight=2)
        tab.rowconfigure(5,weight=1)
        ttk.Label(tab,textvariable=self.erd_status,wraplength=750).grid(row=0,column=0,sticky='ew',pady=(0,6))
        frame=ttk.Frame(tab)
        frame.grid(row=1,column=0,sticky='nsew')
        frame.columnconfigure(0,weight=1)
        frame.rowconfigure(0,weight=1)
        self.canvas=tk.Canvas(frame,background='#f4f7fa',highlightthickness=0)
        self.canvas.grid(row=0,column=0,sticky='nsew')
        x=ttk.Scrollbar(frame,orient='horizontal',command=self.canvas.xview)
        y=ttk.Scrollbar(frame,orient='vertical',command=self.canvas.yview)
        x.grid(row=1,column=0,sticky='ew')
        y.grid(row=0,column=1,sticky='ns')
        self.canvas.configure(xscrollcommand=x.set,yscrollcommand=y.set)
        ttk.Label(tab,text='Declared FK constraints — child → referenced table',style='Title.TLabel',
                  wraplength=740).grid(row=2,column=0,sticky='ew',pady=(9,4))
        self.relations=self._tree(tab,('child','parent','constraint','pairs'),('Child','Referenced','Constraint','Pairs'),(150,150,100,80),3)
        self.relations.configure(height=3)
        self.relations.bind('<<TreeviewSelect>>',self._select_relation)
        ttk.Label(tab,textvariable=self.relation_detail,wraplength=750,justify='left').grid(row=4,column=0,sticky='ew',pady=(6,0))
        self.relation_pairs=self._tree(tab,('position','child','target'),('Position','Child column','Referenced column'),(75,240,240),5)
        self.relation_pairs.configure(height=3)
        ttk.Label(tab,text='PK/FK metadata only. Double-click a table card to describe it. No inferred cardinality or row data.',wraplength=750).grid(row=6,column=0,sticky='ew',pady=(6,0))

    def _clear_erd(self):
        self.diagram=None
        self.diagram_nodes={}
        self.diagram_edges={}
        self.canvas.delete('all')
        self.canvas.configure(scrollregion=(0,0,0,0))
        self._clear(self.relations)
        self._clear(self.relation_pairs)
        self.relation_detail.set('Select a relationship to inspect its ordered column pairs.')
        self.erd_status.set('Build a diagram from 1–12 filtered tables.')

    def build_erd(self):
        if self.busy or self.closed or self.client.dialect is None or not 1<=len(self.names)<=MAX_TABLES:
            return
        names=tuple(self.names.values())
        self._clear_erd()
        self.tabs.select(self.erd_tab)
        self.erd_status.set('Collecting declared table metadata…')
        self._submit('Building a metadata-only ERD…',lambda:build_diagram(self.client,names),self._show_erd)

    def _show_erd(self,graph):
        self.diagram=graph
        nodes,edges,bounds=layout_diagram(graph)
        self.canvas.configure(scrollregion=bounds)
        self.canvas.xview_moveto(0)
        self.canvas.yview_moveto(0)
        for edge in edges:
            self.diagram_edges[edge.index]=self.canvas.create_line(*edge.points,fill='#8194a8',width=1.5,arrow='last',arrowshape=(8,10,4))
        for i,(node,table) in enumerate(zip(nodes,graph.tables)):
            tag='node'+str(i)
            self.diagram_nodes[tag]=table.object.name
            x,y,w,h=node.x,node.y,node.width,node.height
            self.canvas.create_rectangle(x,y,x+w,y+h,fill='white',outline='#b8c7d5',tags=(tag,))
            self.canvas.create_rectangle(x,y,x+w,y+34,fill='#182b42',outline='#182b42',tags=(tag,))
            self.canvas.create_text(x+10,y+17,anchor='w',text=display_text(node.name,38),fill='white',font=('TkDefaultFont',11,'bold'),tags=(tag,))
            fk={a for _,_,a,_,_ in table.foreign_keys}
            for j,col in enumerate(table.columns):
                cy=y+43+22*j
                marks=('PK '+str(col.pk_position) if col.pk_position else '')+(' FK' if col.name in fk else '')
                self.canvas.create_text(x+10,cy,anchor='w',text=display_text(marks.strip() or '—',10),fill='#246c57',font=('TkDefaultFont',9,'bold'),tags=(tag,))
                self.canvas.create_text(x+77,cy,anchor='w',text=display_text(col.name,23),fill='#172b42',tags=(tag,))
                self.canvas.create_text(x+w-10,cy,anchor='e',text=display_text(col.native_type,15),fill='#52667e',tags=(tag,))
            self.canvas.tag_bind(tag,'<Double-1>',lambda _e,n=table.object.name:self._diagram_describe(n))
        for i,rel in enumerate(graph.relationships):
            self.relations.insert('','end',iid='r'+str(i),values=(display_text(rel.source,128),display_text(rel.target,128),rel.constraint_id,len(rel.pairs)))
        self.erd_status.set(f'{len(graph.tables)} tables · {len(graph.relationships)} declared FK constraints · {graph.omitted_constraints} visible constraints outside scope. Metadata snapshot not guaranteed.')
        self.status.set('ERD loaded. No source data rows were read.')

    def _select_relation(self,_event=None):
        if self.busy or self.diagram is None:
            return
        for line in self.diagram_edges.values():
            self.canvas.itemconfigure(line,fill='#8194a8',width=1.5)
        self._clear(self.relation_pairs)
        sel=self.relations.selection()
        if not sel:
            self.relation_detail.set('Select a relationship to inspect its ordered column pairs.')
            return
        index=int(sel[0][1:])
        r=self.diagram.relationships[index]
        self.canvas.itemconfigure(self.diagram_edges[index],fill='#176e59',width=3)
        self.canvas.tag_raise(self.diagram_edges[index])
        for pos,(a,b) in enumerate(r.pairs,1):
            self.relation_pairs.insert('','end',values=(pos,display_text(a),display_text(b) if b is not None else '(implicit; not named)'))
        self.relation_detail.set('FK '+str(r.constraint_id)+' · '+str(len(r.pairs))+' ordered column pairs'+(' · implicit target columns' if r.implicit_target else ''))

    def _diagram_describe(self,name):
        if self.busy or self.closed or self.diagram is None:
            return
        iid=next((i for i,n in self.names.items() if n==name),None)
        if iid is not None:
            self.objects.selection_set(iid)
            self.objects.see(iid)
            self._selected()
            self.describe()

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

    def _add_editor_frame(self,state):
        frame=self.ttk.Frame(self.query_tabs,height=1)
        self.editor_frames[state]=frame
        self.query_tabs.add(frame,text=state.title)
        return frame

    def _refresh_file_labels(self):
        for state,frame in self.editor_frames.items():
            self.query_tabs.tab(frame,text=state.title)
        state=self.active_editor
        if state.file_snapshot is None:
            label='Unsaved query. Only SQL text is saved to a file.'
        else:
            label=display_text(state.file_snapshot.path,512)
            label+=(' — modified' if state.dirty else ' — saved SQL text')
        self.sql_file_status.set(label)

    def _save_editor(self):
        state=self.active_editor
        state.sql=self.sql.get('1.0','end-1c')
        state.parameters=self.parameters.get()
        state.rows=self.max_rows.get()
        state.timeout=self.timeout.get()
        state.result_status=self.result_status.get()
        state.search=self.result_search.get()
        self._refresh_file_labels()

    def _load_editor(self,state):
        self.sql_find.reset()
        self.loading_editor=True
        try:
            self.active_editor=state
            self.sql.delete('1.0','end')
            self.sql.insert('1.0',state.sql)
            self.sql.edit_reset()
            self.sql.edit_modified(False)
            self.parameters.set(state.parameters)
            self.max_rows.set(state.rows)
            self.timeout.set(state.timeout)
            self.result_status.set(state.result_status)
            self.result_search.set(state.search)
            self._render_grid()
            self._highlight()
        finally:
            self.loading_editor=False
        self._refresh_file_labels()
        self._controls()

    def _store_sql_editor(self,state,*,save_as=False):
        """Save a captured tab. Return False without changing its baseline on failure."""
        from tkinter import filedialog, messagebox
        snapshot=state.file_snapshot
        try:
            if save_as or snapshot is None:
                options={'parent':self.root,'title':'Save SQL text',
                         'defaultextension':'.sql','filetypes':(('SQL files','*.sql'),),
                         'confirmoverwrite':False,
                         'initialfile':snapshot.path.name if snapshot is not None else state.name.replace(' ','_')+'.sql'}
                if snapshot is not None:
                    options['initialdir']=str(snapshot.path.parent)
                selected=filedialog.asksaveasfilename(**options)
                if not selected:
                    self.status.set('SQL save cancelled. Editor contents were kept.')
                    return False
                path=Path(selected)
                # A missing current file is still a conflict, even through Save As.
                expected=snapshot if snapshot is not None and path.resolve()==snapshot.path else None
                if path.exists() or path.is_symlink():
                    _,observed=read_sql_file(path,protected_paths=self.client.protected_paths)
                    if not messagebox.askyesno('Replace SQL file?',
                            'Replace the SQL text in '+display_text(observed.path,512)+'?',parent=self.root):
                        self.status.set('SQL save cancelled. Editor contents were kept.')
                        return False
                    # Save As to the current file cannot bypass its stale-file check.
                    if expected is None:
                        expected=observed
            else:
                path=snapshot.path
                expected=snapshot
            written=save_sql_file(path,state.sql,expected_snapshot=expected,
                                  protected_paths=self.client.protected_paths)
        except SqlFileError as exc:
            self.status.set(exc.message)
            return False
        except Exception:
            self.status.set('SQL file could not be saved. Check the file and directory permissions.')
            return False
        state.file_snapshot=written
        state.saved_sql=state.sql
        self._refresh_file_labels()
        self.status.set('SQL text saved. Bind values, results and connection settings were not saved.')
        return True

    def _confirm_unsaved_sql(self,state,action):
        if not state.dirty:
            return True
        from tkinter import messagebox
        label=display_text(state.file_snapshot.path if state.file_snapshot is not None else state.name,512)
        choice=messagebox.askyesnocancel('Save SQL changes?',
            'Save SQL changes in '+label+' before '+action+'?\n\n'
            'Yes saves SQL text only. No discards these edits. Cancel keeps the tab open. '
            'Bind values and query results are temporary.',parent=self.root)
        if choice is None:
            self.status.set('Cancelled. Query tabs and editor contents were kept.')
            return False
        return self._store_sql_editor(state) if choice else True

    def open_sql_file(self):
        if self.busy or self.closed:
            return False
        from tkinter import filedialog
        self._save_editor()
        try:
            selected=filedialog.askopenfilename(parent=self.root,title='Open SQL text',
                                                filetypes=(('SQL files','*.sql'),))
            if not selected:
                self.status.set('SQL open cancelled. Editor contents were kept.')
                return False
            # Reject an invalid selection before asking to discard any current edit.
            read_sql_file(selected,protected_paths=self.client.protected_paths)
            state=self.active_editor
            if not self._confirm_unsaved_sql(state,'opening another SQL file'):
                return False
            # The preceding Save could target this same file. Never apply stale text.
            sql,snapshot=read_sql_file(selected,protected_paths=self.client.protected_paths)
        except SqlFileError as exc:
            self.status.set(exc.message)
            return False
        except Exception:
            self.status.set('SQL file could not be opened. Choose an existing readable UTF-8 .sql file.')
            return False
        state.sql=state.saved_sql=sql
        state.file_snapshot=snapshot
        state.parameters='[]'
        state.rows='100'
        state.timeout='1500'
        state.clear_result()
        state.result_status='SQL file opened. No query executed.'
        self._load_editor(state)
        self.tabs.select(self.query_tab)
        self.sql.focus_set()
        self.status.set('SQL file opened. Review the SQL and bind values before running a read.')
        return True

    def save_sql_file(self):
        if self.busy or self.closed:
            return False
        self._save_editor()
        return self._store_sql_editor(self.active_editor)

    def save_sql_file_as(self):
        if self.busy or self.closed:
            return False
        self._save_editor()
        return self._store_sql_editor(self.active_editor,save_as=True)

    def _open_sql_shortcut(self,_event=None):
        self.open_sql_file()
        return 'break'

    def _save_sql_shortcut(self,_event=None):
        self.save_sql_file()
        return 'break'

    def _save_sql_as_shortcut(self,_event=None):
        self.save_sql_file_as()
        return 'break'

    def _switch_editor(self,_event=None):
        if self.closed or self.loading_editor:
            return
        selected=self.query_tabs.select()
        state=next((s for s,f in self.editor_frames.items() if str(f)==selected),None)
        if state is None or state is self.active_editor:
            return
        if self.busy:
            self.query_tabs.select(self.editor_frames[self.active_editor])
            return
        self._save_editor()
        self._load_editor(state)

    def new_query(self):
        if self.busy or self.closed:
            return
        try:
            self._save_editor()
            state=self.editor_tabs.add()
            frame=self._add_editor_frame(state)
            self.query_tabs.select(frame)
            self._switch_editor()
            self.status.set(state.name+' opened with an empty editor.')
        except NaviError as exc:
            self.status.set(public_error(exc))

    def close_query(self):
        if self.busy or self.closed or len(self.editor_tabs.tabs)<=1:
            return
        from tkinter import messagebox
        self._save_editor()
        old=self.active_editor
        was_dirty=old.dirty
        if not self._confirm_unsaved_sql(old,'closing this query tab'):
            return
        if not was_dirty and (old.parameters!='[]' or old.grid is not None):
            if not messagebox.askyesno('Close query?', 'Discard this query tab and its local result?', parent=self.root):
                return
        self.editor_tabs.remove(old)
        frame=self.editor_frames.pop(old)
        self.query_tabs.forget(frame)
        frame.destroy()
        state=self.editor_tabs.tabs[0]
        self.query_tabs.select(self.editor_frames[state])
        self._load_editor(state)
        self.status.set('Query tab closed.')

    def _highlight(self):
        sql=self.sql.get('1.0','end-1c')
        for tag in ('keyword','string','identifier','number','comment','parameter'):
            self.sql.tag_remove(tag,'1.0','end')
        try:
            tokens,_=lex(sql)
        except NaviError:
            return
        # Highlighting is presentation only; preserve all editor text.
        for token in tokens:
            self.sql.tag_add(token.kind,'1.0+%dc'%token.start,'1.0+%dc'%token.end)

    def _editor_modified(self,_event=None):
        if self.closed or self.loading_editor:
            return
        if self.sql.edit_modified():
            self.sql.edit_modified(False)
            self.active_editor.sql=self.sql.get('1.0','end-1c')
            self._refresh_file_labels()
            self._highlight()
            self.sql_find.refresh(reveal=False)

    def format_query(self):
        if self.busy or self.closed:
            return
        try:
            sql=self.sql.get('1.0','end-1c')
            formatted=normalize_keywords(sql)
            if formatted!=sql:
                self.sql.edit_separator()
                self.sql.delete('1.0','end')
                self.sql.insert('1.0',formatted)
                self.sql.edit_separator()
            self._highlight()
            self.status.set('Keyword capitalization only. SQL is not executed or validated by the formatter.')
        except NaviError:
            self.status.set('Formatting unavailable for this lexical syntax. Editor unchanged.')

    def _complete_shortcut(self,_event):
        self.complete_query()
        return 'break'

    def complete_query(self):
        if self.busy or self.closed or self.client.dialect is None:
            return
        try:
            sql=self.sql.get('1.0','end-1c')
            cursor=len(self.sql.get('1.0','insert'))
            start,options=completion_options(sql,cursor,self.visible_objects,self.table,self.client.dialect)
            if not options:
                self.status.set('No simple visible metadata completion at this position.')
                return
            # Modal list, no generated SQL execution or data lookup.
            top=self.tk.Toplevel(self.root)
            top.title('Visible metadata completion')
            top.transient(self.root)
            box=self.tk.Listbox(top,height=min(10,len(options)),width=45,exportselection=False)
            box.pack(fill='both',expand=True,padx=10,pady=10)
            for option in options:box.insert('end',option)
            box.selection_set(0)
            def insert(_event=None):
                selected=box.curselection()
                if selected:
                    self.sql.delete('insert-%dc'%(cursor-start),'insert')
                    self.sql.insert('insert',options[selected[0]])
                    self._highlight()
                top.destroy()
            box.bind('<Double-1>',insert)
            box.bind('<Return>',insert)
            box.bind('<Escape>',lambda _:top.destroy())
            self.ttk.Button(top,text='Insert selected identifier',command=insert).pack(pady=(0,8))
            top.grab_set()
            box.focus_set()
            self.root.wait_window(top)
            self.sql.focus_set()
        except NaviError as exc:
            self.status.set(public_error(exc))

    def check_inputs(self):
        if self.busy or self.closed:
            return
        try:
            validate_input(self.sql.get('1.0','end-1c'),self.parameters.get(),self.max_rows.get(),self.timeout.get())
            self.status.set('Input bounds and JSON bind values valid. SQL syntax/policy still checked by the engine.')
        except NaviError as exc:
            self.status.set(public_error(exc))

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
        sql = self.sql.get('1.0', 'end-1c')
        params = self.parameters.get()
        try:
            rows,timeout=validate_input(sql,params,self.max_rows.get(),self.timeout.get())
        except NaviError as exc:
            self.status.set(public_error(exc))
            return
        self.result_status.set('Running read query…')
        self._submit('Running through the configured read-only service…',
                     lambda: self.client.query(sql, params, rows, timeout), self._show_grid)

    def _show_grid(self, grid):
        state=self.active_editor
        state.grid=grid
        suffix=' · result truncated by service' if grid.truncated else ''
        state.result_status=str(grid.row_count)+' returned rows · '+str(grid.elapsed_ms)+' ms'+suffix
        self.result_status.set(state.result_status)
        self._render_grid()
        self.status.set('Read complete. Values are displayed locally only.')

    def _filter_grid(self,*_args):
        if self.closed or self.busy or self.loading_editor:
            return
        self.active_editor.search=self.result_search.get()
        self._render_grid()

    def _sort_grid(self,index):
        if self.closed or self.busy or self.active_editor.grid is None:
            return
        state=self.active_editor
        state.descending=not state.descending if state.sort_column==index else False
        state.sort_column=index
        self._render_grid()

    def _csv_export_ready(self):
        if self.busy or self.closed or self.active_editor is None:
            return False
        state=self.active_editor
        if not isinstance(state.grid,QueryGrid):
            return False
        try:
            visible_rows(state.grid,self.result_search.get(),state.sort_column,state.descending)
        except Exception:
            return False
        return True

    def _csv_controls(self):
        self.export_csv_button.configure(state='normal' if self._csv_export_ready() else 'disabled')

    def _csv_export_unchanged(self,state,grid,search,column,descending):
        return (not self.closed and not self.busy and self.active_editor is state
                and state.grid is grid and self.result_search.get()==search
                and state.sort_column==column and state.descending==descending)

    def _csv_protected_paths(self):
        return (*self.client.protected_paths,
                *(state.file_snapshot.path for state in self.editor_tabs.tabs if state.file_snapshot is not None))

    def export_csv(self):
        if self.busy or self.closed:
            return False
        if not self._csv_export_ready():
            self.status.set('Export needs a returned result and a valid result search. No query was run.')
            return False
        from tkinter import filedialog, messagebox
        state=self.active_editor
        grid=state.grid
        search,column,descending=self.result_search.get(),state.sort_column,state.descending
        try:
            exported=build_csv_export(grid,search=search,column=column,descending=descending)
            summary=(f'Export {exported.row_count} displayed rows from {exported.returned_count} returned rows?\n\n'
                     'Current search and sort are included. CSV keeps displayed text, including '
                     'string quotes, null, typed values, escaped controls and clipped markers.\n'
                     'SQL text, bind values and connection settings are not included.\n')
            if exported.row_count==0:
                summary+='Only column headings will be written.\n'
            if exported.truncated:
                summary+='The service limited this result. Additional database rows are not exported.\n'
            if exported.escaped_cells:
                summary+=f'Formula-like fields receiving a leading apostrophe: {exported.escaped_cells}.\n'
            summary+='\nNo query will be run.'
            confirmed=messagebox.askokcancel('Export displayed CSV?',summary,parent=self.root)
            if not self._csv_export_unchanged(state,grid,search,column,descending):
                if not self.closed:
                    self.status.set('The displayed result changed. Start CSV export again.')
                return False
            if not confirmed:
                self.status.set('CSV export cancelled. The result and editor were kept.')
                return False
            selected=filedialog.asksaveasfilename(parent=self.root,title='Export displayed CSV',
                defaultextension='.csv',filetypes=(('CSV files','*.csv'),),confirmoverwrite=False,
                initialfile=state.name.replace(' ','_')+'_display.csv')
            if not self._csv_export_unchanged(state,grid,search,column,descending):
                if not self.closed:
                    self.status.set('The displayed result changed. Start CSV export again.')
                return False
            if not selected:
                self.status.set('CSV export cancelled. The result and editor were kept.')
                return False
            observed=inspect_csv_target(selected,protected_paths=self._csv_protected_paths())
            overwrite=(observed is None or messagebox.askyesno('Replace CSV file?',
                'Replace the existing CSV file '+display_text(observed.path,512)+'?',parent=self.root))
            if not self._csv_export_unchanged(state,grid,search,column,descending):
                if not self.closed:
                    self.status.set('The displayed result changed. Start CSV export again.')
                return False
            if not overwrite:
                self.status.set('CSV export cancelled. The existing file and result were kept.')
                return False
            write_csv_file(selected,exported,expected_snapshot=observed,protected_paths=self._csv_protected_paths())
        except CsvExportError as exc:
            if not self.closed:
                self.status.set(exc.message)
            return False
        except Exception:
            if not self.closed:
                self.status.set('Displayed CSV could not be saved. Check the file and directory permissions.')
            return False
        self.status.set(f'Exported {exported.row_count} displayed rows to CSV. No query was run.')
        return True

    def _render_grid(self):
        self._clear(self.results)
        self.results.configure(columns=())
        state=self.active_editor
        grid=state.grid
        if grid is None:
            self.filtered_count.set('')
            self._csv_controls()
            return
        try:
            rows=visible_rows(grid,state.search,state.sort_column,state.descending)
        except NaviError:
            self.filtered_count.set('Invalid display filter')
            self._csv_controls()
            return
        ids=tuple('c'+str(i) for i in range(len(grid.columns)))
        self.results.configure(columns=ids)
        for i,(key,label) in enumerate(zip(ids,grid.columns)):
            marker=(' ▼' if state.descending else ' ▲') if state.sort_column==i else ''
            self.results.heading(key,text=label+marker,command=lambda n=i:self._sort_grid(n))
            self.results.column(key,width=150,minwidth=60,stretch=False)
        for row in rows:
            self.results.insert('','end',values=row)
        self.filtered_count.set(str(len(rows))+' / '+str(grid.row_count)+' returned')
        self._csv_controls()

    def close(self):
        if self.closed:
            return
        if self.busy:
            self.status.set('A bounded operation is still running. Close after it finishes.')
            return
        self._save_editor()
        for state in self.editor_tabs.tabs:
            if not self._confirm_unsaved_sql(state,'closing or disconnecting this workspace'):
                return
        self.sql_find.reset()
        self.closed = True
        if self.poll_id is not None:
            self.root.after_cancel(self.poll_id)
        callback=self.on_close
        self.ai_panel.dispose()
        self.performance.dispose()
        self.history.dispose()
        self.root.destroy()
        self.editor_tabs.tabs.clear()
        self.editor_frames.clear()
        self.active_editor=None
        self.client=None
        self.on_close=None
        if callback is not None:
            callback()
