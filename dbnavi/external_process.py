"""Launch operator-selected native Java outside the frozen Windows runtime.

PyInstaller changes the process DLL search directory and some runtime hooks may
add bundle directories to PATH. External programs must not inherit those paths:
https://pyinstaller.org/en/stable/common-issues-and-pitfalls.html#launching-external-programs-from-the-frozen-application

SetDllDirectory affects the whole process. The lock below coordinates our Java
launches; it cannot coordinate unrelated native DLL loading in other threads.
Keep the reset window limited to Popen construction, restore before waiting for
the child, and never change the parent's environment mapping.
"""
from __future__ import annotations

import ntpath
import os
from pathlib import Path
import subprocess
import sys
import threading

_DLL_LOCK = threading.RLock()
_CREATE_NO_WINDOW = 0x08000000
_FAILURE = 'External Java runtime could not be started'


def is_frozen_windows():
    return sys.platform == 'win32' and bool(getattr(sys, 'frozen', False))


def _under_bundle(path, bundle):
    """Compare complete Windows path components, including drive and case."""
    path = ntpath.normcase(ntpath.abspath(path))
    bundle = ntpath.normcase(ntpath.abspath(bundle))
    pairs = [(path, bundle)]
    if os.name == 'nt':
        # Keep the lexical test as well: a path inside the bundle remains a
        # bundle path even if a junction points out. Also reject outside aliases
        # pointing in, which could otherwise reintroduce bundled DLLs via PATH.
        pairs.append((ntpath.normcase(os.path.realpath(path)),
                      ntpath.normcase(os.path.realpath(bundle))))
    for candidate, root in pairs:
        try:
            if ntpath.commonpath((candidate, root)) == root:
                return True
        except ValueError:
            continue
    return False


def _external_environment(environment, bundle):
    child = {key: value for key, value in environment.items()
             if not key.upper().startswith('_PYI') and key.upper() != '_MEIPASS2'}
    path_keys = [key for key in child if key.upper() == 'PATH']
    # Windows environment keys are case insensitive. Reject ambiguous injected
    # mappings rather than allowing CreateProcess to choose a different PATH.
    if len(path_keys) > 1:
        raise OSError(_FAILURE)
    if path_keys:
        key = path_keys[0]
        entries = child[key].split(';')
        child[key] = ';'.join(entry for entry in entries
                             if entry.strip().strip('"')
                             and not _under_bundle(entry.strip().strip('"'), bundle))
    return child


def _executable(command, environment, bundle):
    """Resolve before CreateProcess, which cannot use env's PATH for lookup.

    Native .exe files only: do not invoke a shell, batch wrapper, or an executable
    found by the process's current-directory search. Explicit paths stay explicit.
    """
    name = os.fspath(command)
    if not isinstance(name, str) or not name or '\x00' in name:
        raise OSError(_FAILURE)
    if ntpath.dirname(name):
        if not Path(name).is_absolute():
            raise OSError(_FAILURE)
        candidates = (name,)
    else:
        if ntpath.splitext(name)[1].lower() not in ('', '.exe'):
            raise OSError(_FAILURE)
        native = name if name.lower().endswith('.exe') else name + '.exe'
        path = next((value for key, value in environment.items() if key.upper() == 'PATH'), '')
        candidates = tuple(str(Path(entry.strip().strip('"')) / native)
                           for entry in path.split(';')
                           if entry.strip().strip('"')
                           and Path(entry.strip().strip('"')).is_absolute())
    for candidate in candidates:
        if ntpath.splitext(candidate)[1].lower() != '.exe' or _under_bundle(candidate, bundle):
            continue
        try:
            resolved = Path(candidate).resolve(strict=True)
            if resolved.is_file() and not _under_bundle(str(resolved), bundle):
                return str(resolved)
        except (OSError, ValueError):
            continue
    raise OSError(_FAILURE)


class _DllDirectory:
    """Bounded, checked Win32 calls, loaded before resetting the DLL directory."""
    def __init__(self):
        import ctypes
        self.ctypes = ctypes
        library = ctypes.WinDLL('kernel32', use_last_error=True)
        self.get = library.GetDllDirectoryW
        self.get.argtypes = [ctypes.c_uint32, ctypes.c_wchar_p]
        self.get.restype = ctypes.c_uint32
        self.set = library.SetDllDirectoryW
        self.set.argtypes = [ctypes.c_wchar_p]
        self.set.restype = ctypes.c_int

    def read(self):
        buffer = self.ctypes.create_unicode_buffer(32768)
        self.ctypes.set_last_error(0)
        size = self.get(len(buffer), buffer)
        if size >= len(buffer) or (size == 0 and self.ctypes.get_last_error()):
            raise OSError(_FAILURE)
        # Zero may mean NULL or an empty-string setting; do not alter either.
        return buffer.value

    def write(self, value):
        if not self.set(value):
            raise OSError(_FAILURE)


def _stop(process):
    """Reap a child whose parent could not restore its runtime state."""
    try:
        process.kill()
    finally:
        process.communicate()


def _spawn(command, environment, bundle):
    api = _DllDirectory()
    with _DLL_LOCK:
        directory = api.read()
        reset = bool(directory) and _under_bundle(directory, bundle)
        process = None
        try:
            if reset:
                api.write(None)
            process = subprocess.Popen(command, stdin=subprocess.PIPE,
                                       stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                       env=environment, creationflags=_CREATE_NO_WINDOW)
        finally:
            if reset:
                try:
                    api.write(directory)
                except BaseException:
                    if process is not None:
                        _stop(process)
                    raise
        return process


def run_external(command, *, input, env, timeout):
    """Capture one frozen Windows Java call using a separate child environment."""
    bundle = getattr(sys, '_MEIPASS', None)
    # Use the actual filesystem's path rules. WindowsPath requires a drive and
    # root consistently across supported Python versions; lexical ntpath.isabs
    # changed its handling of a single leading slash in Python 3.13.
    if not is_frozen_windows() or not isinstance(bundle, str) or not Path(bundle).is_absolute():
        raise OSError(_FAILURE)
    environment = _external_environment(env, bundle)
    arguments = [_executable(command[0], environment, bundle), *command[1:]]
    process = _spawn(arguments, environment, bundle)
    with process:
        try:
            stdout, stderr = process.communicate(input, timeout=timeout)
        except subprocess.TimeoutExpired as exc:
            process.kill()
            stdout, stderr = process.communicate()
            exc.output, exc.stderr = stdout, stderr
            raise
        except BaseException:
            process.kill()
            process.wait()
            raise
    return subprocess.CompletedProcess(arguments, process.returncode, stdout, stderr)
