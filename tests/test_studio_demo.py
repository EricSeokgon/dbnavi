"""Opt-in demo setup and real SQLite reads, without a desktop or credentials."""
from __future__ import annotations

from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from dbnavi import studio_demo
from dbnavi.core import NaviError
from dbnavi.studio_profiles import ProfileStore, probe_profile
from dbnavi.studio_sql_files import read_sql_file


class DemoProfilesTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.parent = Path(temporary.name).resolve() / '한글 연습 #1 %'
        self.parent.mkdir()

    def test_explicit_creation_uses_only_the_new_folder(self):
        old = self.parent / 'profiles.sqlite'
        old.write_bytes(b'existing')
        with patch('dbnavi.studio_profiles.SQLiteAdapter') as adapter, \
                patch('dbnavi.wire.subprocess.run') as java, \
                patch('dbnavi.llm.LocalChatModel.complete') as model:
            store = studio_demo.create_demo_store(self.parent)
        for operation in (adapter, java, model):
            operation.assert_not_called()
        folder = store.path.parent
        self.assertEqual(folder.parent, self.parent)
        self.assertTrue(folder.name.startswith('DBNavi-Demo-'))
        self.assertEqual(old.read_bytes(), b'existing')
        self.assertEqual(set(self.parent.iterdir()), {old, folder})
        self.assertEqual({p.name for p in folder.iterdir()},
                         {'profiles.sqlite', 'sales.sqlite', 'inventory.sqlite',
                          'sales.sql', 'inventory.sql'})
        sales, inventory = ProfileStore(store.path).list()
        self.assertEqual(sales.config, {'name': 'Demo A - Sales', 'engine': 'sqlite',
                         'db': str(folder / 'sales.sqlite'), 'allow_tables': ['customers', 'orders']})
        self.assertEqual(inventory.config, {'name': 'Demo B - Inventory', 'engine': 'sqlite',
                         'db': str(folder / 'inventory.sqlite'), 'allow_tables': ['products']})

    def test_reopen_sales_inventory_sales_and_execute_saved_examples(self):
        store = studio_demo.create_demo_store(self.parent)
        folder = store.path.parent
        before = {p: p.read_bytes() for p in folder.iterdir()}
        a, b = store.list()
        clients = []
        for profile, basename, columns, values in (
                (a, 'sales', ('id', 'amount'), (12000, 8000, 15000)),
                (b, 'inventory', ('id', 'stock'), (18, 0, 7)),
                (a, 'sales', ('id', 'amount'), (12000, 8000, 15000))):
            client = probe_profile(ProfileStore(store.path), profile)
            self.assertNotIn(client, clients)
            clients.append(client)
            self.assertEqual([o.name for o in client.objects], profile.config['allow_tables'])
            sql, _ = read_sql_file(folder / (basename + '.sql'), protected_paths=client.protected_paths)
            grid = client.query(sql)
            self.assertEqual(grid.columns, columns)
            self.assertEqual(grid.rows, tuple((str(i), str(v)) for i, v in enumerate(values, 1)))
            self.assertFalse(grid.truncated)
            self.assertTrue(client.query(sql, max_rows=1).truncated)
        self.assertEqual(before, {p: p.read_bytes() for p in folder.iterdir()})

    def test_visibility_fk_and_write_protection(self):
        store = studio_demo.create_demo_store(self.parent)
        a, b = store.list()
        sales, inventory = (probe_profile(store, p) for p in (a, b))
        self.assertEqual(sales.describe('orders').foreign_keys,
                         ((0, 0, 'customer_id', 'customers', 'id'),))
        for client, denied in ((sales, ('SELECT note FROM private_notes', 'DELETE FROM orders',
                                        'SELECT stock FROM products')),
                               (inventory, ('UPDATE products SET stock = 9', 'SELECT id FROM orders'))):
            for sql in denied:
                with self.subTest(sql=sql), self.assertRaises(NaviError):
                    client.query(sql)
        self.assertEqual(inventory.query('SELECT stock FROM products WHERE id = ?', '[2]').rows,
                         (('0',),))

    def test_repeated_creation_does_not_change_existing_files(self):
        first = studio_demo.create_demo_store(self.parent)
        original = {p: p.read_bytes() for p in first.path.parent.iterdir()}
        second = studio_demo.create_demo_store(self.parent)
        self.assertNotEqual(first.path.parent, second.path.parent)
        self.assertEqual(original, {p: p.read_bytes() for p in first.path.parent.iterdir()})
        self.assertNotEqual(first.list()[0].profile_id, second.list()[0].profile_id)

    def test_missing_relative_or_file_parent_is_rejected(self):
        file = self.parent / 'keep'
        file.write_text('keep')
        for parent in (self.parent / 'absent', Path('.'), file):
            with self.subTest(parent=parent), self.assertRaises(ValueError):
                studio_demo.create_demo_store(parent)
        self.assertEqual(list(self.parent.iterdir()), [file])

    def test_incomplete_database_and_profile_creation_roll_back(self):
        for target in ('init_inventory', 'init_profile_store', 'ProfileStore.save'):
            with self.subTest(target=target), patch('dbnavi.studio_demo.' + target,
                                                    side_effect=OSError('private')):
                with self.assertRaises(OSError):
                    studio_demo.create_demo_store(self.parent)
                self.assertEqual(list(self.parent.iterdir()), [])

    def test_failed_final_validation_cleans_up_new_files_only(self):
        def extra_file(store):
            (store.path.parent / 'keep').write_text('unrelated')
            return ()
        with patch.object(ProfileStore, 'list', extra_file), self.assertRaises(ValueError):
            studio_demo.create_demo_store(self.parent)
        folder, = self.parent.iterdir()
        self.assertEqual(list(folder.iterdir()), [folder / 'keep'])
        self.assertEqual((folder / 'keep').read_text(), 'unrelated')

    def test_sql_collision_preserves_existing_entry(self):
        def inject_collision(path):
            (path.parent / 'inventory.sql').write_text('keep')
            original(path)
        original = studio_demo.init_profile_store
        with patch.object(studio_demo, 'init_profile_store', inject_collision), \
                self.assertRaises(FileExistsError):
            studio_demo.create_demo_store(self.parent)
        folder, = self.parent.iterdir()
        self.assertEqual(list(folder.iterdir()), [folder / 'inventory.sql'])
        self.assertEqual((folder / 'inventory.sql').read_text(), 'keep')

    def test_cleanup_recognizes_replaced_entry(self):
        entry = self.parent / 'sample'
        entry.write_bytes(b'old')
        identity = entry.lstat()
        replacement = self.parent / 'other'
        replacement.write_bytes(b'new')
        replacement.replace(entry)
        studio_demo._remove_owned(entry, identity)
        self.assertEqual(entry.read_bytes(), b'new')
