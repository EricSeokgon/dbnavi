"""Bounded CSV copies of Studio display cells, without source or model access.

Formula-prefix handling reduces common spreadsheet interpretation; it is not a
universal spreadsheet security guarantee. File checks detect ordinary changes
and known aliases, not a hostile process racing filesystem operations.
"""
from __future__ import annotations

import codecs
import csv
from dataclasses import dataclass, field
import hashlib
import os
from pathlib import Path
import re
import stat
import tempfile

from .core import NaviError
from .studio_client import MAX_CELL_CHARS, MAX_COLUMNS, MAX_ROWS, QueryGrid
from .studio_editor import visible_rows


MAX_CSV_BYTES = 16 * 1024 * 1024
MAX_HEADER_CHARS = 128
CLIPPED_SUFFIX = ' … [clipped]'
_NEGATIVE_NUMBER = re.compile(r'-(?:0|[1-9][0-9]*)(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?')
_FORMULA_PREFIXES = frozenset('=+-@＝＋－＠')
_ERRORS = {
    'grid': ('INVALID_ARGUMENT', 'Choose a valid displayed result and filter before exporting CSV.'),
    'limit': ('RESULT_LIMIT', 'The displayed result exceeds the CSV export limits.'),
    'path': ('INVALID_ARGUMENT', 'Choose a valid .csv file path in an existing directory.'),
    'options': ('INVALID_ARGUMENT', 'Invalid CSV export or file save options.'),
    'unsafe': ('SQL_DENIED', 'Choose a regular CSV file without symbolic links or multiple hardlinks.'),
    'protected': ('SQL_DENIED', 'Choose a CSV file separate from configured application and open SQL files.'),
    'overwrite': ('SQL_DENIED', 'Confirm overwrite of the observed CSV file before replacing it.'),
    'conflict': ('SQL_DENIED', 'The CSV destination changed or is missing. Choose it again before exporting.'),
    'target_limit': ('RESULT_LIMIT', 'Existing CSV files larger than 16 MiB cannot be replaced.'),
    'unavailable': ('SOURCE_UNAVAILABLE', 'The CSV file or its directory is unavailable. Check local file access.'),
}


class CsvExportError(NaviError):
    """A fixed safe ``message`` and standard ``code``; never raw I/O details."""

    def __init__(self, reason):
        self.reason = reason
        code, message = _ERRORS[reason]
        super().__init__(code, message)


def _display_string(value, cap):
    if type(value) is not str or '\x00' in value:
        raise CsvExportError('grid')
    if len(value) > cap and (not value.endswith(CLIPPED_SUFFIX)
                             or len(value) > cap + len(CLIPPED_SUFFIX)):
        raise CsvExportError('limit')
    try:
        value.encode('utf-8')
    except UnicodeError:
        raise CsvExportError('grid') from None


def _validate_display(columns, rows, returned_count, truncated):
    if (type(columns) is not tuple or not columns or type(rows) is not tuple
            or type(returned_count) is not int or type(truncated) is not bool
            or not len(rows) <= returned_count):
        raise CsvExportError('grid')
    if len(columns) > MAX_COLUMNS or returned_count > MAX_ROWS:
        raise CsvExportError('limit')
    for header in columns:
        _display_string(header, MAX_HEADER_CHARS)
    for row in rows:
        if type(row) is not tuple or len(row) != len(columns):
            raise CsvExportError('grid')
        for cell in row:
            _display_string(cell, MAX_CELL_CHARS)


def _spreadsheet_field(text, *, header=False):
    # Only an entire JSON negative number in a data cell is exempt. Headers are
    # semantic labels, so even a negative-looking numeric header stays text.
    if not header and _NEGATIVE_NUMBER.fullmatch(text):
        return text, False
    stripped = text.lstrip()
    leading = text[:len(text) - len(stripped)]
    if ((stripped and stripped[0] in _FORMULA_PREFIXES)
            or any(char in leading for char in '\t\r\n')):
        return "'" + text, True
    return text, False


class _CsvBytes:
    """csv.writer sink that enforces the byte cap before accumulating a row."""

    def __init__(self):
        self.data = bytearray(codecs.BOM_UTF8)

    def write(self, text):
        raw = text.encode('utf-8')
        if len(self.data) + len(raw) > MAX_CSV_BYTES:
            raise CsvExportError('limit')
        self.data.extend(raw)
        return len(text)


def _serialize(columns, rows):
    output = _CsvBytes()
    writer = csv.writer(output, quoting=csv.QUOTE_ALL, lineterminator='\r\n')
    escaped = 0
    for header, row in ((True, columns), *((False, row) for row in rows)):
        fields = []
        for text in row:
            value, prefixed = _spreadsheet_field(text, header=header)
            fields.append(value)
            escaped += prefixed
        writer.writerow(fields)
    return bytes(output.data), escaped


@dataclass(frozen=True)
class CSVExport:
    """Immutable confirmed display view and its bounded serialized bytes.

    ``columns`` and ``rows`` retain the displayed strings before formula-prefix
    additions. ``escaped_cells`` counts prefixed fields, including headers.
    """

    columns: tuple[str, ...]
    rows: tuple[tuple[str, ...], ...]
    returned_count: int
    truncated: bool
    data: bytes = field(init=False, repr=False)
    escaped_cells: int = field(init=False)

    def __post_init__(self):
        _validate_display(self.columns, self.rows, self.returned_count, self.truncated)
        data, escaped = _serialize(self.columns, self.rows)
        object.__setattr__(self, 'data', data)
        object.__setattr__(self, 'escaped_cells', escaped)

    @property
    def row_count(self):
        return len(self.rows)

    @property
    def shown_count(self):
        return self.row_count


def build_csv_export(grid, search='', column=None, descending=False):
    """Capture the existing local display filter/order without querying again."""
    if (not isinstance(grid, QueryGrid) or type(descending) is not bool
            or type(search) is not str or len(search) > MAX_CELL_CHARS or '\x00' in search):
        raise CsvExportError('grid')
    try:
        search.encode('utf-8')
    except UnicodeError:
        raise CsvExportError('grid') from None
    _validate_display(grid.columns, grid.rows, grid.row_count, grid.truncated)
    if grid.row_count != len(grid.rows):
        raise CsvExportError('grid')
    try:
        selected = visible_rows(grid, search, column, descending)
    except NaviError:
        raise CsvExportError('grid') from None
    return CSVExport(grid.columns, selected, grid.row_count, grid.truncated)


@dataclass(frozen=True)
class CsvFileSnapshot:
    path: Path
    raw_sha256: str
    # Reading may change atime, and rename may change ctime; neither is identity.
    stat_identity: tuple[int, int, int, int, int] = field(repr=False)


def _identity(info):
    return (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_mode)


def _regular(info):
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise CsvExportError('unsafe')


def _target(path):
    try:
        path = Path(path)
        raw = str(path)
        raw.encode('utf-8')
        if '\x00' in raw or path.suffix.lower() != '.csv':
            raise CsvExportError('path')
    except (TypeError, ValueError, UnicodeError):
        raise CsvExportError('path') from None
    parent = path.parent.resolve(strict=True)
    if not parent.is_dir():
        raise CsvExportError('unavailable')
    target = parent / path.name
    try:
        info = target.lstat()
    except FileNotFoundError:
        return target
    _regular(info)
    # Normalize existing Windows short-name aliases after rejecting symlinks.
    return target.resolve(strict=True)


def _protected_paths(paths):
    if isinstance(paths, (str, bytes, os.PathLike)):
        raise CsvExportError('options')
    try:
        return tuple(Path(path) for path in paths)
    except (TypeError, ValueError):
        raise CsvExportError('options') from None


def _check_protected(target, paths):
    resolved = target.resolve()
    for protected in paths:
        if resolved == protected.resolve():
            raise CsvExportError('protected')
        try:
            same = os.path.samefile(target, protected)
        except FileNotFoundError:
            same = False
        if same:
            raise CsvExportError('protected')


def _read_existing(path):
    initial = path.lstat()
    _regular(initial)
    if initial.st_size > MAX_CSV_BYTES:
        raise CsvExportError('target_limit')
    flags = os.O_RDONLY | getattr(os, 'O_BINARY', 0)
    flags |= getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0)
    descriptor = os.open(path, flags)
    try:
        stream = os.fdopen(descriptor, 'rb')
        descriptor = None
        with stream:
            opened = os.fstat(stream.fileno())
            _regular(opened)
            if _identity(opened) != _identity(initial):
                raise CsvExportError('conflict')
            raw = stream.read(MAX_CSV_BYTES + 1)
            final = os.fstat(stream.fileno())
        current = path.lstat()
        _regular(current)
        if (_identity(opened) != _identity(final)
                or _identity(final) != _identity(current)
                or len(raw) != final.st_size):
            raise CsvExportError('conflict')
        if len(raw) > MAX_CSV_BYTES:
            raise CsvExportError('target_limit')
        return CsvFileSnapshot(path, hashlib.sha256(raw).hexdigest(), _identity(final))
    finally:
        if descriptor is not None:
            os.close(descriptor)


def _current(path):
    try:
        path.lstat()
    except FileNotFoundError:
        return None
    return _read_existing(path)


def inspect_csv_target(path, *, protected_paths=()):
    """Validate a destination and snapshot bounded existing bytes, or return None.

    Existing .csv files need not decode as UTF-8; the explicit overwrite decision
    is tied to their original raw bytes, not a parsed or re-encoded version.
    """
    try:
        target = _target(path)
        protected = _protected_paths(protected_paths)
        _check_protected(target, protected)
        snapshot = _current(target)
        _check_protected(target, protected)
        return snapshot
    except CsvExportError:
        raise
    except (OSError, ValueError, TypeError, RuntimeError):
        raise CsvExportError('unavailable') from None


def write_csv_file(path, export, *, expected_snapshot: CsvFileSnapshot | None,
                   protected_paths=()):
    """Atomically write one captured display export after rechecking consent.

    A snapshot authorizes only its observed target. None requires an absent
    target, including immediately before replacement. No parent is created.
    """
    temporary = None
    descriptor = None
    try:
        if (type(export) is not CSVExport or type(export.data) is not bytes
                or not export.data.startswith(codecs.BOM_UTF8)
                or not export.data.endswith(b'\r\n')
                or len(export.data) > MAX_CSV_BYTES
                or (expected_snapshot is not None and type(expected_snapshot) is not CsvFileSnapshot)):
            raise CsvExportError('options')
        target = _target(path)
        protected = _protected_paths(protected_paths)
        _check_protected(target, protected)
        if expected_snapshot is not None and expected_snapshot.path != target:
            raise CsvExportError('conflict')
        previous = _current(target)
        if expected_snapshot is not None:
            if previous != expected_snapshot:
                raise CsvExportError('conflict')
        elif previous is not None:
            raise CsvExportError('overwrite')

        descriptor, name = tempfile.mkstemp(prefix='.dbnavi-csv-', suffix='.tmp', dir=target.parent)
        temporary = Path(name)
        stream = os.fdopen(descriptor, 'wb')
        descriptor = None
        with stream:
            stream.write(export.data)
            stream.flush()
            os.fsync(stream.fileno())
            if previous is not None:
                os.chmod(temporary, stat.S_IMODE(previous.stat_identity[-1]))
        # Windows can finalize last-write metadata only after closing the writer.
        completed = temporary.lstat()
        _regular(completed)
        if completed.st_size != len(export.data):
            raise CsvExportError('unavailable')
        _check_protected(target, protected)
        if _current(target) != previous:
            raise CsvExportError('conflict')
        os.replace(temporary, target)
        temporary = None
        # No fallible filesystem read follows the successful commit.
        return target
    except CsvExportError:
        raise
    except (OSError, ValueError, TypeError, RuntimeError):
        raise CsvExportError('unavailable') from None
    finally:
        if descriptor is not None:
            try:
                os.close(descriptor)
            except OSError:
                pass
        if temporary is not None:
            try:
                temporary.unlink(missing_ok=True)
            except PermissionError:
                # Only our exclusive temporary gets writable cleanup permission.
                try:
                    _regular(temporary.lstat())
                    os.chmod(temporary, 0o600)
                    temporary.unlink(missing_ok=True)
                except (OSError, CsvExportError):
                    pass
            except OSError:
                pass
