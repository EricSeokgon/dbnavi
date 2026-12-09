"""Real local file checks for the bounded SQL editor file contract."""
from dataclasses import FrozenInstanceError
import hashlib
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from dbnavi.core import MAX_SQL_BYTES
from dbnavi.studio_sql_files import SqlFileError, read_sql_file, save_sql_file


class StudioSqlFileTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()

    def write(self, name='query.sql', raw=b'SELECT id FROM orders'):
        path = self.root / name
        path.write_bytes(raw)
        return path

    def assert_failure(self, reason, operation):
        with self.assertRaises(SqlFileError) as failure:
            operation()
        error = failure.exception
        if reason is not None:
            self.assertEqual(error.reason, reason)
        self.assertEqual(str(error), error.message)
        self.assertNotIn(str(self.root), error.message)
        self.assertNotIn('private-error-details', error.message)
        return error

    def test_utf8_bom_case_insensitive_suffix_and_immutable_raw_snapshot(self):
        raw = b'\xef\xbb\xbf' + "SELECT '한글 😀'\r\n".encode('utf-8')
        path = self.write('unicode.SQL', raw)
        text, snapshot = read_sql_file(path)
        self.assertEqual(text, "SELECT '한글 😀'\r\n")
        self.assertEqual(snapshot.path, path)
        self.assertEqual(snapshot.raw_sha256, hashlib.sha256(raw).hexdigest())
        self.assertEqual(path.read_bytes(), raw)
        with self.assertRaises(FrozenInstanceError):
            snapshot.raw_sha256 = 'changed'

    def test_empty_and_exact_byte_limits_include_input_bom(self):
        for raw in (b'', b'x' * MAX_SQL_BYTES,
                    b'\xef\xbb\xbf' + b'x' * (MAX_SQL_BYTES - 3)):
            path = self.write(raw=raw)
            text, snapshot = read_sql_file(path)
            self.assertEqual(text.encode('utf-8'), raw.removeprefix(b'\xef\xbb\xbf'))
            self.assertEqual(snapshot.raw_sha256, hashlib.sha256(raw).hexdigest())
        path = self.write(raw=b'\xef\xbb\xbf' + b'x' * (MAX_SQL_BYTES - 2))
        self.assert_failure('text', lambda: read_sql_file(path))

    def test_invalid_utf8_nul_and_oversized_reads_are_rejected(self):
        for raw in (b'\xffprivate-error-details', b'SELECT\x00id', b'x' * (MAX_SQL_BYTES + 1)):
            path = self.write(raw=raw)
            self.assert_failure('text', lambda: read_sql_file(path))
            self.assertEqual(path.read_bytes(), raw)

    def test_new_utf8_save_has_no_added_bom_and_snapshot_can_be_reused(self):
        path = self.root / 'saved.sql'
        sql = "SELECT '한글 😀';\n"
        snapshot = save_sql_file(path, sql, expected_snapshot=None)
        self.assertEqual(path.read_bytes(), sql.encode('utf-8'))
        self.assertEqual(read_sql_file(path), (sql, snapshot))
        updated = save_sql_file(path, '', expected_snapshot=snapshot)
        self.assertEqual(read_sql_file(path), ('', updated))
        self.assertEqual(set(self.root.iterdir()), {path})

    def test_saving_opened_bom_file_writes_plain_utf8(self):
        path = self.write(raw=b'\xef\xbb\xbfSELECT 1')
        sql, snapshot = read_sql_file(path)
        saved = save_sql_file(path, sql, expected_snapshot=snapshot)
        self.assertEqual(path.read_bytes(), b'SELECT 1')
        self.assertEqual(read_sql_file(path)[1], saved)

    def test_invalid_save_text_preserves_original_and_makes_no_temporary_file(self):
        path = self.write()
        original = path.read_bytes()
        _, snapshot = read_sql_file(path)
        for text in (None, b'SELECT 1', 'SELECT\x00id', '\ud800',
                     '한' * (MAX_SQL_BYTES // 3 + 1)):
            self.assert_failure('text', lambda: save_sql_file(path, text, expected_snapshot=snapshot))
            self.assertEqual(path.read_bytes(), original)
            self.assertEqual(set(self.root.iterdir()), {path})
        text = '한' * (MAX_SQL_BYTES // 3) + 'x'
        saved = save_sql_file(path, text, expected_snapshot=snapshot)
        self.assertEqual(len(path.read_bytes()), MAX_SQL_BYTES)
        self.assertEqual(read_sql_file(path), (text, saved))

    def test_non_sql_suffix_missing_source_and_bad_parents_are_rejected(self):
        for name in ('query.txt', 'query.sql.bak', 'query', 'query.sql.'):
            path = self.write(name)
            self.assert_failure('path', lambda: read_sql_file(path))
            self.assert_failure('path', lambda: save_sql_file(path, 'SELECT 2', expected_snapshot=None, overwrite=True))
        self.assert_failure('unavailable', lambda: read_sql_file(self.root / 'missing.sql'))
        for parent in (self.root / 'missing-parent', self.write('parent-file')):
            path = parent / 'query.sql'
            self.assert_failure('unavailable', lambda: save_sql_file(path, '', expected_snapshot=None))
            self.assertFalse(path.exists())

    def test_existing_target_requires_overwrite_or_matching_snapshot(self):
        path = self.write()
        before = path.read_bytes()
        self.assert_failure('overwrite', lambda: save_sql_file(path, 'SELECT 2', expected_snapshot=None))
        self.assertEqual(path.read_bytes(), before)
        saved = save_sql_file(path, 'SELECT 2', expected_snapshot=None, overwrite=True)
        self.assertEqual(read_sql_file(path), ('SELECT 2', saved))
        self.assert_failure('options', lambda: save_sql_file(path, '', expected_snapshot=None, overwrite=1))
        self.assert_failure('options', lambda: save_sql_file(path, '', expected_snapshot='invalid'))

    def test_invalid_existing_text_cannot_be_overwritten_even_when_approved(self):
        for raw in (b'\xffprivate-error-details', b'\x00SQLite format', b'x' * (MAX_SQL_BYTES + 1)):
            path = self.write(raw=raw)
            self.assert_failure('text', lambda: save_sql_file(path, 'SELECT 2', expected_snapshot=None, overwrite=True))
            self.assertEqual(path.read_bytes(), raw)
            self.assertEqual(set(self.root.iterdir()), {path})

    def test_changed_deleted_replaced_and_different_targets_conflict(self):
        path = self.write()
        _, snapshot = read_sql_file(path)
        path.write_bytes(b'SELECT 2')
        self.assert_failure('conflict', lambda: save_sql_file(path, 'SELECT 3', expected_snapshot=snapshot))
        self.assertEqual(path.read_bytes(), b'SELECT 2')
        path.unlink()
        self.assert_failure('conflict', lambda: save_sql_file(path, 'SELECT 3', expected_snapshot=snapshot))
        self.assertFalse(path.exists())
        path = self.write()
        _, snapshot = read_sql_file(path)
        replacement = self.write('replacement.sql', path.read_bytes())
        os.replace(replacement, path)
        self.assert_failure('conflict', lambda: save_sql_file(path, 'SELECT 3', expected_snapshot=snapshot))
        other = self.write('other.sql', b'SELECT 9')
        self.assert_failure('conflict', lambda: save_sql_file(other, 'SELECT 3', expected_snapshot=snapshot))
        self.assertEqual(other.read_bytes(), b'SELECT 9')

    def test_target_appearing_while_temporary_is_written_is_not_overwritten(self):
        path = self.root / 'appeared.sql'
        original_fsync = os.fsync
        def introduce_target(descriptor):
            original_fsync(descriptor)
            path.write_bytes(b'SELECT 99')
        with patch('dbnavi.studio_sql_files.os.fsync', side_effect=introduce_target):
            self.assert_failure('conflict', lambda: save_sql_file(path, 'SELECT 1', expected_snapshot=None))
        self.assertEqual(path.read_bytes(), b'SELECT 99')
        self.assertEqual(set(self.root.iterdir()), {path})

    def test_external_change_during_save_is_rechecked_before_replacement(self):
        path = self.write()
        _, snapshot = read_sql_file(path)
        original_fsync = os.fsync
        def change_target(descriptor):
            original_fsync(descriptor)
            path.write_bytes(b'SELECT 99')
        with patch('dbnavi.studio_sql_files.os.fsync', side_effect=change_target):
            self.assert_failure('conflict', lambda: save_sql_file(path, 'SELECT 1', expected_snapshot=snapshot))
        self.assertEqual(path.read_bytes(), b'SELECT 99')
        self.assertEqual(set(self.root.iterdir()), {path})

    def test_atomic_replace_failure_preserves_original_and_removes_temporary(self):
        path = self.write()
        original = path.read_bytes()
        _, snapshot = read_sql_file(path)
        with patch('dbnavi.studio_sql_files.os.replace', side_effect=OSError('private-error-details')):
            self.assert_failure('unavailable', lambda: save_sql_file(path, 'SELECT 2', expected_snapshot=snapshot))
        self.assertEqual(path.read_bytes(), original)
        self.assertEqual(set(self.root.iterdir()), {path})

    def test_temporary_write_failure_preserves_original_and_cleans_up(self):
        path = self.write()
        original = path.read_bytes()
        _, snapshot = read_sql_file(path)
        with patch('dbnavi.studio_sql_files.os.fsync', side_effect=OSError('private-error-details')):
            self.assert_failure('unavailable', lambda: save_sql_file(path, 'SELECT 2', expected_snapshot=snapshot))
        self.assertEqual(path.read_bytes(), original)
        self.assertEqual(set(self.root.iterdir()), {path})

    def test_failed_save_of_readonly_file_cleans_temporary_without_changing_source_mode(self):
        path = self.write()
        original = path.read_bytes()
        path.chmod(0o400)
        try:
            _, snapshot = read_sql_file(path)
            before_mode = path.stat().st_mode
            with patch('dbnavi.studio_sql_files.os.replace', side_effect=PermissionError('private-error-details')):
                self.assert_failure('unavailable', lambda: save_sql_file(path, 'SELECT 2', expected_snapshot=snapshot))
            self.assertEqual(path.read_bytes(), original)
            self.assertEqual(path.stat().st_mode, before_mode)
            self.assertEqual(set(self.root.iterdir()), {path})
        finally:
            path.chmod(0o600)

    def test_selected_symlinks_including_dangling_links_are_rejected(self):
        path = self.write()
        for name, destination in (('alias.sql', path), ('dangling.sql', self.root / 'missing.sql')):
            alias = self.root / name
            try:
                alias.symlink_to(destination)
            except OSError:
                self.skipTest('Symbolic links are unavailable in this filesystem')
            self.assert_failure('unsafe', lambda: read_sql_file(alias))
            self.assert_failure('unsafe', lambda: save_sql_file(alias, '', expected_snapshot=None, overwrite=True))
            self.assertTrue(alias.is_symlink())

    def test_multiple_hardlinks_are_rejected_for_both_names(self):
        path = self.write()
        alias = self.root / 'hardlink.sql'
        try:
            os.link(path, alias)
        except OSError:
            self.skipTest('Hardlinks are unavailable in this filesystem')
        for target in (path, alias):
            self.assert_failure('unsafe', lambda: read_sql_file(target))
            self.assert_failure('unsafe', lambda: save_sql_file(target, '', expected_snapshot=None, overwrite=True))

    def test_nonregular_entries_are_rejected_without_reading(self):
        directory = self.root / 'directory.sql'
        directory.mkdir()
        self.assert_failure('unsafe', lambda: read_sql_file(directory))
        self.assert_failure('unsafe', lambda: save_sql_file(directory, '', expected_snapshot=None, overwrite=True))
        if hasattr(os, 'mkfifo'):
            fifo = self.root / 'pipe.sql'
            os.mkfifo(fifo)
            self.assert_failure('unsafe', lambda: read_sql_file(fifo))
            self.assert_failure('unsafe', lambda: save_sql_file(fifo, '', expected_snapshot=None, overwrite=True))

    def test_protected_files_and_normalized_paths_are_never_opened_or_replaced(self):
        path = self.write('configured-source.sql')
        child = self.root / 'child'
        child.mkdir()
        alias = child / '..' / path.name
        for target, protected in ((path, (path,)), (alias, (path,)), (path, (alias,))):
            self.assert_failure('protected', lambda: read_sql_file(target, protected_paths=protected))
            self.assert_failure('protected', lambda: save_sql_file(target, '', expected_snapshot=None,
                                                                overwrite=True, protected_paths=protected))
        absent = self.root / 'reserved.sql'
        self.assert_failure('protected', lambda: save_sql_file(absent, '', expected_snapshot=None,
                                                            protected_paths=(absent,)))
        self.assertFalse(absent.exists())

    def test_protected_file_aliases_and_protection_added_before_commit(self):
        path = self.write()
        alias = self.root / 'source-alias'
        try:
            alias.symlink_to(path)
        except OSError:
            self.skipTest('Symbolic links are unavailable in this filesystem')
        self.assert_failure('protected', lambda: read_sql_file(path, protected_paths=(alias,)))
        self.assert_failure('protected', lambda: save_sql_file(path, '', expected_snapshot=None,
                                                            overwrite=True, protected_paths=(alias,)))
        alias.unlink()
        _, snapshot = read_sql_file(path)
        original_fsync = os.fsync
        def protect_target(descriptor):
            original_fsync(descriptor)
            alias.symlink_to(path)
        with patch('dbnavi.studio_sql_files.os.fsync', side_effect=protect_target):
            self.assert_failure('protected', lambda: save_sql_file(path, '', expected_snapshot=snapshot,
                                                                protected_paths=(alias,)))
        self.assertEqual(path.read_bytes(), b'SELECT id FROM orders')
        self.assertEqual(set(self.root.iterdir()), {path, alias})


if __name__ == '__main__':
    unittest.main()
