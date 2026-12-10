"""Exercise the actual frozen Windows Studio EXE in an isolated copied bundle."""
from __future__ import annotations

import argparse
import ctypes
import hashlib
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile
import time

from dbnavi import display_version
from dbnavi.studio_layout_check import SECTIONS as LAYOUT_SECTIONS
from dbnavi.studio_profiles import init_profile_store


REPORT_LIMIT = 16 * 1024
RUNTIME_CHECKS = (
    'tk_startup_create', 'tk_startup_open', 'tk_profile_manager', 'sqlite_read',
    'sql_file_roundtrip', 'csv_export', 'tk_keyboard_navigation', 'sqlite_source_unchanged',
    'closed_cleanly', 'tk_layout_100', 'tk_layout_125', 'tk_layout_150',
    'no_external_dispatch',
)
START_TITLE = 'DBNavi Studio — Start'
MANAGER_TITLE = 'DBNavi Studio — Connection Manager'


class PortableVerificationError(Exception):
    """A fixed build/verification failure without child exception text."""


def file_sha256(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest()


def _ordinary(path, directory=False):
    info = path.lstat()
    if (path.is_symlink() or getattr(info, 'st_file_attributes', 0) & 0x400
            or not (stat.S_ISDIR(info.st_mode) if directory else stat.S_ISREG(info.st_mode))):
        raise PortableVerificationError('Bundle contains a link or nonregular entry.')
    return info


def snapshot_bundle(directory):
    """Hash ordinary files and reject paths that are ambiguous on Windows."""
    directory = Path(directory)
    _ordinary(directory, directory=True)
    result = {}
    folded = set()
    for current, directories, names in os.walk(directory, followlinks=False):
        for name in directories:
            path = Path(current) / name
            _ordinary(path, directory=True)
            relative = path.relative_to(directory).as_posix()
            if '\\' in relative or ':' in relative or relative.casefold() in folded:
                raise PortableVerificationError('Bundle paths are ambiguous on Windows.')
            folded.add(relative.casefold())
        for name in names:
            path = Path(current) / name
            info = _ordinary(path)
            relative = path.relative_to(directory).as_posix()
            if '\\' in relative or ':' in relative or relative.casefold() in folded:
                raise PortableVerificationError('Bundle paths are ambiguous on Windows.')
            folded.add(relative.casefold())
            result[relative] = {'bytes': info.st_size, 'sha256': file_sha256(path)}
    if not result:
        raise PortableVerificationError('Bundle contains no files.')
    return dict(sorted(result.items()))


def _unique_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise PortableVerificationError('Runtime report contains duplicate fields.')
        result[key] = value
    return result


def validate_runtime_report(raw, expected_version):
    if type(raw) is not bytes or len(raw) > REPORT_LIMIT:
        raise PortableVerificationError('Runtime report is missing or oversized.')
    try:
        report = json.loads(raw.decode('utf-8'), object_pairs_hook=_unique_keys)
    except (ValueError, UnicodeError, RecursionError):
        raise PortableVerificationError('Runtime report is not valid JSON.') from None
    fields = {'schema_version', 'product_version', 'scope', 'status', 'frozen',
              'runtime', 'checks', 'failure'}
    if (type(report) is not dict or set(report) != fields
            or type(report['schema_version']) is not int or report['schema_version'] != 1
            or report['product_version'] != expected_version
            or report['scope'] != 'sqlite_portable' or report['status'] != 'passed'
            or report['frozen'] is not True or report['checks'] != list(RUNTIME_CHECKS)
            or report['failure'] is not None):
        raise PortableVerificationError('Frozen runtime report did not pass the required checks.')
    runtime = report['runtime']
    if (type(runtime) is not dict or set(runtime) != {'python', 'architecture_bits', 'tk', 'tcl', 'sqlite'}
            or type(runtime['architecture_bits']) is not int or runtime['architecture_bits'] != 64
            or any(type(runtime[key]) is not str or not runtime[key] or len(runtime[key]) > 64
                   for key in ('python', 'tk', 'tcl', 'sqlite'))
            or not runtime['python'].startswith('3.12.')):
        raise PortableVerificationError('Frozen runtime versions or architecture are invalid.')
    return report


def runtime_failure_summary(raw):
    """Expose only the diagnostic's fixed failure vocabulary to build logs."""
    if type(raw) is not bytes or len(raw) > REPORT_LIMIT:
        return 'no valid failure report'
    try:
        report = json.loads(raw.decode('utf-8'), object_pairs_hook=_unique_keys)
    except (ValueError, UnicodeError, RecursionError, PortableVerificationError):
        return 'no valid failure report'
    failure = report.get('failure') if type(report) is dict else None
    stages = (*RUNTIME_CHECKS, 'synthetic_setup', 'temporary_cleanup', 'runtime',
              *(name + '_' + section for name in ('tk_layout_100', 'tk_layout_125', 'tk_layout_150')
                for section in LAYOUT_SECTIONS))
    if (type(failure) is dict and set(failure) == {'code', 'check'}
            and type(failure['code']) is str and type(failure['check']) is str
            and failure['code'] in ('CHECK_FAILED', 'TK_UNAVAILABLE')
            and failure['check'] in stages):
        return failure['code'] + '/' + failure['check']
    return 'no valid failure report'


def isolated_environment(environ, windows_directory, temporary_directory):
    blocked = ('PYTHON', 'TCL', 'TK', '_PYI', 'PYINSTALLER', 'CONDA', '_CE_')
    environment = {key: value for key, value in environ.items()
                   if not key.upper().startswith(blocked) and key.upper() not in
                   {'PATH', 'VIRTUAL_ENV', 'TEMP', 'TMP'}}
    environment['PATH'] = str(Path(windows_directory) / 'System32')
    environment['TEMP'] = environment['TMP'] = str(temporary_directory)
    return environment


def _windows_directory():
    buffer = ctypes.create_unicode_buffer(32768)
    function = ctypes.windll.kernel32.GetWindowsDirectoryW
    function.argtypes = [ctypes.c_wchar_p, ctypes.c_uint]
    function.restype = ctypes.c_uint
    count = function(buffer, len(buffer))
    if not 0 < count < len(buffer):
        raise PortableVerificationError('Windows system directory could not be identified.')
    return Path(buffer.value)


def _run(executable, arguments, cwd, environment, timeout):
    try:
        completed = subprocess.run([str(executable), *map(str, arguments)], cwd=cwd,
                                   env=environment, stdin=subprocess.DEVNULL,
                                   stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                   timeout=timeout, check=False)
    except subprocess.TimeoutExpired:
        raise PortableVerificationError('Frozen runtime diagnostic exceeded its time budget.') from None
    except OSError:
        raise PortableVerificationError('Frozen executable could not be started.') from None
    return completed.returncode


def _find_window(process_id, required_title):
    from ctypes import wintypes
    user32 = ctypes.windll.user32
    user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    user32.IsWindowVisible.argtypes = [wintypes.HWND]
    user32.IsWindowVisible.restype = wintypes.BOOL
    matches = []
    callback_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    @callback_type
    def visit(handle, _):
        owner = wintypes.DWORD()
        user32.GetWindowThreadProcessId(handle, ctypes.byref(owner))
        if owner.value == process_id and user32.IsWindowVisible(handle):
            title = ctypes.create_unicode_buffer(2048)
            user32.GetWindowTextW(handle, title, len(title))
            if title.value == required_title:
                matches.append(handle)
        return True

    user32.EnumWindows.argtypes = [callback_type, wintypes.LPARAM]
    user32.EnumWindows.restype = wintypes.BOOL
    if not user32.EnumWindows(visit, 0):
        raise PortableVerificationError('Owned Studio window enumeration failed.')
    return matches[0] if matches else None


def _open_and_close(executable, arguments, title, cwd, environment):
    from ctypes import wintypes
    try:
        process = subprocess.Popen([str(executable), *map(str, arguments)], cwd=cwd,
                                   env=environment, stdin=subprocess.DEVNULL,
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError:
        raise PortableVerificationError('Frozen GUI could not be started.') from None
    try:
        deadline = time.monotonic() + 45
        handle = None
        while time.monotonic() < deadline and process.poll() is None:
            handle = _find_window(process.pid, title)
            if handle:
                break
            time.sleep(.05)
        if not handle:
            raise PortableVerificationError('The expected owned Studio window did not appear.')
        post = ctypes.windll.user32.PostMessageW
        post.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
        post.restype = wintypes.BOOL
        if not post(handle, 0x0010, 0, 0):  # WM_CLOSE, only the child PID's matching window.
            raise PortableVerificationError('The owned Studio window could not be closed.')
        try:
            result = process.wait(timeout=30)
        except subprocess.TimeoutExpired:
            raise PortableVerificationError('The owned Studio window did not close in time.') from None
        if result != 0:
            raise PortableVerificationError('Frozen GUI startup or close failed.')
    finally:
        if process.poll() is None:
            process.kill()
            process.wait(timeout=10)


def verify_bundle(bundle_directory, *, source_directory, expected_version=None):
    if sys.platform != 'win32':
        raise PortableVerificationError('Frozen Windows verification requires Windows.')
    expected_version = expected_version or display_version()
    bundle_directory = Path(bundle_directory).resolve(strict=True)
    source_directory = Path(source_directory).resolve(strict=True)
    before = snapshot_bundle(bundle_directory)
    if 'DBNaviStudio.exe' not in before:
        raise PortableVerificationError('DBNaviStudio.exe is missing from the bundle.')
    with tempfile.TemporaryDirectory(prefix='DBNavi portable 검증 ') as temporary:
        temporary = Path(temporary).resolve()
        if temporary.is_relative_to(source_directory):
            raise PortableVerificationError('Portable verification must run outside the checkout.')
        copied = temporary / '프로그램 bundle'
        shutil.copytree(bundle_directory, copied)
        if snapshot_bundle(copied) != before:
            raise PortableVerificationError('Copied bundle does not match the build.')
        cwd = temporary / 'separate working directory'
        cwd.mkdir()
        child_temp = temporary / 'temporary data'
        child_temp.mkdir()
        environment = isolated_environment(os.environ, _windows_directory(), child_temp)
        if any(shutil.which(name, path=environment['PATH']) is not None
               for name in ('python.exe', 'python3.exe', 'py.exe')):
            raise PortableVerificationError('Python commands remain available on the isolated PATH.')
        executable = copied / 'DBNaviStudio.exe'
        report_path = temporary / 'runtime report.json'
        returncode = _run(executable, ['--check-runtime', report_path], cwd, environment, 180)
        try:
            with report_path.open('rb') as stream:
                raw = stream.read(REPORT_LIMIT + 1)
        except OSError:
            raise PortableVerificationError('Packaged runtime report was not created.') from None
        if returncode != 0:
            raise PortableVerificationError('Packaged runtime diagnostic failed: ' + runtime_failure_summary(raw) + '.')
        report = validate_runtime_report(raw, expected_version)
        if (_run(executable, ['--check-runtime', report_path], cwd, environment, 20) != 2
                or report_path.read_bytes() != raw):
            raise PortableVerificationError('An existing runtime report was not preserved.')
        _open_and_close(executable, [], START_TITLE, cwd, environment)
        profile = temporary / '기존 profile store.sqlite'
        init_profile_store(profile)
        profile_before = profile.read_bytes()
        _open_and_close(executable, ['--profile-db', profile], MANAGER_TITLE, cwd, environment)
        if profile.read_bytes() != profile_before:
            raise PortableVerificationError('Opening the existing profile store changed its bytes.')
        if snapshot_bundle(copied) != before:
            raise PortableVerificationError('Verification changed the bundled files.')
    if snapshot_bundle(bundle_directory) != before:
        raise PortableVerificationError('Verification changed the original bundled files.')
    return {
        'schema_version': 1, 'status': 'passed', 'scope': 'sqlite_portable',
        'product_version': expected_version,
        'executable_sha256': before['DBNaviStudio.exe']['sha256'],
        'runtime_report': report,
        'checks': ['no_python_command_on_path', 'outside_checkout_unicode_space_path',
                   'separate_working_directory', 'existing_runtime_report_preserved',
                   'no_args_start_closed', 'existing_profile_manager_closed',
                   'profile_store_unchanged', 'bundle_unchanged'],
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--bundle-directory', type=Path, required=True)
    parser.add_argument('--source-directory', type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        report = verify_bundle(args.bundle_directory, source_directory=args.source_directory)
    except (PortableVerificationError, OSError):
        print('FAIL frozen Windows Studio verification.', file=sys.stderr)
        return 1
    print(json.dumps(report, ensure_ascii=True, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
