"""Desktop startup and explicitly restricted manager scopes without a display."""
import io
import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from dbnavi import studio_launcher as launcher
from dbnavi.core import NaviError
from dbnavi.studio_connections import FIELDS, ProfileManager, SQLITE_SCOPE_TEXT, launch_manager
from dbnavi.studio_profiles import ProfileStore, init_profile_store


class LauncherTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name) / '한글 작업 폴더'
        self.directory.mkdir()
        self.path = self.directory / '연결 profiles.sqlite'
        init_profile_store(self.path)
        self.store = ProfileStore(self.path)
        try:
            import tkinter as tk
            self.interpreter = tk.Tcl()
        except (ImportError, RuntimeError):
            self.skipTest('Tkinter/Tcl is unavailable')
        except tk.TclError:
            self.skipTest('A Tcl interpreter is unavailable')
        self.tk = tk
        for target, name in (
            ('dbnavi.studio_connections.probe_profile', 'source'),
            ('dbnavi.wire.subprocess.run', 'java'),
            ('dbnavi.llm.LocalChatModel.complete', 'model'),
        ):
            guard = patch(target, side_effect=AssertionError('Startup must not dispatch'))
            setattr(self, name, guard.start())
            self.addCleanup(guard.stop)
        self.addCleanup(self.assert_no_dispatch)

    def assert_no_dispatch(self):
        for operation in (self.source, self.java, self.model):
            operation.assert_not_called()

    def window(self):
        window = launcher.StartupWindow.__new__(launcher.StartupWindow)
        window.root = Mock()
        window.selected_store = None
        window.selected_explain = False
        window.closed = False
        window.explain = self.tk.BooleanVar(master=self.interpreter, value=False)
        window.status = self.tk.StringVar(master=self.interpreter)
        return window

    def test_cancel_and_close_do_not_initialize_or_open_a_store(self):
        window = self.window()
        before = self.path.read_bytes()
        with patch('tkinter.filedialog.askopenfilename', return_value=''), \
                patch('tkinter.filedialog.asksaveasfilename', return_value=''), \
                patch.object(launcher, 'init_profile_store') as create, \
                patch.object(launcher, 'ProfileStore') as opened:
            self.assertFalse(window.open_existing())
            self.assertFalse(window.create_new())
            window.close()
            self.assertFalse(window.open_existing())
            self.assertFalse(window.create_new())
        create.assert_not_called()
        opened.assert_not_called()
        self.assertIsNone(window.selected_store)
        window.root.destroy.assert_called_once()
        self.assertEqual(self.path.read_bytes(), before)

    def test_open_valid_store_captures_absolute_unicode_path_and_explain(self):
        window = self.window()
        window.explain.set(True)
        before = self.path.read_bytes()
        with patch('tkinter.filedialog.askopenfilename', return_value=str(self.path)), \
                patch.object(launcher, 'init_profile_store') as create:
            self.assertTrue(window.open_existing())
        create.assert_not_called()
        self.assertEqual(window.selected_store.path, self.path.resolve())
        self.assertTrue(window.selected_explain)
        self.assertTrue(window.closed)
        self.assertEqual(self.path.read_bytes(), before)

    def test_invalid_or_missing_open_keeps_window_and_existing_bytes(self):
        wrong = self.directory / 'wrong.sqlite'
        wrong.write_bytes(b'not a profile store')
        missing = self.directory / 'missing.sqlite'
        window = self.window()
        with patch.object(launcher, 'init_profile_store') as create:
            for path in (missing, wrong, self.directory):
                with self.subTest(path=path), patch('tkinter.filedialog.askopenfilename', return_value=str(path)):
                    self.assertFalse(window.open_existing())
                    self.assertEqual(window.status.get(), launcher.OPEN_ERROR)
                    self.assertIsNone(window.selected_store)
                    self.assertFalse(window.closed)
        create.assert_not_called()
        self.assertFalse(missing.exists())
        self.assertEqual(wrong.read_bytes(), b'not a profile store')

    def test_creation_is_explicit_exclusive_and_returns_empty_valid_store(self):
        window = self.window()
        created = self.directory / '새 프로필.sqlite'
        with patch('tkinter.filedialog.asksaveasfilename', return_value=str(created)) as choose:
            self.assertTrue(window.create_new())
        self.assertFalse(choose.call_args.kwargs['confirmoverwrite'])
        self.assertEqual(window.selected_store.path, created.resolve())
        self.assertEqual(window.selected_store.list(), ())
        self.assertTrue(window.closed)

    def test_creation_never_overwrites_existing_files_or_creates_parent_folders(self):
        original = self.path.read_bytes()
        window = self.window()
        missing = self.directory / 'not created' / 'profiles.sqlite'
        with patch('tkinter.filedialog.asksaveasfilename', return_value=str(self.path)):
            self.assertFalse(window.create_new())
        self.assertEqual(window.status.get(), launcher.EXISTS_ERROR)
        self.assertEqual(self.path.read_bytes(), original)
        with patch('tkinter.filedialog.asksaveasfilename', return_value=str(missing)):
            self.assertFalse(window.create_new())
        self.assertFalse(missing.parent.exists())
        self.assertFalse(window.closed)
        self.assertIsNone(window.selected_store)

    def test_creation_preserves_a_broken_symlink_leaf(self):
        target = self.directory / 'not-created-target.sqlite'
        link = self.directory / 'chosen-link.sqlite'
        try:
            link.symlink_to(target)
        except (OSError, NotImplementedError):
            self.skipTest('Creating symlinks is unavailable')
        window = self.window()
        with patch('tkinter.filedialog.asksaveasfilename', return_value=str(link)), \
                patch.object(launcher, 'init_profile_store', wraps=init_profile_store) as create:
            self.assertFalse(window.create_new())
        create.assert_not_called()
        self.assertTrue(link.is_symlink())
        self.assertFalse(target.exists())
        self.assertFalse(window.closed)

    def test_dialog_failure_and_close_during_selection_do_not_open_or_create(self):
        window = self.window()
        new = self.directory / 'after-close.sqlite'
        with patch('tkinter.filedialog.askopenfilename', side_effect=RuntimeError('private path')):
            self.assertFalse(window.open_existing())
        self.assertEqual(window.status.get(), launcher.OPEN_ERROR)
        def close_then_select(**_kwargs):
            window.close()
            return str(new)
        with patch('tkinter.filedialog.asksaveasfilename', side_effect=close_then_select), \
                patch.object(launcher, 'init_profile_store') as create:
            self.assertFalse(window.create_new())
        create.assert_not_called()
        self.assertFalse(new.exists())

    def test_demo_creation_takes_explain_and_leaves_existing_store_alone(self):
        window = self.window()
        before = self.path.read_bytes()
        window.explain.set(True)
        with patch('tkinter.filedialog.askdirectory', return_value=str(self.directory)) as picker:
            self.assertTrue(window.create_demo())
        self.assertTrue(picker.call_args.kwargs['mustexist'])
        self.assertEqual(window.selected_store.path.parent.parent, self.directory.resolve())
        self.assertEqual(len(window.selected_store.list()), 2)
        self.assertTrue(window.closed and window.selected_explain)
        window.root.destroy.assert_called_once()
        self.assertEqual(before, self.path.read_bytes())

    def test_demo_cancel_or_closed_window_does_nothing(self):
        window = self.window()
        def close_then_choose(**_options):
            window.close()
            return str(self.directory)
        with patch.object(launcher, 'create_demo_store') as create, \
                patch('tkinter.filedialog.askdirectory', side_effect=['', str(self.directory)]) as picker:
            self.assertFalse(window.create_demo())
            self.assertFalse(window.closed)
            picker.side_effect = close_then_choose
            self.assertFalse(window.create_demo())
            self.assertFalse(window.create_demo())
            self.assertEqual(picker.call_count, 2)
        create.assert_not_called()
        self.assertIsNone(window.selected_store)

    def test_demo_failure_has_fixed_message_and_startup_recovers(self):
        window = self.window()
        with patch('tkinter.filedialog.askdirectory', side_effect=OSError('private')):
            self.assertFalse(window.create_demo())
        self.assertEqual(window.status.get(), launcher.DEMO_ERROR)
        with patch('tkinter.filedialog.askdirectory', return_value=str(self.directory)), \
                patch.object(launcher, 'create_demo_store', side_effect=OSError('private')):
            self.assertFalse(window.create_demo())
        self.assertEqual(window.status.get(), launcher.DEMO_ERROR)
        self.assertFalse(window.closed)
        self.assertIsNone(window.selected_store)
        with patch('tkinter.filedialog.askopenfilename', return_value=str(self.path)):
            self.assertTrue(window.open_existing())
        self.assertEqual(window.selected_store.path, self.path.resolve())

    def test_main_uses_explicit_existing_store_and_supports_frozen_external_jdbc(self):
        before = self.path.read_bytes()
        previous = Path.cwd()
        try:
            os.chdir(self.directory)
            for frozen, expected in ((False, ('sqlite', 'jdbc')), (True, ('sqlite', 'jdbc'))):
                with self.subTest(frozen=frozen), patch.object(sys, 'frozen', frozen, create=True), \
                        patch.object(launcher, 'launch_manager', return_value=0) as manager, \
                        patch.object(launcher, '_choose_store') as choose, \
                        patch.object(launcher, 'init_profile_store') as create:
                    self.assertEqual(launcher.main(['--profile-db', self.path.name, '--enable-query-explain']), 0)
                    self.assertEqual(manager.call_args.args[0].path, self.path.resolve())
                    self.assertEqual(manager.call_args.kwargs,
                                     {'enable_explain': True, 'supported_engines': expected})
                    choose.assert_not_called()
                    create.assert_not_called()
        finally:
            os.chdir(previous)
        self.assertEqual(self.path.read_bytes(), before)

    def test_main_no_arguments_honors_cancel_and_start_window_explain_choice(self):
        with patch.object(launcher, 'launch_manager', return_value=0) as manager, \
                patch.object(launcher, '_choose_store', return_value=(None, False)) as choose:
            self.assertEqual(launcher.main([]), 0)
            manager.assert_not_called()
            self.assertFalse(choose.call_args.kwargs['enable_explain'])
        with patch.object(sys, 'frozen', True, create=True), \
                patch.object(launcher, '_choose_store', return_value=(self.store, True)) as choose, \
                patch.object(launcher, 'launch_manager', return_value=0) as manager:
            self.assertEqual(launcher.main([]), 0)
            choose.assert_called_once_with(enable_explain=False, sqlite_only=False)
            manager.assert_called_once_with(self.store, enable_explain=True, supported_engines=('sqlite','jdbc'))

    def test_help_version_and_fixed_startup_errors_work_without_standard_streams(self):
        with patch.object(sys, 'stdin', None), patch.object(sys, 'stdout', None), \
                patch.object(sys, 'stderr', None), patch.object(launcher, '_show_message') as message, \
                patch.object(launcher, '_choose_store') as choose:
            self.assertEqual(launcher.main(['--help']), 0)
            self.assertIn('--profile-db', message.call_args.args[0])
            self.assertEqual(launcher.main(['--version']), 0)
            self.assertIn('DBNavi Studio', message.call_args.args[0])
            with patch.object(launcher, 'ProfileStore', side_effect=RuntimeError('private credential path')):
                self.assertEqual(launcher.main(['--profile-db', 'not-used']), 1)
            message.assert_called_with(launcher.STARTUP_ERROR, error=True)
            choose.assert_not_called()

    def test_help_uses_available_console_and_gui_falls_back_only_after_tk_failure(self):
        output = io.StringIO()
        with patch.object(sys, 'stdout', output), patch.object(launcher, '_show_message') as message:
            self.assertEqual(launcher.main(['--help']), 0)
        self.assertIn('--check-runtime', output.getvalue())
        message.assert_not_called()
        with patch('tkinter.Tk', side_effect=RuntimeError('private display')), \
                patch.object(launcher, '_native_message', return_value=True) as native:
            self.assertTrue(launcher._show_message(launcher.STARTUP_ERROR, error=True))
        native.assert_called_once_with(launcher.STARTUP_ERROR, error=True)

    def test_generic_cli_options_and_unrecognized_arguments_are_not_dispatched(self):
        with patch.object(launcher, 'ProfileStore') as store, \
                patch.object(launcher, '_choose_store') as choose, \
                patch.object(launcher, 'launch_manager') as manager, \
                patch.object(sys, 'stderr', io.StringIO()) as errors:
            for arguments in (['init-demo'], ['--engine', 'jdbc'], ['--private-secret'], ['--prof', 'ignored']):
                self.assertEqual(launcher.main(arguments), 2)
        self.assertNotIn('private-secret', errors.getvalue())
        store.assert_not_called()
        choose.assert_not_called()
        manager.assert_not_called()

    def test_runtime_diagnostic_is_lazy_separate_and_never_shows_dialogs(self):
        report = self.directory / 'runtime.json'
        checker = Mock(return_value=0)
        with patch.dict(sys.modules, {'dbnavi.studio_runtime_check': SimpleNamespace(check_runtime=checker)}), \
                patch.object(launcher, '_show_message') as message, \
                patch.object(launcher, '_choose_store') as choose, \
                patch.object(launcher, 'ProfileStore') as store, \
                patch.object(launcher, 'launch_manager') as manager:
            self.assertEqual(launcher.main(['--check-runtime', str(report)]), 0)
            checker.assert_called_once_with(report)
            message.assert_not_called()
            choose.assert_not_called()
            store.assert_not_called()
            manager.assert_not_called()

    def test_invalid_runtime_arguments_fail_before_gui_store_or_checker(self):
        checker = Mock(return_value=0)
        with patch.dict(sys.modules, {'dbnavi.studio_runtime_check': SimpleNamespace(check_runtime=checker)}), \
                patch.object(launcher, '_show_message') as message, \
                patch.object(launcher, '_choose_store') as choose, \
                patch.object(launcher, 'ProfileStore') as store, \
                patch.object(sys, 'stdin', None), patch.object(sys, 'stdout', None), patch.object(sys, 'stderr', None):
            for arguments in (['--check-runtime'], ['--check-runtime', 'r.json', '--profile-db', 'private'],
                              ['--check-runtime=r.json', '--help'], ['--check-runtime', 'r.json', '--version'],
                              ['--check-runtime', 'r.json', '--enable-query-explain'],
                              ['--check-runtime', 'r.json', '--unsupported']):
                with self.subTest(arguments=arguments):
                    self.assertEqual(launcher.main(arguments), 2)
            checker.assert_not_called()
            message.assert_not_called()
            choose.assert_not_called()
            store.assert_not_called()

    def test_unexpected_runtime_failure_is_fixed_and_noninteractive(self):
        checker = Mock(side_effect=RuntimeError('secret path'))
        with patch.dict(sys.modules, {'dbnavi.studio_runtime_check': SimpleNamespace(check_runtime=checker)}), \
                patch.object(launcher, '_show_message') as message, \
                patch.object(sys, 'stderr', io.StringIO()) as errors:
            self.assertEqual(launcher.main(['--check-runtime', 'report.json']), 1)
        message.assert_not_called()
        self.assertEqual(errors.getvalue().strip(), launcher.RUNTIME_ERROR)

    def test_jdbc_diagnostic_requires_explicit_pair_and_never_launches_normal_gui(self):
        checker=Mock(return_value=0)
        with patch.dict(sys.modules, {'dbnavi.studio_jdbc_runtime_check': SimpleNamespace(check_jdbc_runtime=checker)}), \
                patch.object(launcher, '_show_message') as message, \
                patch.object(launcher, '_choose_store') as choose, \
                patch.object(launcher, 'ProfileStore') as store, \
                patch.object(launcher, 'launch_manager') as manager, \
                patch.object(sys, 'stderr', io.StringIO()) as errors:
            pair=['--check-jdbc-runtime','report.json','--jdbc-check-config','fixture.json']
            self.assertEqual(launcher.main(pair),0)
            checker.assert_called_once_with(Path('report.json'),Path('fixture.json'))
            checker.reset_mock()
            for arguments in (pair[:2],pair[2:],pair+['--help'],pair+['--version'],
                              pair+['--profile-db','private'],pair+['--enable-query-explain'],
                              pair+['--check-runtime','other.json'],['--check-jdbc-runtime']):
                with self.subTest(arguments=arguments):
                    self.assertEqual(launcher.main(arguments),2)
            checker.assert_not_called()
            checker.side_effect=RuntimeError('secret fixture path')
            self.assertEqual(launcher.main(pair),1)
            self.assertNotIn('secret',errors.getvalue())
            for operation in (message,choose,store,manager):
                operation.assert_not_called()


class ScopedManagerTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name).resolve()
        self.path = self.directory / 'profiles.sqlite'
        init_profile_store(self.path)
        self.store = ProfileStore(self.path)
        self.sqlite = {'name': 'SQLite', 'engine': 'sqlite', 'db': str(self.directory / 'source.sqlite'),
                       'allow_tables': ['orders']}
        self.jdbc = {'name': 'PostgreSQL', 'engine': 'jdbc',
                     'jdbc_url': 'jdbc:postgresql://127.0.0.1:5432/dbnavi_test', 'user': 'dbnavi_reader',
                     'schema': 'dbnavi_demo', 'allow_tables': ['orders'],
                     'wire_jar': str(self.directory / 'wire.jar'), 'driver_jar': str(self.directory / 'driver.jar')}
        self.saved_jdbc = self.store.save(self.jdbc)
        try:
            import tkinter as tk
            self.interpreter = tk.Tcl()
        except (ImportError, RuntimeError):
            self.skipTest('Tkinter/Tcl is unavailable')
        except tk.TclError:
            self.skipTest('A Tcl interpreter is unavailable')
        manager = ProfileManager.__new__(ProfileManager)
        manager.root = Mock()
        manager.tk = tk
        manager.store = self.store
        manager.supported_engines = ('sqlite',)
        manager.enable_explain = False
        manager.selected = None
        manager.records = {}
        manager.workspace = None
        manager.busy = False
        manager.closed = False
        manager.poll_id = None
        manager._form_revision = 0
        manager._updating_form = False
        manager._prompting = False
        manager.variables = {name: tk.StringVar(master=self.interpreter) for name in FIELDS}
        manager.status = tk.StringVar(master=self.interpreter)
        manager.readiness = tk.StringVar(master=self.interpreter)
        manager.entries = {name: Mock() for name in FIELDS}
        manager.pick_buttons = {name: Mock() for name in ('db', 'wire_jar', 'driver_jar', 'audit_db')}
        manager.listbox = Mock()
        manager.listbox.selection.return_value = ()
        manager.listbox.get_children.return_value = ()
        for name in ('new_button', 'reload_button', 'save_button', 'revert_button', 'delete_button', 'test_button', 'open_button'):
            setattr(manager, name, Mock())
        manager._form_traces = [(variable, variable.trace_add('write', manager._changed))
                               for variable in manager.variables.values()]
        manager._reset_form()
        self.manager = manager

    def test_saved_jdbc_is_visible_unchanged_with_specific_disabled_scope(self):
        manager = self.manager
        before = self.path.read_bytes()
        manager.reload()
        self.assertEqual(manager.records[self.saved_jdbc.profile_id], self.saved_jdbc)
        manager._load(self.saved_jdbc)
        self.assertEqual(manager.variables['engine'].get(), 'jdbc')
        self.assertEqual(manager.status.get(), SQLITE_SCOPE_TEXT)
        for button in (manager.save_button, manager.delete_button, manager.test_button, manager.open_button):
            button.configure.assert_called_with(state='disabled')
        manager.new_button.configure.assert_called_with(state='normal')
        manager.entries['engine'].configure.assert_called_with(state='disabled')
        self.assertEqual(self.path.read_bytes(), before)

    def test_failed_reload_of_read_only_jdbc_row_leaves_a_clean_sqlite_form(self):
        manager = self.manager
        manager._load(self.saved_jdbc)
        with patch.object(self.store, 'list', side_effect=OSError('private path')), \
                patch('tkinter.messagebox.askyesno') as prompt:
            manager.reload()
            self.assertFalse(manager.records)
            self.assertIsNone(manager.selected)
            self.assertEqual(manager.variables['engine'].get(), 'sqlite')
            self.assertEqual(manager.variables['name'].get(), '')
            self.assertFalse(manager._has_edits())
            self.assertIn('SOURCE_UNAVAILABLE', manager.status.get())
            self.assertNotIn('private path', manager.status.get())
            manager.close()
            manager.root.destroy.assert_called_once()
            prompt.assert_not_called()
        self.assertEqual(self.store.current(self.saved_jdbc), self.saved_jdbc)

    def test_failed_reload_keeps_edited_input_without_a_stale_selection(self):
        manager = self.manager
        manager._load(self.store.save(self.sqlite))
        manager.variables['name'].set('Unfinished')
        with patch.object(self.store, 'list', side_effect=OSError()), \
                patch('tkinter.messagebox.askyesno', return_value=True):
            manager.reload()
        self.assertIsNone(manager.selected)
        self.assertTrue(manager._has_edits())
        self.assertEqual(manager.variables['name'].get(), 'Unfinished')
        manager.test_button.configure.assert_called_with(state='disabled')
        manager.open_button.configure.assert_called_with(state='disabled')

    def test_unsupported_draft_can_be_discarded_but_never_saved_or_connected(self):
        manager = self.manager
        manager.variables['engine'].set('jdbc')
        with patch('tkinter.messagebox.askyesno', side_effect=[False, True]) as prompt, \
                patch.object(self.store, 'save') as save, \
                patch('dbnavi.studio_connections.probe_profile') as probe:
            manager.save()
            manager.start(False)
            manager.new()
            self.assertEqual(manager.variables['engine'].get(), 'jdbc')
            manager.new()
            self.assertEqual(manager.variables['engine'].get(), 'sqlite')
            self.assertEqual(prompt.call_count, 2)
            save.assert_not_called()
            probe.assert_not_called()

    def test_unsupported_callbacks_and_engine_conversion_fail_before_store_or_source(self):
        manager = self.manager
        manager._load(self.saved_jdbc)
        before = self.path.read_bytes()
        with patch.object(manager, '_config') as config, patch.object(self.store, 'save') as save, \
                patch.object(self.store, 'current') as current, patch.object(self.store, 'delete') as delete, \
                patch('dbnavi.studio_connections.probe_profile') as probe, \
                patch('dbnavi.studio_connections.threading.Thread') as worker, \
                patch('tkinter.simpledialog.askstring') as password, \
                patch('tkinter.messagebox.askyesno') as confirmation:
            for engine in ('jdbc', 'sqlite'):
                manager.variables['engine'].set(engine)
                manager.save()
                manager.start(False)
                manager.start(True)
                manager.delete()
                self.assertEqual(manager.status.get(), SQLITE_SCOPE_TEXT)
            for operation in (config, save, current, delete, probe, worker, password, confirmation):
                operation.assert_not_called()
        self.assertEqual(self.path.read_bytes(), before)

    def test_new_sqlite_profile_can_be_saved_without_changing_existing_jdbc(self):
        manager = self.manager
        manager._load(self.saved_jdbc)
        manager.new()
        for field, value in self.sqlite.items():
            manager.variables[field].set(','.join(value) if field == 'allow_tables' else value)
        manager.save()
        self.assertEqual(manager.selected.config, self.sqlite)
        self.assertEqual(self.store.current(self.saved_jdbc), self.saved_jdbc)
        self.assertEqual(len(self.store.list()), 2)
        manager.save_button.configure.assert_called_with(state='normal')

    def test_tampered_new_engine_is_rejected_before_configuration_or_save(self):
        manager = self.manager
        manager.variables['engine'].set('jdbc')
        with patch.object(manager, '_config') as config, patch.object(self.store, 'save') as save:
            manager.save()
        config.assert_not_called()
        save.assert_not_called()
        self.assertEqual(manager.status.get(), SQLITE_SCOPE_TEXT)

    def test_source_manager_keeps_jdbc_available_and_requires_password(self):
        manager = self.manager
        manager.supported_engines = ('sqlite', 'jdbc')
        manager._load(self.saved_jdbc)
        for button in (manager.save_button, manager.delete_button, manager.test_button, manager.open_button):
            button.configure.assert_called_with(state='normal')
        with patch('tkinter.simpledialog.askstring', return_value=None) as password, \
                patch('dbnavi.studio_connections.threading.Thread') as worker:
            manager.start(True)
        password.assert_called_once()
        worker.assert_not_called()
        self.assertEqual(manager.status.get(), 'Connection cancelled.')

    def test_invalid_manager_scope_is_rejected_before_tk_initialization(self):
        with patch('tkinter.Tk') as root:
            for scope in ((), ('jdbc',), ('sqlite', 'sqlite'), ('unknown',), ['sqlite'], None):
                with self.subTest(scope=scope), self.assertRaises(NaviError):
                    launch_manager(self.store, supported_engines=scope)
        root.assert_not_called()


if __name__ == '__main__':
    unittest.main()
