"""Display-backed Tk event smoke test; use a disposable display and data."""
from __future__ import annotations
import argparse
from contextlib import closing
import json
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
        # Actual ERD widgets, filter scope and relationship details.
        app.erd_button.invoke()
        pump(root,app)
        assert app.diagram is not None,app.status.get()
        assert app.tabs.select()==str(app.erd_tab)
        assert len(app.diagram.tables)==2
        assert len(app.diagram.relationships)==1
        assert len(app.diagram_nodes)==2 and len(app.diagram_edges)==1
        assert app.diagram.relationships[0].pairs==(('customer_id','id'),)
        app.relations.selection_set('r0')
        root.update()
        assert len(app.relation_pairs.get_children())==1
        pair=app.relation_pairs.item(app.relation_pairs.get_children()[0],'values')
        assert list(map(str,pair))==['1','customer_id','id'],pair
        app._diagram_describe('customers')
        pump(root,app)
        assert app.table.object.name=='customers'
        app.search.set('ORD')
        root.update()
        assert list(app.names.values())==['orders']
        assert app.diagram is None and not app.canvas.find_all()
        app.erd_button.invoke()
        pump(root,app)
        assert app.diagram is not None and len(app.diagram.tables)==1
        assert len(app.diagram.relationships)==0 and app.diagram.omitted_constraints==1
        app.search.set('not-a-table')
        root.update()
        assert not app.names,app.names
        assert app.erd_button.instate(('disabled',)),app.erd_button.state()
        app.search.set('')
        root.update()
        assert len(app.names)==2 and app.diagram is None
        print('PASS actual Tk Studio filtered explorer, declared ERD and table drill-down ('+dialect+')')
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
        first=app.active_editor
        first_sql=app.sql.get('1.0','end-1c')
        app.new_query_button.invoke()
        root.update()
        second=app.active_editor
        assert first is not second and len(app.editor_tabs.tabs)==2
        assert app.sql.get('1.0','end-1c')=='' and app.parameters.get()=='[]'
        assert not app.results.get_children()
        app.sql.insert('1.0','select id from orders order by id')
        root.update()
        assert app.sql.tag_ranges('keyword'),app.sql.get('1.0','end-1c')
        app.format_button.invoke()
        assert app.sql.get('1.0','end-1c')=='SELECT id FROM orders ORDER BY id'
        app.validate_button.invoke()
        assert app.status.get().startswith('Input bounds')
        app.run_button.invoke()
        pump(root,app)
        assert len(app.results.get_children())==3,app.status.get()
        app._sort_grid(0)
        app._sort_grid(0)
        vals=[str(app.results.item(i,'values')[0]) for i in app.results.get_children()]
        assert vals==['3','2','1'],vals
        app.result_search.set('2')
        root.update()
        assert len(app.results.get_children())==1
        assert str(app.results.item(app.results.get_children()[0],'values')[0])=='2'
        app.query_tabs.select(app.editor_frames[first])
        root.update()
        assert app.active_editor is first
        assert app.sql.get('1.0','end-1c')==first_sql
        assert app.parameters.get()=='[1]' and app.max_rows.get()=='1'
        assert len(app.results.get_children())==1
        assert app.result_search.get()==''
        app.query_tabs.select(app.editor_frames[second])
        root.update()
        assert app.active_editor is second and app.result_search.get()=='2'
        assert str(app.results.item(app.results.get_children()[0],'values')[0])=='2'
        app.refresh_button.invoke()
        pump(root,app)
        assert all(t.grid is None for t in app.editor_tabs.tabs)
        assert not app.results.get_children()
        assert app.sql.get('1.0','end-1c')=='SELECT id FROM orders ORDER BY id'
        from unittest.mock import patch
        with patch('tkinter.messagebox.askyesno',return_value=True):
            app.close_query_button.invoke()
        root.update()
        assert len(app.editor_tabs.tabs)==1 and app.active_editor is first
        assert app.sql.get('1.0','end-1c')==first_sql
        # Explicit metadata completion: select the visible orders identifier.
        app.sql.delete('1.0','end')
        app.sql.insert('1.0','select id from ord')
        app.sql.mark_set('insert','end-1c')
        completion_deadline=time.monotonic()+3
        scheduled=None
        def choose_completion():
            nonlocal scheduled
            scheduled=None
            for win in root.winfo_children():
                if isinstance(win,tk.Toplevel) and win.title()=='Visible metadata completion':
                    for child in win.winfo_children():
                        if isinstance(child,ttk.Button):
                            child.invoke()
                            return
                    if time.monotonic()>=completion_deadline:
                        win.destroy()
                        return
            if time.monotonic()<completion_deadline:
                scheduled=root.after(20,choose_completion)
        scheduled=root.after(20,choose_completion)
        app.complete_button.invoke()
        if scheduled is not None:
            root.after_cancel(scheduled)
        assert app.sql.get('1.0','end-1c')==('select id from "orders"' if dialect=='sqlite' else 'select id from orders')
        print('PASS actual Tk Studio query tabs, formatting, completion and local result navigation ('+dialect+')')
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
        from unittest.mock import Mock,patch
        panel=app.ai_panel
        app.tabs.select(panel.frame)
        model=Mock()
        model.complete.return_value={'kind':'select','table':'orders','columns':['id','amount'],
            'filters':[{'column':'customer_id','op':'=','value':1}],
            'order_by':{'column':'id','direction':'asc'},'reason':'Synthetic candidate'}
        panel.assistant.model_factory=Mock(return_value=model)
        assert panel.llm_timeout.get()=='20'
        assert panel.reasoning_effort.get()=='Server default'
        assert panel.reasoning_effort_box.instate(('readonly',))
        panel.model.set('fake-model')
        panel.question.insert('1.0','List orders for customer 1')
        root.update()
        # Visible tables and consent do not substitute for an actual AI selection.
        assert panel.names and not panel.tables.curselection()
        panel.consent.set(True)
        assert panel.generate_button.instate(('disabled',))
        assert 'AI list' in panel.readiness.get() and 'Source explorer' in panel.readiness.get()
        panel.generate_button.invoke()
        assert not app.busy and not panel.tables.curselection()
        panel.assistant.model_factory.assert_not_called()
        model.complete.assert_not_called()
        panel.tables.selection_set(panel.names.index('orders'))
        panel.tables.event_generate('<<ListboxSelect>>')
        root.update()
        assert not panel.consent.get()
        assert panel.generate_button.instate(('disabled',))
        assert 'Authorize' in panel.readiness.get()
        panel.consent.set(True)
        assert panel.generate_button.instate(('!disabled',))
        panel.generate_button.invoke()
        assert app.busy and panel.llm_timeout_entry.instate(('disabled',))
        assert panel.reasoning_effort_box.instate(('disabled',))
        pump(root,app)
        assert panel.assistant.can_run,panel.status.get()
        assert panel.reasoning_effort_box.instate(('readonly','!disabled'))
        initial_review=json.loads(panel.review.get('1.0','end-1c'))
        assert initial_review['llm_timeout_seconds']==20 and initial_review['reasoning_effort'] is None
        # Each model-control edit invalidates the old proposal and fresh consent.
        for variable,value in ((panel.llm_timeout,'180'),(panel.reasoning_effort,'none')):
            panel.consent.set(True)
            variable.set(value)
            root.update()
            assert not panel.assistant.can_run and panel.assistant.settings is None
            assert not panel.consent.get() and panel.review.get('1.0','end-1c')==''
            assert panel.run_button.instate(('disabled',))
            panel.consent.set(True)
            panel.generate_button.invoke()
            assert app.busy and panel.llm_timeout_entry.instate(('disabled',))
            assert panel.reasoning_effort_box.instate(('disabled',))
            pump(root,app)
            assert panel.assistant.can_run,panel.status.get()
            assert panel.reasoning_effort_box.instate(('readonly','!disabled'))
        assert [call.kwargs for call in panel.assistant.model_factory.call_args_list]==[
            {'timeout':20,'reasoning_effort':None},
            {'timeout':180,'reasoning_effort':None},
            {'timeout':180,'reasoning_effort':'none'}]
        selected_review=json.loads(panel.review.get('1.0','end-1c'))
        assert selected_review['llm_timeout_seconds']==180 and selected_review['reasoning_effort']=='none'
        assert selected_review['proposal']['request']['params']['timeout_ms']==1500
        assert not panel.consent.get()
        assert not panel.results.get_children()
        assert 'SELECT id, amount FROM orders' in panel.review.get('1.0','end-1c')
        with patch('tkinter.messagebox.askyesno',return_value=False):
            panel.run_button.invoke()
        assert panel.assistant.can_run and not panel.results.get_children()
        with patch('tkinter.messagebox.askyesno',return_value=True):
            panel.run_button.invoke()
            pump(root,app)
        assert panel.assistant.state=='executed',panel.status.get()
        assert model.complete.call_count==3
        assert len(panel.results.get_children())==2
        first_row=panel.results.item(panel.results.get_children()[0],'values')
        assert list(map(str,first_row))==['1',str(expected)],first_row
        assert panel.run_button.instate(('disabled',))
        app.refresh_button.invoke()
        pump(root,app)
        assert panel.assistant.state=='empty' and not panel.results.get_children()
        assert panel.review.get('1.0','end-1c')==''
        assert not panel.consent.get()
        print('PASS actual Tk Studio AI selection readiness, model controls, consent, exact review, read and refresh ('+dialect+')')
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
