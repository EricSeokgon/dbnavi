"""Explicit Tk/JDBC diagnostics against an operator-selected disposable fixture.

Only the new report and temporary local profiles/audit are written. The separate
configuration contains no password; the reader password is supplied only through
DBNAVI_STUDIO_CHECK_PASSWORD. No model or modifying source SQL is dispatched.
"""
from __future__ import annotations

from contextlib import ExitStack
import json
import os
from pathlib import Path
import platform
import re
import sqlite3
import stat
import struct
import subprocess
import sys
import tempfile
import time
from unittest.mock import patch

from . import display_version
from .core import VERSION
from .studio_runtime_check import MAX_REPORT_BYTES, _reserve_report, _destroy_root
from .studio_profiles import validate_config
from .wire import ERROR_CODES, MAX_INPUT, MAX_OUTPUT, decode

PASSWORD_VARIABLE = 'DBNAVI_STUDIO_CHECK_PASSWORD'
MAX_CONFIG_BYTES = 16384
JDBC_CHECKS = (
    'jdbc_profile_saved', 'jdbc_connection_test', 'jdbc_workspace_open',
    'jdbc_metadata', 'jdbc_parameterized_read', 'jdbc_scope_denied',
    'jdbc_audit_private', 'jdbc_local_history', 'jdbc_closed_cleanly',
    'jdbc_environment_unchanged', 'no_model_dispatch',
)
_PROCESS_FAILURE_STAGES = frozenset((
    'jdbc_java_start_failed', 'jdbc_java_timeout', 'jdbc_java_main_class_unavailable',
    'jdbc_java_runtime_unavailable', 'jdbc_java_exit_failed',
    'jdbc_wire_source_unavailable', 'jdbc_wire_denied', 'jdbc_wire_failed',
    'jdbc_wire_invalid_response',
))
JDBC_STAGES = frozenset((*JDBC_CHECKS, *_PROCESS_FAILURE_STAGES, 'configuration', 'synthetic_setup',
                         'temporary_cleanup', 'runtime'))
JDBC_FAILURE_CODES = frozenset(('CHECK_FAILED', 'TK_UNAVAILABLE', 'CONFIGURATION_INVALID'))
_CONFIG_FIELDS = frozenset(('schema_version', 'jdbc_url', 'user', 'schema',
                            'wire_jar', 'driver_jar', 'java_executable'))
_VERSION = re.compile(r'[0-9]+(?:\.[0-9A-Za-z]+){1,3}')


class _CheckFailure(Exception):
    def __init__(self, check, code='CHECK_FAILED'):
        self.check = check if check in JDBC_STAGES else 'runtime'
        self.code = code if code in JDBC_FAILURE_CODES else 'CHECK_FAILED'
        super().__init__('Studio JDBC runtime check failed')


def _require(condition, stage):
    if not condition:
        raise _CheckFailure(stage)


def load_jdbc_check_config(config_path):
    """Read a bounded, canonical, non-secret fixture config without source I/O.

    The same loader is available to packaging verification. It never reads the
    password environment variable, loads Java, initializes a database or opens Tk.
    """
    try:
        raw_path = os.fspath(config_path)
        if (not isinstance(raw_path, str) or not 1 <= len(raw_path) <= 4096
                or not raw_path.isprintable() or '\x00' in raw_path):
            raise ValueError()
        path = Path(raw_path).resolve(strict=True)
        if not path.is_file() or path.stat().st_size > MAX_CONFIG_BYTES:
            raise ValueError()
        with path.open('rb') as source:
            if not stat.S_ISREG(os.fstat(source.fileno()).st_mode):
                raise ValueError()
            value = decode(source.read(MAX_CONFIG_BYTES + 1), MAX_CONFIG_BYTES)
        if (type(value) is not dict or set(value) != _CONFIG_FIELDS
                or type(value['schema_version']) is not int or value['schema_version'] != 1):
            raise ValueError()
        config = validate_config({
            'name': 'Portable JDBC diagnostic', 'engine': 'jdbc',
            'allow_tables': ['orders'],
            **{key: value[key] for key in _CONFIG_FIELDS if key != 'schema_version'},
        })
        for field in ('wire_jar', 'driver_jar', 'java_executable'):
            target = Path(config[field]).resolve(strict=True)
            if not target.is_file():
                raise ValueError()
            if field == 'java_executable':
                if ((sys.platform == 'win32' and target.suffix.lower() != '.exe')
                        or (sys.platform != 'win32' and not os.access(target, os.X_OK))):
                    raise ValueError()
        return {'schema_version': 1, **{key: config[key] for key in _CONFIG_FIELDS
                                       if key != 'schema_version'}}
    except Exception:
        # No raw path, malformed JSON, user value or filesystem exception reaches
        # packaging logs or the public diagnostic report.
        raise ValueError('Invalid JDBC diagnostic configuration') from None


def _load_settings(config_path):
    try:
        config = load_jdbc_check_config(config_path)
        password = os.environ.get(PASSWORD_VARIABLE)
        if (not isinstance(password, str) or not 1 <= len(password) <= 4096
                or '\x00' in password):
            raise ValueError()
        password.encode('utf-8', errors='strict')
        return config, password
    except Exception:
        raise _CheckFailure('configuration', 'CONFIGURATION_INVALID') from None


def _base_report():
    return {
        'schema_version': 1,
        'product_version': display_version(),
        'scope': 'jdbc_portable_external',
        'status': 'failed',
        'frozen': getattr(sys, 'frozen', False) is True,
        'runtime': {'python': platform.python_version(),
                    'architecture_bits': struct.calcsize('P') * 8,
                    'tk': None, 'tcl': None, 'sqlite': sqlite3.sqlite_version},
        'checks': [],
        'failure': None,
    }


def _version_text(value, stage):
    _require(isinstance(value, str) and 1 <= len(value) <= 32
             and value.isascii() and _VERSION.fullmatch(value) is not None, stage)
    return value


def _pump(root, owner, stage, timeout=55):
    # Managed discovery contains two bounded Java calls. The outer verifier also
    # bounds the whole diagnostic process, independently of this GUI wait.
    deadline = time.monotonic() + timeout
    while owner.busy:
        root.update()
        if time.monotonic() >= deadline:
            raise _CheckFailure(stage)
        time.sleep(0.01)
    root.update()


def _process_failure_stage(result, request_bytes):
    """Reduce one child result to a fixed category without retaining its data."""
    if result.returncode != 0:
        stderr = result.stderr[:4096] if isinstance(result.stderr, bytes) else b''
        if b'Could not find or load main class io.dbnavi.WireMain' in stderr:
            return 'jdbc_java_main_class_unavailable'
        if b'could not find java.dll' in stderr.lower() or b'could not find java se runtime environment' in stderr.lower():
            return 'jdbc_java_runtime_unavailable'
        return 'jdbc_java_exit_failed'
    try:
        request = decode(request_bytes, MAX_INPUT)
        response = decode(result.stdout, MAX_OUTPUT + 1)
        if (type(request) is not dict or type(request.get('request_id')) is not str
                or not request['request_id'] or request.get('version') != VERSION
                or type(response) is not dict or response.get('version') != VERSION
                or response.get('request_id') != request['request_id']
                or type(response.get('ok')) is not bool):
            return 'jdbc_wire_invalid_response'
        payload = 'result' if response['ok'] else 'error'
        if (set(response) != {'version', 'request_id', 'ok', payload}
                or type(response[payload]) is not dict):
            return 'jdbc_wire_invalid_response'
        if response['ok']:
            return None
        error = response['error']
        if (set(error) != {'code', 'message'} or type(error['code']) is not str
                or error['code'] not in ERROR_CODES or type(error['message']) is not str
                or not error['message']):
            return 'jdbc_wire_invalid_response'
        return {'SOURCE_UNAVAILABLE': 'jdbc_wire_source_unavailable',
                'SQL_DENIED': 'jdbc_wire_denied'}.get(error['code'], 'jdbc_wire_failed')
    except (TypeError, ValueError, UnicodeError, RecursionError):
        return 'jdbc_wire_invalid_response'


def _observed_runner(runner, failures):
    """Forward the real invocation exactly, retaining only fixed classifications."""
    def observe(*args, **kwargs):
        try:
            result = runner(*args, **kwargs)
        except subprocess.TimeoutExpired:
            failures.append('jdbc_java_timeout')
            raise
        except (OSError, ValueError, TypeError, UnicodeError):
            failures.append('jdbc_java_start_failed')
            raise
        try:
            category = _process_failure_stage(result, kwargs.get('input'))
        except Exception:
            # Classification must never change the real runner's return value.
            category = 'jdbc_wire_invalid_response'
        if category is not None:
            failures.append(category)
        return result
    return observe


def _exercise_runtime(report, config, password):
    stage = 'synthetic_setup'
    root = None
    callback_errors = []
    environment_before = dict(os.environ)
    try:
        try:
            import tkinter as tk
            from tkinter import ttk
        except (ImportError, RuntimeError):
            raise _CheckFailure(stage, 'TK_UNAVAILABLE') from None
        from . import external_process
        from .audit import AuditStore, init_audit
        from .studio_connections import ProfileManager
        from .studio_profiles import ProfileStore, init_profile_store
        native_dll = external_process._DllDirectory() if external_process.is_frozen_windows() else None
        native_directory_before = native_dll.read() if native_dll is not None else None

        with tempfile.TemporaryDirectory(prefix='dbnavi-jdbc-runtime-') as temporary:
            directory = Path(temporary) / 'JDBC 확인 공간'
            directory.mkdir()
            profile_path = directory / 'profiles 한글.sqlite'
            audit_path = directory / 'audit 한글.sqlite'
            init_profile_store(profile_path)
            init_audit(audit_path)
            store = ProfileStore(profile_path)
            audit_before = audit_path.read_bytes()
            with ExitStack() as guards:
                def unexpected(*_args, **_kwargs):
                    raise _CheckFailure(stage)

                for name in ('askopenfilename', 'asksaveasfilename', 'askdirectory'):
                    guards.enter_context(patch('tkinter.filedialog.' + name, side_effect=unexpected))
                for name in ('askyesno', 'askyesnocancel', 'askokcancel',
                             'showinfo', 'showwarning', 'showerror'):
                    guards.enter_context(patch('tkinter.messagebox.' + name, side_effect=unexpected))
                prompt = guards.enter_context(patch('tkinter.simpledialog.askstring', return_value=password))
                model = guards.enter_context(patch('dbnavi.llm.LocalChatModel.complete', side_effect=unexpected))
                process_failures = []
                if external_process.is_frozen_windows():
                    observed = _observed_runner(external_process.run_external, process_failures)
                    guards.enter_context(patch.object(external_process, 'run_external', new=observed))
                else:
                    observed = _observed_runner(subprocess.run, process_failures)
                    guards.enter_context(patch('dbnavi.wire.subprocess.run', new=observed))
                # Deliberately wrong ambient reader/writer fields prove that this
                # saved profile and its prompted password own the Java session.
                guards.enter_context(patch.dict(os.environ, {
                    'DBNAVI_JDBC_URL': 'jdbc:postgresql://127.0.0.1:1/wrong_ambient',
                    'DBNAVI_DB_USER': 'wrong_ambient', 'DBNAVI_DB_PASSWORD': 'wrong_ambient',
                    'DBNAVI_DB_SCHEMA': 'wrong_ambient', 'DBNAVI_ALLOWED_TABLES': 'wrong_ambient',
                    'DBNAVI_WRITE_DB_PASSWORD': 'unused_writer', 'PGPASSWORD': 'wrong_ambient',
                }))
                dispatch_environment = dict(os.environ)
                try:
                    root = tk.Tk()
                except tk.TclError:
                    raise _CheckFailure(stage, 'TK_UNAVAILABLE') from None
                root.report_callback_exception = lambda *_args: callback_errors.append(True)
                guards.callback(_destroy_root, root)
                report['runtime']['tk'] = _version_text(root.tk.call('package', 'provide', 'Tk'), stage)
                report['runtime']['tcl'] = _version_text(root.tk.call('info', 'patchlevel'), stage)
                manager = ProfileManager(root, store, tk, ttk, supported_engines=('sqlite', 'jdbc'))
                root.update()

                stage = 'jdbc_profile_saved'
                _require(tuple(manager.entries['engine']['values']) == ('sqlite', 'jdbc'), stage)
                manager.variables['name'].set('Portable JDBC diagnostic')
                manager.variables['engine'].set('jdbc')
                manager.variables['allow_tables'].set('orders')
                manager.variables['audit_db'].set(str(audit_path.resolve()))
                for key in _CONFIG_FIELDS - {'schema_version'}:
                    manager.variables[key].set(config[key])
                _require(manager._readiness()[:2] == (True, False), stage)
                _require(not manager.save_button.instate(('disabled',)) and
                         manager.test_button.instate(('disabled',)) and
                         manager.open_button.instate(('disabled',)), stage)
                manager.save_button.invoke()
                root.update()
                _require(len(store.list()) == 1 and manager.selected is not None, stage)
                _require(manager.selected.config['java_executable'] == config['java_executable'], stage)
                _require('password' not in manager.selected.config, stage)
                _require(manager._readiness()[:2] == (True, True), stage)
                saved_status = manager.status.get()
                with patch('dbnavi.studio_connections.probe_profile', side_effect=unexpected) as blocked:
                    manager.variables['java_executable'].set('relative.exe')
                    _require(manager._readiness()[:2] == (False, False), stage)
                    _require(manager.save_button.instate(('disabled',)) and
                             manager.test_button.instate(('disabled',)) and
                             manager.open_button.instate(('disabled',)), stage)
                    manager.test_button.invoke()
                    manager.open_button.invoke()
                    manager.variables['java_executable'].set(config['java_executable'])
                    manager.variables['user'].set('alternate_reader' if config['user'] == 'different_reader'
                                                  else 'different_reader')
                    _require(manager._readiness()[:2] == (True, False), stage)
                    manager.test_button.invoke()
                    manager.open_button.invoke()
                    manager.variables['user'].set(config['user'])
                    _require(manager._readiness()[:2] == (True, True), stage)
                    _require(manager.status.get() == saved_status and
                             prompt.call_count == 0 and blocked.call_count == 0, stage)
                if len(password.encode('utf-8')) >= 16:
                    _require(password.encode('utf-8') not in profile_path.read_bytes(), stage)
                report['checks'].append(stage)

                stage = 'jdbc_connection_test'
                manager.test_button.invoke()
                _pump(root, manager, stage)
                _require(manager.status.get().startswith('Connection test passed: postgresql'),
                         process_failures[-1] if process_failures else stage)
                _require(manager.workspace is None and prompt.call_count == 1, stage)
                _require(audit_path.read_bytes() == audit_before and AuditStore(audit_path).history()['events'] == [], stage)
                report['checks'].append(stage)

                stage = 'jdbc_workspace_open'
                manager.open_button.invoke()
                _pump(root, manager, stage)
                app = manager.workspace
                _require(app is not None and app.client.dialect == 'postgresql', stage)
                _require(list(app.names.values()) == ['orders'] and prompt.call_count == 2, stage)
                _require(app.history.controller.enabled and app.performance.controller.has_audit
                         and not app.performance.controller.enabled, stage)
                _require(audit_path.read_bytes() == audit_before, stage)
                report['checks'].append(stage)

                stage = 'jdbc_metadata'
                app.objects.selection_set(next(iter(app.names)))
                root.update()
                app.describe()
                _pump(root, app, stage)
                _require(app.table is not None and app.table.object.name == 'orders', stage)
                _require([column.name for column in app.table.columns] == ['id', 'customer_id', 'amount'], stage)
                _require(audit_path.read_bytes() == audit_before, stage)
                report['checks'].append(stage)

                stage = 'jdbc_parameterized_read'
                read_sql = 'SELECT id, amount FROM orders WHERE customer_id = ? ORDER BY id'
                app.tabs.select(app.query_tab)
                app.sql.insert('1.0', read_sql)
                app.parameters.set('[1]')
                app.max_rows.set('1')
                app.run_button.invoke()
                _pump(root, app, stage)
                _require(app.active_editor.grid is not None, stage)
                _require(app.active_editor.grid.rows == (('1', '20000'),)
                         and app.active_editor.grid.truncated is True, stage)
                report['checks'].append(stage)

                stage = 'jdbc_scope_denied'
                denied_sql = 'SELECT id FROM customers'
                app.sql.delete('1.0', 'end')
                app.sql.insert('1.0', denied_sql)
                app.parameters.set('[]')
                app.run_button.invoke()
                _pump(root, app, stage)
                _require(app.status.get().startswith('SQL_DENIED') and not app.results.get_children(), stage)
                report['checks'].append(stage)

                stage = 'jdbc_audit_private'
                events = AuditStore(audit_path).history()['events']
                _require([event['status'] for event in events] == ['denied', 'succeeded'], stage)
                _require(events[0]['error_code'] == 'SQL_DENIED' and events[1]['output_count'] == 1
                         and events[1]['truncated'] is True, stage)
                for event in events:
                    _require((event['operation'], event['transport'], event['review'])
                             == ('query.read', 'cli', 'not_recorded'), stage)
                    _require(not {'sql', 'parameters', 'rows', 'result', 'question', 'password',
                                  'source_id', 'profile_id'} & event.keys(), stage)
                audit_after = audit_path.read_bytes()
                private_values = (read_sql, denied_sql, '[[1,20000]]', '[[1, 20000]]')
                if len(password.encode('utf-8')) >= 16:
                    private_values += (password,)
                for private in private_values:
                    _require(private.encode('utf-8') not in audit_after, stage)
                _require('password' not in manager.selected.config, stage)
                if len(password.encode('utf-8')) >= 16:
                    _require(password.encode('utf-8') not in profile_path.read_bytes(), stage)
                report['checks'].append(stage)

                stage = 'jdbc_local_history'
                with patch.object(app.client.service.backend, 'call', side_effect=unexpected) as source:
                    app.tabs.select(app.history.frame)
                    app.history.refresh_button.invoke()
                    _pump(root, app, stage)
                    _require(app.history.snapshot is not None and app.history.snapshot['events'] == events, stage)
                    _require(app.history.snapshot['scope'] == 'configured_local_audit_file_latest_events_not_source_scoped', stage)
                    _require(len(app.history.events.get_children()) == 2, stage)
                    app.tabs.select(app.performance.frame)
                    app.performance.stats_button.invoke()
                    _pump(root, app, stage)
                    statistics = json.loads(app.performance.output.get('1.0', 'end-1c'))
                    _require(statistics['reads']['event_count'] == 2 and statistics['explain']['event_count'] == 0, stage)
                    _require(statistics['reads']['status_counts']['succeeded'] == 1
                             and statistics['reads']['status_counts']['denied'] == 1, stage)
                    _require(source.call_count == 0, stage)
                _require(audit_path.read_bytes() == audit_after, stage)
                report['checks'].append(stage)

                stage = 'jdbc_closed_cleanly'
                with patch('tkinter.messagebox.askyesnocancel', return_value=False):
                    app.close()
                root.update()
                _require(app.closed and app.client is None and manager.workspace is None, stage)
                _require(app.history.snapshot is None and not app.history.rows, stage)
                manager.close()
                _require(manager.closed and not callback_errors, stage)
                _require(audit_path.read_bytes() == audit_after, stage)
                report['checks'].append(stage)
                stage = 'jdbc_environment_unchanged'
                # Check while the poisoned-environment context is still active:
                # its later restoration must not conceal a launch-time mutation.
                _require(dict(os.environ) == dispatch_environment, stage)
                _require(native_dll is None or native_dll.read() == native_directory_before, stage)
            stage = 'jdbc_environment_unchanged'
            _require(dict(os.environ) == environment_before, stage)
            _require(native_dll is None or native_dll.read() == native_directory_before, stage)
            report['checks'].append(stage)
            stage = 'no_model_dispatch'
            _require(model.call_count == 0 and not callback_errors, stage)
            report['checks'].append(stage)
            stage = 'temporary_cleanup'
    except _CheckFailure:
        raise
    except Exception:
        raise _CheckFailure(stage) from None
    finally:
        if root is not None:
            _destroy_root(root)


def _report_data(report):
    # Even an internal diagnostic mistake must not add private fields to a report.
    baseline = _base_report()
    runtime = report.get('runtime')
    checks = report.get('checks')
    failure = report.get('failure')
    failure_valid = (failure is None or (type(failure) is dict
                     and set(failure) == {'code', 'check'}
                     and type(failure['code']) is str and failure['code'] in JDBC_FAILURE_CODES
                     and type(failure['check']) is str and failure['check'] in JDBC_STAGES))
    valid = (set(report) == set(baseline)
             and all(report[key] == baseline[key] for key in ('schema_version', 'product_version', 'scope', 'frozen'))
             and report['status'] in ('failed', 'passed') and failure_valid
             and ((report['status'] == 'passed') == (failure is None))
             and type(runtime) is dict
             and set(runtime) == set(baseline['runtime'])
             and type(checks) is list and checks == list(JDBC_CHECKS[:len(checks)])
             and type(runtime.get('architecture_bits')) is int
             and runtime['architecture_bits'] in (32, 64))
    if valid:
        valid = all(value is None or (type(value) is str and len(value) <= 32
                    and _VERSION.fullmatch(value) is not None)
                    for key, value in runtime.items() if key != 'architecture_bits')
    if not valid:
        report = baseline
        report['failure'] = {'code': 'CHECK_FAILED', 'check': 'runtime'}
    data = (json.dumps(report, ensure_ascii=True, sort_keys=True, separators=(',', ':')) + '\n').encode('utf-8')
    if len(data) > MAX_REPORT_BYTES:
        report = baseline
        report['failure'] = {'code': 'CHECK_FAILED', 'check': 'runtime'}
        data = (json.dumps(report, ensure_ascii=True, sort_keys=True, separators=(',', ':')) + '\n').encode('utf-8')
    return data, report['status'] == 'passed'


def check_jdbc_runtime(report_path, config_path):
    """Write one new report: 0 passed, 1 check/config failed, 2 output rejected."""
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
                config, password = _load_settings(config_path)
                _exercise_runtime(report, config, password)
                _require(tuple(report['checks']) == JDBC_CHECKS, 'runtime')
                _version_text(report['runtime']['tk'], 'runtime')
                _version_text(report['runtime']['tcl'], 'runtime')
                report['status'] = 'passed'
            except _CheckFailure as failure:
                report['failure'] = {'code': failure.code, 'check': failure.check}
            except Exception:
                report['failure'] = {'code': 'CHECK_FAILED', 'check': 'runtime'}
            data, passed = _report_data(report)
            output.write(data)
            output.flush()
            os.fsync(output.fileno())
            return 0 if passed else 1
    except (OSError, ValueError, TypeError):
        return 2
