"""Display-backed dedicated operator GUI; actual disposable sources only."""
from __future__ import annotations
import argparse
from contextlib import closing
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import tempfile
import time
import tkinter as tk
from tkinter import ttk
from unittest.mock import Mock,patch

from dbnavi.change_plan import ChangePlanService,ChangePolicy
from dbnavi.change_review import ChangeReviewService,ChangeReviewStore,init_change_store
from dbnavi.core import Service,SQLiteAdapter
from dbnavi.metadata import ContextService
from dbnavi.sqlite_apply import SandboxPolicy,init_write_demo
from dbnavi.postgres_apply import PostgresSandboxPolicy
from dbnavi.studio_change import StudioChange
from dbnavi.studio_change_panel import ChangeWindow
from dbnavi.wire import JdbcService
from scripts.verify_studio import pump

ROOT=Path(__file__).resolve().parents[1]
KEY='47a0a450-5e83-4f93-961d-0754f72b7bad'


def exercise(root,controller,saved,amounts):
    app=ChangeWindow(root,controller,tk,ttk)
    def click(button,timeout=75):
        assert not button.instate(('disabled',)),button.cget('text')
        button.invoke()
        pump(root,app,timeout=timeout)
    def decide(button,choice):
        # Real dialog widgets: find the modal and invoke the chosen button.
        deadline=time.monotonic()+65
        pending=[None]
        def choose():
            pending[0]=None
            for top in root.winfo_children():
                if isinstance(top,tk.Toplevel):
                    for frame in top.winfo_children():
                        for widget in frame.winfo_children():
                            if isinstance(widget,ttk.Button) and widget.cget('text')==choice:
                                widget.invoke()
                                return
            if time.monotonic()<deadline:
                pending[0]=root.after(30,choose)
            else:
                for top in root.winfo_children():
                    if isinstance(top,tk.Toplevel):top.destroy()
        pending[0]=root.after(30,choose)
        try:
            click(button,timeout=75)
        finally:
            if pending[0] is not None:root.after_cancel(pending[0])

    assert app.apply_button.instate(('disabled',))
    model=Mock()
    model.complete.return_value={'kind':'update','keys':{'id':{'type':'int64','value':'1'}},
       'expected_old':{'amount':{'type':'int64','value':'12000'}},
       'new_values':{'amount':{'type':'int64','value':'15000'}}}
    controller.model_factory=Mock(return_value=model)
    app.vars['model'].set('fake-model')
    app.vars['question'].set('id 1 amount 12000 to 15000')
    app.consent.set(True)
    click(app.ai_button)
    assert controller._request is not None,app.message.get()
    assert not app.consent.get()
    assert amounts()==[(1,12000),(2,8000)]
    assert controller.review.store.write_history()['events']==[]
    # Test manual validation too, then register the exact candidate.
    click(app.manual_button)
    assert controller._request is not None,app.message.get()
    with patch('tkinter.filedialog.asksaveasfilename',return_value=str(saved)):
        decide(app.register_button,'REGISTER')
    assert controller.report['apply']['review_state']=='DRAFT',app.message.get()
    assert saved.is_file()
    click(app.preview_button)
    assert controller.report['review']['row_state_verified']
    assert len(app.values.get_children())==1
    assert controller.report['review']['preview']['matched_row_count']==1
    click(app.request_button)
    assert controller.report['apply']['review_state']=='APPROVAL_PENDING'
    decide(app.review_button,'CANCEL')
    assert controller.report['apply']['review_state']=='APPROVAL_PENDING'
    decide(app.review_button,'APPROVE')
    assert controller.report['apply']['review_state']=='APPROVED'
    assert amounts()==[(1,12000),(2,8000)]
    decide(app.apply_button,'CANCEL')
    assert controller.report['apply']['apply_state']=='CANCELLED'
    assert amounts()==[(1,12000),(2,8000)]
    click(app.refresh_button)
    decide(app.apply_button,'APPLY')
    assert controller.report['apply']['apply_state']=='APPLIED',app.message.get()
    assert amounts()==[(1,15000),(2,8000)]
    assert app.apply_button.instate(('disabled',))
    click(app.reconcile_button)
    assert controller.report['last_action']['evidence']=='MATCHED'
    with patch('tkinter.messagebox.askyesno',return_value=True):
        click(app.clear_button)
    with patch('tkinter.filedialog.askopenfilename',return_value=str(saved)):
        click(app.load_button)
    assert controller.report['apply']['apply_state']=='APPLIED'
    assert app.apply_button.instate(('disabled',))
    assert model.complete.call_count==1
    print('PASS actual Tk Studio synthetic change candidate, preview, local decision, commit, receipt and reload ('+
          ('sqlite' if controller.sqlite else 'postgresql')+')')
    app.close()


def run_sqlite(path):
    source=path/'write.sqlite';init_write_demo(source)
    state=path/'review.sqlite';init_change_store(state)
    policy=SandboxPolicy.load(ROOT/'examples/write-sandbox-policy.example.json',KEY)
    planning=ChangePolicy.load(ROOT/'examples/change-policy.write-demo.example.json',KEY)
    review=ChangeReviewService(ChangePlanService(ContextService(Service(SQLiteAdapter(source,['write_items'])),KEY),planning),
                               ChangeReviewStore(state),policy.bind(source))
    def amounts():
        with closing(sqlite3.connect(source)) as c:
            return c.execute('SELECT id,amount FROM write_items ORDER BY id').fetchall()
    root=tk.Tk()
    try:exercise(root,StudioChange(review,policy,source,enabled=True),path/'draft.json',amounts)
    finally:
        try:root.destroy()
        except tk.TclError:pass


def run_postgres(path):
    with patch.dict(os.environ,{'DBNAVI_DB_SCHEMA':'dbnavi_write_demo','DBNAVI_ALLOWED_TABLES':'write_items'}):
        # Existing CI synthetic fixture only. Reset known demo row with the
        # disposable writer before running the separate GUI scenario.
        env={**os.environ,'PGPASSWORD':os.environ['DBNAVI_WRITE_DB_PASSWORD']}
        subprocess.run(['psql','-X','-h','127.0.0.1','-U',os.environ['DBNAVI_WRITE_DB_USER'],'-d','dbnavi_test',
                        '-v','ON_ERROR_STOP=1','-c','BEGIN READ WRITE; UPDATE dbnavi_write_demo.write_items SET amount=12000 WHERE id=1; COMMIT;'],
                       env=env,check=True,capture_output=True,timeout=15)
        state=path/'pg-review.sqlite';init_change_store(state)
        jdbc=JdbcService(ROOT/'java-core/build/dbnavi-wire.jar',os.environ['PGJDBC_JAR'])
        policy=PostgresSandboxPolicy.load(ROOT/'examples/postgres-write-sandbox-policy.example.json',KEY,jdbc)
        planning=ChangePolicy.load(ROOT/'examples/change-policy.postgres-write-demo.example.json',KEY)
        review=ChangeReviewService(ChangePlanService(ContextService(jdbc,KEY),planning),ChangeReviewStore(state),policy.bind())
        def amounts():
            r=review.call({'version':'0.1.0-draft','request_id':'gui-check','method':'query.read',
                           'params':{'sql':'SELECT id,amount FROM write_items ORDER BY id'}})
            assert r['ok'],r
            return [tuple(row) for row in r['result']['rows']]
        root=tk.Tk()
        try:exercise(root,StudioChange(review,policy,enabled=True),path/'pg-draft.json',amounts)
        finally:
            try:root.destroy()
            except tk.TclError:pass


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--postgres',action='store_true')
    args=p.parse_args()
    with tempfile.TemporaryDirectory() as td:
        run_sqlite(Path(td))
        if args.postgres:run_postgres(Path(td))
