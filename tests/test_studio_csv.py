"""Display-only CSV semantics and real bounded local file lifecycle checks."""
import codecs
import csv
from dataclasses import FrozenInstanceError
import hashlib
import io
import os
from pathlib import Path
import stat
import tempfile
import unittest
from unittest.mock import patch

from dbnavi.studio_client import MAX_CELL_CHARS, MAX_COLUMNS, MAX_ROWS, QueryGrid, display_cell, display_text
from dbnavi.studio_csv import (CLIPPED_SUFFIX, CSVExport, CsvExportError, MAX_CSV_BYTES,
                               build_csv_export, inspect_csv_target, write_csv_file)


def grid(columns=('value',), rows=(('1',),), *, truncated=False):
    return QueryGrid(columns, rows, len(rows), truncated, 1)


def records(export):
    return list(csv.reader(io.StringIO(export.data.decode('utf-8-sig'), newline='')))


class CsvDisplayTests(unittest.TestCase):
    def assert_error(self, reason, operation):
        with self.assertRaises(CsvExportError) as caught:
            operation()
        self.assertEqual(caught.exception.reason, reason)
        self.assertEqual(str(caught.exception), caught.exception.message)
        return caught.exception

    def test_bom_quote_all_crlf_unicode_and_display_representations_are_preserved(self):
        columns = ('이름, "label"', 'null', 'typed', 'controls', 'clipped', 'empty')
        row = tuple(display_cell(value) for value in (
            '한글 😀, "quoted"', None, {'type': 'int64', 'value': '9007199254740993'},
            'line1\r\n\tline2', 'x' * (MAX_CELL_CHARS + 20), '',
        ))
        export = build_csv_export(grid(columns, (row,)))
        self.assertTrue(export.data.startswith(codecs.BOM_UTF8 + '"이름, ""label"""'.encode('utf-8')))
        self.assertEqual(export.data.count(b'\r\n'), 2)
        self.assertTrue(export.data.endswith(b'\r\n'))
        self.assertEqual(records(export), [list(columns), list(row)])
        self.assertEqual(export.rows, (row,))
        self.assertIn('\\r\\n\\t', row[3])
        self.assertTrue(row[4].endswith(CLIPPED_SUFFIX))
        self.assertEqual(export.escaped_cells, 0)

    def test_existing_display_filter_and_precise_typed_sort_order_are_used(self):
        source = grid(('amount', 'label'), (
            ('{"type":"int64","value":"9007199254740993"}', '"keep C"'),
            ('9', '"keep A"'),
            ('3', '"omit"'),
            ('{"type":"int64","value":"9007199254740992"}', '"keep B"'),
        ), truncated=True)
        export = build_csv_export(source, search='KEEP', column=0, descending=True)
        self.assertEqual(export.rows, (source.rows[0], source.rows[3], source.rows[1]))
        self.assertEqual(export.columns, source.columns)
        self.assertEqual(records(export)[0], ['amount', 'label'])
        self.assertEqual(export.row_count, 3)
        self.assertEqual(export.shown_count, 3)
        self.assertEqual(export.returned_count, 4)
        self.assertTrue(export.truncated)
        self.assertEqual(source.rows[1], ('9', '"keep A"'))

    def test_zero_matches_and_empty_result_produce_headers_only(self):
        for source, search, returned in ((grid(), 'missing', 1), (grid(rows=()), '', 0)):
            with self.subTest(returned=returned):
                export = build_csv_export(source, search=search)
                self.assertEqual(export.data, codecs.BOM_UTF8 + b'"value"\r\n')
                self.assertEqual(export.row_count, 0)
                self.assertEqual(export.returned_count, returned)

    def test_formula_guard_preserves_original_after_prefix_and_counts_headers(self):
        headers = ('=header', '-123', 'normal', '＝wide', ' @header')
        rows = (
            ('=1+1', ' +CMD()', '-1+2', '@SUM(1)', '＝1+1'),
            ('＋1', '－2', '＠SUM(1)', '\t123', '\r123'),
            ('\n123', ' \t123', '\u3000=SUM(1)', ' -1', '-01'),
        )
        export = build_csv_export(grid(headers, rows))
        expected_headers = ["'" + value if i != 2 else value for i, value in enumerate(headers)]
        self.assertEqual(records(export), [expected_headers, *[["'" + value for value in row] for row in rows]])
        self.assertEqual(export.escaped_cells, 4 + 15)
        self.assertEqual(export.columns, headers)
        self.assertEqual(export.rows, rows)

    def test_only_exact_ascii_json_negative_data_numbers_are_exempt(self):
        allowed = ('-1', '-0', '-0.5', '-1e+2', '-10E-20', '-9007199254740993')
        guarded = ('-.5', '-01', '-1.', '-1e', '-Infinity', '-NaN', '-1\n', '-1 ', ' -1', '－1', '+1')
        values = allowed + guarded + ('"=1+1"', 'null', '{"type":"decimal","value":"-1.25"}')
        export = build_csv_export(grid(rows=tuple((value,) for value in values)))
        parsed = [row[0] for row in records(export)[1:]]
        self.assertEqual(parsed[:len(allowed)], list(allowed))
        self.assertEqual(parsed[len(allowed):len(allowed) + len(guarded)], ["'" + value for value in guarded])
        self.assertEqual(parsed[-3:], list(values[-3:]))
        self.assertEqual(export.escaped_cells, len(guarded))

    def test_csv_writer_quotes_commas_quotes_and_embedded_record_characters(self):
        source = grid(('same', 'same', 'arrow ▲'), (('a,b', 'say "hello"', 'inside\r\nrecord'),))
        export = build_csv_export(source)
        self.assertEqual(records(export), [list(source.columns), list(source.rows[0])])
        self.assertIn(b'"say ""hello"""', export.data)
        self.assertIn(b'"inside\r\nrecord"', export.data)
        self.assertEqual(export.escaped_cells, 0)

    def test_snapshot_is_immutable_and_does_not_accept_arbitrary_serialized_bytes(self):
        export = build_csv_export(grid())
        with self.assertRaises(FrozenInstanceError):
            export.returned_count = 99
        with self.assertRaises(FrozenInstanceError):
            export.data = b'forged'
        with self.assertRaises(TypeError):
            export.rows[0][0] = 'changed'
        with self.assertRaises(TypeError):
            CSVExport(('value',), (('1',),), 1, False, data=b'forged')

    def test_display_text_caps_allow_only_the_existing_clipped_suffix(self):
        header = display_text('h' * 129, 128)
        cell = display_text('x' * (MAX_CELL_CHARS + 1))
        export = build_csv_export(grid((header,), ((cell,),)))
        self.assertEqual(records(export), [[header], [cell]])
        for source in (grid(('h' * 129,)), grid(rows=(('x' * (MAX_CELL_CHARS + 1),),)),
                       grid(rows=(('x' * (MAX_CELL_CHARS + 1) + CLIPPED_SUFFIX,),))):
            self.assert_error('limit', lambda: build_csv_export(source))

    def test_row_column_and_serialized_byte_limits_are_independent(self):
        columns = tuple('c' + str(i) for i in range(MAX_COLUMNS))
        ascii_row = ('x' * MAX_CELL_CHARS,) * MAX_COLUMNS
        export = build_csv_export(grid(columns, (ascii_row,) * MAX_ROWS))
        self.assertEqual(export.row_count, MAX_ROWS)
        self.assertLessEqual(len(export.data), MAX_CSV_BYTES)
        unicode_row = ('😀' * MAX_CELL_CHARS,) * MAX_COLUMNS
        error = self.assert_error('limit', lambda: build_csv_export(grid(columns, (unicode_row,) * MAX_ROWS)))
        self.assertEqual(error.code, 'RESULT_LIMIT')
        self.assert_error('limit', lambda: build_csv_export(grid(rows=(('1',),) * (MAX_ROWS + 1))))
        self.assert_error('limit', lambda: build_csv_export(grid(columns + ('overflow',), ())))

    def test_malformed_grid_and_invalid_filter_are_rejected_before_io(self):
        malformed = (
            None, grid(columns=()), grid(columns=['value']), grid(rows=[('1',)]),
            grid(rows=(['1'],)), grid(rows=(('1', 'extra'),)),
            grid(rows=((None,),)), grid(rows=(('\x00',),)), grid(rows=(('\ud800',),)),
            grid(columns=('\ud800',)), grid(columns=('\x00',)),
            QueryGrid(('value',), (('1',),), 0, False, 1),
            QueryGrid(('value',), (('1',),), True, False, 1),
            QueryGrid(('value',), (('1',),), 1, 1, 1),
        )
        with patch('dbnavi.studio_csv.os.open', side_effect=AssertionError('No file access')):
            for source in malformed:
                self.assert_error('grid', lambda: build_csv_export(source))
            for options in ({'search': None}, {'search': '\ud800'}, {'search': '\x00'},
                            {'search': 'x' * 513}, {'column': -1}, {'column': 1},
                            {'column': True}, {'column': 0.0}, {'descending': 1}):
                self.assert_error('grid', lambda: build_csv_export(grid(), **options))


class CsvFileTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.export = build_csv_export(grid(('이름', 'value'), (('"한글 😀"', 'null'),)))

    def write(self, name='result.csv', raw=b'original,bytes\r\n'):
        path = self.root / name
        path.write_bytes(raw)
        return path

    def assert_error(self, reason, operation):
        with self.assertRaises(CsvExportError) as caught:
            operation()
        error = caught.exception
        self.assertEqual(error.reason, reason)
        self.assertEqual(str(error), error.message)
        self.assertNotIn(str(self.root), error.message)
        self.assertNotIn('private-error-details', error.message)
        return error

    def save(self, path, snapshot=None, **kwargs):
        return write_csv_file(path, self.export, expected_snapshot=snapshot, **kwargs)

    def test_new_file_is_bom_csv_and_returns_normalized_path_without_temporary(self):
        child = self.root / 'child'
        child.mkdir()
        path = self.root / 'result.CSV'
        selected = child / '..' / path.name
        self.assertIsNone(inspect_csv_target(selected))
        self.assertEqual(self.save(selected), path)
        self.assertEqual(path.read_bytes(), self.export.data)
        snapshot = inspect_csv_target(path)
        self.assertEqual(snapshot.path, path)
        self.assertEqual(snapshot.raw_sha256, hashlib.sha256(self.export.data).hexdigest())
        self.assertEqual(set(self.root.iterdir()), {path, child})

    def test_existing_arbitrary_bytes_need_snapshot_and_preserve_permissions(self):
        raw = b'\xff\x00private-error-details\r\n'
        path = self.write(raw=raw)
        path.chmod(0o640)
        try:
            old_mode = stat.S_IMODE(path.stat().st_mode)
            snapshot = inspect_csv_target(path)
            self.assertEqual(snapshot.raw_sha256, hashlib.sha256(raw).hexdigest())
            with self.assertRaises(FrozenInstanceError):
                snapshot.raw_sha256 = 'changed'
            self.assert_error('overwrite', lambda: self.save(path))
            self.assertEqual(path.read_bytes(), raw)
            self.assertEqual(self.save(path, snapshot), path)
            self.assertEqual(path.read_bytes(), self.export.data)
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), old_mode)
        finally:
            path.chmod(0o600)

    def test_existing_target_limit_is_raw_bytes_and_never_overwritten(self):
        path = self.root / 'large.csv'
        with path.open('wb') as stream:
            stream.truncate(MAX_CSV_BYTES)
        snapshot = inspect_csv_target(path)
        self.assertEqual(snapshot.raw_sha256, hashlib.sha256(b'\x00' * MAX_CSV_BYTES).hexdigest())
        with path.open('ab') as stream:
            stream.write(b'x')
        before = hashlib.sha256(path.read_bytes()).hexdigest()
        self.assert_error('target_limit', lambda: inspect_csv_target(path))
        self.assert_error('target_limit', lambda: self.save(path, snapshot))
        self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), before)
        self.assertEqual(set(self.root.iterdir()), {path})

    def test_bad_suffix_parent_and_options_are_safe_errors_without_files(self):
        for value in ('result.txt', 'result.csv.bak', 'result', 'result.csv.', 'nul\x00.csv', '\ud800.csv'):
            path = self.root / value
            self.assert_error('path', lambda: inspect_csv_target(path))
            self.assert_error('path', lambda: self.save(path))
        parent_file = self.write('parent-file')
        for parent in (self.root / 'missing', parent_file):
            self.assert_error('unavailable', lambda: self.save(parent / 'result.csv'))
        target = self.root / 'valid.csv'
        self.assert_error('options', lambda: self.save(target, 'invalid'))
        self.assert_error('options', lambda: self.save(target, protected_paths=str(target)))
        self.assert_error('options', lambda: write_csv_file(target, b'raw bytes', expected_snapshot=None))
        self.assertFalse(target.exists())

    def test_changed_bytes_with_restored_mtime_are_not_approved(self):
        path = self.write(raw=b'first')
        snapshot = inspect_csv_target(path)
        info = path.stat()
        path.write_bytes(b'other')
        os.utime(path, ns=(info.st_atime_ns, info.st_mtime_ns))
        self.assert_error('conflict', lambda: self.save(path, snapshot))
        self.assertEqual(path.read_bytes(), b'other')

    def test_deleted_replaced_or_different_targets_do_not_reuse_approval(self):
        path = self.write()
        snapshot = inspect_csv_target(path)
        path.unlink()
        self.assert_error('conflict', lambda: self.save(path, snapshot))
        self.assertFalse(path.exists())
        path = self.write()
        snapshot = inspect_csv_target(path)
        replacement = self.write('replacement.csv', path.read_bytes())
        os.replace(replacement, path)
        self.assert_error('conflict', lambda: self.save(path, snapshot))
        other = self.write('other.csv', b'other')
        self.assert_error('conflict', lambda: self.save(other, snapshot))
        self.assertEqual(other.read_bytes(), b'other')

    def test_destination_appearing_during_write_is_preserved(self):
        path = self.root / 'new.csv'
        original_fsync = os.fsync
        def appear(descriptor):
            original_fsync(descriptor)
            path.write_bytes(b'created by another process')
        with patch('dbnavi.studio_csv.os.fsync', side_effect=appear):
            self.assert_error('conflict', lambda: self.save(path))
        self.assertEqual(path.read_bytes(), b'created by another process')
        self.assertEqual(set(self.root.iterdir()), {path})

    def test_existing_bytes_are_rechecked_after_temporary_write(self):
        path = self.write()
        snapshot = inspect_csv_target(path)
        original_fsync = os.fsync
        def change(descriptor):
            original_fsync(descriptor)
            path.write_bytes(b'external change')
        with patch('dbnavi.studio_csv.os.fsync', side_effect=change):
            self.assert_error('conflict', lambda: self.save(path, snapshot))
        self.assertEqual(path.read_bytes(), b'external change')
        self.assertEqual(set(self.root.iterdir()), {path})

    def test_write_and_replace_failures_preserve_original_and_remove_temporary(self):
        path = self.write()
        before = path.read_bytes()
        snapshot = inspect_csv_target(path)
        for operation in ('os.fsync', 'os.replace', 'os.fdopen'):
            with self.subTest(operation=operation):
                with patch('dbnavi.studio_csv.' + operation, side_effect=OSError('private-error-details')):
                    self.assert_error('unavailable', lambda: self.save(path, snapshot))
                self.assertEqual(path.read_bytes(), before)
                self.assertEqual(set(self.root.iterdir()), {path})

    def test_failed_readonly_replace_preserves_mode_and_cleans_temporary(self):
        path = self.write()
        before = path.read_bytes()
        path.chmod(0o400)
        try:
            snapshot = inspect_csv_target(path)
            mode = path.stat().st_mode
            with patch('dbnavi.studio_csv.os.replace', side_effect=PermissionError('private-error-details')):
                self.assert_error('unavailable', lambda: self.save(path, snapshot))
            self.assertEqual(path.read_bytes(), before)
            self.assertEqual(path.stat().st_mode, mode)
            self.assertEqual(set(self.root.iterdir()), {path})
        finally:
            path.chmod(0o600)

    def test_symlinks_dangling_links_and_hardlinks_are_rejected(self):
        path = self.write()
        for name, destination in (('alias.csv', path), ('dangling.csv', self.root / 'missing.csv')):
            alias = self.root / name
            try:
                alias.symlink_to(destination)
            except OSError:
                self.skipTest('Symbolic links are unavailable in this filesystem')
            self.assert_error('unsafe', lambda: inspect_csv_target(alias))
            self.assert_error('unsafe', lambda: self.save(alias))
        hardlink = self.root / 'hardlink.csv'
        try:
            os.link(path, hardlink)
        except OSError:
            self.skipTest('Hardlinks are unavailable in this filesystem')
        for target in (path, hardlink):
            self.assert_error('unsafe', lambda: inspect_csv_target(target))
            self.assert_error('unsafe', lambda: self.save(target))

    def test_nonregular_targets_are_rejected_without_open(self):
        directory = self.root / 'directory.csv'
        directory.mkdir()
        targets = [directory]
        if hasattr(os, 'mkfifo'):
            fifo = self.root / 'pipe.csv'
            os.mkfifo(fifo)
            targets.append(fifo)
        with patch('dbnavi.studio_csv.os.open', side_effect=AssertionError('Must not open')):
            for target in targets:
                self.assert_error('unsafe', lambda: inspect_csv_target(target))
                self.assert_error('unsafe', lambda: self.save(target))

    def test_protected_paths_and_normalized_aliases_are_refused_before_read(self):
        path = self.write('configured-source.csv')
        child = self.root / 'child'
        child.mkdir()
        alias = child / '..' / path.name
        absent = self.root / 'reserved.csv'
        with patch('dbnavi.studio_csv.os.open', side_effect=AssertionError('Must not read protected bytes')):
            for target, protected in ((path, (path,)), (alias, (path,)), (path, (alias,)), (absent, (absent,))):
                self.assert_error('protected', lambda: inspect_csv_target(target, protected_paths=protected))
                self.assert_error('protected', lambda: self.save(target, protected_paths=protected))
        self.assertFalse(absent.exists())

    def test_protected_symlink_alias_and_protection_added_before_commit(self):
        path = self.write()
        alias = self.root / 'application-file-alias'
        try:
            alias.symlink_to(path)
        except OSError:
            self.skipTest('Symbolic links are unavailable in this filesystem')
        self.assert_error('protected', lambda: inspect_csv_target(path, protected_paths=(alias,)))
        alias.unlink()
        snapshot = inspect_csv_target(path)
        original_fsync = os.fsync
        def protect(descriptor):
            original_fsync(descriptor)
            alias.symlink_to(path)
        with patch('dbnavi.studio_csv.os.fsync', side_effect=protect):
            self.assert_error('protected', lambda: self.save(path, snapshot, protected_paths=(alias,)))
        self.assertEqual(path.read_bytes(), b'original,bytes\r\n')
        self.assertEqual(set(self.root.iterdir()), {path, alias})


if __name__ == '__main__':
    unittest.main()
