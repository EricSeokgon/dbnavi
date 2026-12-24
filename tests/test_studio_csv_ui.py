"""CSV callbacks with real files/Tcl vars; these are not native Tk tests."""
import csv
import io
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from dbnavi import studio
from dbnavi.studio import StudioApp
from dbnavi.studio_client import QueryGrid
from dbnavi.studio_editor import EditorTabs
from dbnavi.studio_sql_files import read_sql_file


class StudioCSVUITests(unittest.TestCase):
    def setUp(self):
        try:
            import tkinter as tk
        except ImportError:
            self.skipTest('Tkinter is unavailable')
        try:
            interpreter=tk.Tcl()
        except tk.TclError:
            self.skipTest('A Tcl interpreter is unavailable')
        directory=tempfile.TemporaryDirectory();self.addCleanup(directory.cleanup)
        self.directory=Path(directory.name)
        app=StudioApp.__new__(StudioApp)
        app.sql_find = Mock()
        app.root=Mock();app.busy=False;app.closed=False;app.loading_editor=False
        self.source=Mock()
        app.client=SimpleNamespace(dialect=None,protected_paths=(),service=self.source,
                                   query=Mock(),refresh=Mock())
        self.client=app.client
        app.editor_tabs=EditorTabs();state=app.active_editor=app.editor_tabs.tabs[0]
        state.sql='SELECT id,value FROM orders';state.saved_sql='SELECT id FROM orders'
        sql_path=self.directory/'query.sql';sql_path.write_bytes(state.saved_sql.encode('utf-8'))
        state.file_snapshot=read_sql_file(sql_path)[1]
        state.parameters='["private-bind"]';state.rows='3';state.timeout='1700'
        state.grid=QueryGrid(('id','value'),(('1','"keep one"'),('3','"drop"'),('2','"keep two"')),3,True,8)
        state.result_status='3 returned rows · 8 ms · result truncated by service'
        app.editor_frames={state:Mock()};app.query_tabs=Mock()
        app.sql=Mock();app.sql.get.return_value=state.sql
        for name,value in (('parameters',state.parameters),('max_rows',state.rows),('timeout',state.timeout),
                           ('result_status',state.result_status),('result_search',''),('status','Ready.'),
                           ('sql_file_status',str(sql_path)+' — modified'),('filtered_count','3 / 3 returned')):
            setattr(app,name,tk.StringVar(master=interpreter,value=value))
        app._render_grid=Mock();app._submit=Mock();app.results=Mock()
        app.names={};app.selected=None;app.table=None
        for name in ('refresh_button','new_query_button','close_query_button','open_sql_button',
                     'save_sql_button','save_sql_as_button','format_button','complete_button',
                     'validate_button','result_search_entry','search_entry','erd_button',
                     'describe_button','template_button','run_button','params_entry','rows_entry',
                     'timeout_entry','objects','ai_panel','performance','history','export_csv_button'):
            setattr(app,name,Mock())
        app.ai_panel.assistant=SimpleNamespace(state='proposed',settings=object(),review_text='private proposal',
                                               can_run=True,can_repair=False)
        app.ai_panel.consent=tk.BooleanVar(master=interpreter,value=True)
        self.app=app
        for target,name in (('dbnavi.llm.LocalChatModel.complete','model'),
                            ('dbnavi.llm.http.client.HTTPConnection','http'),
                            ('dbnavi.audit.AuditStore.start','audit_start'),
                            ('dbnavi.audit.AuditStore.finish','audit_finish')):
            guard=patch(target,side_effect=AssertionError('CSV export must not dispatch or audit'))
            setattr(self,name,guard.start());self.addCleanup(guard.stop)
        self.addCleanup(self.assert_no_dispatch)

    def assert_no_dispatch(self):
        self.source.call.assert_not_called();self.client.query.assert_not_called()
        self.client.refresh.assert_not_called();self.app._submit.assert_not_called()
        self.model.assert_not_called();self.http.assert_not_called()
        self.audit_start.assert_not_called();self.audit_finish.assert_not_called()

    def contents(self):
        app=self.app;state=app.active_editor;assistant=app.ai_panel.assistant
        variables=tuple(getattr(app,name).get() for name in (
            'parameters','max_rows','timeout','result_status','result_search','sql_file_status','filtered_count'))
        return (state,dict(vars(state)),tuple(app.editor_tabs.tabs),app.sql.get('1.0','end-1c'),variables,
                assistant.state,assistant.settings,assistant.review_text,assistant.can_run,assistant.can_repair,
                app.ai_panel.consent.get())

    def export_to(self,path):
        with patch('tkinter.messagebox.askokcancel',return_value=True), \
                patch('tkinter.filedialog.asksaveasfilename',return_value=str(path)), \
                patch('tkinter.messagebox.askyesno',return_value=True):
            return self.app.export_csv()

    def read_csv(self,path):
        raw=path.read_bytes()
        self.assertTrue(raw.startswith(b'\xef\xbb\xbf'))
        self.assertTrue(raw.endswith(b'\r\n'))
        return list(csv.reader(io.StringIO(raw.decode('utf-8-sig'),newline='')))

    def test_disconnected_export_is_available_and_preserves_editor_result_and_ai_state(self):
        app=self.app;state=app.active_editor
        app._controls()
        app.export_csv_button.configure.assert_called_with(state='normal')
        app.run_button.configure.assert_called_with(state='disabled')
        before=self.contents();grid=state.grid;sql_before=state.file_snapshot.path.read_bytes()
        path=self.directory/'displayed.csv'
        self.assertTrue(self.export_to(path))
        self.assertEqual(self.read_csv(path),[['id','value'],['1','"keep one"'],['3','"drop"'],['2','"keep two"']])
        self.assertEqual(path.read_bytes()[:17],b'\xef\xbb\xbf"id","value"\r\n')
        self.assertEqual(self.contents(),before)
        self.assertIs(state.grid,grid)
        self.assertEqual(state.file_snapshot.path.read_bytes(),sql_before)
        self.assertTrue(state.dirty)
        self.assertIn('3',app.status.get())
        self.assertNotIn('private-bind',path.read_bytes().decode('utf-8-sig'))
        self.assertNotIn('private proposal',path.read_bytes().decode('utf-8-sig'))

    def test_current_filter_and_sort_export_display_order_without_header_arrows(self):
        app=self.app;state=app.active_editor
        state.search='stale state filter';app.result_search.set('keep')
        state.sort_column=0;state.descending=True
        before=self.contents();path=self.directory/'filtered.csv'
        self.assertTrue(self.export_to(path))
        self.assertEqual(self.read_csv(path),[['id','value'],['2','"keep two"'],['1','"keep one"']])
        self.assertEqual(self.contents(),before)

    def test_zero_matching_rows_exports_header_only(self):
        app=self.app;app.result_search.set('no matching cell')
        app._controls();app.export_csv_button.configure.assert_called_with(state='normal')
        before=self.contents();path=self.directory/'empty.csv'
        self.assertTrue(self.export_to(path))
        self.assertEqual(self.read_csv(path),[['id','value']])
        self.assertEqual(path.read_bytes(),b'\xef\xbb\xbf"id","value"\r\n')
        self.assertEqual(self.contents(),before)

    def test_csv_reader_preserves_unicode_json_tags_null_and_clipped_display(self):
        app=self.app
        grid=QueryGrid(('이름, "표시"','value','value'),(
            (json.dumps('한글, "인용"\n다음',ensure_ascii=False),'null','{"type":"int64","value":"9007199254740993"}'),
            ('""','{"type":"decimal","value":"10.20"}','"long" … [clipped]'),
        ),2,False,1)
        app.active_editor.grid=grid
        path=self.directory/'표시.csv'
        self.assertTrue(self.export_to(path))
        self.assertEqual(self.read_csv(path),[list(grid.columns),*[list(row) for row in grid.rows]])

    def test_formula_prefix_includes_headers_and_preserves_exact_negative_and_json_string(self):
        app=self.app
        app.active_editor.grid=QueryGrid(('=header','value'),(
            ('=1+1','-12.5'),(' ＠SUM(A1)','"=SUM(A1)"'),('-1+2','+cmd'),
        ),3,False,1)
        path=self.directory/'formula.csv'
        with patch('tkinter.messagebox.askokcancel',return_value=True) as summary, \
                patch('tkinter.filedialog.asksaveasfilename',return_value=str(path)):
            self.assertTrue(app.export_csv())
        self.assertIn('apostrophe: 5',summary.call_args.args[1])
        self.assertEqual(self.read_csv(path),[
            ["'=header",'value'],["'=1+1",'-12.5'],["' ＠SUM(A1)",'"=SUM(A1)"'],["'-1+2","'+cmd"]])

    def test_scope_notice_precedes_destination_and_discloses_counts_and_display_limits(self):
        app=self.app;state=app.active_editor
        app.result_search.set('keep');state.sort_column=0;state.descending=True
        path=self.directory/'notice.csv';events=[]
        def confirm(*_args,**_kwargs):events.append('scope');return True
        def choose(**_kwargs):events.append('destination');return str(path)
        with patch('tkinter.messagebox.askokcancel',side_effect=confirm) as summary, \
                patch('tkinter.filedialog.asksaveasfilename',side_effect=choose) as chooser:
            self.assertTrue(app.export_csv())
        self.assertEqual(events,['scope','destination'])
        message=summary.call_args.args[1].lower()
        for text in ('2 displayed','3 returned','service limited','quotes','null','typed','clipped','escaped'):
            self.assertIn(text,message)
        self.assertEqual(chooser.call_args.kwargs['defaultextension'],'.csv')
        self.assertFalse(chooser.call_args.kwargs['confirmoverwrite'])
        self.assertEqual(self.read_csv(path),[['id','value'],['2','"keep two"'],['1','"keep one"']])

    def test_scope_or_destination_cancellation_preserves_everything(self):
        app=self.app;before=self.contents()
        with patch('tkinter.messagebox.askokcancel',return_value=False), \
                patch('tkinter.filedialog.asksaveasfilename') as chooser, \
                patch('dbnavi.studio.inspect_csv_target') as inspect, \
                patch('dbnavi.studio.write_csv_file') as write:
            self.assertFalse(app.export_csv())
        chooser.assert_not_called();inspect.assert_not_called();write.assert_not_called()
        self.assertEqual(self.contents(),before)
        with patch('tkinter.messagebox.askokcancel',return_value=True), \
                patch('tkinter.filedialog.asksaveasfilename',return_value=''), \
                patch('dbnavi.studio.inspect_csv_target') as inspect, \
                patch('dbnavi.studio.write_csv_file') as write:
            self.assertFalse(app.export_csv())
        inspect.assert_not_called();write.assert_not_called()
        self.assertEqual(self.contents(),before)

    def test_existing_target_needs_separate_overwrite_and_detects_external_change(self):
        app=self.app;before=self.contents();path=self.directory/'existing.csv'
        original=b'"previous"\r\n';path.write_bytes(original)
        with patch('tkinter.messagebox.askokcancel',return_value=True), \
                patch('tkinter.filedialog.asksaveasfilename',return_value=str(path)), \
                patch('tkinter.messagebox.askyesno',return_value=False) as overwrite:
            self.assertFalse(app.export_csv())
        overwrite.assert_called_once();self.assertEqual(path.read_bytes(),original)
        self.assertEqual(self.contents(),before)
        external=b'"external edit"\r\n'
        def changed(*_args,**_kwargs):path.write_bytes(external);return True
        with patch('tkinter.messagebox.askokcancel',return_value=True), \
                patch('tkinter.filedialog.asksaveasfilename',return_value=str(path)), \
                patch('tkinter.messagebox.askyesno',side_effect=changed):
            self.assertFalse(app.export_csv())
        self.assertEqual(path.read_bytes(),external)
        self.assertEqual(self.contents(),before)
        self.assertTrue(self.export_to(path))
        self.assertEqual(self.read_csv(path)[0],['id','value'])

    def test_missing_invalid_filter_busy_and_closed_block_before_dialogs_and_file_io(self):
        app=self.app;state=app.active_editor;grid=state.grid
        for invalid in ('no_result','long_filter','bad_column','busy','closed'):
            with self.subTest(invalid=invalid):
                state.grid=None if invalid=='no_result' else grid
                state.sort_column=4 if invalid=='bad_column' else None
                app.result_search.set('x'*513 if invalid=='long_filter' else '')
                app.busy=invalid=='busy';app.closed=invalid=='closed'
                app._controls();app.export_csv_button.configure.assert_called_with(state='disabled')
                with patch('tkinter.messagebox.askokcancel') as summary, \
                        patch('tkinter.filedialog.asksaveasfilename') as chooser, \
                        patch('dbnavi.studio.inspect_csv_target') as inspect, \
                        patch('dbnavi.studio.write_csv_file') as write:
                    self.assertFalse(app.export_csv())
                summary.assert_not_called();chooser.assert_not_called()
                inspect.assert_not_called();write.assert_not_called()

    def test_destination_and_unexpected_errors_are_fixed_and_preserve_state(self):
        app=self.app;before=self.contents()
        self.assertFalse(self.export_to(self.directory/'missing-private-directory'/'result.csv'))
        self.assertEqual(self.contents(),before)
        self.assertNotIn('missing-private-directory',app.status.get())
        path=self.directory/'failed.csv'
        with patch('dbnavi.studio.write_csv_file',side_effect=RuntimeError('secret SQL password private-path')):
            self.assertFalse(self.export_to(path))
        self.assertFalse(path.exists());self.assertEqual(self.contents(),before)
        for secret in ('secret SQL','password','private-path'):
            self.assertNotIn(secret,app.status.get())

    def test_malformed_grid_is_rejected_before_scope_notice_or_destination_io(self):
        app=self.app
        for grid in (QueryGrid(('id','value'),(('1',),),1,False,1),
                     QueryGrid(('id',),(('1',),),2,False,1),
                     QueryGrid(('id',),(('1',),),1,'private invalid truncation',1)):
            with self.subTest(grid=grid):
                app.active_editor.grid=grid;before=self.contents()
                with patch('tkinter.messagebox.askokcancel') as summary, \
                        patch('tkinter.filedialog.asksaveasfilename') as chooser, \
                        patch('dbnavi.studio.inspect_csv_target') as inspect, \
                        patch('dbnavi.studio.write_csv_file') as write:
                    self.assertFalse(app.export_csv())
                summary.assert_not_called();chooser.assert_not_called()
                inspect.assert_not_called();write.assert_not_called()
                self.assertEqual(self.contents(),before)
                self.assertNotIn('private',app.status.get())

    def test_configured_files_and_all_open_sql_bindings_are_protected(self):
        app=self.app;before=self.contents();protected=self.directory/'configured-source.csv'
        protected.write_bytes(b'configured data');app.client.protected_paths=(protected,)
        with patch('tkinter.messagebox.askokcancel',return_value=True), \
                patch('tkinter.filedialog.asksaveasfilename',return_value=str(protected)), \
                patch('tkinter.messagebox.askyesno') as overwrite:
            self.assertFalse(app.export_csv())
        overwrite.assert_not_called();self.assertEqual(protected.read_bytes(),b'configured data')
        self.assertEqual(self.contents(),before)
        other_path=self.directory/'second.sql';other_path.write_bytes(b'SELECT amount FROM orders')
        other=app.editor_tabs.add();other.file_snapshot=read_sql_file(other_path)[1]
        expected=(protected,app.active_editor.file_snapshot.path,other.file_snapshot.path)
        with patch('dbnavi.studio.inspect_csv_target',wraps=studio.inspect_csv_target) as inspect, \
                patch('dbnavi.studio.write_csv_file',wraps=studio.write_csv_file) as write:
            self.assertTrue(self.export_to(self.directory/'protected-aware.csv'))
        self.assertEqual(inspect.call_args.kwargs['protected_paths'],expected)
        self.assertEqual(write.call_args.kwargs['protected_paths'],expected)

    def test_view_changed_during_destination_dialog_is_not_written(self):
        app=self.app;state=app.active_editor;grid=state.grid
        for change in ('grid','tab','filter','sort','direction','busy','closed'):
            with self.subTest(change=change):
                app.active_editor=state;state.grid=grid;state.sort_column=None;state.descending=False
                app.result_search.set('');app.busy=False;app.closed=False
                path=self.directory/(change+'.csv')
                def choose(**_kwargs):
                    if change=='grid':state.grid=None
                    elif change=='tab':app.active_editor=SimpleNamespace(grid=grid)
                    elif change=='filter':app.result_search.set('keep')
                    elif change=='sort':state.sort_column=0
                    elif change=='direction':state.descending=True
                    elif change=='busy':app.busy=True
                    else:app.closed=True
                    return str(path)
                with patch('tkinter.messagebox.askokcancel',return_value=True), \
                        patch('tkinter.filedialog.asksaveasfilename',side_effect=choose), \
                        patch('dbnavi.studio.write_csv_file') as write:
                    self.assertFalse(app.export_csv())
                write.assert_not_called();self.assertFalse(path.exists())


if __name__=='__main__':
    unittest.main()
