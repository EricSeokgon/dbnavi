"""Bounded local SQL text files for Studio, with no source or model access.

Checks detect ordinary external edits and known file aliases. They are not an
OS-level defense against a hostile process racing filesystem operations.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import hashlib
import os
from pathlib import Path
import stat
import tempfile

from .core import MAX_SQL_BYTES, NaviError


_ERRORS = {
    'path': ('INVALID_ARGUMENT', 'Choose a valid .sql file path in an existing directory.'),
    'text': ('INVALID_ARGUMENT', 'SQL files must contain valid UTF-8 text without NUL and fit within 16384 bytes.'),
    'options': ('INVALID_ARGUMENT', 'Invalid SQL file save options.'),
    'unsafe': ('SQL_DENIED', 'Choose a regular SQL file without symbolic links or multiple hardlinks.'),
    'protected': ('SQL_DENIED', 'Choose a SQL file separate from configured database and application files.'),
    'overwrite': ('SQL_DENIED', 'Confirm overwrite before replacing an existing SQL file.'),
    'conflict': ('SQL_DENIED', 'The SQL file changed or is missing. Reopen it or choose another destination.'),
    'unavailable': ('SOURCE_UNAVAILABLE', 'The SQL file or its directory is unavailable. Check local file access.'),
}


class SqlFileError(NaviError):
    """A fixed safe ``message`` and standard ``code``; never raw I/O details."""

    def __init__(self, reason):
        self.reason = reason
        code, message = _ERRORS[reason]
        super().__init__(code, message)


@dataclass(frozen=True)
class SqlFileSnapshot:
    path: Path
    raw_sha256: str
    # Access time is omitted because reading can change it. Change time is
    # omitted because renaming a completed temporary file can change it.
    stat_identity: tuple[int, int, int, int, int] = field(repr=False)


def _identity(info):
    return (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_mode)


def _regular(info):
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise SqlFileError('unsafe')


def _target(path):
    try:
        path = Path(path)
        raw = str(path)
        raw.encode('utf-8')
        if '\x00' in raw or path.suffix.lower() != '.sql':
            raise SqlFileError('path')
    except (TypeError, ValueError, UnicodeError):
        raise SqlFileError('path') from None
    # Resolve the parent first, then check the selected entry before resolving
    # an existing filename (which also normalizes Windows short-name aliases).
    parent = path.parent.resolve(strict=True)
    if not parent.is_dir():
        raise SqlFileError('unavailable')
    target = parent / path.name
    try:
        info = target.lstat()
    except FileNotFoundError:
        return target
    _regular(info)
    return target.resolve(strict=True)


def _protected_paths(paths):
    try:
        return tuple(Path(path) for path in paths)
    except (TypeError, ValueError):
        raise SqlFileError('path') from None


def _check_protected(target, paths):
    resolved = target.resolve()
    for protected in paths:
        if resolved == protected.resolve():
            raise SqlFileError('protected')
        try:
            same = os.path.samefile(target, protected)
        except FileNotFoundError:
            same = False
        if same:
            raise SqlFileError('protected')


def _sql_bytes(sql):
    if not isinstance(sql, str) or '\x00' in sql:
        raise SqlFileError('text')
    try:
        raw = sql.encode('utf-8')
    except UnicodeError:
        raise SqlFileError('text') from None
    if len(raw) > MAX_SQL_BYTES:
        raise SqlFileError('text')
    return raw


def _read_existing(path):
    initial = path.lstat()
    _regular(initial)
    if initial.st_size > MAX_SQL_BYTES:
        raise SqlFileError('text')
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
                raise SqlFileError('conflict')
            raw = stream.read(MAX_SQL_BYTES + 1)
            final = os.fstat(stream.fileno())
        current = path.lstat()
        _regular(current)
        if (_identity(opened) != _identity(final)
                or _identity(final) != _identity(current)
                or len(raw) != final.st_size):
            raise SqlFileError('conflict')
        if len(raw) > MAX_SQL_BYTES:
            raise SqlFileError('text')
        try:
            text = raw.decode('utf-8-sig')
        except UnicodeError:
            raise SqlFileError('text') from None
        _sql_bytes(text)
        snapshot = SqlFileSnapshot(path, hashlib.sha256(raw).hexdigest(), _identity(final))
        return text, snapshot
    finally:
        if descriptor is not None:
            os.close(descriptor)


def _current(path):
    try:
        path.lstat()
    except FileNotFoundError:
        return None
    return _read_existing(path)[1]


def read_sql_file(path, *, protected_paths=()):
    """Read a regular UTF-8 .sql file; a leading BOM is omitted from the text.

    The byte bound and returned digest include the original BOM, if any.
    """
    try:
        target = _target(path)
        protected = _protected_paths(protected_paths)
        _check_protected(target, protected)
        result = _read_existing(target)
        _check_protected(target, protected)
        return result
    except SqlFileError:
        raise
    except (OSError, ValueError, TypeError, RuntimeError):
        raise SqlFileError('unavailable') from None


def save_sql_file(path, sql, *, expected_snapshot: SqlFileSnapshot | None,
                  overwrite: bool = False, protected_paths=()):
    """Replace validated local SQL text without truncating the original file.

    A snapshot authorizes only the observed file. Without one, an existing file
    requires explicit overwrite; it is still validated and checked again before
    replacement. No directories or configured application files are created.
    """
    temporary = None
    descriptor = None
    try:
        if type(overwrite) is not bool or (expected_snapshot is not None
                                         and type(expected_snapshot) is not SqlFileSnapshot):
            raise SqlFileError('options')
        raw = _sql_bytes(sql)
        target = _target(path)
        protected = _protected_paths(protected_paths)
        _check_protected(target, protected)
        if expected_snapshot is not None and expected_snapshot.path != target:
            raise SqlFileError('conflict')
        previous = _current(target)
        if expected_snapshot is not None:
            if previous != expected_snapshot:
                raise SqlFileError('conflict')
        elif previous is not None and not overwrite:
            raise SqlFileError('overwrite')

        descriptor, name = tempfile.mkstemp(prefix='.dbnavi-sql-', suffix='.tmp', dir=target.parent)
        temporary = Path(name)
        stream = os.fdopen(descriptor, 'wb')
        descriptor = None
        with stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
            if previous is not None:
                os.chmod(temporary, stat.S_IMODE(previous.stat_identity[-1]))
        # Windows may finalize last-write time only after the write handle is
        # closed. Observe that final state before replacement, not after it.
        completed = temporary.lstat()
        _regular(completed)
        if completed.st_size != len(raw):
            raise SqlFileError('unavailable')
        _check_protected(target, protected)
        if _current(target) != previous:
            raise SqlFileError('conflict')
        # The completed file retains its device/inode/size/mtime/mode on rename.
        # Construct the snapshot before the commit, so a successful replacement
        # is not reported as failed due to a later optional filesystem read.
        saved = SqlFileSnapshot(target, hashlib.sha256(raw).hexdigest(), _identity(completed))
        os.replace(temporary, target)
        temporary = None
        return saved
    except SqlFileError:
        raise
    except (OSError, ValueError, TypeError, RuntimeError):
        raise SqlFileError('unavailable') from None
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
                # An existing read-only file's copied mode can make Windows
                # refuse deletion of our exclusive temporary. Reset only that
                # temporary's mode; never alter the selected destination.
                try:
                    _regular(temporary.lstat())
                    os.chmod(temporary, 0o600)
                    temporary.unlink(missing_ok=True)
                except (OSError, SqlFileError):
                    pass
            except OSError:
                pass
