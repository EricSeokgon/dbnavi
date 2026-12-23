"""Managed local audit integration; JDBC is mocked and UI checks use headless Tcl."""
from contextlib import closing
import io
import json
import os
from pathlib import Path
import sqlite3
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from dbnavi.audit import AuditStore, AuditedService, init_audit
from dbnavi.cli import init_demo, main
from dbnavi.core import NaviError, VERSION
from dbnavi.studio_client import StudioClient
from dbnavi.studio_connections import FIELDS, ProfileManager
from dbnavi.studio_history import StudioHistory
from dbnavi.studio_performance import StudioPerformance, count_template
from dbnavi.studio_profiles import ProfileStore, init_profile_store, probe_profile, validate_config


class ProfileAuditFixture(unittest.TestCase):
    def setUp(self):
        temporary=tempfile.TemporaryDirectory();self.addCleanup(temporary.cleanup)
        # Windows temp roots may use 8.3 names; match application path normalization.
        self.root=Path(temporary.name).resolve()
        self.source=self.root/'demo.sqlite';init_demo(self.source)
        self.path=self.root/'profiles.sqlite';init_profile_store(self.path)
        self.audit=self.root/'audit.sqlite';init_audit(self.audit)
        self.store=ProfileStore(self.path)
        self.sqlite={'name':'SQLite demo','engine':'sqlite','db':str(self.source),
                     'allow_tables':['customers','orders']}
        self.jar=self.root/'wire.jar';self.jar.write_bytes(b'trusted mock transport')
        self.driver=self.root/'driver.jar';self.driver.write_bytes(b'trusted mock driver')
        self.pg={'name':'PostgreSQL demo','engine':'jdbc',
                 'jdbc_url':'jdbc:postgresql://127.0.0.1:5432/dbnavi_test',
                 'user':'dbnavi_reader','schema':'dbnavi_demo','allow_tables':['orders'],
                 'wire_jar':str(self.jar),'driver_jar':str(self.driver)}


class ProfileAuditTests(ProfileAuditFixture):
    def test_legacy_v1_shape_optional_roundtrip_and_removal_preserve_audit(self):
        legacy=self.store.save(self.sqlite)
        self.assertEqual(ProfileStore(self.path).list(),(legacy,))
        self.assertEqual(legacy.config,self.sqlite)
        with closing(sqlite3.connect(self.path)) as connection:
            self.assertEqual(connection.execute('PRAGMA user_version').fetchone()[0],1)
            raw=connection.execute('SELECT config_json FROM studio_profiles').fetchone()[0]
        self.assertEqual(json.loads(raw),self.sqlite)
        with_audit=self.store.save({**self.sqlite,'audit_db':str(self.audit)},legacy)
        self.assertEqual(with_audit.revision,2)
        self.assertEqual(ProfileStore(self.path).list(),(with_audit,))
        probe_profile(self.store,with_audit).query('SELECT id FROM orders')
        saved_bytes=self.audit.read_bytes()
        without=self.store.save(self.sqlite,with_audit)
        self.assertEqual(without.revision,3)
        self.assertNotIn('audit_db',without.config)
        self.assertEqual(self.audit.read_bytes(),saved_bytes)
        restored=self.store.save({**without.config,'audit_db':str(self.audit)},without)
        self.store.delete(restored)
        self.assertEqual(self.audit.read_bytes(),saved_bytes)
        self.assertEqual(len(AuditStore(self.audit).history()['events']),1)

    def test_optional_path_validation_is_strict_and_save_never_initializes(self):
        for config in (self.sqlite,self.pg):
            self.assertNotIn('audit_db',validate_config(config))
            for value in ('',None,True,7,'relative.sqlite','bad\npath'):
                with self.subTest(engine=config['engine'],value=value),self.assertRaises(NaviError):
                    validate_config({**config,'audit_db':value})
            for key in ('password','audit_password','audit_file'):
                with self.subTest(key=key),self.assertRaises(NaviError):
                    validate_config({**config,'audit_db':str(self.audit),key:'private-value'})
        missing=self.root/'not-initialized.sqlite'
        profile=self.store.save({**self.sqlite,'audit_db':str(missing)})
        self.assertEqual(profile.config['audit_db'],str(missing))
        self.assertFalse(missing.exists())

    def test_same_path_separation_preserves_source_profile_and_jars(self):
        before={path:path.read_bytes() for path in (self.path,self.source,self.jar,self.driver)}
        for config,target in ((self.sqlite,self.path),(self.sqlite,self.source),
                              (self.pg,self.path),(self.pg,self.jar),(self.pg,self.driver)):
            with self.subTest(target=target),self.assertRaises(NaviError):
                self.store.save({**config,'audit_db':str(target)})
        for path,contents in before.items():self.assertEqual(path.read_bytes(),contents)

    def test_hardlinks_are_rejected_on_save(self):
        for index,(config,target) in enumerate(((self.sqlite,self.path),(self.sqlite,self.source),
                                               (self.pg,self.jar),(self.pg,self.driver))):
            alias=self.root/f'alias-{index}.sqlite'
            try:os.link(target,alias)
            except OSError:self.skipTest('Hardlinks are unavailable in this filesystem')
            with self.subTest(target=target),self.assertRaises(NaviError):
                self.store.save({**config,'audit_db':str(alias)})
        self.assertEqual(self.store.list(),())

    def test_alias_changed_after_save_is_rejected_before_audit_or_source_open(self):
        for index,(config,target) in enumerate(((self.sqlite,self.path),(self.sqlite,self.source),
                                               (self.pg,self.jar),(self.pg,self.driver))):
            audit=self.root/f'changed-{index}.sqlite';init_audit(audit)
            profile=self.store.save({**config,'name':f'Changed {index}','audit_db':str(audit)})
            audit.unlink()
            try:os.link(target,audit)
            except OSError:self.skipTest('Hardlinks are unavailable in this filesystem')
            with self.subTest(target=target),patch('dbnavi.studio_profiles.AuditStore') as audit_store, \
                    patch('dbnavi.studio_profiles.SQLiteAdapter') as sqlite, \
                    patch('dbnavi.studio_profiles.JdbcService') as jdbc:
                with self.assertRaises(NaviError):
                    probe_profile(self.store,profile,'reader-secret' if config['engine']=='jdbc' else None)
                audit_store.assert_not_called();sqlite.assert_not_called();jdbc.assert_not_called()

    def test_missing_wrong_or_invalid_audit_never_constructs_a_source(self):
        missing=self.root/'missing.sqlite'
        wrong=self.root/'wrong.sqlite';init_demo(wrong)
        malformed=self.root/'malformed.sqlite';malformed.write_bytes(b'not a SQLite database')
        for index,(config,password) in enumerate(((self.sqlite,None),(self.pg,'reader-secret'))):
            for number,audit in enumerate((missing,wrong,malformed,self.root)):
                profile=self.store.save({**config,'name':f'Bad audit {index} {number}','audit_db':str(audit)})
                with self.subTest(engine=config['engine'],audit=audit), \
                        patch('dbnavi.studio_profiles.SQLiteAdapter') as sqlite, \
                        patch('dbnavi.studio_profiles.JdbcService') as jdbc, \
                        patch('dbnavi.studio_profiles.StudioClient') as client:
                    with self.assertRaises((NaviError,OSError)):probe_profile(self.store,profile,password)
                    sqlite.assert_not_called();jdbc.assert_not_called();client.assert_not_called()
        self.assertFalse(missing.exists())
        self.assertEqual(malformed.read_bytes(),b'not a SQLite database')

    def test_probe_has_no_events_then_real_reads_have_private_file_scoped_history(self):
        profile=self.store.save({**self.sqlite,'audit_db':str(self.audit)})
        source_before=self.source.read_bytes();audit_before=self.audit.read_bytes()
        client=probe_profile(self.store,profile)
        self.assertIs(type(client.service),AuditedService)
        self.assertEqual({Path(path).resolve() for path in client.protected_paths},
                         {self.store.path,self.source,self.audit})
        self.assertEqual(client.service.transport,'cli')
        self.assertFalse(client.explain_available)
        client.refresh()
        self.assertEqual(self.audit.read_bytes(),audit_before)
        self.assertEqual(client.service.store.history()['events'],[])
        sql='SELECT name FROM customers WHERE name=?'
        self.assertEqual(client.query(sql,'["Demo A"]').rows,(('"Demo A"',),))
        with self.assertRaises(NaviError):client.query('DELETE FROM orders')
        history=StudioHistory(client).history()
        self.assertEqual(history['scope'],'configured_local_audit_file_latest_events_not_source_scoped')
        self.assertEqual([event['status'] for event in history['events']],['denied','succeeded'])
        for event in history['events']:
            self.assertEqual((event['transport'],event['review']),('cli','not_recorded'))
            self.assertFalse({'sql','parameters','rows','question','source_id','profile_id'} & event.keys())
        for value in (sql.encode(),b'Demo A',str(self.source).encode()):
            self.assertNotIn(value,self.audit.read_bytes())
        statistics=StudioPerformance(client).statistics()
        self.assertEqual(statistics['reads']['event_count'],2)
        self.assertEqual(statistics['explain']['event_count'],0)
        self.assertEqual(self.source.read_bytes(),source_before)

    def test_explain_remains_an_independent_opt_in_and_records_no_read(self):
        profile=self.store.save({**self.sqlite,'audit_db':str(self.audit)})
        before=self.source.read_bytes()
        client=probe_profile(self.store,profile,enable_explain=True)
        performance=StudioPerformance(client)
        self.assertTrue(performance.enabled)
        performance.explain(json.dumps(count_template('orders')))
        statistics=performance.statistics()
        self.assertEqual(statistics['reads']['event_count'],0)
        self.assertEqual(statistics['explain']['event_count'],1)
        self.assertEqual(self.source.read_bytes(),before)

    def test_audit_start_failure_blocks_source_dispatch(self):
        profile=self.store.save({**self.sqlite,'audit_db':str(self.audit)})
        client=probe_profile(self.store,profile)
        with patch.object(client.service.store,'start',side_effect=NaviError('SOURCE_UNAVAILABLE','private failure')), \
                patch.object(client.service.backend,'call') as source:
            with self.assertRaises(NaviError) as failure:client.query('SELECT id FROM orders')
            self.assertEqual(failure.exception.code,'SOURCE_UNAVAILABLE')
            self.assertNotIn('private failure',str(failure.exception))
            source.assert_not_called()
        self.assertEqual(AuditStore(self.audit).history()['events'],[])

    def test_audited_shared_and_unaudited_profiles_keep_their_own_settings(self):
        other=self.root/'other-audit.sqlite';init_audit(other)
        a=probe_profile(self.store,self.store.save({**self.sqlite,'name':'A','audit_db':str(self.audit)}))
        b=probe_profile(self.store,self.store.save({**self.sqlite,'name':'B','audit_db':str(other)}))
        shared=probe_profile(self.store,self.store.save({**self.sqlite,'name':'Shared','audit_db':str(self.audit)}))
        plain=probe_profile(self.store,self.store.save({**self.sqlite,'name':'Plain'}))
        for client in (a,b,shared,plain):client.query('SELECT id FROM orders')
        self.assertEqual(len(StudioHistory(a).history()['events']),2)
        self.assertEqual(len(StudioHistory(shared).history()['events']),2)
        self.assertEqual(len(StudioHistory(b).history()['events']),1)
        self.assertFalse(StudioHistory(plain).enabled)
        self.assertFalse(StudioPerformance(plain).has_audit)
        with self.assertRaises(NaviError):StudioHistory(plain).history()

    def test_revision_checked_before_and_after_discovery(self):
        profile=self.store.save({**self.sqlite,'audit_db':str(self.audit)})
        updated=self.store.save({**profile.config,'name':'Updated'},profile)
        with patch('dbnavi.studio_profiles.AuditStore') as audit:
            with self.assertRaises(NaviError):probe_profile(self.store,profile)
            audit.assert_not_called()
        before=self.audit.read_bytes()
        original_refresh=StudioClient.refresh
        def refresh_then_edit(client):
            result=original_refresh(client)
            self.store.save({**updated.config,'name':'Changed during discovery'},updated)
            return result
        with patch.object(StudioClient,'refresh',autospec=True,side_effect=refresh_then_edit):
            with self.assertRaises(NaviError) as failure:probe_profile(self.store,updated)
        self.assertEqual(failure.exception.code,'SQL_DENIED')
        self.assertEqual(self.audit.read_bytes(),before)

    def test_jdbc_audit_stays_local_and_keeps_explicit_reader_environment(self):
        profile=self.store.save({**self.pg,'audit_db':str(self.audit)})
        seen=[]
        def run(command,**kwargs):
            environment=kwargs['env'];request=json.loads(kwargs['input'])
            seen.append((dict(environment),request,list(command)))
            if request['method']=='capabilities.get':
                result={'dialect':'postgresql','read_only':True,'write_supported':False,
                        'operations':['capabilities.get','schema.list','schema.describe','query.read']}
            elif request['method']=='schema.list':
                result={'objects':[{'catalog':'dbnavi_test','schema':'dbnavi_demo','kind':'table','name':'orders'}]}
            else:
                result={'dialect':'postgresql','columns':[{'name':'id'}],'rows':[[1]],'row_count':1,
                        'truncated':False,'elapsed_ms':1}
            return SimpleNamespace(returncode=0,stdout=json.dumps({'version':VERSION,
                'request_id':request['request_id'],'ok':True,'result':result}).encode())
        ambient={'DBNAVI_AUDIT_DB':str(self.root/'ambient.sqlite'),'DBNAVI_DB_USER':'wrong-user',
                 'DBNAVI_DB_PASSWORD':'ambient-secret','DBNAVI_WRITE_DB_PASSWORD':'writer-secret',
                 'PGPASSWORD':'ambient-pg-secret'}
        before=self.audit.read_bytes()
        with patch.dict(os.environ,ambient),patch('dbnavi.wire.subprocess.run',side_effect=run):
            client=probe_profile(self.store,profile,'reader-secret')
            self.assertEqual(self.audit.read_bytes(),before)
            client.query('SELECT id FROM orders')
            self.assertEqual(os.environ['DBNAVI_DB_USER'],'wrong-user')
        self.assertIs(type(client.service),AuditedService)
        self.assertEqual(client.service.store.path,self.audit)
        self.assertEqual(len(AuditStore(self.audit).history()['events']),1)
        for environment,request,command in seen:
            self.assertEqual(environment['DBNAVI_DB_USER'],'dbnavi_reader')
            self.assertEqual(environment['DBNAVI_DB_PASSWORD'],'reader-secret')
            self.assertEqual(environment['DBNAVI_ALLOWED_TABLES'],'orders')
            for key in ('DBNAVI_AUDIT_DB','DBNAVI_WRITE_DB_PASSWORD','PGPASSWORD'):
                self.assertNotIn(key,environment)
            self.assertNotIn(str(self.audit),environment.values())
            self.assertNotIn(str(self.audit),json.dumps(request)+' '.join(command))
        for secret in (b'reader-secret',b'ambient-secret',b'writer-secret'):
            self.assertNotIn(secret,self.path.read_bytes()+self.audit.read_bytes())

    def test_cli_managed_mode_still_rejects_direct_audit_flag(self):
        with patch('dbnavi.studio_connections.launch_manager') as launch,patch.object(sys,'stderr',io.StringIO()):
            self.assertNotEqual(main(['studio','--profile-db',str(self.path),'--audit-db',str(self.audit)]),0)
            launch.assert_not_called()


class ProfileAuditManagerTests(ProfileAuditFixture):
    def setUp(self):
        super().setUp()
        try:
            import tkinter as tk
            interpreter=tk.Tcl()
        except ImportError:self.skipTest('Tkinter is unavailable')
        except tk.TclError:self.skipTest('A Tcl interpreter is unavailable')
        manager=ProfileManager.__new__(ProfileManager)
        manager.root=interpreter
        manager.store=self.store
        manager.supported_engines=('sqlite','jdbc')
        manager.selected=None;manager.records={};manager.workspace=None
        manager.busy=False;manager.closed=False
        manager._form_revision=0;manager._updating_form=False;manager._prompting=False
        manager.variables={name:tk.StringVar(master=interpreter) for name in FIELDS}
        manager.status=tk.StringVar(master=interpreter)
        manager.readiness=tk.StringVar(master=interpreter)
        manager.entries={name:Mock() for name in FIELDS}
        manager.pick_buttons={name:Mock() for name in ('db','wire_jar','driver_jar','audit_db')}
        manager.listbox=Mock()
        manager.listbox.selection.return_value=()
        manager.listbox.get_children.return_value=()
        for name in ('new_button','reload_button','save_button','revert_button','delete_button','test_button','open_button'):
            setattr(manager,name,Mock())
        manager._form_traces=[(variable,variable.trace_add('write',manager._changed))
                              for variable in manager.variables.values()]
        manager._reset_form()
        self.manager=manager

    def test_load_save_clear_and_new_preserve_optional_field(self):
        manager=self.manager
        legacy=self.store.save(self.sqlite)
        manager._load(legacy)
        self.assertEqual(manager.variables['audit_db'].get(),'')
        self.assertEqual(manager._config(),self.sqlite)
        manager.variables['audit_db'].set(str(self.audit))
        manager.save()
        saved=manager.selected
        self.assertEqual(saved.config['audit_db'],str(self.audit))
        manager.new()
        self.assertEqual(manager.variables['audit_db'].get(),'')
        manager._load(saved)
        self.assertEqual(manager.variables['audit_db'].get(),str(self.audit))
        before=self.audit.read_bytes()
        manager.variables['audit_db'].set('   ')
        manager.save()
        self.assertNotIn('audit_db',manager.selected.config)
        self.assertEqual(self.audit.read_bytes(),before)

    def test_both_engines_allow_audit_entry_and_browse_unless_blocked(self):
        manager=self.manager
        for engine in ('sqlite','jdbc'):
            manager.variables['engine'].set(engine)
            manager._controls()
            manager.entries['audit_db'].configure.assert_called_with(state='normal')
            manager.pick_buttons['audit_db'].configure.assert_called_with(state='normal')
            manager.entries['engine'].configure.assert_called_with(state='readonly')
            manager.entries['db'].configure.assert_called_with(state='normal' if engine=='sqlite' else 'disabled')
            manager.pick_buttons['wire_jar'].configure.assert_called_with(state='normal' if engine=='jdbc' else 'disabled')
            for field,value in (('busy',True),('workspace',object()),('closed',True)):
                original=getattr(manager,field);setattr(manager,field,value)
                manager._controls()
                manager.entries['audit_db'].configure.assert_called_with(state='disabled')
                manager.pick_buttons['audit_db'].configure.assert_called_with(state='disabled')
                setattr(manager,field,original)

    def test_audit_browse_selects_an_existing_file_with_no_jar_filter(self):
        manager=self.manager
        before=self.audit.read_bytes()
        with patch('tkinter.filedialog.askopenfilename',return_value=str(self.audit)) as choose:
            for engine in ('sqlite','jdbc'):
                manager.variables['engine'].set(engine)
                manager._browse('audit_db')
                self.assertEqual(manager.variables['audit_db'].get(),str(self.audit))
                self.assertEqual(choose.call_args.kwargs['filetypes'],[('All files','*')])
        self.assertEqual(self.audit.read_bytes(),before)

    def test_unsaved_audit_edit_and_busy_workspace_never_schedule_connection(self):
        manager=self.manager
        profile=self.store.save(self.sqlite);manager._load(profile)
        manager.variables['audit_db'].set(str(self.audit))
        with patch('dbnavi.studio_connections.threading.Thread') as worker, \
                patch('dbnavi.studio_connections.probe_profile') as probe:
            manager.start(True)
            self.assertIn('Save edited settings',manager.status.get())
            manager._load(profile)
            manager.busy=True;manager.start(False)
            manager.busy=False;manager.workspace=object();manager.start(True)
            worker.assert_not_called();probe.assert_not_called()
        self.assertEqual(self.store.current(profile),profile)


if __name__=='__main__':
    unittest.main()
