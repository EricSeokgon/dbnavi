"""Display-backed profile manager test, with optional live PostgreSQL."""
from __future__ import annotations
import argparse
import os
from pathlib import Path
import tempfile
import tkinter as tk
from tkinter import ttk
from unittest.mock import patch

from dbnavi.cli import init_demo
from dbnavi.studio_connections import ProfileManager
from dbnavi.studio_profiles import init_profile_store,ProfileStore,probe_profile
from scripts.verify_studio import pump

ROOT=Path(__file__).resolve().parents[1]

def verify(postgres=False):
    with tempfile.TemporaryDirectory() as td:
        source=Path(td)/'demo.sqlite';init_demo(source)
        path=Path(td)/'profiles.sqlite';init_profile_store(path)
        store=ProfileStore(path)
        root=tk.Tk()
        manager=ProfileManager(root,store,tk,ttk)
        try:
            manager.variables['name'].set('Customers')
            manager.variables['db'].set(str(source))
            manager.variables['allow_tables'].set('customers')
            manager.save_button.invoke()
            root.update()
            assert len(store.list())==1,manager.status.get()
            first=manager.selected
            manager.test_button.invoke()
            pump(root,manager)
            assert 'Connection test passed' in manager.status.get(),manager.status.get()
            manager.open_button.invoke()
            pump(root,manager)
            a=manager.workspace
            assert a is not None,manager.status.get()
            assert list(a.names.values())==['customers']
            a.tabs.select(a.query_tab)
            a.sql.insert('1.0','SELECT name FROM customers WHERE id=?')
            a.parameters.set('[1]')
            a.run_button.invoke()
            pump(root,a)
            assert a.results.get_children(),a.status.get()
            a.close()
            root.update()
            assert manager.workspace is None and a.client is None
            manager.new_button.invoke()
            manager.variables['name'].set('Orders')
            manager.variables['db'].set(str(source))
            manager.variables['allow_tables'].set('orders')
            manager.save_button.invoke()
            root.update()
            second=manager.selected
            assert second.profile_id!=first.profile_id
            manager.open_button.invoke()
            pump(root,manager)
            b=manager.workspace
            assert b is not None,manager.status.get()
            assert list(b.names.values())==['orders']
            assert b.sql.get('1.0','end-1c')==''
            assert b.parameters.get()=='[]'
            assert not b.results.get_children()
            b.close()
            root.update()
            manager.variables['name'].set('Orders renamed')
            manager.save_button.invoke()
            root.update()
            assert manager.selected.revision==2
            with patch('tkinter.messagebox.askyesno',return_value=True):
                manager.delete_button.invoke()
            root.update()
            assert [p.config['name'] for p in store.list()]==['Customers']
            print('PASS actual Tk Studio profile create, test, open, disconnect, switch, edit and delete (sqlite)')
            if postgres:
                pg={'name':'PostgreSQL demo','engine':'jdbc','jdbc_url':os.environ['DBNAVI_JDBC_URL'],
                    'user':os.environ['DBNAVI_DB_USER'],'schema':os.environ['DBNAVI_DB_SCHEMA'],
                    'wire_jar':str((ROOT/'java-core/build/dbnavi-wire.jar').resolve()),
                    'driver_jar':str(Path(os.environ['PGJDBC_JAR']).resolve()),'allow_tables':['orders']}
                password=os.environ['DBNAVI_DB_PASSWORD']
                p=store.save(pg)
                manager.reload()
                manager.listbox.selection_set(p.profile_id)
                root.update()
                assert manager.selected==p
                # Ambient reader/writer config cannot override the selected profile.
                with patch.dict(os.environ,{'DBNAVI_DB_USER':'wrong_ambient','DBNAVI_DB_PASSWORD':'wrong_ambient',
                    'DBNAVI_DB_SCHEMA':'wrong_ambient','DBNAVI_WRITE_DB_PASSWORD':'unused_writer'}),patch(
                    'tkinter.simpledialog.askstring',return_value=password) as prompt:
                    manager.test_button.invoke()
                    pump(root,manager)
                    assert 'Connection test passed' in manager.status.get(),manager.status.get()
                    manager.open_button.invoke()
                    pump(root,manager)
                    c=manager.workspace
                    assert c is not None,manager.status.get()
                    assert list(c.names.values())==['orders']
                    assert c.sql.get('1.0','end-1c')==''
                    c.tabs.select(c.query_tab)
                    c.sql.insert('1.0','SELECT id, amount FROM orders WHERE customer_id = ? ORDER BY id')
                    c.parameters.set('[1]')
                    c.max_rows.set('1')
                    c.run_button.invoke()
                    pump(root,c)
                    assert len(c.results.get_children())==1,c.status.get()
                    row=c.results.item(c.results.get_children()[0],'values')
                    assert list(map(str,row))==['1','20000'],row
                    assert prompt.call_count==2
                    c.close()
                    root.update()
                assert password.encode('utf-8') not in path.read_bytes()
                print('PASS actual Tk Studio managed PostgreSQL password prompt, isolated session and read grid')
        finally:
            root.destroy()

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--postgres',action='store_true')
    verify(p.parse_args().postgres)
