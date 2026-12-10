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

MAX_REPORT_BYTES = 16384
CHECKS = (
    'tk_startup_create', 'tk_startup_open', 'tk_profile_manager', 'sqlite_read',
    'sql_file_roundtrip', 'csv_export', 'sqlite_source_unchanged',
    'closed_cleanly', 'no_external_dispatch',
)
_STAGES = frozenset((*CHECKS, 'synthetic_setup', 'temporary_cleanup', 'runtime'))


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

                for name in ('askopenfilename', 'asksaveasfilename'):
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
                _require(startup.selected_store is None and not startup.explain.get(), stage)
                with patch('tkinter.filedialog.asksaveasfilename', return_value=str(profile_path)):
                    startup.create_button.invoke()
                _require(startup.selected_store is not None, stage)
                _require(startup.selected_store.path == profile_path.resolve(), stage)
                _require(startup.selected_store.list() == (), stage)
                report['checks'].append(stage)

                stage = 'tk_startup_open'
                profile_before = profile_path.read_bytes()
                root = tk.Tk()
                roots.append(root)
                guards.callback(_destroy_root, root)
                startup = StartupWindow(root, tk, ttk, sqlite_only=True)
                root.update()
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
                _require(tuple(manager.entries['engine']['values']) == ('sqlite',), stage)
                manager.variables['name'].set('Portable diagnostic')
                manager.variables['allow_tables'].set('orders')
                manager.variables['db'].set(str(source))
                manager.save_button.invoke()
                root.update()
                _require(len(store.list()) == 1 and manager.selected is not None, stage)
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
