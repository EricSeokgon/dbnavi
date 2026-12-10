"""Storage, input and session-isolation tests for the Studio manager."""
import copy
import io
import json
import os
from pathlib import Path
import sqlite3
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from dbnavi.cli import init_demo,main
from dbnavi.core import NaviError,VERSION
from dbnavi.studio_profiles import ProfileStore,init_profile_store,validate_config,probe_profile
from dbnavi.wire import JdbcService

class ProfileTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.source=self.root/'demo.sqlite';init_demo(self.source)
        self.path=self.root/'profiles.sqlite';init_profile_store(self.path)
        self.store=ProfileStore(self.path)
        self.sqlite={'name':'Local demo','engine':'sqlite','db':str(self.source),
                     'allow_tables':['customers','orders']}
        self.jar=self.root/'wire.jar';self.jar.write_bytes(b'trusted placeholder for transport mock')
        self.driver=self.root/'pg.jar';self.driver.write_bytes(b'trusted placeholder')
        self.pg={'name':'Local PostgreSQL','engine':'jdbc','jdbc_url':'jdbc:postgresql://127.0.0.1:5432/dbnavi_test',
                 'user':'dbnavi_reader','schema':'dbnavi_demo','allow_tables':['orders'],
                 'wire_jar':str(self.jar),'driver_jar':str(self.driver)}

    def test_crud_and_persistence(self):
        self.assertEqual(self.store.list(),())
        p=self.store.save(self.sqlite)
        self.assertEqual(p.revision,1)
        self.assertEqual(ProfileStore(self.path).list(),(p,))
        q=self.store.save({**self.sqlite,'name':'Renamed'},p)
        self.assertEqual(q.profile_id,p.profile_id)
        self.assertEqual(q.revision,2)
        self.assertEqual(ProfileStore(self.path).list(),(q,))
        before=self.source.read_bytes()
        self.store.delete(q)
        self.assertEqual(ProfileStore(self.path).list(),())
        self.assertEqual(before,self.source.read_bytes())

    def test_revision_conflicts_do_not_overwrite(self):
        p=self.store.save(self.sqlite)
        second=ProfileStore(self.path)
        q=second.save({**self.sqlite,'name':'New revision'},p)
        for operation in (lambda:self.store.save(self.sqlite,p),lambda:self.store.delete(p),
                          lambda:self.store.current(p),lambda:probe_profile(self.store,p)):
            with self.assertRaises(NaviError):operation()
        self.assertEqual(self.store.list(),(q,))
        with self.assertRaises(NaviError):self.store.save({**self.sqlite,'name':'NEW REVISION'})

    def test_strict_profile_fields_and_no_credentials(self):
        for bad in ({**self.pg,'password':'never save'},
                    {**self.pg,'jdbc_url':'jdbc:postgresql://localhost:5432/dbnavi_test?password=bad'},
                    {**self.pg,'jdbc_url':'jdbc:postgresql://192.0.2.1:5432/dbnavi_test'},
                    {**self.pg,'jdbc_url':'jdbc:postgresql://localhost:0/dbnavi_test'},
                    {**self.pg,'schema':'pg_catalog'},
                    {**self.pg,'allow_tables':['orders','orders']},
                    {**self.sqlite,'allow_tables':[]},{**self.sqlite,'db':'relative.sqlite'},
                    {**self.sqlite,'allow_tables':['sqlite_schema']},
                    {**self.sqlite,'name':'bad\nname'}):
            with self.subTest(bad=bad),self.assertRaises(NaviError):self.store.save(bad)
        p=self.store.save(self.pg)
        self.assertNotIn('password',p.config)
        self.assertNotIn(b'never save',self.path.read_bytes())
        self.assertNotIn(b'password=',self.path.read_bytes())

    def test_exclusive_store_and_source_aliases(self):
        before=self.source.read_bytes()
        with self.assertRaises(FileExistsError):init_profile_store(self.source)
        with self.assertRaises(NaviError):ProfileStore(self.source)
        with self.assertRaises(NaviError):self.store.save({**self.sqlite,'db':str(self.path)})
        self.assertEqual(before,self.source.read_bytes())
        alias=self.root/'hardlink.sqlite'
        try:
            os.link(self.path,alias)
        except OSError:
            pass
        else:
            with self.assertRaises(NaviError):self.store.save({**self.sqlite,'db':str(alias)})

    def test_untrusted_store_schema_rejected(self):
        from contextlib import closing
        with closing(sqlite3.connect(self.path)) as c,c:
            c.execute('CREATE VIEW extra AS SELECT * FROM studio_profiles')
        with self.assertRaises(NaviError):ProfileStore(self.path)

    def test_actual_sqlite_connections_and_read_only(self):
        p=self.store.save(self.sqlite)
        q=self.store.save({**self.sqlite,'name':'Orders only','allow_tables':['orders']})
        a=probe_profile(self.store,p);b=probe_profile(self.store,q)
        self.assertEqual({Path(path).resolve() for path in a.protected_paths},
                         {self.path.resolve(),self.source.resolve()})
        self.assertEqual([o.name for o in a.objects],['customers','orders'])
        self.assertEqual([o.name for o in b.objects],['orders'])
        self.assertEqual(a.query('SELECT name FROM customers WHERE id=?','[1]').rows,(('"Demo A"',),))
        before=self.source.read_bytes()
        for sql in ('SELECT name FROM customers','DELETE FROM orders','SELECT note FROM private_notes'):
            with self.assertRaises(NaviError):b.query(sql)
        self.assertEqual(before,self.source.read_bytes())
        self.assertEqual(a.refresh()[1][0].name,'customers')

    def test_jdbc_subprocess_config_isolated(self):
        java=self.root/'java 선택.exe'
        java.write_bytes(b'synthetic executable; subprocess mocked')
        java.chmod(0o700)
        p=self.store.save({**self.pg,'java_executable':str(java)})
        second=self.store.save({**self.pg,'name':'Second PG','user':'other_reader','allow_tables':['customers']})
        seen=[]
        def run(command,**kw):
            env=kw['env'];request=json.loads(kw['input']);seen.append((dict(env),request['method'],list(command)))
            if request['method']=='capabilities.get':
                result={'dialect':'postgresql','read_only':True,'write_supported':False,
                        'operations':['capabilities.get','schema.list','schema.describe','query.read']}
            elif request['method']=='schema.list':
                result={'objects':[{'catalog':'dbnavi_test','schema':'dbnavi_demo',
                    'kind':'table','name':env['DBNAVI_ALLOWED_TABLES']}]}
            else:
                result={'dialect':'postgresql','columns':[{'name':'id'}],'rows':[[1]],'row_count':1,
                        'truncated':False,'elapsed_ms':1}
            return SimpleNamespace(returncode=0,stdout=json.dumps({'version':VERSION,'request_id':request['request_id'],
                'ok':True,'result':result}).encode('utf-8'))
        ambient={'DBNAVI_DB_USER':'ambient','DBNAVI_DB_PASSWORD':'ambient-secret',
                 'DBNAVI_WRITE_DB_PASSWORD':'writer-secret','DBNAVI_CANONICAL_VALUES':'1',
                 'PGPASSWORD':'pg-ambient'}
        with patch.dict(os.environ,ambient),patch('dbnavi.wire.subprocess.run',side_effect=run):
            a=probe_profile(self.store,p,'first-session-secret')
            b=probe_profile(self.store,second,'second-session-secret')
            a.query('SELECT id FROM orders')
            self.assertEqual(os.environ['DBNAVI_DB_PASSWORD'],'ambient-secret')
        self.assertEqual(a.objects[0].name,'orders')
        self.assertEqual(b.objects[0].name,'customers')
        self.assertEqual({Path(path).resolve() for path in a.protected_paths},
                         {self.path.resolve(),self.jar.resolve(),self.driver.resolve(),java.resolve()})
        for env,method,command in seen:
            self.assertNotIn('DBNAVI_WRITE_DB_PASSWORD',env)
            self.assertNotIn('DBNAVI_CANONICAL_VALUES',env)
            self.assertNotIn('PGPASSWORD',env)
            self.assertNotIn(env['DBNAVI_DB_PASSWORD'],' '.join(command))
        self.assertEqual([e[0]['DBNAVI_DB_PASSWORD'] for e in seen],
                         ['first-session-secret']*2+['second-session-secret']*2+['first-session-secret'])
        self.assertEqual([item[2][0] for item in seen], [str(java.resolve())]*2+['java']*2+[str(java.resolve())])
        for secret in (b'first-session-secret',b'second-session-secret',b'writer-secret'):
            self.assertNotIn(secret,self.path.read_bytes())

    def test_optional_java_path_roundtrip_and_invalid_runtime_precede_dispatch(self):
        original=self.store.save(self.pg)
        self.assertNotIn('java_executable',ProfileStore(self.path).current(original).config)
        missing=self.root/'missing java.exe'
        updated=self.store.save({**self.pg,'java_executable':str(missing)},original)
        self.assertEqual(ProfileStore(self.path).current(updated).config['java_executable'],str(missing.resolve()))
        with patch('dbnavi.studio_profiles.JdbcService') as jdbc, \
                patch('dbnavi.studio_profiles.AuditStore') as audit:
            with self.assertRaises((OSError,NaviError)):
                probe_profile(self.store,updated,'session-only-password')
            jdbc.assert_not_called()
            audit.assert_not_called()
        restored=self.store.save(self.pg,updated)
        self.assertEqual(restored.config,original.config)
        for config in ({**self.pg,'java_executable':'java'},
                       {**self.pg,'java_executable':''},
                       {**self.pg,'java_executable':str(self.path)},
                       {**self.sqlite,'java_executable':str(missing)}):
            with self.subTest(config=config),self.assertRaises(NaviError):
                self.store.save(config)
        with self.assertRaises(NaviError):
            self.store.save({**self.pg,'java_executable':str(missing),'audit_db':str(missing)})

    def test_missing_source_and_password_fail_closed(self):
        p=self.store.save({**self.sqlite,'db':str(self.root/'missing.sqlite')})
        with self.assertRaises((NaviError,OSError)):probe_profile(self.store,p)
        self.assertFalse((self.root/'missing.sqlite').exists())
        q=self.store.save(self.pg)
        with self.assertRaises(NaviError):probe_profile(self.store,q)
        with self.assertRaises(NaviError):probe_profile(self.store,q,'')
        with self.assertRaises(ValueError):
            JdbcService(self.jar,self.driver,read_config={'DBNAVI_WRITE_DB_PASSWORD':'bad'})

    def test_cli_managed_launch_and_mixed_options(self):
        with patch('dbnavi.studio_connections.launch_manager',return_value=0) as launch:
            self.assertEqual(main(['studio','--profile-db',str(self.path)]),0)
            self.assertEqual(launch.call_args.args[0].path,self.path.resolve())
            with patch.object(sys,'stderr',io.StringIO()):
                self.assertNotEqual(main(['studio','--profile-db',str(self.path),'--db',str(self.source)]),0)
            self.assertEqual(launch.call_count,1)
        path=self.root/'other-profiles.sqlite'
        with patch.object(sys,'stderr',io.StringIO()):
            self.assertEqual(main(['init-studio-profiles','--profile-db',str(path)]),0)
            self.assertNotEqual(main(['init-studio-profiles','--profile-db',str(path)]),0)
        self.assertEqual(ProfileStore(path).list(),())
