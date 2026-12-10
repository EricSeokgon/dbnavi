"""Frozen JDBC packaging evidence contracts; actual Java/EXE calls run in CI."""
from __future__ import annotations

from contextlib import ExitStack
import io
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from dbnavi import display_version
from dbnavi.studio_jdbc_runtime_check import JDBC_CHECKS
from scripts import build_studio_windows as build
from scripts import verify_studio_windows as verify


class WindowsJdbcPackagingTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix='studio JDBC packaging ')
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.source = self.root / 'source checkout'
        self.source.mkdir()
        self.bundle = self.root / 'DBNaviStudio'
        self.bundle.mkdir()
        (self.bundle / 'DBNaviStudio.exe').write_bytes(b'synthetic EXE')
        external = self.root / 'external dependencies'
        external.mkdir()
        self.config = {
            'schema_version': 1,
            'jdbc_url': 'jdbc:postgresql://127.0.0.1:55432/dbnavi_portable_check',
            'user': 'dbnavi_reader', 'schema': 'dbnavi_demo',
        }
        for key, name in (('java_executable', 'java.exe'), ('wire_jar', 'wire.jar'),
                          ('driver_jar', 'driver.jar')):
            path = external / name
            path.write_bytes(('synthetic ' + name).encode('ascii'))
            path.chmod(0o700)
            self.config[key] = str(path)
        self.config_path = self.root / 'fixture.json'
        self.config_path.write_text(json.dumps(self.config), encoding='utf-8')
        self.password = 'synthetic_reader_password_only'

    def report(self, jdbc=False):
        return {
            'schema_version': 1, 'product_version': display_version(),
            'scope': 'jdbc_portable_external' if jdbc else 'sqlite_portable',
            'status': 'passed', 'frozen': True,
            'runtime': {'python': '3.12.10', 'architecture_bits': 64,
                        'tk': '8.6.15', 'tcl': '8.6.15', 'sqlite': '3.49.1'},
            'checks': list(JDBC_CHECKS if jdbc else verify.RUNTIME_CHECKS), 'failure': None,
        }

    def fake_exe(self, calls, *, mutation=None, omit_jdbc=False):
        def run(executable, arguments, cwd, environment, timeout):
            jdbc = arguments[0] == '--check-jdbc-runtime'
            report_path = Path(arguments[1])
            calls.append((jdbc, report_path.exists(), timeout))
            self.assertTrue(Path(executable).is_file())
            self.assertTrue(any(ord(character) > 127 for character in str(executable)))
            self.assertFalse(Path(cwd).is_relative_to(self.source))
            self.assertEqual(environment.get('DBNAVI_STUDIO_CHECK_PASSWORD'), self.password if jdbc else None)
            if report_path.exists():
                if jdbc and mutation == 'existing_report':
                    report_path.write_bytes(b'changed existing report')
                return 2
            if jdbc:
                self.assertEqual(arguments[2], '--jdbc-check-config')
                copied_config_path = Path(arguments[3])
                self.assertTrue(any(ord(character) > 127 for character in str(copied_config_path)))
                copied = json.loads(copied_config_path.read_text(encoding='utf-8'))
                self.assertNotIn(self.password, copied_config_path.read_text(encoding='utf-8'))
                # Keep raw fixture input (which may use a Windows 8.3 temp
                # alias); the validated child config must contain its canonical
                # absolute spelling, not preserve that input alias.
                self.assertEqual(copied['java_executable'],
                                 str(Path(self.config['java_executable']).resolve(strict=True)))
                for key in ('wire_jar', 'driver_jar'):
                    dependency = Path(copied[key])
                    self.assertFalse(dependency.is_relative_to(self.source))
                    self.assertNotEqual(str(dependency), self.config[key])
                    self.assertTrue(str(dependency).isascii())
                    self.assertIn(' ', str(dependency))
                    self.assertFalse(dependency.is_relative_to(Path(executable).parent.parent))
                    self.assertEqual(dependency.read_bytes(), Path(self.config[key]).read_bytes())
                if omit_jdbc:
                    return 0
                if mutation == 'copied_config':
                    copied_config_path.write_text('{}', encoding='utf-8')
                elif mutation == 'original_config':
                    self.config_path.write_text('{}', encoding='utf-8')
                elif mutation in ('copied_driver', 'original_driver', 'java'):
                    target = (copied['driver_jar'] if mutation == 'copied_driver' else
                              self.config['driver_jar'] if mutation == 'original_driver' else
                              self.config['java_executable'])
                    Path(target).write_bytes(b'mutated external dependency')
            report_path.write_text(json.dumps(self.report(jdbc)), encoding='utf-8')
            return 0
        return run

    def verify_fixture(self, calls, **options):
        with patch.object(verify.sys, 'platform', 'win32'), \
                patch.dict(os.environ, {'DBNAVI_STUDIO_CHECK_PASSWORD': self.password}), \
                patch.object(verify, '_windows_directory', return_value=self.root / 'Windows'), \
                patch.object(verify.shutil, 'which', return_value=None), \
                patch.object(verify, '_open_and_close'), \
                patch.object(verify, '_run', side_effect=self.fake_exe(calls, **options)):
            return verify.verify_bundle(self.bundle, source_directory=self.source,
                                        jdbc_check_config=self.config_path)

    def test_jdbc_evidence_requires_every_check_and_cannot_replace_sqlite_report(self):
        raw = json.dumps(self.report(True)).encode()
        self.assertEqual(verify.validate_runtime_report(raw, display_version(), jdbc=True), self.report(True))
        with self.assertRaises(verify.PortableVerificationError):
            verify.validate_runtime_report(raw, display_version())
        with self.assertRaises(verify.PortableVerificationError):
            verify.validate_runtime_report(json.dumps(self.report()).encode(), display_version(), jdbc=True)
        for check in JDBC_CHECKS:
            with self.subTest(missing_check=check):
                report = self.report(True)
                report['checks'].remove(check)
                with self.assertRaises(verify.PortableVerificationError):
                    verify.validate_runtime_report(json.dumps(report).encode(), display_version(), jdbc=True)
        for key, value in (('frozen', False), ('status', 'failed'), ('schema_version', True),
                           ('failure', {'code': 'CHECK_FAILED', 'check': 'jdbc_parameterized_read'})):
            report = self.report(True)
            report[key] = value
            with self.subTest(field=key), self.assertRaises(verify.PortableVerificationError):
                verify.validate_runtime_report(json.dumps(report).encode(), display_version(), jdbc=True)

    def test_jdbc_failure_summary_never_exposes_unrecognized_data(self):
        failure = {'code': 'CONFIGURATION_INVALID', 'check': 'configuration'}
        self.assertEqual(verify.runtime_failure_summary(json.dumps({'failure': failure}).encode(), jdbc=True),
                         'CONFIGURATION_INVALID/configuration')
        for value in ({'code': self.password, 'check': 'configuration'},
                      {'code': 'CHECK_FAILED', 'check': 'private JDBC URL'},
                      {**failure, 'detail': self.password}):
            self.assertEqual(verify.runtime_failure_summary(json.dumps({'failure': value}).encode(), jdbc=True),
                             'no valid failure report')

    def test_bundle_runs_both_diagnostics_and_preserves_external_inputs(self):
        config_before = self.config_path.read_bytes()
        calls = []
        result = self.verify_fixture(calls)
        self.assertEqual(calls, [(False, False, 180), (False, True, 20),
                                 (True, False, 180), (True, True, 20)])
        self.assertEqual(result['scope'], 'sqlite_jdbc_external_portable')
        self.assertEqual(result['runtime_report'], self.report())
        self.assertEqual(result['jdbc_runtime_report'], self.report(True))
        self.assertEqual(self.config_path.read_bytes(), config_before)
        self.assertEqual(result['external_runtime'], {
            key + '_sha256': verify.file_sha256(self.config[key])
            for key in ('java_executable', 'wire_jar', 'driver_jar')})
        self.assertNotIn(self.password, json.dumps(result))
        for check in ('existing_jdbc_report_preserved', 'jdbc_configuration_unchanged',
                      'external_dependencies_unchanged'):
            self.assertIn(check, result['checks'])

    def test_success_exit_without_jdbc_evidence_fails(self):
        with self.assertRaisesRegex(verify.PortableVerificationError, 'JDBC runtime report was not created'):
            self.verify_fixture([], omit_jdbc=True)

    def test_report_config_and_dependency_mutations_are_rejected(self):
        paths = [self.config_path, *(Path(self.config[key])
                                    for key in ('java_executable', 'wire_jar', 'driver_jar'))]
        original = {path: path.read_bytes() for path in paths}
        for mutation in ('existing_report', 'copied_config', 'original_config',
                         'copied_driver', 'original_driver', 'java'):
            try:
                with self.subTest(mutation=mutation), self.assertRaises(verify.PortableVerificationError):
                    self.verify_fixture([], mutation=mutation)
            finally:
                for path, raw in original.items():
                    path.write_bytes(raw)

    def test_bad_configuration_cli_uses_fixed_failure_without_traceback(self):
        self.config_path.write_text('{"private":"' + self.password + '"}', encoding='utf-8')
        output = io.StringIO()
        with patch.object(verify.sys, 'platform', 'win32'), patch('sys.stderr', output):
            self.assertEqual(verify.main(['--bundle-directory', str(self.bundle), '--source-directory', str(self.source),
                                          '--jdbc-check-config', str(self.config_path)]), 1)
        self.assertEqual(output.getvalue(), 'FAIL frozen Windows Studio verification.\n')

    def test_builder_requires_initial_and_final_archive_jdbc_verification(self):
        for failing_pass in (None, 1, 2):
            with self.subTest(failing_pass=failing_pass):
                output = self.root / ('output-' + str(failing_pass))
                calls = []

                def fake_build(command, **kwargs):
                    destination = Path(command[command.index('--distpath') + 1]) / build.BUNDLE_NAME
                    destination.mkdir(parents=True)
                    (destination / 'DBNaviStudio.exe').write_bytes(b'synthetic built EXE')
                    return subprocess.CompletedProcess(command, 0)

                def fake_verify(bundle_directory, *, source_directory, jdbc_check_config):
                    self.assertEqual(Path(jdbc_check_config), self.config_path)
                    self.assertEqual(Path(source_directory), build.ROOT)
                    calls.append(Path(bundle_directory))
                    if len(calls) == failing_pass:
                        raise verify.PortableVerificationError('Synthetic failed frozen evidence.')
                    return {'schema_version': 1, 'status': 'passed', 'scope': 'sqlite_jdbc_external_portable',
                            'runtime_report': self.report(), 'jdbc_runtime_report': self.report(True)}

                with ExitStack() as stack:
                    stack.enter_context(patch.object(build, 'ROOT', self.source))
                    stack.enter_context(patch.object(build, 'validate_build_runtime'))
                    stack.enter_context(patch.object(build, 'source_revision', return_value='a' * 40))
                    stack.enter_context(patch.object(build.platform, 'platform', return_value='synthetic-platform'))
                    stack.enter_context(patch.dict(os.environ, {'DBNAVI_STUDIO_CHECK_PASSWORD': self.password}))
                    stack.enter_context(patch.object(build.subprocess, 'run', side_effect=fake_build))
                    stack.enter_context(patch.object(build, 'collect_notices'))
                    stack.enter_context(patch.object(build, 'verify_bundle', side_effect=fake_verify))
                    if failing_pass is None:
                        result = build.build(output, jdbc_check_config=self.config_path)
                        self.assertEqual(result['scope'], 'sqlite_jdbc_external_portable')
                        self.assertTrue((output / 'build-result.json').is_file())
                    else:
                        with self.assertRaises(verify.PortableVerificationError):
                            build.build(output, jdbc_check_config=self.config_path)
                        self.assertFalse((output / 'build-result.json').exists())
                self.assertEqual(len(calls), failing_pass or 2)
                if len(calls) == 2:
                    self.assertNotEqual(calls[0], calls[1])
                    self.assertFalse(calls[1].is_relative_to(output))

    def test_builder_missing_password_stops_before_output_or_pyinstaller(self):
        output = self.root / 'never allocated'
        with patch.object(build, 'validate_build_runtime'), \
                patch.object(build, 'source_revision', return_value='a' * 40), \
                patch.dict(os.environ, {'DBNAVI_STUDIO_CHECK_PASSWORD': ''}), \
                patch.object(build.subprocess, 'run') as process:
            with self.assertRaises(build.WindowsBuildError):
                build.build(output, jdbc_check_config=self.config_path)
        process.assert_not_called()
        self.assertFalse(output.exists())


if __name__ == '__main__':
    unittest.main()
