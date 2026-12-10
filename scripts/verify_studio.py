"""Display-backed Tk event smoke test; use a disposable display and data."""
from __future__ import annotations
import argparse
from contextlib import closing
import csv
import io
import json
import os
from pathlib import Path
import tempfile
import time
import tkinter as tk
from tkinter import ttk
from unittest.mock import Mock,patch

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


def verify_csv_export(root,app,directory,name,expected_rows,*,exercise_errors=False):
    """Export actual returned widgets without another source/model/audit call."""
    state=app.active_editor;grid=state.grid
    path=directory/(name+'.csv')
    assert app.export_csv_button.instate(('!disabled',)),app.export_csv_button.state()
    def contents():
        assistant=app.ai_panel.assistant
        return (app.active_editor,dict(vars(state)),app.sql.get('1.0','end-1c'),app.parameters.get(),
                app.max_rows.get(),app.timeout.get(),app.result_status.get(),app.result_search.get(),
                app.sql_file_status.get(),app.filtered_count.get(),
                [app.results.item(i,'values') for i in app.results.get_children()],
                [app.results.heading(key,'text') for key in app.results['columns']],
                assistant.state,assistant.settings,assistant.review_text,assistant.can_run,assistant.can_repair,
                app.ai_panel.consent.get())
    before=contents()
    with patch.object(app.client.service,'call',side_effect=AssertionError(
            'CSV export must not call the source')) as source_calls, \
            patch('dbnavi.llm.LocalChatModel.complete',side_effect=AssertionError(
                'CSV export must not call a model')) as model_calls, \
            patch('dbnavi.audit.AuditStore.start',side_effect=AssertionError(
                'CSV export must not append audit events')) as audit_calls:
        with patch('tkinter.messagebox.askokcancel',return_value=True) as summary, \
                patch('tkinter.filedialog.asksaveasfilename',return_value=str(path)), \
                patch('tkinter.messagebox.askyesno') as overwrite:
            app.export_csv_button.invoke()
        root.update();summary.assert_called_once();overwrite.assert_not_called()
        raw=path.read_bytes()
        assert raw.startswith(b'\xef\xbb\xbf') and raw.endswith(b'\r\n')
        actual=list(csv.reader(io.StringIO(raw.decode('utf-8-sig'),newline='')))
        assert actual==expected_rows,(actual,expected_rows)
        notice=summary.call_args.args[1]
        assert f'{len(expected_rows)-1} displayed rows from {grid.row_count} returned rows' in notice
        assert 'clipped' in notice and 'escaped' in notice
        if grid.truncated:assert 'service limited' in notice
        assert state.grid is grid and contents()==before
        if exercise_errors:
            with patch('tkinter.messagebox.askokcancel',return_value=False), \
                    patch('tkinter.filedialog.asksaveasfilename') as choose:
                app.export_csv_button.invoke()
            choose.assert_not_called();assert contents()==before
            with patch('tkinter.messagebox.askokcancel',return_value=True), \
                    patch('tkinter.filedialog.asksaveasfilename',return_value=''):
                app.export_csv_button.invoke()
            assert contents()==before
            with patch('tkinter.messagebox.askokcancel',return_value=True), \
                    patch('tkinter.filedialog.asksaveasfilename',return_value=str(path)), \
                    patch('tkinter.messagebox.askyesno',return_value=False) as overwrite:
                app.export_csv_button.invoke()
            overwrite.assert_called_once()
            assert path.read_bytes()==raw and contents()==before
            invalid=directory/'not-created'/'invalid.csv'
            with patch('tkinter.messagebox.askokcancel',return_value=True), \
                    patch('tkinter.filedialog.asksaveasfilename',return_value=str(invalid)), \
                    patch('tkinter.messagebox.askyesno') as overwrite:
                app.export_csv_button.invoke()
            overwrite.assert_not_called()
            assert not invalid.exists() and contents()==before
            assert 'not-created' not in app.status.get()
            original_search=app.result_search.get()
            app.result_search.set('x'*513);root.update()
            assert app.export_csv_button.instate(('disabled',))
            with patch('tkinter.messagebox.askokcancel') as summary, \
                    patch('tkinter.filedialog.asksaveasfilename') as choose:
                app.export_csv_button.invoke()
                assert app.export_csv() is False
            summary.assert_not_called();choose.assert_not_called()
            app.result_search.set(original_search);root.update()
            assert app.export_csv_button.instate(('!disabled',)) and contents()==before
        source_calls.assert_not_called();model_calls.assert_not_called();audit_calls.assert_not_called()


def verify_sql_files(root,app,directory,expected_amount):
    """Exercise actual editor widgets using only disposable local SQL files."""
    first=app.active_editor
    original_parameters=app.parameters.get()
    original_grid=first.grid
    original_values=[app.results.item(i,'values') for i in app.results.get_children()]
    saved=directory/'query-한글.sql'
    copied=directory/'copied.sql'
    replacement=directory/'replacement.sql'
    invalid=directory/'invalid.sql'
    copied.write_bytes(b'SELECT id FROM customers\n')
    replacement.write_bytes(b'SELECT name FROM customers\n')
    invalid.write_bytes(b'\xffinvalid UTF-8')
    with patch.object(app.client.service,'call',side_effect=AssertionError(
            'SQL file actions must not call the source')) as source_calls, \
            patch('dbnavi.llm.LocalChatModel.complete',side_effect=AssertionError(
                'SQL file actions must not call a model')) as model_calls:
        app.sql.insert('1.0','-- 한글 SQL 파일 검사\n')
        app.parameters.set('["bind-value-not-saved"]')
        root.update()
        sql=app.sql.get('1.0','end-1c')
        assert first.dirty and '*' in first.title
        assert app.query_tabs.tab(app.editor_frames[first],'text')==first.title
        with patch('tkinter.filedialog.asksaveasfilename',return_value=str(saved)):
            app.save_sql_button.invoke()
        root.update()
        assert saved.read_bytes()==sql.encode('utf-8')
        assert first.file_snapshot.path==saved.resolve() and first.saved_sql==sql and not first.dirty
        assert saved.name in app.sql_file_status.get()
        assert app.query_tabs.tab(app.editor_frames[first],'text')==first.title
        assert first.grid is original_grid
        assert [app.results.item(i,'values') for i in app.results.get_children()]==original_values
        assert 'bind-value-not-saved' not in saved.read_text(encoding='utf-8')
        assert str(expected_amount) not in saved.read_text(encoding='utf-8')
        snapshot=first.file_snapshot
        copy_before=copied.read_bytes()
        with patch('tkinter.filedialog.asksaveasfilename',return_value=str(copied)), \
                patch('tkinter.messagebox.askyesno',return_value=False) as overwrite:
            app.save_sql_as_button.invoke()
            overwrite.assert_called_once()
        assert first.file_snapshot==snapshot and copied.read_bytes()==copy_before
        with patch('tkinter.filedialog.asksaveasfilename',return_value=str(copied)), \
                patch('tkinter.messagebox.askyesno',return_value=True) as overwrite:
            app.save_sql_as_button.invoke()
            overwrite.assert_called_once()
        root.update()
        assert copied.read_bytes()==sql.encode('utf-8') and saved.read_bytes()==sql.encode('utf-8')
        assert first.file_snapshot.path==copied.resolve() and not first.dirty
        app.sql.insert('end-1c','\n-- 저장 후 수정')
        root.update()
        assert first.dirty and '*' in first.title
        with patch('tkinter.filedialog.asksaveasfilename') as choose:
            app.save_sql_button.invoke()
            choose.assert_not_called()
        root.update()
        sql=app.sql.get('1.0','end-1c')
        assert copied.read_bytes()==sql.encode('utf-8') and first.saved_sql==sql and not first.dirty
        app.parameters.set(original_parameters)
        assert not first.dirty  # Bind changes do not alter the SQL-file baseline.
        app.new_query_button.invoke();root.update()
        second=app.active_editor
        assert second is not first and not second.dirty and second.file_snapshot is None
        assert second.saved_sql==''
        with patch('tkinter.filedialog.askopenfilename',return_value=str(copied)), \
                patch('tkinter.messagebox.askyesnocancel') as unsaved:
            app.open_sql_button.invoke()
            unsaved.assert_not_called()
        root.update()
        assert second.file_snapshot.path==copied.resolve() and not second.dirty
        assert app.sql.get('1.0','end-1c')==sql
        assert app.parameters.get()=='[]' and app.max_rows.get()=='100' and app.timeout.get()=='1500'
        assert not app.results.get_children() and second.grid is None
        assert app.query_tabs.tab(app.editor_frames[second],'text')==second.title
        app.sql.insert('end-1c','\n-- 취소할 편집')
        app.parameters.set('["cancelled-open-bind"]')
        app.max_rows.set('7');app.timeout.set('1700');root.update()
        before=(app.sql.get('1.0','end-1c'),app.parameters.get(),app.max_rows.get(),app.timeout.get(),
                second.file_snapshot,second.saved_sql,app.sql_file_status.get())
        for operation in ('close_tab','open','close_window','invalid_open'):
            with patch('tkinter.messagebox.askyesnocancel',return_value=None) as unsaved, \
                    patch('tkinter.filedialog.askopenfilename',return_value=str(invalid if operation=='invalid_open' else replacement)):
                if operation=='close_tab':app.close_query_button.invoke()
                elif operation=='close_window':app.close()
                else:app.open_sql_button.invoke()
                if operation=='invalid_open':unsaved.assert_not_called()
                else:unsaved.assert_called_once()
            root.update()
            assert not app.closed and app.active_editor is second and len(app.editor_tabs.tabs)==2
            assert before==(app.sql.get('1.0','end-1c'),app.parameters.get(),app.max_rows.get(),app.timeout.get(),
                            second.file_snapshot,second.saved_sql,app.sql_file_status.get())
        with patch('tkinter.filedialog.askopenfilename',return_value=str(replacement)), \
                patch('tkinter.messagebox.askyesnocancel',return_value=False):
            app.open_sql_button.invoke()
        root.update()
        assert app.sql.get('1.0','end-1c')==replacement.read_bytes().decode('utf-8')
        assert second.file_snapshot.path==replacement.resolve() and not second.dirty
        assert app.parameters.get()=='[]' and app.max_rows.get()=='100' and app.timeout.get()=='1500'
        assert not app.results.get_children() and second.grid is None and app.result_search.get()==''
        # A clean, saved-SQL-only tab needs no discard dialog.
        with patch('tkinter.messagebox.askyesnocancel') as unsaved,patch('tkinter.messagebox.askyesno') as discard:
            app.close_query_button.invoke()
            unsaved.assert_not_called();discard.assert_not_called()
        root.update()
        assert app.active_editor is first and len(app.editor_tabs.tabs)==1
        assert first.file_snapshot.path==copied.resolve() and first.saved_sql==sql and not first.dirty
        assert first.grid is original_grid and app.parameters.get()==original_parameters
        assert [app.results.item(i,'values') for i in app.results.get_children()]==original_values
        assert copied.name in app.sql_file_status.get()
        source_calls.assert_not_called();model_calls.assert_not_called()


def verify(service,dialect):
    root=tk.Tk()
    app=StudioApp(root,StudioClient(service),tk,ttk)
    sql_directory=tempfile.TemporaryDirectory()
    try:
        pump(root,app)
        assert not app.active_editor.dirty and app.active_editor.file_snapshot is None
        assert app.export_csv_button.instate(('disabled',))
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
        assert app.busy and app.export_csv_button.instate(('disabled',))
        pump(root,app)
        assert '1 returned rows' in app.result_status.get(),app.status.get()
        assert 'truncated' in app.result_status.get()
        children=app.results.get_children()
        assert len(children)==1
        expected=12000 if dialect=='sqlite' else 20000
        row=app.results.item(children[0],'values')
        assert list(map(str,row))==['1',str(expected)],row
        verify_csv_export(root,app,Path(sql_directory.name),'truncated-display',
                          [['id','amount'],['1',str(expected)]],exercise_errors=True)
        verify_sql_files(root,app,Path(sql_directory.name),expected)
        first=app.active_editor
        first_sql=app.sql.get('1.0','end-1c')
        first_file=first.file_snapshot
        app.new_query_button.invoke()
        root.update()
        second=app.active_editor
        assert first is not second and len(app.editor_tabs.tabs)==2
        assert app.sql.get('1.0','end-1c')=='' and app.parameters.get()=='[]'
        assert not app.results.get_children()
        assert app.export_csv_button.instate(('disabled',))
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
        verify_csv_export(root,app,Path(sql_directory.name),'sorted-display',[['id'],['3'],['2'],['1']])
        app.result_search.set('2')
        root.update()
        assert len(app.results.get_children())==1
        assert str(app.results.item(app.results.get_children()[0],'values')[0])=='2'
        verify_csv_export(root,app,Path(sql_directory.name),'filtered-display',[['id'],['2']])
        app.result_search.set('not-a-returned-cell');root.update()
        assert not app.results.get_children()
        verify_csv_export(root,app,Path(sql_directory.name),'header-only',[['id']])
        app.result_search.set('2');root.update()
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
        assert app.export_csv_button.instate(('disabled',))
        assert app.sql.get('1.0','end-1c')=='SELECT id FROM orders ORDER BY id'
        assert first.file_snapshot==first_file and first.saved_sql==first_sql and not first.dirty
        assert first_file.path.read_text(encoding='utf-8')==first_sql
        with patch('tkinter.messagebox.askyesnocancel',return_value=False), \
                patch('tkinter.messagebox.askyesno',return_value=True):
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
        print('PASS actual Tk Studio displayed CSV, SQL files, query tabs, formatting, completion and result navigation ('+dialect+')')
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
        sql_directory.cleanup()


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
