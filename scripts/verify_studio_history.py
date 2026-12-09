"""Display-backed local history metadata and lifecycle checks, no replay."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import tempfile
import tkinter as tk
from tkinter import ttk
from unittest.mock import patch

from dbnavi.audit import AuditStore, AuditedService, init_audit
from dbnavi.cli import init_demo
from dbnavi.core import NaviError, Service, SQLiteAdapter
from dbnavi.studio import StudioApp
from dbnavi.studio_client import StudioClient
from dbnavi.studio_profiles import ProfileStore, init_profile_store, probe_profile
from scripts.verify_studio import pump

ROOT = Path(__file__).resolve().parents[1]


def exercise(backend, audit, dialect):
    store = AuditStore(audit)
    service = AuditedService(backend, store, 'cli')
    root = tk.Tk()
    app = StudioApp(root, StudioClient(service), tk, ttk)
    try:
        pump(root, app, timeout=65)
        panel = app.history
        assert panel.controller.enabled
        assert panel.snapshot is None and not panel.events.get_children()

        # Create real audit outcomes through the existing read/explain controls.
        app.sql.insert('1.0', 'SELECT id FROM orders ORDER BY id')
        app.run_button.invoke()
        pump(root, app, timeout=65)
        assert app.active_editor.grid is not None, app.status.get()
        app.sql.delete('1.0', 'end')
        app.sql.insert('1.0', 'DELETE FROM orders')
        app.run_button.invoke()
        pump(root, app, timeout=65)
        assert 'SQL_DENIED' in app.status.get(), app.status.get()
        iid = next(i for i, name in app.names.items() if name == 'orders')
        app.objects.selection_set(iid)
        root.update()
        app.performance.count_button.invoke()
        app.performance.explain_button.invoke()
        pump(root, app, timeout=65)
        assert app.performance.controller.current is not None, app.performance.status.get()

        app.tabs.select(panel.frame)
        with patch.object(backend, 'call', wraps=backend.call) as source_calls:
            panel.refresh_button.invoke()
            pump(root, app)
            assert source_calls.call_count == 0
            report = panel.snapshot
            assert report['scope'] == 'configured_local_audit_file_latest_events_not_source_scoped'
            assert report['state_freshness'] == 'stored_not_revalidated'
            assert len(report['events']) == 3, report
            assert report['statistics']['event_count'] == 3, report
            assert len(panel.events.get_children()) == 3
            panel.operation.set('query.read')
            root.update()
            assert len(panel.events.get_children()) == 2
            panel.state.set('denied')
            root.update()
            matches = panel.events.get_children()
            assert len(matches) == 1
            panel.events.selection_set(matches[0])
            root.update()
            detail = json.loads(panel.detail.get('1.0', 'end-1c'))
            assert detail['operation'] == 'query.read' and detail['status'] == 'denied', detail
            assert detail['error_code'] == 'SQL_DENIED'
            assert not {'sql', 'parameters', 'rows', 'question', 'source_id'} & detail.keys()
            assert source_calls.call_count == 0

            # A failed refresh cannot leave a successful old snapshot visible.
            with patch.object(store, 'history', side_effect=NaviError('SOURCE_UNAVAILABLE', 'private audit failure')):
                panel.refresh_button.invoke()
                pump(root, app)
            assert panel.snapshot is None
            assert not panel.events.get_children()
            assert not panel.detail.get('1.0', 'end-1c')
            assert 'private audit failure' not in panel.status.get()
            assert source_calls.call_count == 0
            panel.refresh_button.invoke()
            pump(root, app)
            assert panel.snapshot is not None
            assert source_calls.call_count == 0

        # Source refresh invalidates all local history presentation state.
        app.refresh_button.invoke()
        pump(root, app, timeout=65)
        assert panel.snapshot is None and not panel.events.get_children()
        assert not panel.detail.get('1.0', 'end-1c')
        assert panel.operation.get() == 'All' and panel.state.get() == 'All'
        with patch('tkinter.messagebox.askyesnocancel',return_value=False):
            app.close()
        assert panel.snapshot is None
        print('PASS actual Tk Studio local query history, filtering, metadata details, error clearing and lifecycle (' + dialect + ')')
    finally:
        try:
            root.destroy()
        except tk.TclError:
            pass

    # Ordinary sessions without a configured local audit store cannot browse one.
    root = tk.Tk()
    app = StudioApp(root, StudioClient(backend), tk, ttk)
    try:
        pump(root, app, timeout=65)
        panel = app.history
        assert not panel.controller.enabled
        assert panel.refresh_button.instate(('disabled',))
        assert panel.snapshot is None and not panel.events.get_children()
        with patch('tkinter.messagebox.askyesnocancel',return_value=False):
            app.close()
        print('PASS actual Tk Studio history unavailable without configured audit store (' + dialect + ')')
    finally:
        try:
            root.destroy()
        except tk.TclError:
            pass


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--postgres', action='store_true')
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as td:
        directory = Path(td)
        source = directory / 'demo.sqlite'
        init_demo(source)
        before = source.read_bytes()
        audit = directory / 'audit.sqlite'
        init_audit(audit)
        exercise(Service(SQLiteAdapter(source, ['customers', 'orders'], relational_read=True)), audit, 'sqlite')
        assert source.read_bytes() == before
        if args.postgres:
            profiles = directory / 'profiles.sqlite'
            init_profile_store(profiles)
            store = ProfileStore(profiles)
            profile = store.save({
                'name': 'PG history', 'engine': 'jdbc', 'jdbc_url': os.environ['DBNAVI_JDBC_URL'],
                'user': os.environ['DBNAVI_DB_USER'], 'schema': os.environ['DBNAVI_DB_SCHEMA'],
                'allow_tables': ['customers', 'orders'],
                'wire_jar': str(ROOT / 'java-core/build/dbnavi-wire.jar'),
                'driver_jar': str(Path(os.environ['PGJDBC_JAR']).resolve()),
            })
            client = probe_profile(store, profile, os.environ['DBNAVI_DB_PASSWORD'], enable_explain=True)
            pg_audit = directory / 'pg-audit.sqlite'
            init_audit(pg_audit)
            exercise(client.service, pg_audit, 'postgresql')


if __name__ == '__main__':
    main()
