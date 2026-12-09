"""Display-backed Tk event smoke test; use a disposable display and data."""
from __future__ import annotations
import argparse
from contextlib import closing
import os
from pathlib import Path
import tempfile
import time
import tkinter as tk
from tkinter import ttk

from dbnavi.cli import init_demo
from dbnavi.core import SQLiteAdapter,Service
from dbnavi.studio import StudioApp
from dbnavi.studio_client import StudioClient
from dbnavi.wire import JdbcService

ROOT=Path(__file__).resolve().parents[1]


def pump(root,app,timeout=45):
    deadline=time.monotonic()+timeout
    while app.busy:
        root.update()
        if time.monotonic()>deadline:
            raise AssertionError('Studio worker exceeded smoke-test budget')
        time.sleep(.01)
    root.update()


def verify(service,dialect):
    root=tk.Tk()
    app=StudioApp(root,StudioClient(service),tk,ttk)
    try:
        pump(root,app)
        assert dialect in app.connection.get(),app.status.get()
        assert 'read only' in app.connection.get()
        assert len(app.objects.get_children())==2
        assert 'private_notes' not in app.names.values()
        oid=next(i for i,name in app.names.items() if name=='orders')
        app.objects.selection_set(oid)
        root.update()
        assert app.selected=='orders'
        app.describe_button.invoke()
        pump(root,app)
        assert len(app.columns.get_children())==3,app.status.get()
        assert len(app.foreign.get_children())==1,app.status.get()
        app.template_button.invoke()
        root.update()
        assert app.sql.get('1.0','end-1c').startswith('SELECT ')
        assert app.tabs.select()==str(app.query_tab)
        app.sql.delete('1.0','end')
        app.sql.insert('1.0','SELECT id, amount FROM orders WHERE customer_id = ? ORDER BY id')
        app.parameters.set('[1]')
        app.max_rows.set('1')
        app.run_button.invoke()
        pump(root,app)
        assert '1 returned rows' in app.result_status.get(),app.status.get()
        assert 'truncated' in app.result_status.get()
        children=app.results.get_children()
        assert len(children)==1
        expected=12000 if dialect=='sqlite' else 20000
        row=app.results.item(children[0],'values')
        assert list(map(str,row))==['1',str(expected)],row
        app.sql.delete('1.0','end')
        app.sql.insert('1.0','UPDATE orders SET amount=0')
        app.parameters.set('[]')
        app.run_button.invoke()
        pump(root,app)
        assert app.status.get().startswith('SQL_DENIED'),app.status.get()
        assert not app.results.get_children()
        assert app.result_status.get()=='No result: read failed.'
        app.refresh_button.invoke()
        pump(root,app)
        assert len(app.objects.get_children())==2
        print('PASS actual Tk Studio explorer, metadata, parameterized result grid and read policy ('+dialect+')')
    finally:
        if root.winfo_exists():
            root.destroy()


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--postgres',action='store_true')
    args=p.parse_args()
    with tempfile.TemporaryDirectory() as td:
        path=Path(td)/'demo.sqlite'
        init_demo(path)
        before=path.read_bytes()
        verify(Service(SQLiteAdapter(path,['customers','orders'])),'sqlite')
        assert path.read_bytes()==before
    if args.postgres:
        service=JdbcService(ROOT/'java-core/build/dbnavi-wire.jar',os.environ['PGJDBC_JAR'])
        verify(service,'postgresql')


if __name__=='__main__':
    main()
