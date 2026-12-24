"""Disposable, actual-Tk checks for ordinary Studio layout at fixed scales.

Only this diagnostic changes Tk scaling, before constructing each fresh window.
Fixtures are in memory. Focus and resize never invoke a button, dispatch a read,
open a file picker, save a profile, or contact a model. Failures expose a bounded
section name, never widget contents, paths, SQL, or exception text.
"""
from __future__ import annotations

from contextlib import ExitStack, contextmanager
from unittest.mock import patch


SECTIONS = (
    'setup', 'startup', 'manager', 'workspace', 'workspace_fit', 'workspace_resize',
    'workspace_header', 'workspace_sidebar', 'details', 'sql', 'erd', 'ai',
    'ai_settings', 'ai_consent', 'ai_actions', 'ai_text',
    'performance', 'history', 'rows', 'state', 'dispatch', 'cleanup',
)


class LayoutCheckError(Exception):
    def __init__(self, section):
        self.section = section if section in SECTIONS else 'setup'
        super().__init__('Studio layout check failed')


def _require(condition, section):
    if not condition:
        raise LayoutCheckError(section)


class _BlockedService:
    def __init__(self):
        self.calls = 0

    def call(self, *_args, **_kwargs):
        self.calls += 1
        raise LayoutCheckError('dispatch')


class _MemoryProfiles:
    def __init__(self, profiles):
        self.profiles = profiles
        self.reads = 0
        self.writes = 0

    def list(self):
        self.reads += 1
        return self.profiles

    def _blocked(self, *_args, **_kwargs):
        self.writes += 1
        raise LayoutCheckError('dispatch')

    save = delete = current = _blocked


@contextmanager
def _no_actions():
    """Catch accidental dispatch even when a product callback handles errors."""
    targets = (
        'threading.Thread.start', 'sqlite3.connect', 'subprocess.run',
        'dbnavi.llm.LocalChatModel.complete',
        'dbnavi.studio_connections.probe_profile',
        'dbnavi.studio_profiles.probe_profile',
        'dbnavi.studio_launcher.init_profile_store', 'dbnavi.studio_launcher.create_demo_store',
        'dbnavi.studio_launcher.ProfileStore',
        'dbnavi.studio.read_sql_file', 'dbnavi.studio.save_sql_file',
        'dbnavi.studio.inspect_csv_target', 'dbnavi.studio.write_csv_file',
        'tkinter.filedialog.askopenfilename', 'tkinter.filedialog.askdirectory',
        'tkinter.filedialog.asksaveasfilename',
        'tkinter.simpledialog.askstring',
        'tkinter.messagebox.askyesno', 'tkinter.messagebox.askyesnocancel',
        'tkinter.messagebox.askokcancel', 'tkinter.messagebox.showinfo',
        'tkinter.messagebox.showerror', 'tkinter.messagebox.showwarning',
    )
    with ExitStack() as stack:
        guards = [stack.enter_context(patch(name, side_effect=LayoutCheckError('dispatch')))
                  for name in targets]
        yield
        _require(all(guard.call_count == 0 for guard in guards), 'dispatch')


@contextmanager
def _scaled_window(tk, dpi, section):
    root = None
    original = None
    failed = False
    cleanup_failed = False
    try:
        root = tk.Tk()
        original = root.tk.call('tk', 'scaling')
        root.tk.call('tk', 'scaling', dpi / 72)
        _require(abs(float(root.tk.call('tk', 'scaling')) - dpi / 72) < 0.04, 'setup')
        root._layout_check_callbacks = []
        root.report_callback_exception = lambda *_: root._layout_check_callbacks.append(True)
        yield root
    except LayoutCheckError:
        failed = True
        raise
    except Exception:
        failed = True
        raise LayoutCheckError(section) from None
    finally:
        if root is not None:
            try:
                if original is not None:
                    root.tk.call('tk', 'scaling', original)
            except Exception:
                cleanup_failed = True
            try:
                root.destroy()
            except Exception:
                cleanup_failed = True
            # Python <Destroy> handlers are reported through Tk's callback hook
            # and can fail without making destroy() itself raise.
            if getattr(root, '_layout_check_callbacks', ()):
                cleanup_failed = True
        if cleanup_failed and not failed:
            raise LayoutCheckError('cleanup') from None


def _settle(root, section):
    # Both FlowRow and canvas focus reveal coalesce work with after_idle. More
    # than one geometry pass is needed when wrapping changes a body's height.
    for _ in range(5):
        root.update_idletasks()
        root.update()
    _require(not root._layout_check_callbacks, section)


def _initial_fit(root, section):
    from .studio_layout import pixels

    _settle(root, section)
    caps = (max(1, root.winfo_screenwidth() - pixels(root, 32)),
            max(1, root.winfo_screenheight() - pixels(root, 80)))
    actual = (root.winfo_width(), root.winfo_height())
    minimum = tuple(int(value) for value in root.minsize())
    _require(all(1 <= floor <= size <= cap
                 for floor, size, cap in zip(minimum, actual, caps)), section)


def _resize(root, size, section):
    # Deliberately smaller physical clients stress scrolling at the higher
    # scales. This diagnostic override is never used by product windows.
    # Windows also constrains wm geometry by the screen-dependent maximum.
    # Keep that bound: a smaller viewport strengthens the containment checks.
    maximum = tuple(int(value) for value in root.maxsize())
    _require(len(maximum) == 2 and all(value > 0 for value in maximum), section)
    size = tuple(min(wanted, bound) for wanted, bound in zip(size, maximum))
    root.minsize(1, 1)
    root.geometry(f'{size[0]}x{size[1]}')
    _settle(root, section)
    _require(abs(root.winfo_width() - size[0]) <= 2
             and abs(root.winfo_height() - size[1]) <= 2, section)


def _rect(widget):
    x, y = widget.winfo_rootx(), widget.winfo_rooty()
    return x, y, x + widget.winfo_width(), y + widget.winfo_height()


def _intersection(widget):
    left, top, right, bottom = _rect(widget)
    current = widget.master
    while current is not None:
        x, y, end_x, end_y = _rect(current)
        left, top = max(left, x), max(top, y)
        right, bottom = min(right, end_x), min(bottom, end_y)
        current = current.master
    return left, top, right, bottom


def _focus(root, widget, section, *, complete=True):
    # focus_force is confined to disposable diagnostics. A real FocusIn event
    # must reveal the control; directly calling reveal would hide that failure.
    root.focus_force()
    _settle(root, section)
    widget.focus_force()
    _settle(root, section)
    _require(root.focus_get() == widget and widget.winfo_viewable(), section)
    full, clipped = _rect(widget), _intersection(widget)
    _require(full[2] > full[0] and full[3] > full[1], section)
    if complete:
        # Compare against every clipping ancestor, including the canvas and
        # notebook page. A mapped widget alone says nothing about reachability.
        _require(all(abs(a - b) <= 1 for a, b in zip(full, clipped)), section)
    else:
        # Text and trees own scrolling and can be wider than the outer viewport.
        # Their content must still have a useful exposed editing/reading area.
        _require(clipped[2] - clipped[0] >= 20 and clipped[3] - clipped[1] >= 20, section)
    kind = widget.winfo_class()
    if kind in ('TButton', 'TCheckbutton', 'Button', 'Checkbutton'):
        _require(widget.winfo_width() + 1 >= widget.winfo_reqwidth()
                 and widget.winfo_height() + 1 >= widget.winfo_reqheight(), section)
    elif kind in ('TEntry', 'TCombobox', 'Entry'):
        _require(widget.winfo_height() + 1 >= widget.winfo_reqheight(), section)


def _controls(root, widgets, section):
    for widget in widgets:
        _focus(root, widget, section)


def _tree_rows(root, ttk, tree):
    from tkinter import font
    from .studio_layout import pixels, TREE_STYLE

    _focus(root, tree, 'rows', complete=False)
    children = tree.get_children('')
    _require(len(children) >= 2, 'rows')
    tree.yview_moveto(0)
    _settle(root, 'rows')
    style = ttk.Style(root)
    _require(str(tree.cget('style')) == TREE_STYLE, 'rows')
    measured = font.Font(root=root, font=style.lookup(TREE_STYLE, 'font'))
    minimum = int(measured.metrics('linespace')) + 2 * pixels(root, 3)
    configured = int(style.lookup(TREE_STYLE, 'rowheight'))
    _require(configured >= max(25, minimum), 'rows')
    boxes = [tree.bbox(item) for item in children[:2]]
    _require(all(len(box) == 4 and box[3] >= minimum for box in boxes), 'rows')
    _require(boxes[1][1] >= boxes[0][1] + boxes[0][3], 'rows')
    clipped = _intersection(tree)
    for box in boxes:
        row_top = tree.winfo_rooty() + box[1]
        _require(row_top >= clipped[1] - 1
                 and row_top + box[3] <= clipped[3] + 1, 'rows')


def _states(widgets):
    return tuple(str(widget.cget('state')) for widget in widgets)


def _startup(tk, ttk, dpi):
    from .studio_launcher import StartupWindow

    with _scaled_window(tk, dpi, 'startup') as root:
        window = StartupWindow(root, tk, ttk, sqlite_only=True)
        _initial_fit(root, 'startup')
        window.explain.set(True)
        controls = (window.open_button, window.create_button, window.demo_button,
                    window.close_button, window.explain_button)
        before = (window.selected_store, window.selected_explain, window.explain.get(),
                  window.closed, window.status.get(), _states(controls))
        for size in ((700, 400), (620, 360)):
            _resize(root, size, 'startup')
            _controls(root, controls, 'startup')
            _require(before == (window.selected_store, window.selected_explain,
                     window.explain.get(), window.closed, window.status.get(),
                     _states(controls)), 'state')


def _manager(tk, ttk, dpi):
    from .studio_connections import ProfileManager
    from .studio_profiles import Profile

    profiles = (
        Profile('layout-sqlite', 1, {'name': 'Layout SQLite 확인', 'engine': 'sqlite',
                'allow_tables': ['orders'], 'db': 'layout-source.sqlite',
                'audit_db': 'layout-audit.sqlite'}),
        Profile('layout-jdbc', 1, {'name': 'Layout JDBC', 'engine': 'jdbc',
                'allow_tables': ['orders'],
                'jdbc_url': 'jdbc:postgresql://127.0.0.1:5432/layout',
                'user': 'layout_reader', 'schema': 'layout',
                'wire_jar': 'layout-wire.jar', 'driver_jar': 'layout-driver.jar'}),
    )
    store = _MemoryProfiles(profiles)
    with _scaled_window(tk, dpi, 'manager') as root:
        manager = ProfileManager(root, store, tk, ttk)
        _initial_fit(root, 'manager')
        _require(len(manager.records) == 2 and store.reads == 1, 'manager')
        controls = (*manager.entries.values(), *manager.pick_buttons.values(),
                    manager.new_button, manager.reload_button, manager.save_button,
                    manager.revert_button, manager.delete_button, manager.test_button, manager.open_button)
        for profile, size in zip(profiles, ((1000, 660), (960, 620))):
            manager.listbox.selection_set(profile.profile_id)
            manager._load(profile)
            _settle(root, 'manager')
            manager.variables['name'].set(profile.config['name'] + ' edited')
            before = (tuple(var.get() for var in manager.variables.values()),
                      manager.selected, manager.status.get(), _states(controls))
            _resize(root, size, 'manager')
            _controls(root, controls, 'manager')
            _tree_rows(root, ttk, manager.listbox)
            _require(before == (tuple(var.get() for var in manager.variables.values()),
                     manager.selected, manager.status.get(), _states(controls)), 'state')
            _require(manager.selected is profile and manager.workspace is None
                     and not manager.busy and not manager.closed, 'state')
        _require(store.reads == 1 and store.writes == 0, 'dispatch')


def _seed_pending_proposal(ai):
    from .agent import compile_plan
    from .wire import encode

    inputs = ai._inputs()
    proposal = compile_plan({
        'kind': 'select', 'table': 'orders', 'columns': ['id', 'amount'],
        'filters': [{'column': 'amount', 'op': '>', 'value': 42}],
        'order_by': {'column': 'amount', 'direction': 'desc'},
        'reason': 'Synthetic layout fixture',
    }, {'dialect': 'sqlite', 'relational_read': False, 'tables': [
        {'table': 'orders', 'columns': [{'name': 'id'}, {'name': 'amount'}]},
    ]}, inputs[4], inputs[5])
    # Feed only an in-memory planner result into the real controller. Its
    # settings validation, candidate freezing and exact-review construction
    # remain active; neither metadata collection nor model completion runs.
    with patch('dbnavi.studio_ai.QueryAgent.plan', return_value=proposal) as planner:
        status = ai.assistant.generate(*inputs[:6], consent=True,
            llm_timeout_seconds=inputs[6], reasoning_effort=inputs[7])
        _require(planner.call_count == 1, 'ai')
    _require(status == 'proposed' and ai.assistant.can_run
             and ai.assistant._candidate == encode(proposal['request'], 65536), 'ai')
    ai._proposal_done((True, status))


def _seed_workspace(app, root):
    from .studio_client import ColumnInfo, QueryGrid, TableInfo

    app.objects.selection_set(next(iid for iid, name in app.names.items() if name == 'orders'))
    _settle(root, 'workspace')
    app._show_table(TableInfo(app.client.objects[0], (
        ColumnInfo('id', 'INTEGER', False, 1, 'Synthetic identity'),
        ColumnInfo('amount', 'INTEGER', False, 0, 'Synthetic amount'),
    ), ((0, 0, 'id', 'customers', 'id'), (1, 0, 'id', 'customers', 'id'))))
    state = app.active_editor
    state.sql = 'SELECT id, amount FROM orders WHERE amount > ? -- layout 확인'
    state.parameters, state.rows, state.timeout = '[42]', '2', '400'
    state.saved_sql = 'SELECT id FROM orders'
    state.grid = QueryGrid(('id', 'amount'), (('3', '15000'), ('1', '12000'),
                           ('2', '8000')), 3, False, 1)
    state.result_status = '3 synthetic rows · local layout fixture'
    state.search, state.sort_column, state.descending = '1', 1, True
    app._load_editor(state)
    # Tree rows exercise the actual widget style without obtaining metadata or
    # results from a source. The ERD canvas's card typography is outside scope.
    for tree in (app.relations, app.relation_pairs, app.performance.plan):
        count = len(tree.cget('columns'))
        for index in range(2):
            tree.insert('', 'end', text='Synthetic', values=tuple(str(index + 1) for _ in range(count)))
    app.performance.request.insert('1.0', '{"synthetic_layout": true}')
    app.performance._write({'synthetic_layout': True})
    history = app.history
    history.snapshot = {'events': [
        {'seq': index, 'started_at': '2000-01-01T00:00:00Z', 'operation': 'query.read',
         'status': 'succeeded', 'output_count': 0, 'elapsed_ms': 0, 'transport': 'layout'}
        for index in (1, 2)]}
    history.operation.set('query.read')
    history.state.set('succeeded')
    history._filter()
    ai = app.ai_panel
    ai.model.set('layout-diagnostic')
    ai.reasoning_effort.set('none')
    ai.tables.selection_set(ai.names.index('orders'))
    ai.question.insert('1.0', 'Show the selected synthetic columns. 확인')
    _settle(root, 'workspace')
    _seed_pending_proposal(ai)
    ai.results.configure(columns=('value',))
    ai.results.heading('value', text='Synthetic value')
    for index in (1, 2):
        ai.results.insert('', 'end', values=(str(index),))
    ai.consent.set(True)
    _settle(root, 'workspace')
    app._save_editor()
    _require(state.dirty and ai.consent.get() and ai.assistant.can_run
             and ai._same_inputs() and ai.review.get('1.0', 'end-1c') == ai.assistant.review_text
             and str(ai.generate_button.cget('state')) == 'normal'
             and str(ai.run_button.cget('state')) == 'normal', 'state')


def _workspace_state(app):
    state, ai = app.active_editor, app.ai_panel
    return (
        state, state.sql, state.parameters, state.rows, state.timeout, id(state.grid),
        state.grid, state.search, state.sort_column, state.descending, state.saved_sql,
        state.file_snapshot, state.dirty, state.result_status,
        app.sql.get('1.0', 'end-1c'), app.parameters.get(), app.max_rows.get(),
        app.timeout.get(), app.result_search.get(), app.result_status.get(),
        tuple(tuple(app.results.item(item, 'values')) for item in app.results.get_children()),
        app.selected, app.search.get(), app.table, app.visible_objects, app.client.objects,
        tuple(variable.get() for variable in (ai.endpoint, ai.model, ai.rows, ai.timeout,
              ai.llm_timeout, ai.reasoning_effort, ai.consent)),
        ai.tables.curselection(), ai.question.get('1.0', 'end-1c'),
        ai.review.get('1.0', 'end-1c'), id(ai.assistant.settings), ai.assistant.settings,
        ai.assistant.state, ai.assistant._candidate, ai.assistant._previous_params,
        ai.assistant.error_code, ai.assistant.repair_used, ai._same_inputs(),
        ai.assistant.review_text, ai.assistant.can_run, ai.assistant.can_repair,
        app.performance.request.get('1.0', 'end-1c'),
        app.performance.output.get('1.0', 'end-1c'),
        app.history.operation.get(), app.history.state.get(),
        tuple(tuple(app.history.events.item(item, 'values')) for item in app.history.events.get_children()),
        app.busy, app.closed,
    )


def _workspace(tk, ttk, dpi):
    from .studio import StudioApp
    from .studio_client import ObjectInfo, StudioClient

    service = _BlockedService()
    client = StudioClient(service)
    client.dialect = 'sqlite'
    client.objects = (ObjectInfo('orders', 'main', None), ObjectInfo('customers', 'main', None))
    client.explain_available = True
    with _scaled_window(tk, dpi, 'workspace') as root:
        app = StudioApp(root, client, tk, ttk, on_close=lambda: None,
                        profile_name='Synthetic layout')
        _initial_fit(root, 'workspace_fit')
        _require(len(app.tabs.tabs()) == len(app.scroll_areas) == 6, 'workspace')
        _seed_workspace(app, root)
        ai, performance, history = app.ai_panel, app.performance, app.history
        views = (
            ('details', app.details, (app.template_button,), (), (app.columns, app.foreign)),
            ('sql', app.query_tab, (app.new_query_button, app.close_query_button,
             app.format_button, app.complete_button, app.validate_button, app.open_sql_button,
             app.save_sql_button, app.save_sql_as_button, app.sql_find.button,
             app.params_entry, app.rows_entry,
             app.timeout_entry, app.run_button, app.result_search_entry, app.export_csv_button),
             (app.sql,), (app.results,)),
            ('erd', app.erd_tab, (), (), (app.relations, app.relation_pairs)),
            ('ai', ai.frame, (*ai.entries, ai.reasoning_effort_box, ai.consent_box,
             ai.generate_button, ai.repair_button, ai.clear_button, ai.run_button),
             (ai.tables, ai.question, ai.review), (ai.results,)),
            ('performance', performance.frame, (performance.count_button, performance.fk_button,
             performance.explain_button, performance.pin_button, performance.compare_button,
             performance.stats_button), (performance.request, performance.output), (performance.plan,)),
            ('history', history.frame, (history.refresh_button, history.operation_filter,
             history.state_filter), (history.detail,), (history.events,)),
        )
        sidebar = (app.refresh_button, app.search_entry, app.describe_button, app.erd_button)
        # Header actions do not belong to any scrolling tab and must remain
        # reachable at the same physical client sizes as the six views.
        descendants, pending = [], list(root.winfo_children())
        while pending:
            widget = pending.pop()
            descendants.append(widget)
            pending.extend(widget.winfo_children())
        header = tuple(widget for widget in descendants if widget.winfo_class() == 'TButton'
                       and str(widget.cget('text')) in ('Disconnect / Profiles', 'Keyboard (F1)'))
        _require(len(header) == 2, 'workspace_header')
        controls = (*header, *sidebar,
                    *(control for _, _, items, _, _ in views for control in items))
        before, control_states = _workspace_state(app), _states(controls)
        for size in ((1100, 720), (1000, 660)):
            _resize(root, size, 'workspace_resize')
            _controls(root, header, 'workspace_header')
            _controls(root, sidebar, 'workspace_sidebar')
            _tree_rows(root, ttk, app.objects)
            for section, page, actions, text_widgets, trees in views:
                app.tabs.select(page)
                _settle(root, section)
                if section == 'ai':
                    _controls(root, (*ai.entries, ai.reasoning_effort_box), 'ai_settings')
                    _controls(root, (ai.consent_box,), 'ai_consent')
                    _controls(root, (ai.generate_button, ai.repair_button,
                                    ai.clear_button, ai.run_button), 'ai_actions')
                else:
                    _controls(root, actions, section)
                if section == 'sql':
                    # Exercise wrapping and focus reveal in both rows without
                    # applying an edit to the active query.
                    find = app.sql_find
                    find.button.invoke()
                    find.term.set('amount')
                    _settle(root, section)
                    _require(find.visible and find.status.get().startswith('1 / 2'), section)
                    _controls(root, (find.entry, find.case_button, find.previous_button,
                                     find.next_button, find.replace_toggle, find.close_button), section)
                    find.replace_toggle.invoke()
                    find.replacement.set('총액')
                    _settle(root, section)
                    _require(find.replacing and find.term.get() == 'amount', section)
                    _controls(root, (find.replace_entry, find.replace_button,
                                     find.replace_all_button, find.undo_button), section)
                    find.close_button.invoke()
                    _settle(root, section)
                    _require(not find.visible and not find.frame.winfo_ismapped()
                             and not find.replacing and not find.replacement.get(), section)
                for widget in text_widgets:
                    _focus(root, widget, 'ai_text' if section == 'ai' else section,
                           complete=False)
                for tree in trees:
                    _tree_rows(root, ttk, tree)
                _require(_workspace_state(app) == before
                         and _states(controls) == control_states, 'state')
            _require(service.calls == 0 and app.poll_id is None, 'dispatch')
        # Destroy the disposable root directly: closing an edited query through
        # the product handler would correctly ask whether to save its text.
        app.closed = True


def verify_scaled_layout(tk, ttk, *, dpi: int):
    """Verify real layout at 96/120/144 DPI without operator resources or I/O.

    The caller must close earlier diagnostic Tk windows before this check. Each
    of the three windows here restores its previous interpreter scale before
    destruction. The bounded return value is suitable for diagnostic reports.
    """
    if type(dpi) is not int or dpi not in (96, 120, 144):
        raise LayoutCheckError('setup')
    try:
        with _no_actions():
            _startup(tk, ttk, dpi)
            _manager(tk, ttk, dpi)
            _workspace(tk, ttk, dpi)
    except LayoutCheckError:
        raise
    except Exception:
        raise LayoutCheckError('setup') from None
    return {'dpi': dpi, 'windows': 3, 'views': 6, 'external_dispatches': 0}
