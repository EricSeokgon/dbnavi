"""Synthetic SQLite fixtures shared by the CLI and optional Studio setup."""
from contextlib import closing
from pathlib import Path
import sqlite3


def _create_source(path: Path, sql: str):
    # Exclusive creation: never overwrite an existing database.
    with path.open('xb'):
        pass
    try:
        with closing(sqlite3.connect(path)) as conn, conn:
            conn.executescript(sql)
    except BaseException:
        path.unlink(missing_ok=True)
        raise


def init_demo(path: Path):
    _create_source(path, '''
        CREATE TABLE customers(id INTEGER PRIMARY KEY, name TEXT NOT NULL, status TEXT NOT NULL);
        CREATE TABLE orders(id INTEGER PRIMARY KEY, customer_id INTEGER NOT NULL REFERENCES customers(id), amount INTEGER NOT NULL);
        CREATE TABLE private_notes(id INTEGER PRIMARY KEY, note TEXT NOT NULL);
        INSERT INTO customers VALUES (1,'Demo A','ACTIVE'),(2,'Demo B','ACTIVE'),(3,'Demo C','DORMANT');
        INSERT INTO orders VALUES (1,1,12000),(2,1,8000),(3,2,15000);
        INSERT INTO private_notes VALUES (1,'synthetic restricted value');
        ''')


def init_inventory(path: Path):
    _create_source(path, '''
        CREATE TABLE products(id INTEGER PRIMARY KEY, name TEXT NOT NULL, stock INTEGER NOT NULL);
        INSERT INTO products VALUES (1,'Keyboard',18),(2,'Mouse',0),(3,'USB hub',7);
        ''')
