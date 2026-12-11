"""Profile file selection edits only the unchanged, eligible draft form."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from dbnavi.studio_connections import FIELDS, FILE_PICKER_ERROR, ProfileManager
from dbnavi.studio_profiles import Profile, ProfileStore, init_profile_store


class ProfilePickerTests(unittest.TestCase):
    def setUp(self):
        temporary=tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory=Path(temporary.name)/'한글 선택 폴더'
        self.directory.mkdir()
        self.paths={name:self.directory/filename for name,filename in (
            ('db','source 한글.sqlite'),('audit_db','audit 한글.sqlite'),
            ('wire_jar','wire 한글.jar'),('driver_jar','driver 한글.jar'),('java_executable','java 한글.exe'))}
        for name,path in self.paths.items():
            path.write_bytes(('synthetic '+name).encode('utf-8'))
        self.profile_path=self.directory/'profiles.sqlite'
        init_profile_store(self.profile_path)
        self.store=ProfileStore(self.profile_path)
        self.original_files={path:path.read_bytes() for path in (*self.paths.values(),self.profile_path)}
        try:
            import tkinter as tk
            self.interpreter=tk.Tcl()
        except (ImportError,RuntimeError):
            self.skipTest('Tkinter/Tcl is unavailable')
        except tk.TclError:
            self.skipTest('A Tcl interpreter is unavailable')
        self.tk=tk
        self.operations=[]
        for target in ('dbnavi.studio_connections.probe_profile',
                       'dbnavi.studio_connections.threading.Thread',
                       'dbnavi.studio_profiles.SQLiteAdapter',
                       'dbnavi.studio_profiles.JdbcService',
                       'dbnavi.llm.LocalChatModel.complete',
                       'dbnavi.wire.subprocess.run'):
            guard=patch(target,side_effect=AssertionError('Picker must not dispatch'))
            self.operations.append(guard.start())
            self.addCleanup(guard.stop)
        for method in ('save','delete','current','list'):
            guard=patch.object(self.store,method,side_effect=AssertionError('Picker must not access the store'))
            self.operations.append(guard.start())
            self.addCleanup(guard.stop)
        self.addCleanup(self.assert_no_dispatch_or_writes)

    def assert_no_dispatch_or_writes(self):
        for operation in self.operations:
            operation.assert_not_called()
        self.assertEqual({path:path.read_bytes() for path in self.original_files},self.original_files)
        self.assertEqual(set(self.directory.iterdir()),set(self.original_files))

    def manager(self,engine='sqlite',scope=('sqlite','jdbc')):
        manager=ProfileManager.__new__(ProfileManager)
        manager.root=self.interpreter
        manager.store=self.store
        manager.supported_engines=scope
        manager.selected=None
        manager.busy=False
        manager.closed=False
        manager.workspace=None
        manager._prompting=False
        manager._updating_form=False
        manager._form_revision=0
        manager._form_traces=[]
        manager.variables={name:self.tk.StringVar(master=self.interpreter,value='before '+name) for name in FIELDS}
        manager.variables['engine'].set(engine)
        manager.status=self.tk.StringVar(master=self.interpreter,value='Existing guidance')
        return manager

    @staticmethod
    def values(manager):
        return {name:variable.get() for name,variable in manager.variables.items()}

    def profile(self,engine='sqlite'):
        config={'name':'Saved profile','engine':engine,'allow_tables':['orders']}
        if engine=='sqlite':
            config['db']=str(self.paths['db'])
        else:
            config.update(jdbc_url='jdbc:postgresql://127.0.0.1:5432/dbnavi_test',
                          user='dbnavi_reader',schema='dbnavi_demo',
                          wire_jar=str(self.paths['wire_jar']),driver_jar=str(self.paths['driver_jar']))
        return Profile('7a12d2e1-42ab-463c-a24a-34fb089f492f',1,config)

    def test_allowed_fields_keep_filters_and_edit_only_one_unsaved_path(self):
        for engine,scope,fields in (
                ('sqlite',('sqlite','jdbc'),('db','audit_db')),
                ('jdbc',('sqlite','jdbc'),('wire_jar','driver_jar','java_executable','audit_db')),
                ('sqlite',('sqlite',),('db','audit_db'))):
            for name in fields:
                with self.subTest(engine=engine,scope=scope,field=name):
                    manager=self.manager(engine,scope)
                    # Exercise edits to saved SQLite/JDBC profiles as well as
                    # the new-profile form used by the portable startup path.
                    if scope==('sqlite','jdbc'):
                        manager.selected=self.profile(engine)
                    expected=self.values(manager)
                    expected[name]=str(self.paths[name].resolve())
                    with patch('tkinter.filedialog.askopenfilename',return_value=str(self.paths[name])) as choose:
                        self.assertTrue(manager._browse(name))
                    self.assertEqual(self.values(manager),expected)
                    self.assertIs(choose.call_args.kwargs['parent'],manager.root)
                    filters=[('JAR files','*.jar'),('All files','*')] if name in ('wire_jar','driver_jar') else [('All files','*')]
                    self.assertEqual(choose.call_args.kwargs['filetypes'],filters)
                    self.assertEqual(manager.status.get(),'Existing guidance')

    def test_invalid_and_inactive_fields_never_open_picker_or_resolve_path(self):
        for engine,fields in (
                ('sqlite',('wire_jar','driver_jar','java_executable','name','engine','allow_tables','unknown',None,[],False)),
                ('jdbc',('db',)),('unknown',tuple(self.paths))):
            for name in fields:
                with self.subTest(engine=engine,field=name):
                    manager=self.manager(engine)
                    before=self.values(manager)
                    with patch('tkinter.filedialog.askopenfilename') as choose, \
                            patch('dbnavi.studio_connections.Path') as path:
                        self.assertFalse(manager._browse(name))
                    choose.assert_not_called()
                    path.assert_not_called()
                    self.assertEqual(self.values(manager),before)

    def test_busy_closed_and_open_workspace_block_before_picker(self):
        for field,value in (('busy',True),('closed',True),('workspace',object())):
            with self.subTest(state=field):
                manager=self.manager()
                setattr(manager,field,value)
                before=self.values(manager)
                with patch('tkinter.filedialog.askopenfilename') as choose, \
                        patch('dbnavi.studio_connections.Path') as path:
                    self.assertFalse(manager._browse('db'))
                choose.assert_not_called()
                path.assert_not_called()
                self.assertEqual(self.values(manager),before)
                self.assertEqual(manager.status.get(),'Existing guidance')

    def test_portable_rejects_unsupported_engine_and_saved_profile(self):
        for selected,engine in ((None,'jdbc'),(self.profile('jdbc'),'jdbc'),(self.profile('jdbc'),'sqlite')):
            manager=self.manager(engine,('sqlite',))
            manager.selected=selected
            before=self.values(manager)
            with patch('tkinter.filedialog.askopenfilename') as choose:
                for name in self.paths:
                    self.assertFalse(manager._browse(name))
            choose.assert_not_called()
            self.assertEqual(self.values(manager),before)

    def test_cancellation_preserves_all_form_values_and_existing_status(self):
        manager=self.manager()
        before=self.values(manager)
        with patch('tkinter.filedialog.askopenfilename',return_value=''), \
                patch('dbnavi.studio_connections.Path') as path:
            self.assertFalse(manager._browse('db'))
        path.assert_not_called()
        self.assertEqual(self.values(manager),before)
        self.assertEqual(manager.status.get(),'Existing guidance')

    def test_picker_failure_is_fixed_public_guidance_and_keeps_form(self):
        manager=self.manager()
        before=self.values(manager)
        with patch('tkinter.filedialog.askopenfilename',side_effect=RuntimeError('private path and credentials')):
            self.assertFalse(manager._browse('db'))
        self.assertEqual(self.values(manager),before)
        self.assertEqual(manager.status.get(),FILE_PICKER_ERROR)
        self.assertNotIn('private',manager.status.get())

    def test_path_resolution_failure_is_fixed_public_guidance_and_keeps_form(self):
        for error in (OSError('private filesystem detail'),RuntimeError('private link cycle')):
            with self.subTest(error=type(error).__name__):
                manager=self.manager()
                before=self.values(manager)
                with patch('tkinter.filedialog.askopenfilename',return_value=str(self.paths['db'])), \
                        patch.object(Path,'resolve',side_effect=error):
                    self.assertFalse(manager._browse('db'))
                self.assertEqual(self.values(manager),before)
                self.assertEqual(manager.status.get(),FILE_PICKER_ERROR)

    def test_any_form_edit_during_picker_rejects_stale_path(self):
        for field in FIELDS:
            with self.subTest(field=field):
                manager=self.manager()
                before=self.values(manager)
                expected={**before,field:'changed '+field}
                def choose(**_kwargs):
                    manager.variables[field].set(expected[field])
                    return str(self.paths['db'])
                with patch('tkinter.filedialog.askopenfilename',side_effect=choose), \
                        patch('dbnavi.studio_connections.Path') as path:
                    self.assertFalse(manager._browse('db'))
                path.assert_not_called()
                self.assertEqual(self.values(manager),expected)
                self.assertEqual(manager.status.get(),'Existing guidance')

    def test_selection_change_rejects_even_a_new_equal_record(self):
        for replacement in (None,self.profile()):
            with self.subTest(replacement=replacement):
                manager=self.manager()
                manager.selected=self.profile()
                before=self.values(manager)
                def choose(**_kwargs):
                    manager.selected=replacement
                    return str(self.paths['db'])
                with patch('tkinter.filedialog.askopenfilename',side_effect=choose), \
                        patch('dbnavi.studio_connections.Path') as path:
                    self.assertFalse(manager._browse('db'))
                path.assert_not_called()
                self.assertIs(manager.selected,replacement)
                self.assertEqual(self.values(manager),before)

    def test_scope_change_rejects_a_path_even_when_field_remains_allowed(self):
        manager=self.manager()
        before=self.values(manager)
        def choose(**_kwargs):
            manager.supported_engines=('sqlite',)
            return str(self.paths['db'])
        with patch('tkinter.filedialog.askopenfilename',side_effect=choose), \
                patch('dbnavi.studio_connections.Path') as path:
            self.assertFalse(manager._browse('db'))
        path.assert_not_called()
        self.assertEqual(self.values(manager),before)

    def test_busy_closed_and_open_workspace_after_picker_reject_returned_path(self):
        for field,value in (('busy',True),('closed',True),('workspace',object())):
            with self.subTest(state=field):
                manager=self.manager()
                before=self.values(manager)
                def choose(**_kwargs):
                    setattr(manager,field,value)
                    manager.status.set('New lifecycle status')
                    return str(self.paths['db'])
                with patch('tkinter.filedialog.askopenfilename',side_effect=choose), \
                        patch('dbnavi.studio_connections.Path') as path:
                    self.assertFalse(manager._browse('db'))
                path.assert_not_called()
                self.assertEqual(self.values(manager),before)
                self.assertEqual(manager.status.get(),'New lifecycle status')

    def test_context_changed_during_resolution_is_not_assigned(self):
        manager=self.manager()
        before=self.values(manager)
        def resolve(*_args,**_kwargs):
            manager.variables['name'].set('New name')
            return self.paths['db']
        with patch('tkinter.filedialog.askopenfilename',return_value=str(self.paths['db'])), \
                patch.object(Path,'resolve',side_effect=resolve):
            self.assertFalse(manager._browse('db'))
        self.assertEqual(self.values(manager),{**before,'name':'New name'})

    def test_picker_failure_after_close_preserves_existing_lifecycle_status(self):
        manager=self.manager()
        before=self.values(manager)
        def choose(**_kwargs):
            manager.closed=True
            manager.status.set('Closed')
            raise RuntimeError('private late failure')
        with patch('tkinter.filedialog.askopenfilename',side_effect=choose):
            self.assertFalse(manager._browse('db'))
        self.assertEqual(self.values(manager),before)
        self.assertEqual(manager.status.get(),'Closed')


if __name__=='__main__':
    unittest.main()
