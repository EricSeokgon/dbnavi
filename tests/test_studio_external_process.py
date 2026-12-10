import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

from dbnavi import external_process as external
from dbnavi.core import VERSION
from dbnavi.wire import JdbcService, encode


class FakeProcess:
    def __init__(self, response=b'{}', *, timeout=False):
        self.response = response
        self.timeout = timeout
        self.returncode = 0
        self.calls = []

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.calls.append('close')

    def communicate(self, data=None, timeout=None):
        self.calls.append(('communicate', data, timeout))
        if self.timeout and timeout is not None:
            raise subprocess.TimeoutExpired('private-java-command', timeout)
        return self.response, b'private-child-stderr'

    def kill(self):
        self.calls.append('kill')

    def wait(self):
        self.calls.append('wait')


class FakeDll:
    def __init__(self, directory):
        self.directory = directory
        self.calls = []

    def read(self):
        self.calls.append(('read', self.directory))
        return self.directory

    def write(self, directory):
        self.calls.append(('write', directory))
        self.directory = directory


class ExternalProcessTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.bundle = self.root / '묶음 폴더' / '_internal'
        self.bundle.mkdir(parents=True)
        self.java = self.root / '외부 Java' / 'bin' / 'java.exe'
        self.java.parent.mkdir(parents=True)
        self.java.touch()
        self.environment = {'PATH': str(self.java.parent), 'SystemRoot': 'C:\\Windows',
                            'DBNAVI_DB_PASSWORD': 'private-reader-password'}
        self.dll = FakeDll(str(self.bundle))

    def frozen(self):
        return patch.multiple(sys, platform='win32', frozen=True,
                              _MEIPASS=str(self.bundle), create=True)

    def call(self, process=None, command=None):
        process = process or FakeProcess()
        with self.frozen(), patch.object(external, '_DllDirectory', return_value=self.dll), \
                patch.object(external.subprocess, 'Popen', return_value=process) as spawn:
            result = external.run_external(command or ['java', '-cp', 'chosen.jar', 'io.dbnavi.WireMain'],
                                           input=b'wire', env=self.environment, timeout=20)
        return result, process, spawn

    def test_child_path_uses_windows_boundaries_and_preserves_parent_environment(self):
        bundle = r'C:\App Folder\_internal'
        environment = {'Path': r'"C:\APP Folder\_internal";C:\App Folder\_internal\libs;'
                       r'C:\App Folder\_internal-other;D:\Java\bin;C:\Windows\System32',
                       '_PYI_APPLICATION_HOME_DIR': 'private-bundle-path',
                       '_MEIPASS2': 'private-bundle-path', 'SystemRoot': r'C:\Windows',
                       'DBNAVI_DB_PASSWORD': 'private-reader-password'}
        before = dict(environment)
        child = external._external_environment(environment, bundle)
        self.assertEqual(environment, before)
        self.assertEqual(child['Path'],
                         r'C:\App Folder\_internal-other;D:\Java\bin;C:\Windows\System32')
        self.assertEqual(child['DBNAVI_DB_PASSWORD'], environment['DBNAVI_DB_PASSWORD'])
        self.assertEqual(child['SystemRoot'], environment['SystemRoot'])
        self.assertNotIn('_PYI_APPLICATION_HOME_DIR', child)
        self.assertNotIn('_MEIPASS2', child)

    def test_ambiguous_windows_path_mapping_rejected(self):
        with self.assertRaises(OSError):
            external._external_environment({'PATH': 'one', 'Path': 'two'}, str(self.bundle))

    def test_path_fallback_resolves_external_exe_and_restores_before_communication(self):
        process = FakeProcess()
        original = process.communicate
        def communicate(*args, **kwargs):
            self.assertEqual(self.dll.directory, str(self.bundle))
            return original(*args, **kwargs)
        process.communicate = communicate
        before = dict(self.environment)
        result, process, spawn = self.call(process)
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout, b'{}')
        self.assertEqual(spawn.call_args.args[0][0], str(self.java.resolve()))
        self.assertEqual(spawn.call_args.kwargs['creationflags'], 0x08000000)
        self.assertEqual(spawn.call_args.kwargs['env'], before)
        self.assertIsNot(spawn.call_args.kwargs['env'], self.environment)
        self.assertEqual(self.environment, before)
        self.assertEqual(self.dll.calls, [('read', str(self.bundle)), ('write', None),
                                          ('write', str(self.bundle))])
        self.assertEqual(process.calls, [('communicate', b'wire', 20), 'close'])

    def test_explicit_external_executable_does_not_fall_back_to_path(self):
        self.environment['PATH'] = str(self.bundle)
        result, _, _ = self.call(command=[str(self.java), '-version'])
        self.assertEqual(result.args, [str(self.java.resolve()), '-version'])
        with self.frozen(), patch.object(external, '_spawn') as spawn:
            with self.assertRaises(OSError):
                external.run_external([str(self.root / 'missing.exe')], input=b'',
                                      env={'PATH': str(self.java.parent)}, timeout=20)
            spawn.assert_not_called()

    def test_bundle_executable_and_batch_wrapper_rejected_before_spawn(self):
        bundled = self.bundle / 'java.exe'
        bundled.touch()
        wrapper = self.java.with_suffix('.cmd')
        wrapper.touch()
        for command in ([str(bundled)], [str(wrapper)], ['java.cmd'], ['relative/java.exe']):
            with self.subTest(command=command), self.frozen(), \
                    patch.object(external, '_spawn') as spawn:
                with self.assertRaises(OSError):
                    external.run_external(command, input=b'', env=self.environment, timeout=20)
                spawn.assert_not_called()

    def test_relative_or_empty_path_does_not_search_current_directory(self):
        for value in ('', '.', 'relative', ';.;relative;'):
            with self.subTest(value=value), self.frozen(), patch.object(external, '_spawn') as spawn:
                with self.assertRaises(OSError):
                    external.run_external(['java'], input=b'', env={'PATH': value}, timeout=20)
                spawn.assert_not_called()

    def test_missing_frozen_bundle_rejected_before_native_api(self):
        for value in (None, '', 'relative'):
            with self.subTest(value=value), self.frozen(), \
                    patch.object(sys, '_MEIPASS', value), patch.object(external, '_DllDirectory') as api:
                with self.assertRaises(OSError):
                    external.run_external(['java'], input=b'', env=self.environment, timeout=20)
                api.assert_not_called()

    def test_foreign_or_empty_dll_directory_is_preserved(self):
        for directory in ('', str(self.root / 'external dlls')):
            with self.subTest(directory=directory):
                self.dll = FakeDll(directory)
                self.call()
                self.assertEqual(self.dll.calls, [('read', directory)])
                self.assertEqual(self.dll.directory, directory)

    def test_spawn_failure_restores_parent_dll_directory(self):
        with self.frozen(), patch.object(external, '_DllDirectory', return_value=self.dll), \
                patch.object(external.subprocess, 'Popen', side_effect=OSError('private-launch-error')):
            with self.assertRaises(OSError):
                external.run_external(['java'], input=b'', env=self.environment, timeout=20)
        self.assertEqual(self.dll.directory, str(self.bundle))
        self.assertEqual(self.dll.calls[-1], ('write', str(self.bundle)))

    def test_reset_failure_does_not_spawn_and_attempts_restoration(self):
        original = self.dll.write
        def write(directory):
            original(directory)
            if directory is None:
                raise OSError('private-reset-error')
        self.dll.write = write
        with self.frozen(), patch.object(external, '_DllDirectory', return_value=self.dll), \
                patch.object(external.subprocess, 'Popen') as spawn:
            with self.assertRaises(OSError):
                external.run_external(['java'], input=b'', env=self.environment, timeout=20)
        spawn.assert_not_called()
        self.assertEqual(self.dll.directory, str(self.bundle))

    def test_restore_failure_kills_and_reaps_child(self):
        original = self.dll.write
        def write(directory):
            if directory is not None:
                raise OSError('private-restore-error')
            original(directory)
        self.dll.write = write
        process = FakeProcess()
        with self.assertRaises(OSError):
            self.call(process)
        self.assertEqual(process.calls, ['kill', ('communicate', None, None)])

    def test_timeout_kills_and_reaps_after_parent_state_restored(self):
        process = FakeProcess(timeout=True)
        with self.assertRaises(subprocess.TimeoutExpired):
            self.call(process)
        self.assertEqual(self.dll.directory, str(self.bundle))
        self.assertEqual(process.calls, [('communicate', b'wire', 20), 'kill',
                                          ('communicate', None, None), 'close'])

    def test_concurrent_launches_restore_individually_without_locking_child_wait(self):
        first_spawned = threading.Event()
        second_spawned = threading.Event()
        second_attempted = threading.Event()
        release_first = threading.Event()
        class ObservedLock:
            def __init__(self):
                self.lock = threading.RLock()
            def __enter__(self):
                if threading.current_thread().name == 'second-java-launch':
                    second_attempted.set()
                self.lock.acquire()
            def __exit__(self, *args):
                self.lock.release()
        first = FakeProcess()
        second = FakeProcess()
        original = first.communicate
        def communicate(*args, **kwargs):
            self.assertTrue(second_spawned.wait(5), 'launch lock was held during child wait')
            return original(*args, **kwargs)
        first.communicate = communicate
        def spawn(command, **kwargs):
            self.assertIsNone(self.dll.directory)
            if command[-1] == 'first':
                first_spawned.set()
                self.assertTrue(release_first.wait(5), 'first launch was not released')
                return first
            second_spawned.set()
            return second
        failures = []
        def run(label):
            try:
                external.run_external(['java', label], input=b'', env=self.environment, timeout=20)
            except BaseException as exc:
                failures.append(exc)
        with self.frozen(), patch.object(external, '_DllDirectory', return_value=self.dll), \
                patch.object(external, '_DLL_LOCK', ObservedLock()), \
                patch.object(external.subprocess, 'Popen', side_effect=spawn):
            a = threading.Thread(target=run, args=('first',))
            b = threading.Thread(target=run, args=('second',), name='second-java-launch')
            try:
                a.start()
                self.assertTrue(first_spawned.wait(5))
                b.start()
                self.assertTrue(second_attempted.wait(5))
                self.assertFalse(second_spawned.is_set(), 'overlapping DLL reset windows')
            finally:
                release_first.set()
            a.join(10)
            b.join(10)
        self.assertFalse(a.is_alive() or b.is_alive())
        self.assertEqual(failures, [])
        self.assertEqual(self.dll.directory, str(self.bundle))
        self.assertEqual(self.dll.calls, [('read', str(self.bundle)), ('write', None),
            ('write', str(self.bundle)), ('read', str(self.bundle)), ('write', None),
            ('write', str(self.bundle))])

    def test_jdbc_frozen_dispatch_keeps_reader_isolation_and_redacts_errors(self):
        jar = self.root / 'wire.jar'
        jar.touch()
        config = {'DBNAVI_JDBC_URL': 'jdbc:postgresql://127.0.0.1:5432/disposable',
                  'DBNAVI_DB_USER': 'reader', 'DBNAVI_DB_PASSWORD': 'private-reader-password',
                  'DBNAVI_DB_SCHEMA': 'example', 'DBNAVI_ALLOWED_TABLES': 'orders'}
        service = JdbcService(jar, java=str(self.java), read_config=config)
        request = {'version': VERSION, 'request_id': 'fixture', 'method': 'capabilities.get', 'params': {}}
        response = {'version': VERSION, 'request_id': 'fixture', 'ok': True, 'result': {}}
        process = subprocess.CompletedProcess([], 0, encode(response), b'')
        ambient = {'DBNAVI_DB_PASSWORD': 'ambient-secret', 'PGPASSWORD': 'ambient-postgres',
                   'DBNAVI_WRITE_DB_PASSWORD': 'writer-secret'}
        with self.frozen(), patch.dict(os.environ, ambient), \
                patch.object(external, 'run_external', return_value=process) as runner:
            self.assertEqual(service.call(request), response)
            environment = runner.call_args.kwargs['env']
            self.assertEqual(environment['DBNAVI_DB_PASSWORD'], 'private-reader-password')
            self.assertNotIn('PGPASSWORD', environment)
            self.assertNotIn('DBNAVI_WRITE_DB_PASSWORD', environment)
            self.assertNotIn('private-reader-password', str(runner.call_args.args[0]))
            self.assertEqual(os.environ['DBNAVI_DB_PASSWORD'], 'ambient-secret')
        for failure, code in ((OSError('private-native-error'), 'SOURCE_UNAVAILABLE'),
                              (subprocess.TimeoutExpired('private-java-command', 20), 'QUERY_TIMEOUT')):
            with self.subTest(code=code), self.frozen(), \
                    patch.object(external, 'run_external', side_effect=failure):
                result = service.call(request)
                self.assertEqual(result['error']['code'], code)
                self.assertNotIn('private', str(result))


if __name__ == '__main__':
    unittest.main()
