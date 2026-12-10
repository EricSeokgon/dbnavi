from __future__ import annotations

import json
import os
from pathlib import Path
import stat
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

from dbnavi import display_version
from dbnavi import studio_runtime_check as diagnostics


def completed(report):
    report['runtime']['tk'] = '8.6.13'
    report['runtime']['tcl'] = '8.6.13'
    report['checks'].extend(diagnostics.CHECKS)


class StudioRuntimeCheckTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.directory = Path(self.temporary.name) / 'report 한글 공간'
        self.directory.mkdir()

    def read(self, path):
        raw = path.read_bytes()
        self.assertLessEqual(len(raw), diagnostics.MAX_REPORT_BYTES)
        self.assertTrue(raw.endswith(b'\n'))
        return json.loads(raw.decode('utf-8'))

    def test_success_report_has_bounded_public_schema_and_frozen_identity(self):
        path = self.directory / 'runtime.json'
        with patch.object(diagnostics, '_exercise_runtime', side_effect=completed) as exercise, \
                patch.object(sys, 'frozen', True, create=True):
            self.assertEqual(diagnostics.check_runtime(path), 0)
        exercise.assert_called_once()
        report = self.read(path)
        self.assertEqual(set(report), {'schema_version', 'product_version', 'scope', 'status',
                                      'frozen', 'runtime', 'checks', 'failure'})
        self.assertEqual(report['schema_version'], 1)
        self.assertEqual(report['product_version'], display_version())
        self.assertEqual(report['scope'], 'sqlite_portable')
        self.assertEqual(report['status'], 'passed')
        self.assertIs(report['frozen'], True)
        self.assertIsNone(report['failure'])
        self.assertEqual(report['checks'], list(diagnostics.CHECKS))
        self.assertEqual(set(report['runtime']), {'python', 'architecture_bits', 'tk', 'tcl', 'sqlite'})
        self.assertIn(report['runtime']['architecture_bits'], (32, 64))
        self.assertNotIn(str(self.directory), path.read_text())
        if os.name != 'nt':
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)

    def test_success_needs_no_standard_streams(self):
        path = self.directory / 'windowed.json'
        with patch.object(diagnostics, '_exercise_runtime', side_effect=completed), \
                patch.object(sys, 'stdin', None), patch.object(sys, 'stdout', None), \
                patch.object(sys, 'stderr', None), patch.object(sys, 'frozen', False, create=True):
            result = diagnostics.check_runtime(path)
        self.assertEqual(result, 0)
        self.assertIs(self.read(path)['frozen'], False)

    def test_existing_report_is_unchanged_before_any_runtime_work(self):
        path = self.directory / 'existing.json'
        original = b'private existing report\x00\xff'
        path.write_bytes(original)
        with patch.object(diagnostics, '_exercise_runtime') as exercise:
            self.assertEqual(diagnostics.check_runtime(path), 2)
        exercise.assert_not_called()
        self.assertEqual(path.read_bytes(), original)

    def test_nonregular_open_handle_is_closed_before_any_runtime_work(self):
        path = self.directory / 'device.json'
        with patch.object(diagnostics.os, 'fstat', return_value=Mock(st_mode=stat.S_IFCHR)), \
                patch.object(diagnostics.os, 'close', wraps=os.close) as close, \
                patch.object(diagnostics, '_exercise_runtime') as exercise:
            self.assertEqual(diagnostics.check_runtime(path), 2)
        close.assert_called_once()
        exercise.assert_not_called()
        self.assertEqual(path.read_bytes(), b'')

    def test_missing_parent_directory_is_not_initialized(self):
        path = self.directory / 'not created' / 'report.json'
        with patch.object(diagnostics, '_exercise_runtime') as exercise:
            self.assertEqual(diagnostics.check_runtime(path), 2)
        exercise.assert_not_called()
        self.assertFalse(path.parent.exists())

    def test_invalid_report_arguments_never_enter_runtime(self):
        directory = self.directory / 'directory.json'
        directory.mkdir()
        for path in (None, False, 7, b'bytes.json', '', 'null\x00.json', 'line\n.json',
                     'x' * 4097 + '.json', self.directory / 'report.txt', directory):
            with self.subTest(path_type=type(path).__name__), \
                    patch.object(diagnostics, '_exercise_runtime') as exercise:
                self.assertEqual(diagnostics.check_runtime(path), 2)
                exercise.assert_not_called()
        self.assertEqual(list(self.directory.iterdir()), [directory])

    def test_final_symlink_is_not_followed_or_replaced(self):
        target = self.directory / 'missing target.json'
        link = self.directory / 'link.json'
        try:
            link.symlink_to(target)
        except (OSError, NotImplementedError):
            self.skipTest('Symbolic link creation is not available')
        with patch.object(diagnostics, '_exercise_runtime') as exercise, \
                patch.object(diagnostics.os, 'open', wraps=os.open) as opened:
            self.assertEqual(diagnostics.check_runtime(link), 2)
        exercise.assert_not_called()
        opened.assert_not_called()
        self.assertTrue(link.is_symlink())
        self.assertFalse(target.exists())

    def test_windows_reparse_entry_is_rejected_before_open_on_every_platform(self):
        path = self.directory / 'reparse.json'
        reparse = Mock(st_mode=stat.S_IFREG,
                       st_file_attributes=getattr(stat, 'FILE_ATTRIBUTE_REPARSE_POINT', 0x400))
        with patch.object(Path, 'lstat', return_value=reparse) as entry, \
                patch.object(diagnostics.os, 'open') as opened, \
                patch.object(diagnostics, '_exercise_runtime') as exercise:
            self.assertEqual(diagnostics.check_runtime(path), 2)
        entry.assert_called_once_with()
        opened.assert_not_called()
        exercise.assert_not_called()
        self.assertFalse(path.exists())

    def test_existing_hardlink_is_unchanged(self):
        original = self.directory / 'original.json'
        link = self.directory / 'hardlink.json'
        original.write_bytes(b'original private bytes')
        os.link(original, link)
        with patch.object(diagnostics, '_exercise_runtime') as exercise:
            self.assertEqual(diagnostics.check_runtime(link), 2)
        exercise.assert_not_called()
        self.assertEqual(original.read_bytes(), b'original private bytes')
        self.assertEqual(link.read_bytes(), original.read_bytes())

    def test_relative_report_uses_existing_current_directory(self):
        previous = Path.cwd()
        try:
            os.chdir(self.directory)
            with patch.object(diagnostics, '_exercise_runtime', side_effect=completed):
                self.assertEqual(diagnostics.check_runtime('relative.JSON'), 0)
        finally:
            os.chdir(previous)
        self.assertEqual(self.read(self.directory / 'relative.JSON')['status'], 'passed')

    def test_runtime_exception_is_a_fixed_private_data_free_failure(self):
        path = self.directory / 'failed.json'
        private = 'password=private-value source=C:\\private\\source.sqlite'
        with patch.object(diagnostics, '_exercise_runtime', side_effect=RuntimeError(private)):
            self.assertEqual(diagnostics.check_runtime(path), 1)
        report = self.read(path)
        self.assertEqual(report['status'], 'failed')
        self.assertEqual(report['failure'], {'code': 'CHECK_FAILED', 'check': 'runtime'})
        self.assertNotIn(private, path.read_text())
        self.assertNotIn('Traceback', path.read_text())

    def test_named_failure_preserves_only_completed_checks(self):
        path = self.directory / 'partial.json'

        def partial(report):
            report['checks'].append('tk_startup_create')
            raise diagnostics._CheckFailure('tk_startup_open')

        with patch.object(diagnostics, '_exercise_runtime', side_effect=partial):
            self.assertEqual(diagnostics.check_runtime(path), 1)
        report = self.read(path)
        self.assertEqual(report['checks'], ['tk_startup_create'])
        self.assertEqual(report['failure'], {'code': 'CHECK_FAILED', 'check': 'tk_startup_open'})

    def test_unavailable_tk_does_not_require_a_dialog_or_stream(self):
        path = self.directory / 'no-display.json'
        failure = diagnostics._CheckFailure('tk_startup_create', 'TK_UNAVAILABLE')
        with patch.object(diagnostics, '_exercise_runtime', side_effect=failure), \
                patch.object(sys, 'stderr', None), patch.object(sys, 'stdout', None):
            result = diagnostics.check_runtime(path)
        self.assertEqual(result, 1)
        self.assertEqual(self.read(path)['failure'],
                         {'code': 'TK_UNAVAILABLE', 'check': 'tk_startup_create'})

    def test_unknown_failure_identifiers_are_not_serialized(self):
        path = self.directory / 'fixed.json'
        failure = diagnostics._CheckFailure('private_path', 'private_code')
        with patch.object(diagnostics, '_exercise_runtime', side_effect=failure):
            self.assertEqual(diagnostics.check_runtime(path), 1)
        self.assertEqual(self.read(path)['failure'], {'code': 'CHECK_FAILED', 'check': 'runtime'})
        self.assertNotIn('private_', path.read_text())

    def test_missing_or_reordered_checks_cannot_report_success(self):
        for index, checks in enumerate(([], list(reversed(diagnostics.CHECKS)), list(diagnostics.CHECKS[:-1]))):
            path = self.directory / ('incomplete-' + str(index) + '.json')

            def incomplete(report):
                report['checks'].extend(checks)

            with patch.object(diagnostics, '_exercise_runtime', side_effect=incomplete):
                self.assertEqual(diagnostics.check_runtime(path), 1)
            self.assertEqual(self.read(path)['failure']['check'], 'runtime')

    def test_oversized_internal_result_is_replaced_by_bounded_failure(self):
        path = self.directory / 'oversized.json'

        def oversized(report):
            completed(report)
            report['unexpected'] = 'private-large-value' * diagnostics.MAX_REPORT_BYTES

        with patch.object(diagnostics, '_exercise_runtime', side_effect=oversized):
            self.assertEqual(diagnostics.check_runtime(path), 1)
        report = self.read(path)
        self.assertEqual(report['status'], 'failed')
        self.assertNotIn('unexpected', report)
        self.assertNotIn('private-large-value', path.read_text())

    def test_missing_runtime_versions_cannot_report_success(self):
        path = self.directory / 'no-tk-version.json'

        def missing_versions(report):
            report['checks'].extend(diagnostics.CHECKS)

        with patch.object(diagnostics, '_exercise_runtime', side_effect=missing_versions):
            self.assertEqual(diagnostics.check_runtime(path), 1)
        self.assertEqual(self.read(path)['failure'], {'code': 'CHECK_FAILED', 'check': 'runtime'})

    def test_failure_to_wrap_descriptor_closes_it_without_runtime_work(self):
        path = self.directory / 'descriptor.json'
        with patch.object(diagnostics.os, 'fdopen', side_effect=OSError('private')), \
                patch.object(diagnostics.os, 'close', wraps=os.close) as close, \
                patch.object(diagnostics, '_exercise_runtime') as exercise:
            self.assertEqual(diagnostics.check_runtime(path), 2)
        exercise.assert_not_called()
        close.assert_called_once()
        self.assertEqual(path.read_bytes(), b'')

    def test_report_flush_error_returns_output_failure(self):
        path = self.directory / 'flush.json'
        with patch.object(diagnostics, '_exercise_runtime', side_effect=completed), \
                patch.object(diagnostics.os, 'fsync', side_effect=OSError('private flush')):
            self.assertEqual(diagnostics.check_runtime(path), 2)
        self.assertTrue(path.exists())
        with path.open('ab'):
            pass  # The report descriptor was closed after the failed flush.

    def test_event_pump_has_a_bounded_wait(self):
        root = Mock()
        owner = Mock(busy=True)
        with patch.object(diagnostics.time, 'monotonic', side_effect=(0.0, 2.0)), \
                patch.object(diagnostics.time, 'sleep') as sleep:
            with self.assertRaises(diagnostics._CheckFailure) as caught:
                diagnostics._pump(root, owner, 'sqlite_read', timeout=1.0)
        self.assertEqual(caught.exception.check, 'sqlite_read')
        root.update.assert_called_once()
        sleep.assert_not_called()


if __name__ == '__main__':
    unittest.main()
