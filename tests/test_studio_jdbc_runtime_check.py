from __future__ import annotations

import json
import os
from pathlib import Path
import sys
import subprocess
import tempfile
import unittest
from unittest.mock import Mock, patch

from dbnavi import display_version
from dbnavi.core import VERSION
from dbnavi import studio_jdbc_runtime_check as diagnostics


PASSWORD = 'disposable-diagnostic-secret-2981'


def completed(report, config, password):
    report['runtime']['tk'] = '8.6.15'
    report['runtime']['tcl'] = '8.6.15'
    report['checks'].extend(diagnostics.JDBC_CHECKS)


class StudioJdbcRuntimeCheckTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.directory = Path(self.temporary.name) / 'JDBC 확인 공간'
        self.directory.mkdir()
        self.java = self.directory / 'java.exe'
        self.java.write_bytes(b'MZ synthetic executable; never run by unit tests')
        self.java.chmod(0o700)
        self.wire = self.directory / 'wire.jar'
        self.driver = self.directory / 'driver.jar'
        self.wire.write_bytes(b'synthetic wire JAR; never run')
        self.driver.write_bytes(b'synthetic JDBC driver; never run')
        self.config = {'schema_version': 1, 'jdbc_url': 'jdbc:postgresql://127.0.0.1:55432/dbnavi_portable_check',
                       'user': 'dbnavi_reader', 'schema': 'dbnavi_demo',
                       'wire_jar': str(self.wire), 'driver_jar': str(self.driver),
                       'java_executable': str(self.java)}
        # Windows TEMP may use an 8.3 alias; the loader returns resolved paths.
        self.expected_config = {**self.config, **{name: str(Path(self.config[name]).resolve())
                                for name in ('wire_jar', 'driver_jar', 'java_executable')}}
        self.config_path = self.directory / 'fixture.json'
        self.save_config(self.config)
        self.password = patch.dict(os.environ, {diagnostics.PASSWORD_VARIABLE: PASSWORD})
        self.password.start()
        self.addCleanup(self.password.stop)

    def save_config(self, value):
        self.config_path.write_text(json.dumps(value), encoding='utf-8')

    def report(self, name='report.json'):
        return self.directory / name

    def read(self, path):
        raw = path.read_bytes()
        self.assertLessEqual(len(raw), diagnostics.MAX_REPORT_BYTES)
        self.assertTrue(raw.endswith(b'\n'))
        return json.loads(raw)

    def test_config_loader_is_bounded_non_secret_canonical_and_has_no_source_io(self):
        original = self.config_path.read_bytes()
        with patch('dbnavi.studio_profiles.JdbcService') as source, \
                patch('dbnavi.studio_profiles.init_profile_store') as profile, \
                patch.object(diagnostics, '_exercise_runtime') as exercise, \
                patch.dict(os.environ, {}, clear=True):
            actual = diagnostics.load_jdbc_check_config(self.config_path)
        self.assertEqual(actual, self.expected_config)
        self.assertNotIn('password', actual)
        self.assertEqual(self.config_path.read_bytes(), original)
        source.assert_not_called()
        profile.assert_not_called()
        exercise.assert_not_called()

    def test_unknown_secret_missing_fields_and_outside_loopback_are_rejected_before_runtime(self):
        cases = [
            {**self.config, 'password': PASSWORD},
            {**self.config, 'allow_tables': ['customers']},
            {**self.config, 'schema_version': True},
            {**self.config, 'schema_version': 2},
            {key: value for key, value in self.config.items() if key != 'java_executable'},
            {**self.config, 'jdbc_url': 'jdbc:postgresql://remote.example:5432/db'},
            {**self.config, 'jdbc_url': 'jdbc:postgresql://127.0.0.1:5432/db?password=private'},
            {**self.config, 'java_executable': 'java'},
            {**self.config, 'schema': 'pg_catalog'},
        ]
        for index, config in enumerate(cases):
            self.save_config(config)
            path = self.report('invalid-' + str(index) + '.json')
            with self.subTest(index=index), patch.object(diagnostics, '_exercise_runtime') as exercise:
                self.assertEqual(diagnostics.check_jdbc_runtime(path, self.config_path), 1)
            exercise.assert_not_called()
            self.assertEqual(self.read(path)['failure'],
                             {'code': 'CONFIGURATION_INVALID', 'check': 'configuration'})
            self.assertNotIn(PASSWORD, path.read_text())
            self.assertNotIn(str(self.directory), path.read_text())

    def test_duplicate_oversized_and_malformed_config_never_start_runtime(self):
        raw = json.dumps(self.config)
        cases = [raw[:-1] + ',"schema_version":1}', b'{' + b'x' * diagnostics.MAX_CONFIG_BYTES,
                 b'[]', b'{"schema_version":', b'\xff']
        for index, value in enumerate(cases):
            self.config_path.write_bytes(value.encode() if isinstance(value, str) else value)
            with self.subTest(index=index), patch.object(diagnostics, '_exercise_runtime') as exercise:
                path = self.report('malformed-' + str(index) + '.json')
                self.assertEqual(diagnostics.check_jdbc_runtime(path, self.config_path), 1)
            exercise.assert_not_called()
            self.assertEqual(self.read(path)['failure']['check'], 'configuration')

    def test_unavailable_files_and_windows_script_launch_are_rejected(self):
        missing = self.directory / 'missing.jar'
        directory = self.directory / 'directory.jar'
        directory.mkdir()
        for index, field in enumerate(('wire_jar', 'driver_jar', 'java_executable')):
            for target in (missing, directory):
                self.save_config({**self.config, field: str(target)})
                with self.subTest(field=field, target=target.name), self.assertRaisesRegex(
                        ValueError, '^Invalid JDBC diagnostic configuration$'):
                    diagnostics.load_jdbc_check_config(self.config_path)
        script = self.directory / 'java.cmd'
        script.write_bytes(b'@echo private')
        script.chmod(0o700)
        self.save_config({**self.config, 'java_executable': str(script)})
        with patch.object(sys, 'platform', 'win32'), self.assertRaises(ValueError):
            diagnostics.load_jdbc_check_config(self.config_path)

    @unittest.skipIf(sys.platform == 'win32', 'POSIX executable mode is checked only on POSIX')
    def test_nonexecutable_java_file_is_rejected(self):
        self.java.chmod(0o600)
        with self.assertRaises(ValueError):
            diagnostics.load_jdbc_check_config(self.config_path)

    def test_missing_explicit_password_never_falls_back_to_ambient_reader_or_pg_password(self):
        for index, password in enumerate((None, '', 'x' * 4097, '\x00')):
            environment = {'DBNAVI_DB_PASSWORD': PASSWORD, 'PGPASSWORD': PASSWORD}
            if password is not None:
                environment[diagnostics.PASSWORD_VARIABLE] = password
            with self.subTest(index=index), patch.object(diagnostics.os, 'environ', environment), \
                    patch.object(diagnostics, '_exercise_runtime') as exercise:
                path = self.report('password-' + str(index) + '.json')
                self.assertEqual(diagnostics.check_jdbc_runtime(path, self.config_path), 1)
            exercise.assert_not_called()
            self.assertEqual(self.read(path)['failure'],
                             {'code': 'CONFIGURATION_INVALID', 'check': 'configuration'})

    def test_report_conflict_rejects_before_config_password_gui_or_source_and_preserves_file(self):
        path = self.report()
        original = b'private previous report\x00\xff'
        path.write_bytes(original)
        with patch.object(diagnostics, '_load_settings') as settings, \
                patch.object(diagnostics, '_exercise_runtime') as exercise:
            self.assertEqual(diagnostics.check_jdbc_runtime(path, self.config_path), 2)
        settings.assert_not_called()
        exercise.assert_not_called()
        self.assertEqual(path.read_bytes(), original)

    def test_invalid_output_parent_is_not_created_or_used(self):
        path = self.directory / 'not-created' / 'report.json'
        with patch.object(diagnostics, '_load_settings') as settings:
            self.assertEqual(diagnostics.check_jdbc_runtime(path, self.config_path), 2)
        settings.assert_not_called()
        self.assertFalse(path.parent.exists())

    def test_success_report_identifies_external_jdbc_scope_and_frozen_runtime_without_secrets(self):
        path = self.report()
        with patch.object(diagnostics, '_exercise_runtime', side_effect=completed) as exercise, \
                patch.object(sys, 'frozen', True, create=True), \
                patch.object(sys, 'stdin', None), patch.object(sys, 'stdout', None), \
                patch.object(sys, 'stderr', None):
            self.assertEqual(diagnostics.check_jdbc_runtime(path, self.config_path), 0)
        report = self.read(path)
        self.assertEqual(set(report), {'schema_version', 'product_version', 'scope', 'status',
                                      'frozen', 'runtime', 'checks', 'failure'})
        self.assertEqual(report['schema_version'], 1)
        self.assertEqual(report['product_version'], display_version())
        self.assertEqual(report['scope'], 'jdbc_portable_external')
        self.assertEqual(report['status'], 'passed')
        self.assertIs(report['frozen'], True)
        self.assertIsNone(report['failure'])
        self.assertEqual(report['checks'], list(diagnostics.JDBC_CHECKS))
        self.assertEqual(set(report['runtime']), {'python', 'architecture_bits', 'tk', 'tcl', 'sqlite'})
        self.assertEqual(exercise.call_args.args[1:], (self.expected_config, PASSWORD))
        self.assertNotIn(PASSWORD, path.read_text())
        self.assertNotIn(str(self.directory), path.read_text())
        self.assertNotIn(self.config['jdbc_url'], path.read_text())

    def test_failure_only_records_fixed_stage_without_exception_or_partial_data(self):
        path = self.report()
        private = 'password=' + PASSWORD + ' java=' + str(self.java)
        with patch.object(diagnostics, '_exercise_runtime', side_effect=RuntimeError(private)):
            self.assertEqual(diagnostics.check_jdbc_runtime(path, self.config_path), 1)
        report = self.read(path)
        self.assertEqual(report['failure'], {'code': 'CHECK_FAILED', 'check': 'runtime'})
        self.assertNotIn(PASSWORD, path.read_text())
        self.assertNotIn(str(self.directory), path.read_text())

    def test_named_failure_keeps_completed_prefix_but_clamps_unknown_vocabulary(self):
        def partial(report, _config, _password):
            report['checks'].append('jdbc_profile_saved')
            raise diagnostics._CheckFailure('jdbc_connection_test')

        path = self.report()
        with patch.object(diagnostics, '_exercise_runtime', side_effect=partial):
            self.assertEqual(diagnostics.check_jdbc_runtime(path, self.config_path), 1)
        self.assertEqual(self.read(path)['checks'], ['jdbc_profile_saved'])
        self.assertEqual(self.read(path)['failure'], {'code': 'CHECK_FAILED', 'check': 'jdbc_connection_test'})
        path = self.report('unknown.json')
        failure = diagnostics._CheckFailure(str(self.directory), PASSWORD)
        with patch.object(diagnostics, '_exercise_runtime', side_effect=failure):
            self.assertEqual(diagnostics.check_jdbc_runtime(path, self.config_path), 1)
        self.assertEqual(self.read(path)['failure'], {'code': 'CHECK_FAILED', 'check': 'runtime'})

    def test_missing_reordered_checks_and_missing_versions_cannot_report_success(self):
        cases = ([], list(reversed(diagnostics.JDBC_CHECKS)), list(diagnostics.JDBC_CHECKS[:-1]),
                 list(diagnostics.JDBC_CHECKS))
        for index, checks in enumerate(cases):
            def incomplete(report, _config, _password):
                report['checks'].extend(checks)
            path = self.report('incomplete-' + str(index) + '.json')
            with self.subTest(index=index), patch.object(diagnostics, '_exercise_runtime', side_effect=incomplete):
                self.assertEqual(diagnostics.check_jdbc_runtime(path, self.config_path), 1)
            self.assertEqual(self.read(path)['status'], 'failed')
            self.assertEqual(self.read(path)['failure'], {'code': 'CHECK_FAILED', 'check': 'runtime'})

    def test_unexpected_internal_fields_are_not_written_even_when_small(self):
        def injected(report, config, password):
            completed(report, config, password)
            report['unexpected'] = password
        path = self.report()
        with patch.object(diagnostics, '_exercise_runtime', side_effect=injected):
            self.assertEqual(diagnostics.check_jdbc_runtime(path, self.config_path), 1)
        self.assertNotIn('unexpected', self.read(path))
        self.assertNotIn(PASSWORD, path.read_text())

    def test_process_observer_forwards_exact_arguments_and_return_object(self):
        request = json.dumps({'version': VERSION, 'request_id': 'diagnostic-request',
                              'method': 'capabilities.get', 'params': {}}).encode()
        response = json.dumps({'version': VERSION, 'request_id': 'diagnostic-request',
                               'ok': True, 'result': {}}).encode()
        command = [str(self.java), '-cp', str(self.wire), 'io.dbnavi.WireMain']
        environment = {'DBNAVI_DB_PASSWORD': PASSWORD}
        result = subprocess.CompletedProcess(command, 0, response,
                    b'Could not find or load main class io.dbnavi.WireMain')
        original = Mock(return_value=result)
        failures = []
        observed = diagnostics._observed_runner(original, failures)
        actual = observed(command, input=request, env=environment, timeout=20)
        self.assertIs(actual, result)
        self.assertIs(original.call_args.args[0], command)
        self.assertIs(original.call_args.kwargs['env'], environment)
        self.assertIs(original.call_args.kwargs['input'], request)
        self.assertEqual(original.call_args.kwargs['timeout'], 20)
        self.assertEqual(failures, [])  # stderr text alone never labels a successful process.

    def test_nonzero_java_result_only_records_fixed_categories_in_report(self):
        cases = ((b'Could not find or load main class io.dbnavi.WireMain', 'jdbc_java_main_class_unavailable'),
                 (b'Error: could not find java.dll', 'jdbc_java_runtime_unavailable'),
                 (b'private arbitrary child failure', 'jdbc_java_exit_failed'))
        for index, (message, category) in enumerate(cases):
            def exercise(report, config, password):
                failures = []
                stderr = message + b' ' + password.encode() + b' ' + str(self.directory).encode()
                result = subprocess.CompletedProcess(['private-java-command'], 1, b'', stderr)
                observed = diagnostics._observed_runner(Mock(return_value=result), failures)
                self.assertIs(observed(['private-java-command'], input=b'{}'), result)
                self.assertEqual(failures, [category])
                raise diagnostics._CheckFailure(failures[-1])
            path = self.report('java-failure-' + str(index) + '.json')
            with self.subTest(category=category), patch.object(diagnostics, '_exercise_runtime', side_effect=exercise):
                self.assertEqual(diagnostics.check_jdbc_runtime(path, self.config_path), 1)
            self.assertEqual(self.read(path)['failure'], {'code': 'CHECK_FAILED', 'check': category})
            self.assertNotIn(PASSWORD, path.read_text())
            self.assertNotIn(str(self.directory), path.read_text())
            self.assertNotIn('private-java-command', path.read_text())

    def test_wire_failure_categories_require_bounded_valid_matching_envelopes(self):
        request = json.dumps({'version': VERSION, 'request_id': 'check-1'}).encode()
        cases = [('SOURCE_UNAVAILABLE', 'jdbc_wire_source_unavailable'),
                 ('SQL_DENIED', 'jdbc_wire_denied'), ('QUERY_FAILED', 'jdbc_wire_failed'),
                 ('private_error_code', 'jdbc_wire_invalid_response')]
        for code, expected in cases:
            response = json.dumps({'version': VERSION, 'request_id': 'check-1', 'ok': False,
                'error': {'code': code, 'message': PASSWORD + str(self.directory)}}).encode()
            result = subprocess.CompletedProcess(['private'], 0, response, b'')
            with self.subTest(code=code):
                self.assertEqual(diagnostics._process_failure_stage(result, request), expected)
        invalid = [b'private invalid JSON', b'x' * (diagnostics.MAX_OUTPUT + 2),
                   json.dumps({'version': VERSION, 'request_id': 'wrong-id', 'ok': False,
                    'error': {'code': 'SQL_DENIED', 'message': PASSWORD}}).encode()]
        for index, response in enumerate(invalid):
            result = subprocess.CompletedProcess(['private'], 0, response, b'')
            with self.subTest(invalid=index):
                self.assertEqual(diagnostics._process_failure_stage(result, request), 'jdbc_wire_invalid_response')

    def test_process_observer_preserves_original_spawn_and_timeout_exceptions(self):
        errors = [(OSError(PASSWORD + str(self.directory)), 'jdbc_java_start_failed'),
                  (subprocess.TimeoutExpired('private-command', 20, output=PASSWORD.encode()), 'jdbc_java_timeout')]
        for error, expected in errors:
            original = Mock(side_effect=error)
            failures = []
            observed = diagnostics._observed_runner(original, failures)
            with self.subTest(expected=expected), self.assertRaises(type(error)) as caught:
                observed(['private-command'], input=b'{}', env={'password': PASSWORD}, timeout=20)
            self.assertIs(caught.exception, error)
            self.assertEqual(failures, [expected])
            original.assert_called_once_with(['private-command'], input=b'{}',
                                             env={'password': PASSWORD}, timeout=20)

    def test_stream_or_flush_failure_closes_report_and_returns_output_failure(self):
        path = self.report('fdopen.json')
        with patch.object(diagnostics.os, 'fdopen', side_effect=OSError('private')), \
                patch.object(diagnostics.os, 'close', wraps=os.close) as close, \
                patch.object(diagnostics, '_load_settings') as settings:
            self.assertEqual(diagnostics.check_jdbc_runtime(path, self.config_path), 2)
        close.assert_called_once()
        settings.assert_not_called()
        path = self.report('flush.json')
        with patch.object(diagnostics, '_exercise_runtime', side_effect=completed), \
                patch.object(diagnostics.os, 'fsync', side_effect=OSError('private')):
            self.assertEqual(diagnostics.check_jdbc_runtime(path, self.config_path), 2)
        with path.open('ab'):
            pass


if __name__ == '__main__':
    unittest.main()
