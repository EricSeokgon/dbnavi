"""Display-backed profile manager test, with optional live PostgreSQL."""
from __future__ import annotations
import argparse
import json
import os
from pathlib import Path
import tempfile
import tkinter as tk
from tkinter import ttk
from unittest.mock import patch

from dbnavi.audit import AuditStore,init_audit
from dbnavi.cli import init_demo
from dbnavi.studio_connections import ProfileManager
from dbnavi.studio_profiles import init_profile_store,ProfileStore,probe_profile
from scripts.verify_studio import pump

ROOT=Path(__file__).resolve().parents[1]

def verify(postgres=False):
    with tempfile.TemporaryDirectory() as td:
        source=Path(td)/'demo.sqlite';init_demo(source)
        source_before=source.read_bytes()
        path=Path(td)/'profiles.sqlite';init_profile_store(path)
        audit=Path(td)/'audit.sqlite';init_audit(audit)
        audit_before=audit.read_bytes()
        store=ProfileStore(path)
        root=tk.Tk()
        manager=ProfileManager(root,store,tk,ttk)
        try:
            assert manager.save_button.instate(('disabled',))
            assert manager.test_button.instate(('disabled',)) and manager.open_button.instate(('disabled',))
            manager.variables['name'].set('Customers')
            manager.variables['db'].set(str(source))
            manager.variables['allow_tables'].set('customers')
            assert manager._readiness()[:2]==(True,False)
            assert not manager.save_button.instate(('disabled',))
            assert manager.test_button.instate(('disabled',)) and manager.open_button.instate(('disabled',))
            assert not manager.entries['audit_db'].instate(('disabled',))
            with patch('tkinter.filedialog.askopenfilename',return_value=str(audit)):
                manager.pick_buttons['audit_db'].invoke()
            assert manager.variables['audit_db'].get()==str(audit.resolve())
            manager.save_button.invoke()
            root.update()
            assert len(store.list())==1,manager.status.get()
            first=manager.selected
            assert manager._readiness()[:2]==(True,True)
            assert not manager.test_button.instate(('disabled',)) and not manager.open_button.instate(('disabled',))
            manager.test_button.invoke()
            pump(root,manager)
            assert 'Connection test passed' in manager.status.get(),manager.status.get()
            assert audit.read_bytes()==audit_before
            completed_status=manager.status.get()
            with patch('dbnavi.studio_connections.probe_profile',side_effect=AssertionError('Unsaved settings dispatched')) as blocked:
                manager.variables['allow_tables'].set('orders')
                assert manager._readiness()[:2]==(True,False)
                assert manager.test_button.instate(('disabled',)) and manager.open_button.instate(('disabled',))
                manager.test_button.invoke();manager.open_button.invoke()
                assert manager.status.get()==completed_status
                manager.variables['allow_tables'].set('customers')
                assert manager._readiness()[:2]==(True,True)
                assert manager.status.get()==completed_status
                blocked.assert_not_called()
            assert manager.selected is first and audit.read_bytes()==audit_before
            manager.open_button.invoke()
            pump(root,manager)
            a=manager.workspace
            assert a is not None,manager.status.get()
            assert list(a.names.values())==['customers']
            assert a.history.controller.enabled and a.performance.controller.has_audit
            assert not a.performance.controller.enabled  # Explain remains a separate opt-in.
            assert audit.read_bytes()==audit_before
            a.tabs.select(a.query_tab)
            a.sql.insert('1.0','SELECT name FROM customers WHERE id=?')
            a.parameters.set('[1]')
            a.run_button.invoke()
            pump(root,a)
            assert a.results.get_children(),a.status.get()
            a.tabs.select(a.history.frame)
            a.history.refresh_button.invoke()
            pump(root,a)
            assert len(a.history.events.get_children())==1,a.history.status.get()
            assert a.history.snapshot['scope']=='configured_local_audit_file_latest_events_not_source_scoped'
            assert a.history.snapshot['events'][0]['status']=='succeeded'
            a.tabs.select(a.performance.frame)
            a.performance.stats_button.invoke()
            pump(root,a)
            statistics=json.loads(a.performance.output.get('1.0','end-1c'))
            assert statistics['reads']['event_count']==1 and statistics['explain']['event_count']==0
            audit_after=audit.read_bytes()
            with patch('tkinter.messagebox.askyesnocancel',return_value=False):
                a.close()
            root.update()
            assert manager.workspace is None and a.client is None
            assert a.history.snapshot is None and not a.history.rows
            assert audit.read_bytes()==audit_after
            manager.new_button.invoke()
            assert manager.variables['audit_db'].get()==''
            manager.variables['name'].set('Orders')
            manager.variables['db'].set(str(source))
            manager.variables['allow_tables'].set('orders')
            manager.save_button.invoke()
            root.update()
            second=manager.selected
            assert second.profile_id!=first.profile_id
            assert 'audit_db' not in second.config
            manager.open_button.invoke()
            pump(root,manager)
            b=manager.workspace
            assert b is not None,manager.status.get()
            assert list(b.names.values())==['orders']
            assert b.sql.get('1.0','end-1c')==''
            assert b.parameters.get()=='[]'
            assert not b.results.get_children()
            assert not b.history.controller.enabled and not b.performance.controller.has_audit
            assert b.history.refresh_button.instate(('disabled',))
            assert b.performance.stats_button.instate(('disabled',))
            assert b.history.snapshot is None and not b.history.events.get_children()
            assert audit.read_bytes()==audit_after
            with patch('tkinter.messagebox.askyesnocancel',return_value=False):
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
            assert len(AuditStore(audit).history()['events'])==1
            assert source.read_bytes()==source_before
            print('PASS actual Tk Studio connection readiness, managed audit, local history/statistics and isolated profile lifecycle (sqlite)')
            if postgres:
                pg_audit=Path(td)/'pg-audit.sqlite';init_audit(pg_audit)
                pg_audit_before=pg_audit.read_bytes()
                pg={'name':'PostgreSQL demo','engine':'jdbc','jdbc_url':os.environ['DBNAVI_JDBC_URL'],
                    'user':os.environ['DBNAVI_DB_USER'],'schema':os.environ['DBNAVI_DB_SCHEMA'],
                    'wire_jar':str((ROOT/'java-core/build/dbnavi-wire.jar').resolve()),
                    'driver_jar':str(Path(os.environ['PGJDBC_JAR']).resolve()),'allow_tables':['orders'],
                    'audit_db':str(pg_audit.resolve())}
                password=os.environ['DBNAVI_DB_PASSWORD']
                p=store.save(pg)
                manager.reload()
                manager.listbox.selection_set(p.profile_id)
                root.update()
                assert manager.selected==p
                assert manager.variables['audit_db'].get()==str(pg_audit.resolve())
                assert manager._readiness()[:2]==(True,True)
                assert not manager.entries['audit_db'].instate(('disabled',))
                assert not manager.pick_buttons['audit_db'].instate(('disabled',))
                # Ambient reader/writer config cannot override the selected profile.
                with patch.dict(os.environ,{'DBNAVI_DB_USER':'wrong_ambient','DBNAVI_DB_PASSWORD':'wrong_ambient',
                    'DBNAVI_DB_SCHEMA':'wrong_ambient','DBNAVI_WRITE_DB_PASSWORD':'unused_writer'}),patch(
                    'tkinter.simpledialog.askstring',return_value=password) as prompt:
                    with patch('dbnavi.studio_connections.probe_profile',side_effect=AssertionError('Invalid JDBC draft dispatched')) as blocked:
                        manager.variables['wire_jar'].set('relative.jar')
                        assert manager._readiness()[:2]==(False,False)
                        assert manager.save_button.instate(('disabled',))
                        assert manager.test_button.instate(('disabled',)) and manager.open_button.instate(('disabled',))
                        manager.test_button.invoke();manager.open_button.invoke()
                        manager.variables['wire_jar'].set(pg['wire_jar'])
                        assert manager._readiness()[:2]==(True,True)
                        prompt.assert_not_called();blocked.assert_not_called()
                    manager.test_button.invoke()
                    pump(root,manager)
                    assert 'Connection test passed' in manager.status.get(),manager.status.get()
                    assert pg_audit.read_bytes()==pg_audit_before
                    assert AuditStore(pg_audit).history()['events']==[]
                    manager.open_button.invoke()
                    pump(root,manager)
                    c=manager.workspace
                    assert c is not None,manager.status.get()
                    assert list(c.names.values())==['orders']
                    assert c.sql.get('1.0','end-1c')==''
                    assert c.history.controller.enabled and c.performance.controller.has_audit
                    assert not c.performance.controller.enabled
                    assert c.client.service.store.path==pg_audit.resolve()
                    assert pg_audit.read_bytes()==pg_audit_before
                    read_sql='SELECT id, amount FROM orders WHERE customer_id = ? ORDER BY id'
                    c.tabs.select(c.query_tab)
                    c.sql.insert('1.0',read_sql)
                    c.parameters.set('[1]')
                    c.max_rows.set('1')
                    c.run_button.invoke()
                    pump(root,c)
                    assert len(c.results.get_children())==1,c.status.get()
                    row=c.results.item(c.results.get_children()[0],'values')
                    assert list(map(str,row))==['1','20000'],row
                    assert prompt.call_count==2
                    # A reader-granted table outside this profile is denied by
                    # the existing SELECT policy; no modifying SQL is used.
                    denied_sql='SELECT id FROM customers'
                    c.sql.delete('1.0','end');c.sql.insert('1.0',denied_sql)
                    c.parameters.set('[]')
                    c.run_button.invoke()
                    pump(root,c)
                    assert c.status.get().startswith('SQL_DENIED'),c.status.get()
                    assert not c.results.get_children()
                    pg_events=AuditStore(pg_audit).history()['events']
                    assert [event['status'] for event in pg_events]==['denied','succeeded'],pg_events
                    assert pg_events[0]['error_code']=='SQL_DENIED'
                    assert pg_events[1]['output_count']==1 and pg_events[1]['truncated'] is True
                    for event in pg_events:
                        assert (event['operation'],event['transport'],event['review'])==('query.read','cli','not_recorded')
                        assert not {'sql','parameters','rows','result','question','password','source_id','profile_id'} & event.keys()
                    pg_audit_after=pg_audit.read_bytes()
                    for private_value in (read_sql,denied_sql,password,json.dumps([[1,20000]]),
                                          json.dumps([[1,20000]],separators=(',',':'))):
                        assert private_value.encode('utf-8') not in pg_audit_after
                    # Reading history/statistics must stay local even though the
                    # preceding events came from the live PostgreSQL adapter.
                    with patch.object(c.client.service.backend,'call',side_effect=AssertionError(
                            'History/statistics must not call the source')) as source_calls:
                        c.tabs.select(c.history.frame)
                        c.history.refresh_button.invoke()
                        pump(root,c)
                        assert c.history.snapshot is not None,c.history.status.get()
                        assert c.history.snapshot['scope']=='configured_local_audit_file_latest_events_not_source_scoped'
                        assert c.history.snapshot['events']==pg_events
                        assert len(c.history.events.get_children())==2
                        c.history.events.selection_set(c.history.events.get_children()[0]);root.update()
                        assert json.loads(c.history.detail.get('1.0','end-1c'))==pg_events[0]
                        c.tabs.select(c.performance.frame)
                        c.performance.stats_button.invoke()
                        pump(root,c)
                        statistics=json.loads(c.performance.output.get('1.0','end-1c'))
                        assert statistics['scope']=='configured_local_audit_file_latest_events_not_source_scoped'
                        assert statistics['reads']['event_count']==2 and statistics['explain']['event_count']==0
                        assert statistics['reads']['status_counts']['succeeded']==1
                        assert statistics['reads']['status_counts']['denied']==1
                        source_calls.assert_not_called()
                    assert pg_audit.read_bytes()==pg_audit_after
                    with patch('tkinter.messagebox.askyesnocancel',return_value=False):
                        c.close()
                    root.update()
                    assert manager.workspace is None and c.client is None
                    assert c.history.snapshot is None and not c.history.rows
                    assert pg_audit.read_bytes()==pg_audit_after

                    # A separate unaudited PostgreSQL profile has a fresh
                    # workspace and cannot inherit either prior audit file.
                    plain_config={key:value for key,value in pg.items() if key!='audit_db'}
                    plain=store.save({**plain_config,'name':'PostgreSQL without audit'})
                    manager.reload();manager.listbox.selection_set(plain.profile_id);root.update()
                    assert manager.selected==plain and manager.variables['audit_db'].get()==''
                    manager.open_button.invoke();pump(root,manager)
                    d=manager.workspace
                    assert d is not None,manager.status.get()
                    assert list(d.names.values())==['orders']
                    assert d.sql.get('1.0','end-1c')=='' and d.parameters.get()=='[]'
                    assert not d.results.get_children()
                    assert not d.history.controller.enabled and not d.performance.controller.has_audit
                    assert d.history.refresh_button.instate(('disabled',))
                    assert d.performance.stats_button.instate(('disabled',))
                    assert d.history.snapshot is None and not d.history.events.get_children()
                    d.tabs.select(d.query_tab)
                    d.sql.insert('1.0','SELECT id, customer_id, amount FROM orders ORDER BY id')
                    d.run_button.invoke();pump(root,d)
                    actual=[[json.loads(str(value)) for value in d.results.item(iid,'values')]
                            for iid in d.results.get_children()]
                    assert actual==[[1,1,20000],[2,2,15000],
                                    [3,1,{'type':'int64','value':'9007199254740993'}]],actual
                    assert pg_audit.read_bytes()==pg_audit_after and audit.read_bytes()==audit_after
                    assert prompt.call_count==3
                    with patch('tkinter.messagebox.askyesnocancel',return_value=False):
                        d.close()
                    root.update()
                    assert manager.workspace is None and d.client is None
                    assert d.history.snapshot is None and not d.history.rows

                    # Save/Test/Open are the actual GUI path. Invalid audit
                    # stores must fail before constructing the JDBC reader.
                    missing=Path(td)/'pg-missing-audit.sqlite'
                    malformed=Path(td)/'pg-malformed-audit.sqlite'
                    malformed.write_bytes(b'not a DBNavi audit database')
                    manager.listbox.selection_set(p.profile_id);root.update()
                    assert manager.selected.profile_id==p.profile_id
                    for number,bad_audit in enumerate((missing,malformed)):
                        manager.variables['name'].set('Invalid PG audit '+str(number))
                        manager.variables['audit_db'].set(str(bad_audit.resolve()))
                        manager.save_button.invoke();root.update()
                        assert manager.selected.config['audit_db']==str(bad_audit.resolve())
                        assert manager.status.get().startswith('Profile saved.'),manager.status.get()
                        with patch('dbnavi.studio_profiles.JdbcService',side_effect=AssertionError(
                                'Invalid audit reached JDBC construction')) as jdbc:
                            for button in (manager.test_button,manager.open_button):
                                assert not button.instate(('disabled',))
                                button.invoke();pump(root,manager)
                                assert manager.workspace is None
                                assert manager.status.get().startswith('SOURCE_UNAVAILABLE'),manager.status.get()
                                assert str(bad_audit) not in manager.status.get()
                                assert password not in manager.status.get()
                                jdbc.assert_not_called()
                    assert prompt.call_count==7  # Each Test/Open still asks for the reader password.
                    assert not missing.exists()
                    assert malformed.read_bytes()==b'not a DBNavi audit database'
                    assert pg_audit.read_bytes()==pg_audit_after and audit.read_bytes()==audit_after
                assert password.encode('utf-8') not in path.read_bytes()
                assert password.encode('utf-8') not in pg_audit.read_bytes()
                print('PASS actual Tk Studio managed PostgreSQL audit, read/denial history, statistics, isolation and invalid audit gates')
        finally:
            root.destroy()

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--postgres',action='store_true')
    verify(p.parse_args().postgres)
