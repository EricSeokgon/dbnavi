"""Pure connection-form guidance preserves canonical validation and privacy."""
from contextlib import ExitStack
from dataclasses import FrozenInstanceError
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from dbnavi.core import NaviError
from dbnavi.studio_profile_inputs import profile_input, profile_error
from dbnavi.studio_profiles import ProfileConfigError, validate_config, validate_config_syntax
from dbnavi.wire import ERROR_CODES


class ProfileInputTests(unittest.TestCase):
    def setUp(self):
        temporary=tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory=Path(temporary.name).resolve()
        self.sqlite={'name':'Local demo','engine':'sqlite','allow_tables':'orders, customers',
                     'db':str(self.directory/'source 한글.sqlite')}
        self.jdbc={'name':'Local PostgreSQL','engine':'jdbc','allow_tables':'orders',
                   'jdbc_url':'jdbc:postgresql://127.0.0.1:5432/dbnavi_test',
                   'user':'dbnavi_reader','schema':'dbnavi_demo',
                   'wire_jar':str(self.directory/'wire 한글.data'),
                   'driver_jar':str(self.directory/'driver with spaces.data')}

    def test_sqlite_active_fields_trim_without_resolving_or_including_jdbc(self):
        path=str(self.directory/'child'/'..'/'source 한글.sqlite')
        values={**self.sqlite,'name':'  Local demo  ','allow_tables':' orders , customers ',
                'db':'  '+path+'  ','jdbc_url':'not active','user':'not active',
                'schema':'not active','wire_jar':'not active','driver_jar':'not active',
                'java_executable':'not active','audit_db':'  '}
        before=dict(values)
        state=profile_input(values)
        self.assertEqual(state.config,{'name':'Local demo','engine':'sqlite',
                                      'allow_tables':['orders','customers'],'db':path})
        self.assertIsNone(state.field)
        self.assertEqual(state.message,'')
        self.assertEqual(values,before)

    def test_jdbc_optional_paths_preserve_legacy_shape_and_unicode(self):
        legacy=profile_input({**self.jdbc,'db':'inactive relative path',
                              'java_executable':'   ','audit_db':'   '}).config
        self.assertIsNotNone(legacy)
        self.assertNotIn('java_executable',legacy)
        self.assertNotIn('audit_db',legacy)
        self.assertNotIn('db',legacy)
        self.assertEqual(legacy['wire_jar'],self.jdbc['wire_jar'])
        java=str(self.directory/'Java 한글 folder'/'java.exe')
        audit=str(self.directory/'감사.sqlite')
        configured=profile_input({**self.jdbc,'java_executable':' '+java+' ','audit_db':' '+audit+' '})
        self.assertEqual(configured.config,{**legacy,'java_executable':java,'audit_db':audit})
        self.assertFalse((self.directory/'Java 한글 folder').exists())
        self.assertFalse(Path(audit).exists())

    def test_result_is_immutable_and_config_copies_do_not_share_tables(self):
        state=profile_input(self.sqlite)
        first=state.config
        first['name']='changed'
        first['allow_tables'].append('hidden')
        self.assertEqual(state.config['name'],'Local demo')
        self.assertEqual(state.config['allow_tables'],['orders','customers'])
        with self.assertRaises(FrozenInstanceError):
            state.message='changed'
        self.assertEqual(self.sqlite['allow_tables'],'orders, customers')

    def test_field_failures_have_specific_fixed_hints_without_values(self):
        cases=(
            ('name',''),('name','private\nname'),('name','x'*81),
            ('engine','private-engine'),('allow_tables',''),('allow_tables','orders,orders'),
            ('allow_tables','Orders'),('allow_tables','sqlite_schema'),('allow_tables','1orders'),
            ('allow_tables',','.join('table_'+str(i) for i in range(101))),
            ('jdbc_url','jdbc:postgresql://192.0.2.1:5432/private_db'),
            ('jdbc_url','jdbc:postgresql://127.0.0.1:0/private_db'),
            ('jdbc_url','jdbc:postgresql://localhost:65536/private_db'),
            ('jdbc_url','jdbc:postgresql://localhost:5432/private_db?password=private-secret'),
            ('user','private-user'),('schema','pg_private'),('schema','information_schema'),
            ('schema','Private'),('wire_jar','private-wire'),('driver_jar','private-driver'),
            ('java_executable','private-java'),('audit_db','private-audit'),
        )
        for field,value in cases:
            with self.subTest(field=field,value_length=len(value)):
                state=profile_input({**self.jdbc,field:value})
                self.assertIsNone(state.config)
                self.assertEqual(state.field,field)
                self.assertTrue(state.message)
                self.assertNotIn('private',state.message)
                self.assertEqual(state.message,profile_input({**self.jdbc,field:value}).message)
        bad_db=profile_input({**self.sqlite,'db':'private-source.sqlite'})
        self.assertEqual(bad_db.field,'db')
        self.assertNotIn('private-source',bad_db.message)

    def test_supported_boundaries_and_default_java_are_ready(self):
        tables=['t'+str(i).zfill(2)+'a'*60 for i in range(100)]
        base=str(self.directory)+os.sep
        longest_path=base+'x'*(4096-len(base))
        state=profile_input({**self.jdbc,'name':'n'*80,'allow_tables':','.join(tables),
                             'user':'u'*63,'schema':'s'*63,
                             'jdbc_url':'jdbc:postgresql://localhost:65535/'+'d'*63,
                             'wire_jar':longest_path})
        self.assertIsNotNone(state.config)
        self.assertEqual(len(state.config['wire_jar']),4096)
        self.assertEqual(len(state.config['allow_tables']),100)
        self.assertNotIn('java_executable',state.config)
        minimum=profile_input({**self.jdbc,'name':'n','user':'u','schema':'s',
                               'jdbc_url':'jdbc:postgresql://127.0.0.1:1/d'})
        self.assertIsNotNone(minimum.config)

    def test_path_text_and_total_size_bounds_are_applied(self):
        prefix=str(self.directory)+os.sep
        path=prefix+'x'*(4097-len(prefix))
        for field in ('wire_jar','driver_jar','java_executable','audit_db'):
            with self.subTest(field=field):
                self.assertEqual(profile_input({**self.jdbc,field:path}).field,field)
        self.assertEqual(profile_input({**self.sqlite,'db':path}).field,'db')
        for field,value in (('user','u'*64),('schema','s'*64),('allow_tables','t'*64),
                            ('name','bad\ud800name'),('wire_jar',prefix+'bad\x00path')):
            with self.subTest(field=field):
                self.assertEqual(profile_input({**self.jdbc,field:value}).field,field)
        large=prefix+'한'*(4096-len(prefix))
        state=profile_input({**self.jdbc,'wire_jar':large,'driver_jar':large,
                             'java_executable':large,'audit_db':large})
        self.assertIsNone(state.config)
        self.assertIsNone(state.field)
        self.assertIn('size',state.message)
        self.assertNotIn('한',state.message)

    def test_unknown_fields_and_malformed_form_values_are_rejected(self):
        for values in (None,[],{**self.jdbc,'password':'private-password'},
                       {**self.jdbc,17:'private-value'}):
            with self.subTest(value_type=type(values).__name__):
                state=profile_input(values)
                self.assertIsNone(state.config)
                self.assertNotIn('private',state.message)
        self.assertEqual(profile_input({**self.jdbc,'user':None}).field,'user')
        self.assertEqual(profile_input({}).field,'engine')

    def test_typing_never_uses_files_store_process_source_or_network(self):
        guards=(
            'pathlib.Path.resolve','pathlib.Path.stat','pathlib.Path.exists','pathlib.Path.is_file',
            'os.access','sqlite3.connect','subprocess.run','subprocess.Popen','socket.socket',
            'socket.create_connection','dbnavi.studio_profiles.ProfileStore.current',
            'dbnavi.studio_profiles.ProfileStore.list','dbnavi.studio_profiles.SQLiteAdapter',
            'dbnavi.studio_profiles.JdbcService','dbnavi.studio_profiles.AuditStore',
            'dbnavi.llm.LocalChatModel.complete',
        )
        with ExitStack() as stack:
            operations=[stack.enter_context(patch(target,side_effect=AssertionError('Input performed I/O')))
                        for target in guards]
            for values in (self.sqlite,self.jdbc,{**self.jdbc,'java_executable':str(self.directory/'java.exe')},
                           {**self.jdbc,'jdbc_url':'bad'},{**self.sqlite,'db':'relative.sqlite'}):
                state=profile_input(values)
                self.assertTrue(state.config is not None or state.message)
            self.assertIsNotNone(profile_input(self.jdbc).config)
            for operation in operations:
                operation.assert_not_called()

    def test_explicit_canonical_validation_still_resolves_paths(self):
        child=self.directory/'child'
        child.mkdir()
        raw=str(child/'..'/'source.sqlite')
        expected=str((self.directory/'source.sqlite').resolve())
        original=Path.resolve
        with patch.object(Path,'resolve',autospec=True,side_effect=original) as resolve:
            state=profile_input({**self.sqlite,'db':raw})
            self.assertEqual(state.config['db'],raw)
            resolve.assert_not_called()
            canonical=validate_config(state.config)
            self.assertEqual(canonical['db'],expected)
            self.assertGreater(resolve.call_count,0)
        self.assertEqual(canonical['allow_tables'],['orders','customers'])
        self.assertFalse(Path(expected).exists())

    def test_shared_validator_preserves_strict_authoritative_field_policy(self):
        sqlite={'name':'Local demo','engine':'sqlite','allow_tables':['orders'],
                'db':str(self.directory/'source.sqlite')}
        jdbc=profile_input(self.jdbc).config
        rejected=(
            {**sqlite,'password':'private'}, {**sqlite,'java_executable':str(self.directory/'java.exe')},
            {**sqlite,'allow_tables':('orders',)}, {**sqlite,'allow_tables':['orders','orders']},
            {**sqlite,'name':' padded '}, {**sqlite,'db':'relative.sqlite'},
            {**jdbc,'schema':'pg_catalog'}, {**jdbc,'java_executable':''},
            {**jdbc,'jdbc_url':'jdbc:postgresql://[::1]:5432/dbnavi_test'},
        )
        for config in rejected:
            for validate in (validate_config_syntax,validate_config):
                with self.subTest(validator=validate.__name__,keys=tuple(config)),self.assertRaises(NaviError) as caught:
                    validate(config)
                self.assertEqual(caught.exception.code,'INVALID_ARGUMENT')
                self.assertNotIn('private',str(caught.exception))
        self.assertEqual(validate_config_syntax(sqlite),sqlite)
        self.assertEqual(validate_config(sqlite),sqlite)
        self.assertEqual(validate_config_syntax(jdbc),jdbc)
        self.assertEqual(validate_config(jdbc),jdbc)

    def test_unexpected_or_forged_validation_details_never_reach_guidance(self):
        forged=ProfileConfigError('name')
        forged.field='private-field'
        forged.message='private-path and private-password'
        for error in (RuntimeError('private-path and private-password'),forged):
            with patch('dbnavi.studio_profile_inputs.validate_config_syntax',side_effect=error):
                state=profile_input(self.jdbc)
            self.assertIsNone(state.config)
            self.assertIsNone(state.field)
            self.assertNotIn('private',state.message)


class ProfileErrorTests(unittest.TestCase):
    def test_manager_errors_use_fixed_allowlisted_codes_without_exception_text(self):
        errors=[NaviError(code,'private-password private-path SELECT secret') for code in ERROR_CODES]
        errors.extend((RuntimeError('private-password private-path'),
                       NaviError('private-code','private-message'),NaviError(['private-code'],'private-message')))
        for error in errors:
            for action in ('load','save','delete','connect','private-action',None):
                with self.subTest(error_type=type(error).__name__,action=action):
                    message=profile_error(error,action=action,engine='private-engine')
                    self.assertIn(message.split(' — ',1)[0],ERROR_CODES)
                    for private in ('private','SELECT secret'):
                        self.assertNotIn(private,message)

    def test_invalid_profile_guidance_does_not_describe_sql_binds(self):
        error=NaviError('INVALID_ARGUMENT','private SQL')
        messages={action:profile_error(error,action=action)
                  for action in ('load','save','delete','connect')}
        self.assertEqual(len(set(messages.values())),4)
        self.assertIn('profile store',messages['load'])
        self.assertIn('connection fields',messages['save'])
        self.assertIn('saved profile',messages['delete'])
        for message in messages.values():
            self.assertNotIn('SQL',message)
            self.assertNotIn('bind',message)

    def test_source_guidance_uses_engine_without_claiming_a_root_cause(self):
        error=NaviError('SOURCE_UNAVAILABLE','password authentication failed for private-user')
        jdbc=profile_error(error,action='connect',engine='jdbc')
        sqlite=profile_error(error,action='connect',engine='sqlite')
        self.assertIn('Java',jdbc)
        self.assertIn('JAR',jdbc)
        self.assertIn('PostgreSQL',jdbc)
        self.assertIn('SQLite file',sqlite)
        self.assertNotIn('Java',sqlite)
        for message in (jdbc,sqlite):
            self.assertNotIn('authentication failed',message)
            self.assertNotIn('private-user',message)
        self.assertIn('Reload',profile_error(NaviError('SQL_DENIED','private'),action='save'))


if __name__=='__main__':
    unittest.main()
