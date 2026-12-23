"""Tcl-backed connection guidance and modal-intent guards; no desktop claim."""
from contextlib import ExitStack
from dataclasses import replace
from pathlib import Path
import queue
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from dbnavi.cli import init_demo
from dbnavi.core import NaviError
from dbnavi.studio_connections import FIELDS, ProfileManager, SQLITE_SCOPE_TEXT
from dbnavi.studio_profiles import ProfileStore, init_profile_store


class StudioConnectionReadinessTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name).resolve()
        self.source = self.directory / 'source 한글.sqlite'
        init_demo(self.source)
        self.path = self.directory / 'profiles.sqlite'
        init_profile_store(self.path)
        self.store = ProfileStore(self.path)
        self.wire = self.directory / 'wire 한글.jar'
        self.driver = self.directory / 'driver 한글.jar'
        self.java = self.directory / 'java 선택.exe'
        for path in (self.wire, self.driver, self.java):
            path.write_bytes(b'synthetic dependency; no real process is started')
        self.java.chmod(0o700)
        self.sqlite = self.store.save({'name': 'SQLite fixture', 'engine': 'sqlite',
            'allow_tables': ['orders'], 'db': str(self.source)})
        self.jdbc = self.store.save({'name': 'JDBC fixture', 'engine': 'jdbc',
            'allow_tables': ['orders'], 'jdbc_url': 'jdbc:postgresql://127.0.0.1:5432/dbnavi_test',
            'user': 'dbnavi_reader', 'schema': 'dbnavi_demo',
            'wire_jar': str(self.wire), 'driver_jar': str(self.driver)})
        try:
            import tkinter as tk
            self.interpreter = tk.Tcl()
        except (ImportError, RuntimeError):
            self.skipTest('Tkinter/Tcl is unavailable')
        except tk.TclError:
            self.skipTest('A Tcl interpreter is unavailable')
        self.tk = tk
        self.manager = self.make_manager()

    def make_manager(self):
        manager = ProfileManager.__new__(ProfileManager)
        manager.root = Mock()
        manager.root.after.return_value = 'after-connection-test'
        manager.tk, manager.ttk = self.tk, Mock()
        manager.store = self.store
        manager.enable_explain = False
        manager.supported_engines = ('sqlite', 'jdbc')
        manager.selected = None
        manager.records = {}
        manager.workspace = None
        manager.busy = False
        manager.closed = False
        manager._form_revision = 0
        manager._updating_form = False
        manager._prompting = False
        manager.completions = queue.Queue()
        manager.poll_id = None
        manager.variables = {name: self.tk.StringVar(master=self.interpreter) for name in FIELDS}
        manager.status = self.tk.StringVar(master=self.interpreter)
        manager.readiness = self.tk.StringVar(master=self.interpreter)
        manager.entries = {name: Mock() for name in FIELDS}
        manager.pick_buttons = {name: Mock() for name in
                                ('db', 'wire_jar', 'driver_jar', 'java_executable', 'audit_db')}
        manager.listbox = Mock()
        manager.listbox.selection.return_value = ()
        manager.listbox.get_children.return_value = ()
        for name in ('new_button', 'reload_button', 'save_button', 'revert_button', 'delete_button',
                     'test_button', 'open_button'):
            setattr(manager, name, Mock())
        manager._form_traces = [(variable, variable.trace_add('write', manager._changed))
                               for variable in manager.variables.values()]
        manager._reset_form()
        return manager

    def assert_connect_enabled(self, enabled):
        for button in (self.manager.test_button, self.manager.open_button):
            button.configure.assert_called_with(state='normal' if enabled else 'disabled')
        self.assertEqual(self.manager._readiness()[1], enabled)

    def test_new_valid_form_requires_save_and_explicit_connection(self):
        manager = self.manager
        self.assert_connect_enabled(False)
        manager.save_button.configure.assert_called_with(state='disabled')
        for field, value in self.sqlite.config.items():
            manager.variables[field].set(','.join(value) if field == 'allow_tables' else value)
        manager.save_button.configure.assert_called_with(state='normal')
        self.assert_connect_enabled(False)
        self.assertIn('save', manager.readiness.get().lower())
        with patch.object(self.store, 'current') as current, \
                patch('tkinter.simpledialog.askstring') as prompt, \
                patch('dbnavi.studio_connections.threading.Thread') as thread, \
                patch('dbnavi.studio_connections.probe_profile') as probe:
            manager.start(False)
            manager.start(True)
        for operation in (current, prompt, thread, probe):
            operation.assert_not_called()

    def test_saved_profile_edits_disable_connection_and_preserve_result_status(self):
        manager = self.manager
        manager._load(self.sqlite)
        manager.status.set('Connection test passed: sqlite · 1 visible tables.')
        self.assert_connect_enabled(True)
        original_revision = manager._form_revision
        for field, value in (('name', 'Changed name'), ('allow_tables', 'customers'),
                             ('db', str(self.directory / 'different.sqlite')),
                             ('audit_db', str(self.directory / 'audit.sqlite'))):
            with self.subTest(field=field):
                before = manager.variables[field].get()
                manager.variables[field].set(value)
                self.assert_connect_enabled(False)
                self.assertIn('Save edited settings', manager.readiness.get())
                manager.delete_button.configure.assert_called_with(state='normal')
                self.assertEqual(manager.status.get(), 'Connection test passed: sqlite · 1 visible tables.')
                manager.variables[field].set(before)
                self.assert_connect_enabled(True)
        self.assertGreater(manager._form_revision, original_revision)

    def test_new_reload_and_close_require_consent_for_new_or_saved_drafts(self):
        for action in ('new', 'reload', 'close'):
            for profile in (None, self.sqlite):
                with self.subTest(action=action, selected=profile is not None):
                    manager = self.make_manager()
                    if profile:
                        manager._load(profile)
                    manager.variables['allow_tables'].set('private-value,')
                    original = manager._values()
                    status = manager.status.get()
                    with patch('tkinter.messagebox.askyesno', side_effect=[False, True]) as prompt, \
                            patch.object(self.store, 'list', wraps=self.store.list) as listing, \
                            patch.object(self.store, 'save') as save:
                        getattr(manager, action)()
                        self.assertIs(manager.selected, profile)
                        self.assertEqual(manager._values(), original)
                        self.assertEqual(manager.status.get(), status)
                        manager.root.destroy.assert_not_called()
                        listing.assert_not_called()
                        getattr(manager, action)()
                        self.assertEqual(prompt.call_count, 2)
                        self.assertNotIn('private-value', str(prompt.call_args_list))
                        self.assertEqual(listing.call_count, int(action == 'reload'))
                        save.assert_not_called()
                    if action == 'close':
                        manager.root.destroy.assert_called_once()
                        self.assertFalse(manager._form_traces)
                    else:
                        self.assertFalse(manager.closed)
                        self.assertIsNone(manager.selected)
                        self.assertFalse(manager._has_edits())

    def test_cancel_switch_keeps_draft_and_restores_selection_or_empty_list(self):
        for profile in (None, self.sqlite):
            with self.subTest(selected=profile is not None):
                manager = self.make_manager()
                manager.reload()
                if profile:
                    manager._load(profile)
                manager.variables['db'].set('unfinished')
                manager.listbox.selection.return_value = (self.jdbc.profile_id,)
                with patch('tkinter.messagebox.askyesno', side_effect=[False, True]) as prompt:
                    manager._select()
                    self.assertIs(manager.selected, profile)
                    self.assertEqual(manager.variables['db'].get(), 'unfinished')
                    if profile:
                        manager.listbox.selection_set.assert_called_with(profile.profile_id)
                        manager.listbox.focus.assert_called_with(profile.profile_id)
                    else:
                        manager.listbox.selection_remove.assert_called_with(self.jdbc.profile_id)
                    manager._select()
                    self.assertEqual(manager.selected, self.jdbc)
                    self.assertFalse(manager._has_edits())
                    self.assertEqual(prompt.call_count, 2)

    def test_dialog_failure_or_newer_selection_never_discards_a_draft(self):
        manager = self.manager
        manager.reload()
        manager._load(self.sqlite)
        manager.variables['db'].set('unfinished')
        manager.listbox.selection.return_value = (self.jdbc.profile_id,)
        def change_selection(*args, **kwargs):
            manager.listbox.selection.return_value = ()
            manager.new()
            manager.reload()
            manager.close()
            manager.save()
            return True
        with patch('tkinter.messagebox.askyesno', side_effect=change_selection) as confirm:
            manager._select()
            confirm.assert_called_once()
        with patch('tkinter.messagebox.askyesno', side_effect=RuntimeError('private-error')):
            manager.close()
        self.assertNotIn('private-error', manager.status.get())
        self.assertFalse(manager._prompting)
        self.assertFalse(manager.closed)
        self.assertIs(manager.selected, self.sqlite)
        self.assertEqual(manager.variables['db'].get(), 'unfinished')
        manager.root.destroy.assert_not_called()

    def test_untouched_restored_and_saved_forms_do_not_prompt(self):
        manager = self.manager
        with patch('tkinter.messagebox.askyesno') as prompt:
            manager.new()
            manager.reload()
            manager._load(self.jdbc)
            manager.variables['name'].set('Transient')
            manager.variables['name'].set(self.jdbc.config['name'])
            manager.new()
            manager._load(self.sqlite)
            manager.variables['name'].set('Renamed')
            manager.save()
            self.assertEqual(manager.selected.revision, 2)
            self.assertFalse(manager._has_edits())
            manager.close()
            self.assertTrue(manager.closed)
            prompt.assert_not_called()

    def test_inactive_and_whitespace_edits_are_protected_without_changing_readiness(self):
        manager = self.manager
        manager._load(self.sqlite)
        manager.variables['db'].set('  ' + str(self.source))
        self.assertTrue(manager._has_edits())
        manager.variables['db'].set(str(self.source))
        self.assertFalse(manager._has_edits())
        manager.variables['engine'].set('jdbc')
        manager.variables['jdbc_url'].set('incomplete')
        manager.variables['engine'].set('sqlite')
        self.assertTrue(manager._has_edits())
        self.assert_connect_enabled(True)
        with patch('tkinter.messagebox.askyesno', return_value=False) as prompt:
            manager.reload()
            prompt.assert_called_once()
        self.assertEqual(manager.variables['jdbc_url'].get(), 'incomplete')

    def test_revert_restores_saved_fields_without_saving_or_connecting(self):
        manager = self.manager
        with patch.object(self.store, 'save') as save, patch.object(self.store, 'delete') as delete, \
                patch('tkinter.simpledialog.askstring') as password, \
                patch('dbnavi.studio_connections.threading.Thread') as thread, \
                patch('dbnavi.studio_connections.probe_profile') as probe:
            for profile in (self.sqlite, self.jdbc):
                with self.subTest(engine=profile.config['engine']):
                    manager._load(profile)
                    original = manager._values()
                    manager.revert_button.configure.assert_called_with(state='disabled')
                    manager.variables['name'].set('Unsaved name')
                    manager.revert_button.configure.assert_called_with(state='normal')
                    self.assertIn('Unsaved edits', manager.readiness.get())
                    self.assert_connect_enabled(False)
                    manager.variables['allow_tables'].set('orders,orders')
                    manager.variables['audit_db'].set('private-secret')
                    manager.save_button.configure.assert_called_with(state='disabled')
                    manager.revert_button.configure.assert_called_with(state='normal')
                    self.assertTrue(manager._has_edits())
                    with patch('tkinter.messagebox.askyesno', return_value=True) as confirm:
                        manager.revert()
                    confirm.assert_called_once()
                    self.assertEqual(confirm.call_args.kwargs['default'], 'no')
                    self.assertIs(confirm.call_args.kwargs['parent'], manager.root)
                    self.assertNotIn('private-secret', str(confirm.call_args))
                    self.assertNotIn('private-secret', manager.status.get())
                    self.assertIn('restored', manager.status.get().lower())
                    self.assertNotIn('Unsaved edits', manager.readiness.get())
                    self.assertEqual(manager.selected, profile)
                    self.assertEqual(manager._values(), original)
                    self.assertFalse(manager._has_edits())
                    manager.revert_button.configure.assert_called_with(state='disabled')
                    self.assert_connect_enabled(True)
        for operation in (save, delete, password, thread, probe, manager.root.after):
            operation.assert_not_called()

    def test_revert_requires_explicit_yes_and_blocks_reentry(self):
        manager = self.manager
        manager._load(self.sqlite)
        manager.variables['name'].set('Local draft')
        manager.status.set('Prior connection result')
        draft = manager._values()
        for answer in (False, None, 'yes', 1):
            with self.subTest(answer=answer):
                def decline(*_args, **_kwargs):
                    self.assertTrue(manager._prompting)
                    manager.revert_button.configure.assert_called_with(state='disabled')
                    manager.revert()
                    return answer
                with patch('tkinter.messagebox.askyesno', side_effect=decline) as confirm:
                    manager.revert()
                confirm.assert_called_once()
                self.assertFalse(manager._prompting)
                self.assertIs(manager.selected, self.sqlite)
                self.assertEqual(manager._values(), draft)
                self.assertEqual(manager.status.get(), 'Prior connection result')
                manager.revert_button.configure.assert_called_with(state='normal')
                self.assert_connect_enabled(False)

    def test_revert_preserves_draft_after_external_revision_or_deletion(self):
        manager = self.manager
        for profile in (self.sqlite, self.jdbc):
            with self.subTest(engine=profile.config['engine']):
                manager._load(profile)
                manager.variables['name'].set('Local draft')
                draft = manager._values()
                def revise(*_args, **_kwargs):
                    if profile is self.sqlite:
                        self.store.save(profile.config, profile)  # Identical fields, newer revision.
                    else:
                        self.store.delete(profile)
                    return True
                with patch('tkinter.messagebox.askyesno', side_effect=revise) as confirm:
                    manager.revert()
                confirm.assert_called_once()
                self.assertEqual(manager._values(), draft)
                self.assertIs(manager.selected, profile)
                self.assertIn('reload', manager.status.get().lower())
                self.assert_connect_enabled(False)
        self.assertEqual(self.store.list(), (replace(self.sqlite, revision=self.sqlite.revision + 1),))

    def test_revert_discards_confirmation_after_modal_context_drift(self):
        for change in ('edit_restore', 'selection', 'scope'):
            with self.subTest(change=change):
                manager = self.make_manager()
                manager._load(self.jdbc)
                manager.variables['name'].set('Local draft')
                draft = manager._values()
                other = replace(self.jdbc)
                def mutate(*_args, **_kwargs):
                    if change == 'edit_restore':
                        manager.variables['name'].set('Temporary edit')
                        manager.variables['name'].set(draft['name'])
                    elif change == 'selection':
                        manager.selected = other
                    else:
                        manager.supported_engines = ('sqlite',)
                    manager.status.set('Newer lifecycle status')
                    return True
                with patch('tkinter.messagebox.askyesno', side_effect=mutate) as confirm:
                    manager.revert()
                confirm.assert_called_once()
                self.assertFalse(manager._prompting)
                self.assertIs(manager.selected, other if change == 'selection' else self.jdbc)
                self.assertEqual(manager._values(), draft)
                self.assertEqual(manager.status.get(), 'Newer lifecycle status')

    def test_revert_ignores_unchanged_unsupported_and_blocked_forms(self):
        with patch('tkinter.messagebox.askyesno') as confirm:
            self.manager.variables['name'].set('New draft')
            self.manager.revert_button.configure.assert_called_with(state='disabled')
            self.manager.revert()
            self.assertEqual(self.manager.variables['name'].get(), 'New draft')
            self.manager._load(self.sqlite)
            self.manager.revert()
            for field, value in (('busy', True), ('closed', True), ('workspace', object()),
                                 ('_prompting', True), ('supported_engines', ('sqlite',))):
                with self.subTest(field=field):
                    manager = self.make_manager()
                    manager._load(self.jdbc)
                    manager.variables['name'].set('Local draft')
                    setattr(manager, field, value)
                    manager._controls()
                    manager.revert_button.configure.assert_called_with(state='disabled')
                    manager.revert()
                    self.assertEqual(manager.variables['name'].get(), 'Local draft')
            confirm.assert_not_called()

    def test_field_guidance_prevents_save_password_and_worker_for_invalid_inputs(self):
        manager = self.manager
        cases = ((self.sqlite, 'name', '', 'name'),
                 (self.sqlite, 'name', 'bad\x00name', 'name'),
                 (self.sqlite, 'allow_tables', '', 'table'),
                 (self.sqlite, 'allow_tables', 'orders,orders', 'table'),
                 (self.sqlite, 'db', 'relative.sqlite', 'sqlite'),
                 (self.sqlite, 'audit_db', 'relative.sqlite', 'audit'),
                 (self.jdbc, 'jdbc_url', 'jdbc:postgresql://example.org:5432/db', 'jdbc'),
                 (self.jdbc, 'user', 'reader;private-secret', 'user'),
                 (self.jdbc, 'schema', 'pg_catalog', 'schema'),
                 (self.jdbc, 'wire_jar', '', 'wire'),
                 (self.jdbc, 'driver_jar', 'relative.jar', 'driver'),
                 (self.jdbc, 'java_executable', 'relative.exe', 'java'))
        with patch.object(self.store, 'save') as save, patch.object(self.store, 'current') as current, \
                patch('tkinter.simpledialog.askstring') as prompt, \
                patch('dbnavi.studio_connections.threading.Thread') as thread, \
                patch('dbnavi.studio_connections.probe_profile') as probe:
            for profile, field, value, hint in cases:
                with self.subTest(field=field, value=value):
                    manager._load(profile)
                    manager.variables[field].set(value)
                    self.assert_connect_enabled(False)
                    manager.save_button.configure.assert_called_with(state='disabled')
                    self.assertIn(hint, manager.readiness.get().lower())
                    manager.save()
                    manager.start(False)
                    manager.start(True)
                    self.assertIn(hint, manager.status.get().lower())
                    self.assertNotIn('private-secret', manager.status.get())
                    self.assertNotIn('SQL, bind', manager.status.get())
        for operation in (save, current, prompt, thread, probe):
            operation.assert_not_called()

    def test_typing_and_readiness_have_no_filesystem_store_or_dispatch_io(self):
        manager = self.manager
        operations = []
        with ExitStack() as guards:
            for target in ('pathlib.Path.resolve', 'pathlib.Path.stat',
                           'dbnavi.studio_profiles.sqlite3.connect',
                           'dbnavi.studio_connections.probe_profile',
                           'dbnavi.studio_connections.threading.Thread',
                           'dbnavi.studio_profiles.SQLiteAdapter',
                           'dbnavi.studio_profiles.JdbcService',
                           'dbnavi.wire.subprocess.run', 'dbnavi.wire.subprocess.Popen'):
                operations.append(guards.enter_context(patch(target,
                    side_effect=AssertionError('Readiness must not perform I/O'))))
            for method in ('current', 'list', 'save', 'delete', 'separate'):
                operations.append(guards.enter_context(patch.object(self.store, method,
                    side_effect=AssertionError('Readiness must not access the profile store'))))
            for profile in (self.sqlite, self.jdbc):
                manager._load(profile)
                manager.status.set('Existing result and error remain visible.')
                for field in FIELDS:
                    old = manager.variables[field].get()
                    manager.variables[field].set('invalid private-secret')
                    manager._controls()
                    manager.variables[field].set(old)
                self.assert_connect_enabled(True)
                self.assertEqual(manager.status.get(), 'Existing result and error remain visible.')
        for operation in operations:
            operation.assert_not_called()
        manager.root.after.assert_not_called()

    def test_optional_java_legacy_path_and_inactive_values_preserve_saved_readiness(self):
        manager = self.manager
        manager._load(self.jdbc)
        self.assertEqual(manager.variables['java_executable'].get(), '')
        self.assert_connect_enabled(True)
        manager.variables['db'].set('inactive invalid SQLite path')
        self.assert_connect_enabled(True)
        manager.variables['java_executable'].set(str(self.java))
        self.assert_connect_enabled(False)
        manager.save()
        self.assert_connect_enabled(True)
        self.assertEqual(manager.selected.config['java_executable'], str(self.java))
        self.assertNotIn('password', manager.selected.config)
        manager.variables['java_executable'].set('')
        self.assert_connect_enabled(False)
        manager.save()
        self.assert_connect_enabled(True)
        self.assertNotIn('java_executable', manager.selected.config)
        manager._load(self.sqlite)
        for field in ('jdbc_url', 'user', 'schema', 'wire_jar', 'driver_jar', 'java_executable'):
            manager.variables[field].set('inactive invalid JDBC input')
        self.assert_connect_enabled(True)

    def test_blocked_lifecycle_and_engine_scope_never_prompt_or_schedule(self):
        manager = self.manager
        with patch('tkinter.simpledialog.askstring') as prompt, \
                patch('dbnavi.studio_connections.threading.Thread') as thread:
            for field, value in (('busy', True), ('closed', True), ('workspace', object()),
                                 ('_prompting', True)):
                manager._load(self.jdbc)
                previous = getattr(manager, field)
                setattr(manager, field, value)
                manager._controls()
                self.assert_connect_enabled(False)
                manager.start(False)
                manager.start(True)
                setattr(manager, field, previous)
            manager._load(self.jdbc)
            manager.supported_engines = ('sqlite',)
            manager._controls()
            self.assert_connect_enabled(False)
            manager.start(True)
            self.assertEqual(manager.status.get(), SQLITE_SCOPE_TEXT)
            manager.new()
            manager.start(False)
        prompt.assert_not_called()
        thread.assert_not_called()

    def test_cancelled_or_empty_password_restores_controls_without_dispatch(self):
        manager = self.manager
        for answer in (None, ''):
            with self.subTest(answer=answer):
                manager._load(self.jdbc)
                with patch('tkinter.simpledialog.askstring', return_value=answer) as prompt, \
                        patch('dbnavi.studio_connections.threading.Thread') as thread, \
                        patch('dbnavi.studio_connections.probe_profile') as probe:
                    manager.start(True)
                prompt.assert_called_once()
                thread.assert_not_called()
                probe.assert_not_called()
                self.assertFalse(manager.busy)
                self.assertFalse(manager._prompting)
                self.assert_connect_enabled(True)
                self.assertNotIn('password', manager.selected.config)

    def test_password_modal_field_edit_and_edit_then_restore_never_authorize_worker(self):
        manager = self.manager
        for restore in (False, True):
            with self.subTest(restore=restore):
                manager._load(self.jdbc)
                def prompt_edit(*_args, **_kwargs):
                    previous = manager.variables['name'].get()
                    manager.variables['name'].set('Edited during password prompt')
                    if restore:
                        manager.variables['name'].set(previous)
                    return 'private-secret'
                with patch('tkinter.simpledialog.askstring', side_effect=prompt_edit), \
                        patch('dbnavi.studio_connections.threading.Thread') as thread, \
                        patch('dbnavi.studio_connections.probe_profile') as probe:
                    manager.start(True)
                thread.assert_not_called()
                probe.assert_not_called()
                self.assertFalse(manager.busy)
                self.assertFalse(manager._prompting)
                self.assertNotIn('private-secret', manager.status.get())

    def test_password_modal_selection_scope_and_lifecycle_drift_block_dispatch(self):
        for field, value in (('selected', self.sqlite), ('selected', replace(self.jdbc)),
                             ('supported_engines', ('sqlite',)), ('closed', True),
                             ('workspace', object()), ('busy', True)):
            with self.subTest(field=field, value_type=type(value).__name__):
                manager = self.make_manager()
                manager._load(self.jdbc)
                def prompt_edit(*_args, **_kwargs):
                    setattr(manager, field, value)
                    return 'private-secret'
                with patch('tkinter.simpledialog.askstring', side_effect=prompt_edit), \
                        patch('dbnavi.studio_connections.threading.Thread') as thread, \
                        patch('dbnavi.studio_connections.probe_profile') as probe:
                    manager.start(True)
                thread.assert_not_called()
                probe.assert_not_called()
                self.assertFalse(manager._prompting)
                self.assertNotIn('private-secret', manager.status.get())

    def test_profile_revision_is_rechecked_after_password_prompt(self):
        manager = self.manager
        manager._load(self.jdbc)
        def revise(*_args, **_kwargs):
            self.store.save({**self.jdbc.config, 'name': 'Other editor revision'}, self.jdbc)
            return 'private-secret'
        with patch('tkinter.simpledialog.askstring', side_effect=revise), \
                patch('dbnavi.studio_connections.threading.Thread') as thread, \
                patch('dbnavi.studio_connections.probe_profile') as probe:
            manager.start(True)
        thread.assert_not_called()
        probe.assert_not_called()
        self.assertFalse(manager.busy)
        self.assertFalse(manager._prompting)
        self.assertTrue(manager.status.get().startswith('SQL_DENIED'), manager.status.get())
        self.assertNotIn('private-secret', manager.status.get())

    def test_reentrant_start_is_blocked_and_valid_outer_request_schedules_once(self):
        manager = self.manager
        manager._load(self.jdbc)
        client = SimpleNamespace(dialect='postgresql', objects=(object(),))
        def prompt_reenter(*_args, **_kwargs):
            self.assertTrue(manager._prompting)
            self.assert_connect_enabled(False)
            manager.start(False)
            return 'private-secret'
        with patch('tkinter.simpledialog.askstring', side_effect=prompt_reenter) as prompt, \
                patch('dbnavi.studio_connections.threading.Thread') as thread, \
                patch('dbnavi.studio_connections.probe_profile', return_value=client) as probe:
            manager.start(False)
            prompt.assert_called_once()
            thread.assert_called_once()
            thread.return_value.start.assert_called_once()
            probe.assert_not_called()
            self.assertTrue(manager.busy)
            thread.call_args.kwargs['target']()
            probe.assert_called_once_with(self.store, self.jdbc, 'private-secret', enable_explain=False)
            manager._poll()
        self.assertFalse(manager.busy)
        self.assertFalse(manager._prompting)
        self.assert_connect_enabled(True)
        self.assertEqual(manager.status.get(), 'Connection test passed: postgresql · 1 visible tables.')
        self.assertNotIn(b'private-secret', self.path.read_bytes())

    def test_failed_worker_uses_fixed_profile_guidance_and_keeps_readiness_separate(self):
        manager = self.manager
        for error in (NaviError('INVALID_ARGUMENT', 'private-secret SQL and path'),
                      NaviError('SOURCE_UNAVAILABLE', 'private-secret java stderr'),
                      NaviError('QUERY_TIMEOUT', 'private-secret password'),
                      NaviError('SQL_DENIED', 'private-secret access detail'),
                      RuntimeError('private-secret runtime detail')):
            with self.subTest(code=getattr(error, 'code', None)):
                manager._load(self.jdbc)
                with patch('tkinter.simpledialog.askstring', return_value='private-secret'), \
                        patch('dbnavi.studio_connections.threading.Thread') as thread, \
                        patch('dbnavi.studio_connections.probe_profile', side_effect=error):
                    manager.start(False)
                    thread.call_args.kwargs['target']()
                    manager._poll()
                visible_error = manager.status.get()
                self.assertNotIn('private-secret', visible_error)
                self.assertNotIn('SQL, bind', visible_error)
                manager._controls()
                self.assertEqual(manager.status.get(), visible_error)
                self.assert_connect_enabled(True)

    def test_password_prompt_exception_is_private_and_restores_ready_controls(self):
        manager = self.manager
        manager._load(self.jdbc)
        with patch('tkinter.simpledialog.askstring', side_effect=RuntimeError('private-secret dialog path')), \
                patch('dbnavi.studio_connections.threading.Thread') as thread:
            manager.start(True)
        thread.assert_not_called()
        self.assertFalse(manager.busy)
        self.assertFalse(manager._prompting)
        self.assert_connect_enabled(True)
        self.assertNotIn('private-secret', manager.status.get())

    def test_delete_modal_selection_drift_cannot_delete_another_profile(self):
        manager = self.manager
        manager._load(self.sqlite)
        before = self.path.read_bytes()
        def select_other(*_args, **_kwargs):
            manager.selected = self.jdbc
            return True
        with patch('tkinter.messagebox.askyesno', side_effect=select_other), \
                patch.object(self.store, 'delete') as delete:
            manager.delete()
        delete.assert_not_called()
        self.assertEqual(self.path.read_bytes(), before)

    def test_dialog_exception_after_context_change_preserves_newer_lifecycle_status(self):
        for action in ('start', 'delete'):
            for field, value in (('selected', self.sqlite), ('busy', True), ('closed', True),
                                 ('workspace', object()), ('form_name', 'Updated draft name')):
                with self.subTest(action=action, field=field):
                    manager = self.make_manager()
                    manager._load(self.jdbc)
                    def fail_after_change(*_args, **_kwargs):
                        if field == 'form_name':
                            manager.variables['name'].set(value)
                        else:
                            setattr(manager, field, value)
                        manager.status.set('Newer lifecycle status')
                        raise RuntimeError('private-secret from a closed dialog')
                    target = 'tkinter.simpledialog.askstring' if action == 'start' else 'tkinter.messagebox.askyesno'
                    with patch(target, side_effect=fail_after_change), \
                            patch('dbnavi.studio_connections.threading.Thread') as thread, \
                            patch.object(self.store, 'delete') as delete:
                        manager.start(True) if action == 'start' else manager.delete()
                    thread.assert_not_called()
                    delete.assert_not_called()
                    self.assertEqual(manager.status.get(), 'Newer lifecycle status')
                    if field == 'form_name':
                        self.assertEqual(manager.variables['name'].get(), value)
                    else:
                        self.assertIs(getattr(manager, field), value)
                    self.assertFalse(manager._prompting)

    def test_delete_cancel_edit_restore_and_stale_revision_never_delete(self):
        manager = self.manager
        for mode in ('cancel', 'edit_restore', 'revision'):
            with self.subTest(mode=mode):
                manager._load(self.sqlite)
                def confirmation(*_args, **_kwargs):
                    if mode == 'edit_restore':
                        old = manager.variables['name'].get()
                        manager.variables['name'].set('Transient edit')
                        manager.variables['name'].set(old)
                    elif mode == 'revision':
                        self.store.save({**self.sqlite.config, 'name': 'New stored revision'}, self.sqlite)
                    return mode != 'cancel'
                with patch('tkinter.messagebox.askyesno', side_effect=confirmation), \
                        patch.object(self.store, 'delete') as delete:
                    manager.delete()
                delete.assert_not_called()
                self.assertFalse(manager._prompting)
                self.assertEqual(len(self.store.list()), 2)

    def test_delete_of_saved_profile_remains_available_for_an_invalid_draft(self):
        manager = self.manager
        manager._load(self.sqlite)
        source_before = self.source.read_bytes()
        manager.variables['name'].set('')
        manager.delete_button.configure.assert_called_with(state='normal')
        manager.save_button.configure.assert_called_with(state='disabled')
        self.assert_connect_enabled(False)
        with patch('tkinter.messagebox.askyesno', return_value=True) as confirm:
            manager.delete()
        confirm.assert_called_once()
        self.assertEqual(confirm.call_args.kwargs['default'], 'no')
        self.assertIn('unsaved', confirm.call_args.args[1])
        self.assertEqual(self.store.list(), (self.jdbc,))
        self.assertEqual(self.source.read_bytes(), source_before)
        self.assertIsNone(manager.selected)

    def test_poll_registration_failure_never_starts_an_untracked_worker(self):
        manager = self.manager
        manager._load(self.sqlite)
        manager.root.after.side_effect = RuntimeError('private-secret callback registration')
        with patch('dbnavi.studio_connections.threading.Thread') as thread, \
                patch('dbnavi.studio_connections.probe_profile') as probe:
            manager.start(False)
        thread.assert_called_once()
        thread.return_value.start.assert_not_called()
        probe.assert_not_called()
        manager.root.after_cancel.assert_not_called()
        self.assertFalse(manager.busy)
        self.assertIsNone(manager.poll_id)
        self.assertTrue(manager.completions.empty())
        self.assert_connect_enabled(True)
        self.assertNotIn('private-secret', manager.status.get())

    def test_thread_start_failure_cancels_exact_registered_poll_and_restores_state(self):
        manager = self.manager
        manager._load(self.sqlite)
        with patch('dbnavi.studio_connections.threading.Thread') as thread, \
                patch('dbnavi.studio_connections.probe_profile') as probe:
            thread.return_value.start.side_effect = RuntimeError('private-secret worker start')
            manager.start(False)
        manager.root.after.assert_called_once_with(40, manager._poll)
        thread.return_value.start.assert_called_once()
        manager.root.after_cancel.assert_called_once_with('after-connection-test')
        probe.assert_not_called()
        self.assertFalse(manager.busy)
        self.assertIsNone(manager.poll_id)
        self.assertTrue(manager.completions.empty())
        self.assert_connect_enabled(True)
        self.assertNotIn('private-secret', manager.status.get())

        manager.root.after.return_value = 'retry-poll'
        client = SimpleNamespace(dialect='sqlite', objects=(object(),))
        with patch('dbnavi.studio_connections.threading.Thread') as retry_thread, \
                patch('dbnavi.studio_connections.probe_profile', return_value=client) as retry_probe:
            manager.start(False)
            retry_thread.assert_called_once()
            retry_thread.return_value.start.assert_called_once()
            self.assertEqual(manager.poll_id, 'retry-poll')
            retry_thread.call_args.kwargs['target']()
            manager._poll()
        retry_probe.assert_called_once_with(self.store, self.sqlite, None, enable_explain=False)
        self.assertFalse(manager.busy)
        self.assertIsNone(manager.poll_id)
        self.assertTrue(manager.completions.empty())
        self.assertEqual(manager.status.get(), 'Connection test passed: sqlite · 1 visible tables.')
        manager.root.after_cancel.assert_called_once_with('after-connection-test')

    def test_demo_test_open_disconnect_cycles_use_fresh_sqlite_clients(self):
        from dbnavi.studio_demo import create_demo_store

        manager = self.manager
        manager.store = create_demo_store(self.directory)
        manager.reload()
        sales, inventory = manager.store.list()
        clients = []

        def complete(open_workspace):
            # Keep Tcl on this thread. The normal worker still probes the actual
            # profile store and SQLite source, then delivers through the queue.
            with patch('dbnavi.studio_connections.threading.Thread') as thread:
                manager.start(open_workspace)
                thread.return_value.start.assert_called_once()
                thread.call_args.kwargs['target']()
            manager._poll()
            self.assertFalse(manager.busy)
            self.assertTrue(manager.completions.empty())

        with patch('tkinter.Toplevel'), patch('dbnavi.studio_connections.StudioApp') as app:
            for profile in (sales, inventory, sales):
                manager.listbox.selection.return_value = (profile.profile_id,)
                manager._select()
                self.assert_connect_enabled(True)
                complete(False)
                self.assertIn('Connection test passed', manager.status.get())
                self.assertIsNone(manager.workspace)
                complete(True)
                self.assertIsNotNone(manager.workspace)
                self.assertEqual(app.call_args.kwargs['profile_name'], profile.config['name'])
                client = app.call_args.args[1]
                self.assertNotIn(client, clients)
                clients.append(client)
                self.assertEqual([o.name for o in client.objects], profile.config['allow_tables'])
                self.assert_connect_enabled(False)
                app.call_args.kwargs['on_close']()
                self.assertIsNone(manager.workspace)
                self.assert_connect_enabled(True)
        self.assertEqual(app.call_count, 3)

    def test_completion_poll_is_registered_before_worker_start(self):
        manager = self.manager
        manager._load(self.sqlite)
        events = []
        def register_poll(milliseconds, callback):
            self.assertEqual(milliseconds, 40)
            self.assertEqual(callback, manager._poll)
            self.assertTrue(manager.busy)
            events.append('poll registered')
            return 'ordered-poll'
        def start_worker():
            self.assertEqual(manager.poll_id, 'ordered-poll')
            events.append('worker started')
        manager.root.after.side_effect = register_poll
        with patch('dbnavi.studio_connections.threading.Thread') as thread, \
                patch('dbnavi.studio_connections.probe_profile') as probe:
            thread.return_value.start.side_effect = start_worker
            manager.start(False)
        self.assertEqual(events, ['poll registered', 'worker started'])
        thread.assert_called_once()
        thread.return_value.start.assert_called_once()
        probe.assert_not_called()
        manager.root.after_cancel.assert_not_called()
        self.assertTrue(manager.busy)
        self.assertEqual(manager.poll_id, 'ordered-poll')


if __name__ == '__main__':
    unittest.main()
