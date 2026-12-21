"""Opt-in, persistent sample profiles created in a fresh operator-owned folder."""
from __future__ import annotations

from contextlib import ExitStack, suppress
import os
from pathlib import Path
import stat
import tempfile

from .demo import init_demo, init_inventory
from .studio_profiles import ProfileStore, init_profile_store


def _remove_owned(path, identity):
    """Do not remove a replacement or unknown files left in a partial folder."""
    with suppress(OSError):
        if os.path.samestat(path.lstat(), identity):
            if stat.S_ISDIR(identity.st_mode):
                path.rmdir()
            else:
                path.unlink()


def create_demo_store(parent: Path) -> ProfileStore:
    """Create two synthetic sources. Neither is opened as a Studio session."""
    parent = Path(parent)
    if not parent.is_absolute() or not parent.is_dir():
        raise ValueError('Choose an existing absolute demo parent directory.')
    parent = parent.resolve(strict=True)
    with ExitStack() as rollback:
        folder = Path(tempfile.mkdtemp(prefix='DBNavi-Demo-', dir=parent))
        rollback.callback(_remove_owned, folder, folder.lstat())
        sales, inventory = folder / 'sales.sqlite', folder / 'inventory.sqlite'
        profiles = folder / 'profiles.sqlite'
        for path, initialize in ((sales, init_demo), (inventory, init_inventory),
                                 (profiles, init_profile_store)):
            initialize(path)
            rollback.callback(_remove_owned, path, path.lstat())

        for name, query in (('sales.sql', 'SELECT id, amount FROM orders ORDER BY id'),
                            ('inventory.sql', 'SELECT id, stock FROM products ORDER BY id')):
            path = folder / name
            with path.open('x', encoding='utf-8', newline='\n') as output:
                rollback.callback(_remove_owned, path, os.fstat(output.fileno()))
                output.write(query + '\n')

        store = ProfileStore(profiles)
        first = store.save({'name': 'Demo A - Sales', 'engine': 'sqlite',
                            'db': str(sales), 'allow_tables': ['customers', 'orders']})
        second = store.save({'name': 'Demo B - Inventory', 'engine': 'sqlite',
                             'db': str(inventory), 'allow_tables': ['products']})
        if store.list() != (first, second):
            raise ValueError('Could not verify the demo profiles.')
        rollback.pop_all()
        return store
