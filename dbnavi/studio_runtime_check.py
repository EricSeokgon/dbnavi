"""Explicit, disposable Tk/SQLite diagnostics for the portable Studio runtime.

The only caller-selected file is a new JSON report. Source/profile/SQL/CSV files
used by the check live in its own temporary directory. No standard streams are
required, so the same operation works from the windowed frozen executable.
"""
from __future__ import annotations

from contextlib import ExitStack, closing
import csv
import io
import json
import os
from pathlib import Path
import platform
import re
import sqlite3
import stat
import struct
import sys
import tempfile
import time
from unittest.mock import patch

from . import display_version
from .studio_layout_check import LayoutCheckError, SECTIONS as _LAYOUT_SECTIONS, verify_scaled_layout

MAX_REPORT_BYTES = 16384
_LAYOUT_CASES = ((96, 'tk_layout_100'), (120, 'tk_layout_125'), (144, 'tk_layout_150'))
CHECKS = (
    'tk_startup_create', 'tk_startup_open', 'tk_profile_manager', 'sqlite_read',
    'sql_file_roundtrip', 'csv_export', 'tk_keyboard_navigation', 'sqlite_source_unchanged',
    'closed_cleanly', 'tk_layout_100', 'tk_layout_125', 'tk_layout_150',
    'no_external_dispatch',
)
_STAGES = frozenset((*CHECKS, 'synthetic_setup', 'temporary_cleanup', 'runtime',
                    *(name + '_' + section for _, name in _LAYOUT_CASES
                      for section in _LAYOUT_SECTIONS)))


class _CheckFailure(Exception):
    def __init__(self, check, code='CHECK_FAILED'):
        self.check = check if check in _STAGES else 'runtime'
        self.code = code if code in ('CHECK_FAILED', 'TK_UNAVAILABLE') else 'CHECK_FAILED'
        super().__init__('Studio runtime check failed')


def _require(condition, stage):
    if not condition:
        raise _CheckFailure(stage)


def _base_report():
    return {
        'schema_version': 1,
        'product_version': display_version(),
        'scope': 'sqlite_portable',
        'status': 'failed',
        'frozen': getattr(sys, 'frozen', False) is True,
        'runtime': {
            'python': platform.python_version(),
            'architecture_bits': struct.calcsize('P') * 8,
            'tk': None,
            'tcl': None,
            'sqlite': sqlite3.sqlite_version,
        },
        'checks': [],
        'failure': None,
    }


def _reserve_report(value):
    raw = os.fspath(value)
    if (not isinstance(raw, str) or not 1 <= len(raw) <= 4096
            or not raw.isprintable() or '\x00' in raw):
        raise ValueError('Invalid report path')
    path = Path(raw)
    if path.suffix.lower() != '.json' or not path.name:
        raise ValueError('Invalid report extension')
    # Resolve only the parent. Resolving a final symlink could create its target.
    parent = path.parent.resolve(strict=True)
    if not parent.is_dir():
        raise ValueError('Report parent must be an existing directory')
    path = parent / path.name
    # lstat observes the directory entry itself, including dangling symlinks
    # and Windows reparse points. Windows O_EXCL alone can follow a dangling
    # final link, so reject every existing entry before attempting creation.
    try:
        path.lstat()
    except FileNotFoundError:
        pass
    else:
        raise FileExistsError('Report destination already exists')
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, 'O_BINARY', 0)
    flags |= getattr(os, 'O_NOFOLLOW', 0)
    descriptor = os.open(path, flags, 0o600)
    try:
        # Some Windows reserved names can resolve to devices despite looking
        # like filenames. Never begin diagnostics or write to a non-file handle.
        if not stat.S_ISREG(os.fstat(descriptor).st_mode):
            raise ValueError('Report must be a regular file')
    except BaseException:
        os.close(descriptor)
        raise
    return descriptor


def _pump(root, owner, stage, *, timeout=20.0):
    deadline = time.monotonic() + timeout
    while owner.busy:
        root.update()
        if time.monotonic() >= deadline:
            raise _CheckFailure(stage)
        time.sleep(0.01)
    root.update()


def _version_text(value, stage):
    _require(isinstance(value, str) and 1 <= len(value) <= 32 and value.isascii()
             and re.fullmatch(r'[0-9]+(?:\.[0-9A-Za-z]+){1,3}', value) is not None, stage)
    return value


def _destroy_root(root):
    try:
        root.destroy()
    except Exception:
        # Previously closed Tk roots also raise on a second destroy.
        pass


def _keyboard_event(root, widget, sequence, stage):
    """Send a Tk key event to an actually focused widget in this disposable UI."""
    root.update()
    # Only the diagnostic forces focus. Product startup requests normal focus.
    widget.focus_force()
    root.update()
    _require(widget.focus_get() == widget, stage)
    widget.event_generate(sequence, when='tail')
    root.update()


def _exercise_keyboard(root, app, stage):
    """Check class-binding interactions, focus, and per-tab state without I/O."""
    from .studio_keyboard import KEYBOARD_HELP

    def unexpected(*_args, **_kwargs):
        raise _CheckFailure(stage)

    def saved_state(state):
        return (state.sql, state.parameters, state.rows, state.timeout,
                state.grid, state.search, state.file_snapshot, state.dirty,
                state.sort_column, state.descending, state.result_status)

    first = app.active_editor
    app._save_editor()
    first_values = saved_state(first)
    consent = app.ai_panel.consent.get()
    with patch.object(app.client.service, 'call', side_effect=unexpected) as source, \
            patch('dbnavi.studio.save_sql_file', side_effect=unexpected) as save:
        app.tabs.select(app.query_tab)
        # Change both occurrences in the saved query once, even though the
        # replacement includes the search term. One undo restores its baseline.
        find = app.sql_find
        original = first.saved_sql
        _require(not first.dirty and original.count('amount') == 2, stage)
        _keyboard_event(root, app.sql, '<Control-h>', stage)
        _require(find.visible and find.replacing and root.focus_get() == find.entry, stage)
        find.entry.insert(0, 'AMOUNT')
        find.replace_entry.insert(0, 'amount_원')
        root.update()
        find.replace_all_button.invoke()
        root.update()
        _require(app.sql.get('1.0', 'end-1c') == first.sql == original.replace('amount', 'amount_원')
                 and first.dirty and first.saved_sql == original and first.grid is first_values[4]
                 and app.result_search.get() == first_values[5], stage)
        _keyboard_event(root, app.sql, '<Control-z>', stage)
        _require(app.sql.get('1.0', 'end-1c') == original and saved_state(first) == first_values, stage)
        _keyboard_event(root, find.replace_entry, '<Escape>', stage)
        _require(not find.visible and not find.replacing and not find.term.get()
                 and not find.replacement.get() and root.focus_get() == app.sql, stage)

        app.new_query()
        root.update()
        second = app.active_editor
        _require(second is not first, stage)
        text = 'SELECT amount FROM orders\nWHERE amount > ? -- 확인 😀 keyboard'
        app.sql.insert('1.0', text)
        app.sql.mark_set('insert', 'end-1c')
        app.parameters.set('[42]')
        app.max_rows.set('2')
        app.timeout.set('400')
        _keyboard_event(root, app.sql, '<Tab>', stage)
        _require(app.sql.get('1.0', 'end-1c') == text + '\t', stage)
        text += '\t'

        next_control = app.sql.tk_focusNext()
        _keyboard_event(root, app.sql, '<F6>', stage)
        _require(app.root.focus_get() == next_control and next_control != app.sql, stage)
        _keyboard_event(root, next_control, '<Shift-F6>', stage)
        _require(app.root.focus_get() == app.sql, stage)
        _require(app.sql.get('1.0', 'end-1c') == text, stage)

        # Find must consume Enter and F3 without using the editor selection,
        # moving its insertion point or sending the query to the source.
        cursor = app.sql.index('insert')
        _keyboard_event(root, app.sql, '<Control-f>', stage)
        _require(find.visible and root.focus_get() == find.entry, stage)
        find.entry.insert(0, 'AMOUNT')
        root.update()
        for sequence, hit in ((None, 1), ('<Return>', 2), ('<F3>', 1),
                              ('<Shift-Return>', 2), ('<Shift-F3>', 1)):
            if sequence:
                _keyboard_event(root, find.entry, sequence, stage)
            span = app.sql.tag_ranges(find.tag)
            _require(find.status.get().startswith(f'{hit} / 2') and len(span) == 2
                     and app.sql.get(*span) == 'amount'
                     and app.sql.index(span[0]) == ('1.7' if hit == 1 else '2.6')
                     and root.focus_get() == find.entry, stage)
        find.case_button.invoke()
        root.update()
        _require(find.status.get() == 'No matches' and not app.sql.tag_ranges(find.tag), stage)
        _keyboard_event(root, find.entry, '<Escape>', stage)
        _require(not find.visible and not find.term.get() and root.focus_get() == app.sql
                 and app.sql.index('insert') == cursor and not app.sql.tag_ranges('sel')
                 and app.sql.get('1.0', 'end-1c') == text, stage)

        # The second hit, not the first, must be edited. Undo must leave the
        # preceding Tab keystroke intact, including text after the emoji.
        find.button.invoke()
        find.term.set('amount')
        _keyboard_event(root, find.entry, '<Control-h>', stage)
        _require(find.replacing and root.focus_get() == find.replace_entry, stage)
        find.replace_entry.insert(0, '금액')
        _keyboard_event(root, find.replace_entry, '<F3>', stage)
        find.replace_button.invoke()
        root.update()
        _require(app.sql.get('1.0', 'end-1c') == second.sql == text.replace('WHERE amount', 'WHERE 금액')
                 and second.dirty and app.parameters.get() == '[42]', stage)
        find.undo_button.invoke()
        root.update()
        _require(app.sql.get('1.0', 'end-1c') == second.sql == text, stage)

        # A hit after Korean text and an emoji must stay aligned and disappear on tab change.
        find.term.set('keyboard')
        root.update()
        span = app.sql.tag_ranges(find.tag)
        _require(len(span) == 2 and app.sql.get(*span) == 'keyboard', stage)
        _keyboard_event(root, find.replace_entry, '<Control-Prior>', stage)
        _require(not find.visible and not find.replacing and not find.term.get()
                 and not find.replacement.get() and not app.sql.tag_ranges(find.tag), stage)
        _require(app.active_editor is first, stage)
        _require(saved_state(first) == first_values, stage)
        _require(first.grid is first_values[4], stage)
        _keyboard_event(root, app.sql, '<Control-Next>', stage)
        _require(app.active_editor is second, stage)
        _require((app.sql.get('1.0', 'end-1c'), app.parameters.get(),
                  app.max_rows.get(), app.timeout.get()) == (text, '[42]', '2', '400'), stage)
        _require(second.dirty and second.grid is None, stage)
        # Query-tab header and non-Text SQL controls also use the same route.
        _keyboard_event(root, app.query_tabs, '<Control-Next>', stage)
        _require(app.active_editor is first, stage)
        _keyboard_event(root, app.params_entry, '<Control-Prior>', stage)
        _require(app.active_editor is second, stage)

        views = tuple(app.tabs.tabs())
        index = views.index(app.tabs.select())
        for offset in range(1, len(views) + 1):
            target = app.sql if offset == 1 else app.tabs
            _keyboard_event(root, target, '<Control-F6>', stage)
            _require(app.tabs.select() == views[(index + offset) % len(views)], stage)
            _require(app.root.focus_get() == app.tabs, stage)
        _keyboard_event(root, app.tabs, '<Control-Shift-F6>', stage)
        _require(app.tabs.select() == views[(index - 1) % len(views)], stage)
        _require(app.root.focus_get() == app.tabs, stage)

        app.tabs.select(app.ai_panel.frame)
        root.update()
        review = app.ai_panel.review
        _require(str(review.cget('takefocus')) == '1', stage)
        next_control = review.tk_focusNext()
        _keyboard_event(root, review, '<F6>', stage)
        _require(app.root.focus_get() == next_control and next_control != review, stage)
        with patch('tkinter.messagebox.showinfo') as help_dialog:
            _keyboard_event(root, app.ai_panel.question, '<F1>', stage)
            _require(help_dialog.call_count == 1, stage)
            _require(KEYBOARD_HELP in help_dialog.call_args.args, stage)
            _require(help_dialog.call_args.kwargs.get('parent') is app.root, stage)
        _require(app.ai_panel.consent.get() == consent, stage)

        app.tabs.select(app.query_tab)
        try:
            for flag in ('busy', 'closed'):
                setattr(app, flag, True)
                _keyboard_event(root, app.sql, '<Control-f>', stage)
                _keyboard_event(root, app.sql, '<Control-h>', stage)
                _require(not find.visible, stage)
                _keyboard_event(root, app.sql, '<Control-Next>', stage)
                _keyboard_event(root, app.sql, '<Control-F6>', stage)
                _require(app.active_editor is second and app.tabs.select() == str(app.query_tab), stage)
                setattr(app, flag, False)
        finally:
            app.busy = app.closed = False
        _require(app.sql.get('1.0', 'end-1c') == text, stage)
        _require(source.call_count == save.call_count == 0, stage)
        # Restore the disposable second tab to its empty baseline before closing.
        app.sql.delete('1.0', 'end')
        app.parameters.set('[]')
        app.close_query()
        root.update()
        _require(app.active_editor is first and len(app.editor_tabs.tabs) == 1, stage)
        _require(saved_state(first) == first_values, stage)


def _exercise_runtime(report):
    stage = 'synthetic_setup'
    roots = []
    try:
        try:
            import tkinter as tk
            from tkinter import ttk
        except (ImportError, RuntimeError):
            raise _CheckFailure('tk_startup_create', 'TK_UNAVAILABLE') from None
        from .studio_launcher import StartupWindow
        from .studio_connections import ProfileManager

        with tempfile.TemporaryDirectory(prefix='dbnavi-runtime-') as temporary:
            directory = Path(temporary) / 'Studio 확인 공간'
            directory.mkdir()
            source = directory / 'synthetic.sqlite'
            with closing(sqlite3.connect(source)) as connection, connection:
                connection.executescript(
                    'CREATE TABLE orders(id INTEGER PRIMARY KEY, amount INTEGER NOT NULL);'
                    'INSERT INTO orders VALUES (1,12000),(2,8000),(3,15000);'
                )
            original_source = source.read_bytes()
            profile_path = directory / 'profiles 한글.sqlite'

            with ExitStack() as guards:
                # A diagnostic must not wait for a native dialog or dispatch to
                # an external model/Java. Explicit disposable choices below
                # temporarily replace the corresponding guard.
                def unexpected(*_args, **_kwargs):
                    raise _CheckFailure(stage)

                for name in ('askopenfilename', 'asksaveasfilename', 'askdirectory'):
                    guards.enter_context(patch('tkinter.filedialog.' + name, side_effect=unexpected))
                for name in ('askyesno', 'askyesnocancel', 'askokcancel',
                             'showinfo', 'showwarning', 'showerror'):
                    guards.enter_context(patch('tkinter.messagebox.' + name, side_effect=unexpected))
                guards.enter_context(patch('tkinter.simpledialog.askstring', side_effect=unexpected))
                model = guards.enter_context(patch('dbnavi.llm.LocalChatModel.complete', side_effect=unexpected))
                java = guards.enter_context(patch('dbnavi.wire.subprocess.run', side_effect=unexpected))

                stage = 'tk_startup_create'
                try:
                    root = tk.Tk()
                except tk.TclError:
                    raise _CheckFailure(stage, 'TK_UNAVAILABLE') from None
                roots.append(root)
                guards.callback(_destroy_root, root)
                report['runtime']['tk'] = _version_text(root.tk.call('package', 'provide', 'Tk'), stage)
                report['runtime']['tcl'] = _version_text(root.tk.call('info', 'patchlevel'), stage)
                startup = StartupWindow(root, tk, ttk, sqlite_only=True)
                root.update()
                _require(root.focus_lastfor() == startup.open_button, stage)
                _require(startup.selected_store is None and not startup.explain.get(), stage)
                with patch('tkinter.filedialog.asksaveasfilename', return_value=str(profile_path)):
                    startup.create_button.invoke()
                _require(startup.selected_store is not None, stage)
                _require(startup.selected_store.path == profile_path.resolve(), stage)
                _require(startup.selected_store.list() == (), stage)

                profile_before_demo = profile_path.read_bytes()
                # Exercise the second explicit creation path in source, frozen
                # and extracted builds without changing the public report schema.
                root = tk.Tk()
                roots.append(root)
                guards.callback(_destroy_root, root)
                startup = StartupWindow(root, tk, ttk, sqlite_only=True)
                root.update()
                with patch('tkinter.filedialog.askdirectory', return_value=str(directory.resolve())):
                    startup.demo_button.invoke()
                samples = startup.selected_store
                _require(samples is not None and samples.path.parent.parent == directory.resolve(), stage)
                _require([p.config['allow_tables'] for p in samples.list()]
                         == [['customers', 'orders'], ['products']], stage)
                _require(startup.closed and profile_path.read_bytes() == profile_before_demo, stage)
                report['checks'].append(stage)

                stage = 'tk_startup_open'
                profile_before = profile_path.read_bytes()
                root = tk.Tk()
                roots.append(root)
                guards.callback(_destroy_root, root)
                startup = StartupWindow(root, tk, ttk, sqlite_only=True)
                root.update()
                _require(root.focus_lastfor() == startup.open_button, stage)
                with patch('tkinter.filedialog.askopenfilename', return_value=str(profile_path)):
                    startup.open_button.invoke()
                store = startup.selected_store
                _require(store is not None and store.path == profile_path.resolve(), stage)
                _require(profile_path.read_bytes() == profile_before, stage)
                report['checks'].append(stage)

                stage = 'tk_profile_manager'
                root = tk.Tk()
                roots.append(root)
                guards.callback(_destroy_root, root)
                manager = ProfileManager(root, store, tk, ttk, supported_engines=('sqlite',))
                root.update()
                _require(root.focus_lastfor() == manager.entries['name'], stage)
                _require(tuple(manager.entries['engine']['values']) == ('sqlite',), stage)
                _require(manager.save_button.instate(('disabled',)) and
                         manager.test_button.instate(('disabled',)) and
                         manager.open_button.instate(('disabled',)), stage)
                manager.variables['name'].set('Portable diagnostic')
                manager.variables['allow_tables'].set('orders')
                manager.variables['db'].set(str(source))
                _require(manager._readiness()[:2] == (True, False), stage)
                _require(not manager.save_button.instate(('disabled',)) and
                         manager.open_button.instate(('disabled',)), stage)
                manager.save_button.invoke()
                root.update()
                _require(len(store.list()) == 1 and manager.selected is not None, stage)
                _require(manager._readiness()[:2] == (True, True), stage)
                saved_status = manager.status.get()
                with patch('dbnavi.studio_connections.probe_profile', side_effect=unexpected) as blocked:
                    manager.variables['allow_tables'].set('customers')
                    _require(manager._readiness()[:2] == (True, False), stage)
                    _require(manager.test_button.instate(('disabled',)) and
                             manager.open_button.instate(('disabled',)), stage)
                    manager.test_button.invoke()
                    manager.open_button.invoke()
                    _require(manager.status.get() == saved_status and blocked.call_count == 0, stage)
                    manager.variables['allow_tables'].set('orders')
                    _require(manager._readiness()[:2] == (True, True) and
                             manager.status.get() == saved_status, stage)
                    saved_bytes = profile_path.read_bytes()
                    manager.variables['allow_tables'].set('')
                    _require(manager.revert_button.instate(('!disabled',)), stage)
                    with patch('tkinter.messagebox.askyesno', side_effect=[False, True]) as confirm:
                        manager.revert_button.invoke()
                        _require(manager.variables['allow_tables'].get() == '', stage)
                        manager.revert_button.invoke()
                        _require(confirm.call_count == 2, stage)
                    _require(manager.variables['allow_tables'].get() == 'orders' and
                             manager.revert_button.instate(('disabled',)) and
                             manager._readiness()[:2] == (True, True) and
                             profile_path.read_bytes() == saved_bytes and blocked.call_count == 0, stage)
                manager.open_button.invoke()
                _pump(root, manager, stage)
                app = manager.workspace
                _require(app is not None and app.client.dialect == 'sqlite', stage)
                _require(list(app.names.values()) == ['orders'], stage)
                report['checks'].append(stage)

                stage = 'sqlite_read'
                sql = 'SELECT id, amount FROM orders ORDER BY amount DESC'
                app.tabs.select(app.query_tab)
                app.sql.insert('1.0', sql)
                app.run_button.invoke()
                _pump(root, app, stage)
                _require(app.active_editor.grid is not None, stage)
                _require(app.active_editor.grid.rows == (('3', '15000'), ('1', '12000'), ('2', '8000')), stage)
                report['checks'].append(stage)

                stage = 'sql_file_roundtrip'
                sql_path = directory / 'read 한글.sql'
                with patch.object(app.client.service, 'call', side_effect=unexpected) as file_source:
                    with patch('tkinter.filedialog.asksaveasfilename', return_value=str(sql_path)):
                        _require(app.save_sql_file(), stage)
                    _require(sql_path.read_text(encoding='utf-8') == sql, stage)
                    with patch('tkinter.filedialog.askopenfilename', return_value=str(sql_path)):
                        _require(app.open_sql_file(), stage)
                    _require(app.sql.get('1.0', 'end-1c') == sql, stage)
                    _require(app.active_editor.grid is None and not app.active_editor.dirty, stage)
                    _require(file_source.call_count == 0, stage)
                app.run_button.invoke()
                _pump(root, app, stage)
                _require(app.active_editor.grid is not None, stage)
                report['checks'].append(stage)

                stage = 'csv_export'
                app._sort_grid(1)
                app._sort_grid(1)
                app.result_search.set('15000')
                root.update()
                csv_path = directory / 'display 한글.csv'
                grid = app.active_editor.grid
                with patch.object(app.client.service, 'call', side_effect=unexpected) as csv_source:
                    with patch('tkinter.messagebox.askokcancel', return_value=True), \
                            patch('tkinter.filedialog.asksaveasfilename', return_value=str(csv_path)):
                        _require(app.export_csv(), stage)
                    _require(csv_source.call_count == 0, stage)
                raw = csv_path.read_bytes()
                _require(raw.startswith(b'\xef\xbb\xbf') and raw.endswith(b'\r\n'), stage)
                values = list(csv.reader(io.StringIO(raw.decode('utf-8-sig'), newline='')))
                _require(values == [['id', 'amount'], ['3', '15000']], stage)
                _require(app.active_editor.grid is grid and app.result_search.get() == '15000', stage)
                report['checks'].append(stage)

                stage = 'tk_keyboard_navigation'
                _exercise_keyboard(root, app, stage)
                report['checks'].append(stage)

                stage = 'sqlite_source_unchanged'
                _require(source.read_bytes() == original_source, stage)
                report['checks'].append(stage)

                stage = 'closed_cleanly'
                app.close()
                root.update()
                _require(app.closed and app.client is None and manager.workspace is None, stage)
                manager.close()
                _require(manager.closed, stage)
                report['checks'].append(stage)

                # Earlier roots have closed. Tk only promises the new scaling
                # for subsequently created widgets, so each case owns fresh
                # disposable windows and restores their scale before cleanup.
                for dpi, stage in _LAYOUT_CASES:
                    try:
                        verify_scaled_layout(tk, ttk, dpi=dpi)
                    except LayoutCheckError as failure:
                        raise _CheckFailure(stage + '_' + failure.section) from None
                    report['checks'].append(stage)

                stage = 'no_external_dispatch'
                _require(model.call_count == 0 and java.call_count == 0, stage)
                report['checks'].append(stage)
            stage = 'temporary_cleanup'
    except _CheckFailure:
        raise
    except Exception:
        raise _CheckFailure(stage) from None
    finally:
        for root in reversed(roots):
            _destroy_root(root)


def check_runtime(report_path):
    """Write a new diagnostic report: 0 passed, 1 failed, 2 rejected/write error."""
    try:
        descriptor = _reserve_report(report_path)
    except (TypeError, ValueError, OSError, RuntimeError):
        return 2
    try:
        output = os.fdopen(descriptor, 'wb')
    except (OSError, ValueError, TypeError):
        os.close(descriptor)
        return 2
    try:
        with output:
            report = _base_report()
            try:
                _exercise_runtime(report)
                _require(tuple(report['checks']) == CHECKS, 'runtime')
                _version_text(report['runtime']['tk'], 'runtime')
                _version_text(report['runtime']['tcl'], 'runtime')
                report['status'] = 'passed'
            except _CheckFailure as failure:
                report['failure'] = {'code': failure.code, 'check': failure.check}
            except Exception:
                report['failure'] = {'code': 'CHECK_FAILED', 'check': 'runtime'}
            data = (json.dumps(report, ensure_ascii=True, sort_keys=True, separators=(',', ':')) + '\n').encode('utf-8')
            if len(data) > MAX_REPORT_BYTES:
                report = _base_report()
                report['failure'] = {'code': 'CHECK_FAILED', 'check': 'runtime'}
                data = (json.dumps(report, ensure_ascii=True, sort_keys=True) + '\n').encode('utf-8')
            output.write(data)
            output.flush()
            os.fsync(output.fileno())
            return 0 if report['status'] == 'passed' else 1
    except (OSError, ValueError, TypeError):
        return 2
