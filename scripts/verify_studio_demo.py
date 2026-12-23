"""Display-backed startup and A → B → A smoke test using disposable SQLite data."""
from __future__ import annotations

from pathlib import Path
import tempfile
import tkinter as tk
from tkinter import ttk
from unittest.mock import patch

from dbnavi.studio_connections import ProfileManager
from dbnavi.studio_launcher import StartupWindow
from scripts.verify_studio import pump


def _create(parent):
    root = tk.Tk()
    try:
        start = StartupWindow(root, tk, ttk)
        root.update()
        with patch('tkinter.filedialog.askdirectory', return_value=str(parent)) as picker:
            start.demo_button.invoke()
        picker.assert_called_once()
        assert start.closed and start.selected_store is not None
        return start.selected_store
    finally:
        try:
            root.destroy()
        except tk.TclError:
            pass  # The successful startup action closes its own root.


def _profile_edits(manager, sales, inventory):
    tree = manager.listbox

    def select(profile):
        tree.focus(profile.profile_id)
        tree.selection_set(profile.profile_id)
        manager.root.update()

    with patch('tkinter.messagebox.askyesno', side_effect=[False, True, True]) as confirm:
        select(sales)
        assert manager.selected == sales
        manager.variables['name'].set('Unsaved sales')
        select(inventory)
        confirm.assert_called_once()
        assert confirm.call_args.kwargs['default'] == 'no'
        assert manager.selected == sales and tree.selection() == (sales.profile_id,)
        assert tree.focus() == sales.profile_id
        assert manager.variables['name'].get() == 'Unsaved sales'

        select(inventory)
        assert confirm.call_count == 2 and manager.selected == inventory
        assert manager.variables['name'].get() == inventory.config['name']
        manager.variables['allow_tables'].set('')
        assert manager.revert_button.instate(('!disabled',))
        assert manager.test_button.instate(('disabled',)) and manager.open_button.instate(('disabled',))
        manager.revert_button.invoke()
        manager.root.update()
        assert confirm.call_count == 3 and manager.selected == inventory
        assert manager.variables['allow_tables'].get() == 'products'
        assert manager.revert_button.instate(('disabled',))
        assert manager.test_button.instate(('!disabled',)) and manager.open_button.instate(('!disabled',))
        assert not manager.busy and manager.workspace is None


def _round_trip(manager, profile, tables, sql_path, expected):
    root = manager.root
    manager.listbox.selection_set(profile.profile_id)
    root.update()
    assert manager.selected == profile
    manager.test_button.invoke()
    pump(root, manager)
    assert manager.status.get().startswith('Connection test passed'), manager.status.get()
    assert manager.workspace is None
    manager.open_button.invoke()
    pump(root, manager)
    app = manager.workspace
    assert app is not None, manager.status.get()
    assert app.profile_name == profile.config['name']
    assert sorted(app.names.values()) == tables
    assert len(app.editor_tabs.tabs) == 1
    assert app.sql.get('1.0', 'end-1c') == '' and app.parameters.get() == '[]'
    assert app.max_rows.get() == '100' and app.result_search.get() == ''
    assert app.active_editor.file_snapshot is None and app.active_editor.grid is None
    assert not app.results.get_children() and app.export_csv_button.instate(('disabled',))

    # Drive the usual file-open action without a native dialog.
    with patch('tkinter.filedialog.askopenfilename', return_value=str(sql_path)):
        opened = app.open_sql_file()
    assert opened, app.status.get()
    state = app.active_editor
    assert state.file_snapshot.path == sql_path
    root.update()
    assert not app.results.get_children()
    app.run_button.invoke()
    pump(root, app)
    rows = [tuple(map(str, app.results.item(iid, 'values'))) for iid in app.results.get_children()]
    assert rows == expected, (rows, app.status.get())
    assert app.export_csv_button.instate(('!disabled',))

    # Leave non-default inputs, file association and a live grid behind.
    app.parameters.set('[42]')
    app.max_rows.set('5')
    app.result_search.set('1')
    root.update()
    assert not state.dirty and state.grid is not None
    app.close()
    root.update()
    assert manager.workspace is None and app.closed
    assert app.client is None and app.active_editor is None and not app.editor_tabs.tabs


def main():
    with tempfile.TemporaryDirectory(prefix='dbnavi-demo-check-') as temporary:
        parent = Path(temporary).resolve()
        store = _create(parent)
        folder = store.path.parent
        assert folder.parent == parent and folder.name.startswith('DBNavi-Demo-')
        assert store.path.name == 'profiles.sqlite'
        sales, inventory = store.list()
        assert sales.config['name'] == 'Demo A - Sales'
        assert inventory.config['name'] == 'Demo B - Inventory'
        before = {file: file.read_bytes() for file in folder.iterdir()}
        root = tk.Tk()
        try:
            manager = ProfileManager(root, store, tk, ttk)
            root.update()
            assert manager.workspace is None
            _profile_edits(manager, sales, inventory)
            a = (sales, ['customers', 'orders'], folder / 'sales.sql',
                 [('1', '12000'), ('2', '8000'), ('3', '15000')])
            b = (inventory, ['products'], folder / 'inventory.sql',
                 [('1', '18'), ('2', '0'), ('3', '7')])
            with patch('tkinter.messagebox.askyesno', return_value=False) as unexpected:
                for case in (a, b, a):
                    _round_trip(manager, *case)
                unexpected.assert_not_called()
        finally:
            root.destroy()
        assert {file: file.read_bytes() for file in folder.iterdir()} == before
        print('PASS Tk profile switch cancellation, confirmed switch and saved settings recovery')
        print('PASS Tk demo creation, Sales / Inventory / Sales switching, SQL examples and isolation')


if __name__ == '__main__':
    main()
