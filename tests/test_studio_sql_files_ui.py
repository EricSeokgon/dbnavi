"""Studio file callbacks with real local files/Tcl vars, not native Tk widgets."""
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from dbnavi.studio import StudioApp
from dbnavi.studio_editor import EditorTabs


class EditorText:
    """Only the Text operations used by file callbacks and modified events."""
    def __init__(self):
        self.value=''
        self.modified=False
        self.configure=Mock()
        self.focus_set=Mock()
        self.edit_reset=Mock()

    def get(self,*_args):
        return self.value

    def delete(self,*_args):
        self.value=''
        self.modified=True

    def insert(self,index,text):
        self.value=text+self.value if index=='1.0' else self.value+text
        self.modified=True

    def edit_modified(self,value=None):
        if value is None:
            return self.modified
        self.modified=value


class StudioSQLFileUITests(unittest.TestCase):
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
        app.root=Mock()
        app.busy=False;app.closed=False;app.loading_editor=False
        app.on_close=Mock();app.poll_id=None
        self.source=Mock()
        app.client=SimpleNamespace(dialect=None,protected_paths=(),service=self.source,
                                   query=Mock(),refresh=Mock())
        self.client=app.client
        app.editor_tabs=EditorTabs()
        app.active_editor=app.editor_tabs.tabs[0]
        app.editor_frames={app.active_editor:Mock()}
        app.query_tabs=Mock();app.tabs=Mock();app.query_tab=Mock()
        app.sql=EditorText()
        for name,value in (('parameters','[]'),('max_rows','100'),('timeout','1500'),
                           ('result_status','No query executed.'),('result_search',''),
                           ('status','Ready.'),('sql_file_status','')):
            setattr(app,name,tk.StringVar(master=interpreter,value=value))
        app._render_grid=Mock();app._highlight=Mock();app._submit=Mock()
        app.names={};app.selected=None;app.table=None
        for name in ('refresh_button','new_query_button','close_query_button','open_sql_button',
                     'save_sql_button','save_sql_as_button','format_button','complete_button',
                     'validate_button','result_search_entry','export_csv_button','search_entry','erd_button',
                     'describe_button','template_button','run_button','params_entry',
                     'rows_entry','timeout_entry','objects','ai_panel','performance','history'):
            setattr(app,name,Mock())
        self.app=app
        app._refresh_file_labels()
        for target,name in (('dbnavi.llm.LocalChatModel.complete','model'),
                            ('dbnavi.llm.http.client.HTTPConnection','http')):
            guard=patch(target,side_effect=AssertionError('File callbacks must not perform network/model I/O'))
            setattr(self,name,guard.start());self.addCleanup(guard.stop)
        self.addCleanup(self.assert_no_dispatch)

    def assert_no_dispatch(self):
        self.source.call.assert_not_called()
        self.client.query.assert_not_called()
        self.client.refresh.assert_not_called()
        self.app._submit.assert_not_called()
        self.model.assert_not_called()
        self.http.assert_not_called()

    def edit(self,text):
        self.app.sql.delete('1.0','end')
        self.app.sql.insert('1.0',text)
        self.app._editor_modified()

    def add_editor(self,text=''):
        self.app._save_editor()
        state=self.app.editor_tabs.add()
        self.app.editor_frames[state]=Mock()
        state.sql=text
        self.app._load_editor(state)
        return state

    def open_file(self,path):
        with patch('tkinter.filedialog.askopenfilename',return_value=str(path)):
            return self.app.open_sql_file()

    def save_new(self,path):
        with patch('tkinter.filedialog.asksaveasfilename',return_value=str(path)):
            return self.app.save_sql_file()

    def contents(self):
        app=self.app;state=app.active_editor
        return (state.sql,state.saved_sql,state.file_snapshot,state.parameters,state.rows,state.timeout,
                state.grid,state.result_status,state.search,state.sort_column,state.descending,
                app.sql.get('1.0','end-1c'),app.parameters.get(),app.max_rows.get(),app.timeout.get(),
                app.result_status.get(),app.result_search.get(),app.sql_file_status.get(),
                tuple(app.editor_tabs.tabs),app.active_editor)

    def test_disconnected_save_preserves_results_and_writes_only_utf8_sql(self):
        app=self.app;state=app.active_editor
        self.assertFalse(state.dirty)
        self.edit('-- 한글 파일\nSELECT id FROM orders\n')
        app.parameters.set('["bind-secret"]');app.max_rows.set('7');app.timeout.set('1700')
        grid=object();state.grid=grid
        app.result_status.set('Result secret');app.result_search.set('result-secret')
        self.assertTrue(state.dirty)
        self.assertTrue(state.title.endswith(' *'))
        app.query_tabs.tab.assert_called_with(app.editor_frames[state],text=state.title)
        path=self.directory/'조회.sql'
        self.assertTrue(self.save_new(path))
        self.assertEqual(path.read_bytes(),state.sql.encode('utf-8'))
        self.assertEqual(state.file_snapshot.path,path.resolve())
        self.assertEqual(state.saved_sql,state.sql)
        self.assertFalse(state.dirty)
        self.assertIs(state.grid,grid)
        self.assertEqual(app.parameters.get(),'["bind-secret"]')
        self.assertEqual(app.result_status.get(),'Result secret')
        self.assertIn(path.name,app.sql_file_status.get())
        self.assertIn('saved SQL text',app.sql_file_status.get())
        app.parameters.set('[2]');app.max_rows.set('8');app.timeout.set('1800')
        app._save_editor()
        self.assertFalse(state.dirty)
        self.assertEqual(path.read_bytes(),state.sql.encode('utf-8'))

    def test_open_resets_local_query_state_without_dispatch(self):
        app=self.app;state=app.active_editor
        self.edit('SELECT old FROM orders')
        app.parameters.set('["old"]');app.max_rows.set('7');app.timeout.set('1700')
        app.result_status.set('Old result');app.result_search.set('old')
        state.grid=object();state.sort_column=0;state.descending=True
        path=self.directory/'loaded.sql'
        expected_sql='-- 새 파일\nSELECT id FROM orders'
        path.write_bytes(expected_sql.encode('utf-8'))
        with patch('tkinter.messagebox.askyesnocancel',return_value=False) as unsaved:
            self.assertTrue(self.open_file(path))
        unsaved.assert_called_once()
        app.sql_find.reset.assert_called_once_with()
        self.assertEqual(state.sql,expected_sql)
        self.assertEqual(state.saved_sql,state.sql)
        self.assertEqual(state.file_snapshot.path,path.resolve())
        self.assertFalse(state.dirty)
        self.assertEqual((app.parameters.get(),app.max_rows.get(),app.timeout.get()),('[]','100','1500'))
        self.assertIsNone(state.grid)
        self.assertIsNone(state.sort_column)
        self.assertFalse(state.descending)
        self.assertEqual(app.result_search.get(),'')
        self.assertIn('No query executed',app.result_status.get())

    def test_invalid_open_preserves_state_before_unsaved_confirmation(self):
        app=self.app;state=app.active_editor
        path=self.directory/'original.sql'
        self.edit('SELECT id FROM orders');self.assertTrue(self.save_new(path))
        self.edit('SELECT amount FROM orders')
        state.grid=object();state.sort_column=1;state.descending=True
        app.parameters.set('["kept"]');app.max_rows.set('7');app.timeout.set('1700')
        app.result_status.set('Previous result');app.result_search.set('kept')
        app._save_editor();before=self.contents();original=path.read_bytes()
        invalid=self.directory/'invalid.sql';invalid.write_bytes(b'\xffprivate-data')
        with patch('tkinter.messagebox.askyesnocancel') as unsaved:
            self.assertFalse(self.open_file(invalid))
        unsaved.assert_not_called()
        self.assertEqual(self.contents(),before)
        self.assertEqual(path.read_bytes(),original)
        self.assertNotIn('private-data',app.status.get())

    def test_cancelled_open_or_save_before_open_keeps_current_state(self):
        app=self.app
        self.edit('SELECT pending FROM orders')
        app.parameters.set('["kept"]');app._save_editor()
        before=self.contents()
        target=self.directory/'another.sql';target.write_text('SELECT id FROM orders',encoding='utf-8')
        with patch('tkinter.filedialog.askopenfilename',return_value=''), \
                patch('tkinter.messagebox.askyesnocancel') as unsaved:
            self.assertFalse(app.open_sql_file())
        unsaved.assert_not_called();self.assertEqual(self.contents(),before)
        for choice in (None,True):
            with self.subTest(choice=choice), \
                    patch('tkinter.messagebox.askyesnocancel',return_value=choice), \
                    patch('tkinter.filedialog.asksaveasfilename',return_value=''):
                self.assertFalse(self.open_file(target))
                self.assertEqual(self.contents(),before)
        app.sql_find.reset.assert_not_called()
        self.assertEqual(target.read_text(encoding='utf-8'),'SELECT id FROM orders')

    def test_open_same_path_after_explicit_save_uses_saved_text(self):
        app=self.app;state=app.active_editor
        path=self.directory/'same.sql';path.write_text('SELECT id FROM orders',encoding='utf-8')
        self.assertTrue(self.open_file(path))
        self.edit('SELECT amount FROM orders\n-- 새 편집')
        latest=state.sql
        app.parameters.set('["discarded-bind"]');state.grid=object()
        with patch('tkinter.messagebox.askyesnocancel',return_value=True), \
                patch('tkinter.filedialog.asksaveasfilename') as choose:
            self.assertTrue(self.open_file(path))
        choose.assert_not_called()
        self.assertEqual(path.read_text(encoding='utf-8'),latest)
        self.assertEqual(app.sql.get('1.0','end-1c'),latest)
        self.assertEqual(state.saved_sql,latest)
        self.assertFalse(state.dirty)
        self.assertEqual(app.parameters.get(),'[]')
        self.assertIsNone(state.grid)

    def test_save_as_confirmed_copy_preserves_original_and_only_then_rebinds(self):
        app=self.app;state=app.active_editor
        original=self.directory/'original.sql';other=self.directory/'copy.sql'
        self.edit('SELECT id FROM orders');self.assertTrue(self.save_new(original))
        before=original.read_bytes();snapshot=state.file_snapshot
        other.write_text('SELECT old FROM orders',encoding='utf-8');other_before=other.read_bytes()
        self.edit('SELECT amount FROM orders')
        with patch('tkinter.filedialog.asksaveasfilename',return_value=str(other)), \
                patch('tkinter.messagebox.askyesno',return_value=False) as overwrite:
            self.assertFalse(app.save_sql_file_as())
        overwrite.assert_called_once()
        self.assertEqual(state.file_snapshot,snapshot)
        self.assertEqual(other.read_bytes(),other_before)
        self.assertTrue(state.dirty)
        with patch('tkinter.filedialog.asksaveasfilename',return_value=str(other)), \
                patch('tkinter.messagebox.askyesno',return_value=True) as overwrite:
            self.assertTrue(app.save_sql_file_as())
        overwrite.assert_called_once()
        self.assertEqual(original.read_bytes(),before)
        self.assertEqual(other.read_bytes(),state.sql.encode('utf-8'))
        self.assertEqual(state.file_snapshot.path,other.resolve())
        self.assertFalse(state.dirty)

    def test_save_and_save_as_same_file_do_not_bypass_external_change(self):
        app=self.app;state=app.active_editor
        path=self.directory/'changed.sql'
        self.edit('SELECT id FROM orders');self.assertTrue(self.save_new(path))
        self.edit('SELECT amount FROM orders');baseline=state.saved_sql;snapshot=state.file_snapshot
        external=b'SELECT customer_id FROM orders\n';path.write_bytes(external)
        self.assertFalse(app.save_sql_file())
        with patch('tkinter.filedialog.asksaveasfilename',return_value=str(path)), \
                patch('tkinter.messagebox.askyesno',return_value=True):
            self.assertFalse(app.save_sql_file_as())
        self.assertEqual(path.read_bytes(),external)
        self.assertEqual(state.file_snapshot,snapshot)
        self.assertEqual(state.saved_sql,baseline)
        self.assertTrue(state.dirty)
        self.assertIn('changed or is missing',app.status.get())

    def test_deleted_bound_file_requires_a_different_save_as_destination(self):
        app=self.app;state=app.active_editor
        path=self.directory/'removed.sql'
        self.edit('SELECT id FROM orders');self.assertTrue(self.save_new(path))
        snapshot=state.file_snapshot;baseline=state.saved_sql
        self.edit('SELECT amount FROM orders');path.unlink()
        with patch('tkinter.filedialog.asksaveasfilename',return_value=str(path)), \
                patch('tkinter.messagebox.askyesno') as overwrite:
            self.assertFalse(app.save_sql_file_as())
        overwrite.assert_not_called()
        self.assertFalse(path.exists())
        self.assertEqual(state.file_snapshot,snapshot)
        self.assertEqual(state.saved_sql,baseline)
        self.assertTrue(state.dirty)
        self.assertIn('changed or is missing',app.status.get())
        new=self.directory/'recovered.sql'
        with patch('tkinter.filedialog.asksaveasfilename',return_value=str(new)):
            self.assertTrue(app.save_sql_file_as())
        self.assertFalse(path.exists())
        self.assertEqual(new.read_bytes(),state.sql.encode('utf-8'))
        self.assertEqual(state.file_snapshot.path,new.resolve())
        self.assertFalse(state.dirty)

    def test_dirty_tab_cancel_preserves_it_and_discard_needs_one_dialog(self):
        app=self.app;first=app.active_editor
        second=self.add_editor('SELECT pending FROM orders')
        second.grid=object();app.parameters.set('["temporary"]');app._save_editor()
        before=self.contents()
        with patch('tkinter.messagebox.askyesnocancel',return_value=None), \
                patch('tkinter.messagebox.askyesno') as discard:
            app.close_query()
        discard.assert_not_called()
        self.assertEqual(self.contents(),before)
        with patch('tkinter.messagebox.askyesnocancel',return_value=False) as unsaved, \
                patch('tkinter.messagebox.askyesno') as discard:
            app.close_query()
        unsaved.assert_called_once();discard.assert_not_called()
        self.assertEqual(app.editor_tabs.tabs,[first])
        self.assertIs(app.active_editor,first)

    def test_clean_sql_only_tab_closes_without_prompt_but_local_result_still_confirms(self):
        app=self.app;first=app.active_editor
        second=self.add_editor('SELECT id FROM orders')
        self.assertTrue(self.save_new(self.directory/'clean.sql'))
        with patch('tkinter.messagebox.askyesnocancel') as unsaved, \
                patch('tkinter.messagebox.askyesno') as discard:
            app.close_query()
        unsaved.assert_not_called();discard.assert_not_called()
        self.assertEqual(app.editor_tabs.tabs,[first])
        third=self.add_editor();third.grid=object()
        with patch('tkinter.messagebox.askyesnocancel') as unsaved, \
                patch('tkinter.messagebox.askyesno',return_value=False) as discard:
            app.close_query()
        unsaved.assert_not_called();discard.assert_called_once()
        self.assertIs(app.active_editor,third)
        self.assertEqual(app.editor_tabs.tabs,[first,third])

    def test_window_close_cancel_keeps_all_tabs_and_any_earlier_explicit_save(self):
        app=self.app;first=app.active_editor
        self.edit('SELECT id FROM orders')
        second=self.add_editor('SELECT amount FROM orders')
        app.parameters.set('["retained"]');app._save_editor()
        second_before=self.contents();path=self.directory/'first.sql';callback=app.on_close
        with patch('tkinter.messagebox.askyesnocancel',side_effect=[True,None]) as unsaved, \
                patch('tkinter.filedialog.asksaveasfilename',return_value=str(path)):
            app.close()
        self.assertEqual(unsaved.call_count,2)
        self.assertFalse(app.closed)
        self.assertEqual(app.editor_tabs.tabs,[first,second])
        self.assertEqual(self.contents(),second_before)
        self.assertEqual(path.read_text(encoding='utf-8'),first.sql)
        self.assertEqual(first.saved_sql,first.sql)
        self.assertFalse(first.dirty)
        self.assertTrue(second.dirty)
        app.root.destroy.assert_not_called();callback.assert_not_called()
        for panel in (app.ai_panel,app.performance,app.history):panel.dispose.assert_not_called()
        with patch('tkinter.messagebox.askyesnocancel',return_value=False) as unsaved:
            app.close()
        unsaved.assert_called_once()
        self.assertTrue(app.closed)
        self.assertEqual(app.editor_tabs.tabs,[])
        app.root.destroy.assert_called_once();callback.assert_called_once()
        for panel in (app.ai_panel,app.performance,app.history):panel.dispose.assert_called_once()

    def test_file_controls_work_disconnected_and_busy_closed_callbacks_do_no_io(self):
        app=self.app
        app._controls()
        for button in (app.open_sql_button,app.save_sql_button,app.save_sql_as_button):
            button.configure.assert_called_with(state='normal')
        app.run_button.configure.assert_called_with(state='disabled')
        for busy,closed in ((True,False),(False,True)):
            with self.subTest(busy=busy,closed=closed), \
                    patch('tkinter.filedialog.askopenfilename') as opening, \
                    patch('tkinter.filedialog.asksaveasfilename') as saving, \
                    patch('dbnavi.studio.read_sql_file') as read, \
                    patch('dbnavi.studio.save_sql_file') as write:
                app.busy=busy;app.closed=closed;app._controls()
                for button in (app.open_sql_button,app.save_sql_button,app.save_sql_as_button):
                    button.configure.assert_called_with(state='disabled')
                self.assertFalse(app.open_sql_file())
                self.assertFalse(app.save_sql_file())
                self.assertFalse(app.save_sql_file_as())
                opening.assert_not_called();saving.assert_not_called()
                read.assert_not_called();write.assert_not_called()

    def test_protected_path_rejected_before_open_or_overwrite_confirmation(self):
        app=self.app;path=self.directory/'configured-source.sql'
        path.write_text('SELECT source_marker FROM orders',encoding='utf-8')
        original=path.read_bytes();app.client.protected_paths=(path,)
        self.edit('SELECT pending FROM orders');app._save_editor();before=self.contents()
        with patch('tkinter.messagebox.askyesnocancel') as unsaved:
            self.assertFalse(self.open_file(path))
        unsaved.assert_not_called()
        with patch('tkinter.filedialog.asksaveasfilename',return_value=str(path)), \
                patch('tkinter.messagebox.askyesno') as overwrite:
            self.assertFalse(app.save_sql_file_as())
        overwrite.assert_not_called()
        self.assertEqual(self.contents(),before)
        self.assertEqual(path.read_bytes(),original)
        self.assertIn('separate from configured database',app.status.get())


if __name__=='__main__':
    unittest.main()
