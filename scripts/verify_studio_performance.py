"""Actual Tk performance tab and non-executing SQLite/PostgreSQL planning."""
from contextlib import closing
import argparse
import json
import os
from pathlib import Path
import tempfile
import tkinter as tk
from tkinter import ttk
from unittest.mock import patch

from dbnavi.audit import AuditStore,AuditedService,init_audit
from dbnavi.cli import init_demo
from dbnavi.core import SQLiteAdapter,Service
from dbnavi.studio import StudioApp
from dbnavi.studio_client import StudioClient
from dbnavi.studio_performance import count_template
from dbnavi.studio_profiles import ProfileStore,init_profile_store,probe_profile
from scripts.verify_studio import pump

ROOT=Path(__file__).resolve().parents[1]


def exercise(client):
    root=tk.Tk()
    app=StudioApp(root,client,tk,ttk)
    try:
        pump(root,app)
        panel=app.performance
        assert panel.controller.enabled,app.status.get()
        app.tabs.select(panel.frame)
        iid=next(i for i,n in app.names.items() if n=='orders')
        app.objects.selection_set(iid);root.update()
        panel.count_button.invoke()
        assert json.loads(panel.request.get('1.0','end-1c'))['table']=='orders'
        panel.explain_button.invoke();pump(root,app,timeout=65)
        assert panel.controller.current is not None,panel.status.get()
        assert panel.plan.get_children()
        assert 'underlying SELECT not executed' in panel.status.get()
        panel.pin_button.invoke()
        assert panel.controller.baseline is not None
        app.erd_button.invoke();pump(root,app,timeout=65)
        assert app.diagram is not None,app.status.get()
        app.relations.selection_set('r0');root.update()
        app.tabs.select(panel.frame)
        with patch('tkinter.messagebox.askyesno',return_value=True):
            panel.fk_button.invoke()
        p=json.loads(panel.request.get('1.0','end-1c'))
        assert p['join']['pairs']==[{'from_column':'customer_id','to_column':'id'}],p
        panel.explain_button.invoke();pump(root,app,timeout=65)
        assert panel.controller.current is not None,panel.status.get()
        assert panel.plan.get_children()
        panel.compare_button.invoke()
        comparison=json.loads(panel.output.get('1.0','end-1c'))
        assert not comparison['same_request']
        assert not comparison['runtime_comparison_performed']
        if panel.controller.has_audit:
            panel.stats_button.invoke();pump(root,app)
            stats=json.loads(panel.output.get('1.0','end-1c'))
            assert stats['explain']['event_count']==2,stats
            assert stats['reads']['event_count']==0,stats
        panel.request.delete('1.0','end')
        panel.request.insert('1.0','EXPLAIN ANALYZE SELECT id FROM orders')
        panel.explain_button.invoke();pump(root,app)
        assert panel.controller.current is None
        assert not panel.plan.get_children()
        assert panel.compare_button.instate(('disabled',))
        app.refresh_button.invoke();pump(root,app,timeout=65)
        assert panel.controller.baseline is None and panel.controller.current is None
        assert not panel.request.get('1.0','end-1c')
        print('PASS actual Tk Studio non-executing plan tree, FK template, baseline and statistics gates ('+client.dialect+')')
    finally:
        root.destroy()


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--postgres',action='store_true')
    args=p.parse_args()
    with tempfile.TemporaryDirectory() as td:
        path=Path(td)/'demo.sqlite';init_demo(path)
        before=path.read_bytes()
        audit=Path(td)/'audit.sqlite';init_audit(audit)
        service=AuditedService(Service(SQLiteAdapter(path,['customers','orders'],relational_read=True)),AuditStore(audit),'cli')
        exercise(StudioClient(service))
        assert path.read_bytes()==before
        if args.postgres:
            # Verify managed explicit opt-in and isolated JDBC reader settings.
            profiles=Path(td)/'profiles.sqlite';init_profile_store(profiles)
            store=ProfileStore(profiles)
            pg=store.save({'name':'PG plan','engine':'jdbc','jdbc_url':os.environ['DBNAVI_JDBC_URL'],
                'user':os.environ['DBNAVI_DB_USER'],'schema':os.environ['DBNAVI_DB_SCHEMA'],
                'allow_tables':['customers','orders'],
                'wire_jar':str(ROOT/'java-core/build/dbnavi-wire.jar'),
                'driver_jar':str(Path(os.environ['PGJDBC_JAR']).resolve())})
            c=probe_profile(store,pg,os.environ['DBNAVI_DB_PASSWORD'],enable_explain=True)
            exercise(c)

if __name__=='__main__':
    main()
