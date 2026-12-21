"""Explicit desktop startup for source Studio and the Windows portable preview.

This entry is deliberately limited to managed read workspaces. It does not proxy
the general CLI or create a default source, profile store, audit log or model.
"""
from __future__ import annotations

import argparse
from pathlib import Path
import sys

from . import display_version
from .core import VERSION
from .studio_connections import launch_manager
from .studio_demo import create_demo_store
from .studio_profiles import ProfileStore, init_profile_store
from .studio_layout import FlowRow, fit_window, pixels, wrap_label
from .studio_scroll import ScrollArea


TITLE = 'DBNavi Studio — Start'
STARTUP_ERROR = ('Studio could not start. Check that a desktop display and Tk runtime are available '
                 'and that the selected Studio profile store is valid and accessible.')
ARGUMENT_ERROR = 'Check the Studio startup options. Use --help for supported options.'
OPEN_ERROR = 'Choose an existing, valid Studio profile store that you can read.'
CREATE_ERROR = 'The profile store could not be created. Choose a new file in an existing writable folder.'
DEMO_ERROR = ('Could not create the demo. Choose a writable local folder. '
              'An incomplete DBNavi-Demo folder may remain.')
EXISTS_ERROR = 'That file already exists. Choose a new profile-store filename.'
RUNTIME_ERROR = 'The runtime diagnostic could not complete.'


class _ArgumentError(Exception):
    pass


class _Parser(argparse.ArgumentParser):
    def error(self, _message):
        # argparse's default message may contain arbitrary operator arguments.
        raise _ArgumentError


def _parser():
    parser = _Parser(prog='dbnavi-studio', add_help=False, allow_abbrev=False,
                     description='Open Studio through an explicitly selected local profile store.')
    parser.add_argument('--profile-db', metavar='PATH', help='Open an existing Studio profile store')
    parser.add_argument('--enable-query-explain', action='store_true',
                        help='Opt in to the existing non-executing query Explain feature')
    parser.add_argument('--check-runtime', metavar='REPORT.json',
                        help='Check the packaged runtime using disposable data and create a new report')
    parser.add_argument('--check-jdbc-runtime', metavar='REPORT.json',
                        help='Check external Java and a configured disposable PostgreSQL fixture')
    parser.add_argument('--jdbc-check-config', metavar='CONFIG.json',
                        help='Explicit non-secret fixture configuration for --check-jdbc-runtime')
    parser.add_argument('--help', action='store_true', help='Show this help')
    parser.add_argument('--version', action='store_true', help='Show the Studio version')
    return parser


def _write_message(text, *, error=False):
    stream = sys.stderr if error else sys.stdout
    if stream is None:
        return False
    try:
        stream.write(text + ('' if text.endswith('\n') else '\n'))
        stream.flush()
        return True
    except (AttributeError, OSError, UnicodeError, ValueError):
        return False


def _native_message(text, *, error=False):
    """Last resort only when Tk cannot display a startup message on Windows."""
    if sys.platform != 'win32':
        return False
    try:
        import ctypes
        ctypes.windll.user32.MessageBoxW(None, text, TITLE, 0x10 if error else 0x40)
        return True
    except (AttributeError, OSError):
        return False


def _show_message(text, *, error=False):
    root = None
    try:
        import tkinter as tk
        from tkinter import messagebox
        root = tk.Tk()
        root.withdraw()
        if error:
            messagebox.showerror(TITLE, text, parent=root)
        else:
            messagebox.showinfo(TITLE, text, parent=root)
        return True
    except Exception:
        return _native_message(text, error=error)
    finally:
        if root is not None:
            try:
                root.destroy()
            except Exception:
                pass


def _inform(text, *, error=False):
    if not _write_message(text, error=error):
        _show_message(text, error=error)


class StartupWindow:
    """Choose or explicitly create a store; no source connection is attempted."""

    def __init__(self, root, tk, ttk, *, enable_explain=False, sqlite_only=False):
        if type(enable_explain) is not bool or type(sqlite_only) is not bool:
            raise ValueError('Invalid Studio startup options')
        self.root, self.tk, self.ttk = root, tk, ttk
        self.selected_store = None
        self.selected_explain = enable_explain
        self.closed = False
        self.explain = tk.BooleanVar(master=root, value=enable_explain)
        self.status = tk.StringVar(master=root, value=(
            'Try Sales and Inventory with “Create demo profiles”. Studio saves the sample '
            'databases and SQL files in a new DBNavi-Demo subfolder.'))
        root.title(TITLE)
        fit_window(root, preferred=(680, 360), minimum=(540, 280))
        root.protocol('WM_DELETE_WINDOW', self.close)
        root.columnconfigure(0, weight=1)
        root.rowconfigure(0, weight=1)
        self.scroll_area = ScrollArea(root, tk, ttk, padding=pixels(root, 20),
                                      min_width=pixels(root, 340))
        self.scroll_area.frame.grid(row=0, column=0, sticky='nsew')
        frame = self.scroll_area.content
        frame.columnconfigure(0, weight=1)
        ttk.Label(frame, text='DBNavi Studio ' + display_version(),
                  font=('TkDefaultFont', 16, 'bold')).grid(row=0, column=0, sticky='w', pady=(0, 12))
        scope = ('SQLite portable preview. Choose a profile store for SQLite read workspaces.'
                 if sqlite_only else 'Choose a profile store for your read-only connections.')
        scope_label = ttk.Label(frame, text=scope, wraplength=pixels(root, 570), justify='left')
        scope_label.grid(row=1, column=0, sticky='ew')
        note_label = ttk.Label(frame,
            text='A connection starts only when you choose Test or Open in the connection manager.',
            wraplength=pixels(root, 570), justify='left')
        note_label.grid(row=2, column=0, sticky='ew', pady=(5, 12))
        self.explain_button = ttk.Checkbutton(frame, text='Enable non-executing query Explain',
                                             variable=self.explain)
        self.explain_button.grid(row=3, column=0, sticky='w', pady=(0, 12))
        buttons = ttk.Frame(frame)
        buttons.grid(row=4, column=0, sticky='ew')
        self.open_button = ttk.Button(buttons, text='Open profile store', command=self.open_existing)
        self.create_button = ttk.Button(buttons, text='Create profile store', command=self.create_new)
        self.demo_button = ttk.Button(buttons, text='Create demo profiles', command=self.create_demo)
        self.close_button = ttk.Button(buttons, text='Close', command=self.close)
        self._button_flow = FlowRow(buttons, (self.open_button, self.create_button,
                                              self.demo_button, self.close_button), gap=8)
        status_label = ttk.Label(frame, textvariable=self.status,
                                 wraplength=pixels(root, 570), justify='left')
        status_label.grid(row=5, column=0, sticky='ew', pady=(16, 0))
        self._layout_wraps = [wrap_label(label, padding=0)
                              for label in (scope_label, note_label, status_label)]
        self.scroll_area.bind_focus()
        self.open_button.focus_set()

    def _accept(self, path, *, create=False):
        if self.closed:
            return False
        try:
            target = Path(path)
            if create:
                # Windows can follow a broken reparse leaf during creation.
                # Check the selected leaf itself before any path normalization;
                # lstat also sees links whose targets do not exist.
                try:
                    target.lstat()
                except FileNotFoundError:
                    pass
                else:
                    raise FileExistsError
            target = target.absolute()
            if create:
                init_profile_store(target)
            store = ProfileStore(target)
        except FileExistsError:
            self.status.set(EXISTS_ERROR if create else OPEN_ERROR)
            return False
        except Exception:
            self.status.set(CREATE_ERROR if create else OPEN_ERROR)
            return False
        return self._select(store)

    def _select(self, store):
        self.selected_store = store
        self.selected_explain = self.explain.get()
        self.close()
        return True

    def open_existing(self):
        if self.closed:
            return False
        from tkinter import filedialog
        try:
            path = filedialog.askopenfilename(parent=self.root, title='Open existing Studio profile store',
                                             filetypes=[('Studio profile stores', '*.sqlite'), ('All files', '*')])
        except Exception:
            if not self.closed:
                self.status.set(OPEN_ERROR)
            return False
        if self.closed:
            return False
        if not path:
            self.status.set('Opening cancelled. Select a profile store when ready.')
            return False
        return self._accept(path)

    def create_new(self):
        if self.closed:
            return False
        from tkinter import filedialog
        try:
            path = filedialog.asksaveasfilename(parent=self.root, title='Create new Studio profile store',
                    initialfile='studio-profiles.sqlite', defaultextension='.sqlite', confirmoverwrite=False,
                    filetypes=[('Studio profile stores', '*.sqlite'), ('All files', '*')])
        except Exception:
            if not self.closed:
                self.status.set(CREATE_ERROR)
            return False
        if self.closed:
            return False
        if not path:
            self.status.set('Creation cancelled. No profile store was created.')
            return False
        return self._accept(path, create=True)

    def create_demo(self):
        if self.closed:
            return False
        from tkinter import filedialog
        try:
            parent = filedialog.askdirectory(
                parent=self.root, mustexist=True,
                title='Choose a folder for a new DBNavi-Demo subfolder')
            if self.closed:
                return False
            if not parent:
                self.status.set('Demo cancelled. No sample files were created.')
                return False
            store = create_demo_store(Path(parent))
        except Exception:
            if not self.closed:
                self.status.set(DEMO_ERROR)
            return False
        return self._select(store)

    def close(self):
        if not self.closed:
            self.closed = True
            self.root.destroy()


def _choose_store(*, enable_explain=False, sqlite_only=False):
    import tkinter as tk
    from tkinter import ttk
    root = tk.Tk()
    try:
        window = StartupWindow(root, tk, ttk, enable_explain=enable_explain, sqlite_only=sqlite_only)
        root.mainloop()
        return window.selected_store, window.selected_explain
    finally:
        try:
            root.destroy()
        except Exception:
            pass


def main(argv=None):
    arguments = list(sys.argv[1:] if argv is None else argv)
    diagnostic_options = ('--check-runtime', '--check-jdbc-runtime', '--jdbc-check-config')
    diagnostic = any(isinstance(value, str) and
                     any(value == option or value.startswith(option + '=')
                         for option in diagnostic_options) for value in arguments)
    parser = _parser()
    try:
        args = parser.parse_args(arguments)
        launch_options = (args.profile_db is not None or args.enable_query_explain or args.help or args.version)
        if args.check_runtime is not None and (launch_options or args.check_jdbc_runtime is not None
                                              or args.jdbc_check_config is not None):
            raise _ArgumentError
        if ((args.check_jdbc_runtime is None) != (args.jdbc_check_config is None)
                or (args.check_jdbc_runtime is not None and launch_options)):
            raise _ArgumentError
    except (_ArgumentError, TypeError, ValueError):
        if diagnostic:
            _write_message(ARGUMENT_ERROR, error=True)
        else:
            _inform(ARGUMENT_ERROR, error=True)
        return 2
    if args.check_runtime is not None:
        # This separate operation performs its own exclusive report validation
        # before any GUI/source work. Never display a dialog in diagnostic mode.
        try:
            from .studio_runtime_check import check_runtime
            return check_runtime(Path(args.check_runtime))
        except Exception:
            _write_message(RUNTIME_ERROR, error=True)
            return 1
    if args.check_jdbc_runtime is not None:
        try:
            from .studio_jdbc_runtime_check import check_jdbc_runtime
            return check_jdbc_runtime(Path(args.check_jdbc_runtime), Path(args.jdbc_check_config))
        except Exception:
            _write_message(RUNTIME_ERROR, error=True)
            return 1
    if args.help:
        _inform(parser.format_help())
        return 0
    if args.version:
        _inform(f'DBNavi Studio v{display_version()} (spec {VERSION})')
        return 0
    try:
        if args.profile_db is not None:
            store = ProfileStore(Path(args.profile_db))
            explain = args.enable_query_explain
        else:
            store, explain = _choose_store(enable_explain=args.enable_query_explain, sqlite_only=False)
        if store is None:
            return 0
        return launch_manager(store, enable_explain=explain, supported_engines=('sqlite', 'jdbc'))
    except Exception:
        _inform(STARTUP_ERROR, error=True)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
