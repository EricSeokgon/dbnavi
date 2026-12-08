from __future__ import annotations
import argparse
import json
import sqlite3
import sys
from contextlib import closing
from pathlib import Path
from .core import SQLiteAdapter, Service, NaviError, VERSION
from . import display_version
from .metadata import ContextService
from .glossary import Glossary, GlossaryService
from .wire import JdbcService, decode, encode, error, MAX_INPUT


def init_demo(path: Path):
    # Exclusive creation: never overwrite an existing database.
    with path.open('xb'):
        pass
    try:
        with closing(sqlite3.connect(path)) as conn, conn:
            conn.executescript('''
            CREATE TABLE customers(id INTEGER PRIMARY KEY, name TEXT NOT NULL, status TEXT NOT NULL);
            CREATE TABLE orders(id INTEGER PRIMARY KEY, customer_id INTEGER NOT NULL REFERENCES customers(id), amount INTEGER NOT NULL);
            CREATE TABLE private_notes(id INTEGER PRIMARY KEY, note TEXT NOT NULL);
            INSERT INTO customers VALUES (1,'Demo A','ACTIVE'),(2,'Demo B','ACTIVE'),(3,'Demo C','DORMANT');
            INSERT INTO orders VALUES (1,1,12000),(2,1,8000),(3,2,15000);
            INSERT INTO private_notes VALUES (1,'synthetic restricted value');
            ''')
    except BaseException:
        path.unlink(missing_ok=True)
        raise


def main(argv=None):
    parser=argparse.ArgumentParser(prog='dbnavi')
    parser.add_argument('--version', action='version', version=f'DBNavi v{display_version()} (spec {VERSION})')
    sub=parser.add_subparsers(dest='command',required=True)
    demo=sub.add_parser('init-demo',help='Create a new synthetic demo SQLite file')
    demo.add_argument('--db',required=True,type=Path)
    for name in ('call','mcp-serve'):
        p=sub.add_parser(name)
        p.add_argument('--glossary',type=Path,help='Trusted local operator glossary JSON; requires --source-key')
        p.add_argument('--source-key',help='Enable experimental metadata context with an operator-owned stable UUID')
        p.add_argument('--engine', choices=('sqlite','jdbc'), default='sqlite')
        p.add_argument('--db',type=Path)
        p.add_argument('--allow-table',action='append')
        p.add_argument('--jdbc-jar',type=Path,help='Trusted local DBNavi wire JAR')
        p.add_argument('--pgjdbc-jar',type=Path,help='Trusted local PostgreSQL JDBC driver JAR')
        if name=='call': p.add_argument('--request',default='-',help='UTF-8 JSON request path or - for stdin')
    args=parser.parse_args(argv)
    try:
        if args.command=='init-demo':
            init_demo(args.db)
            print('Created synthetic demo database.',file=sys.stderr)
            return 0
        if args.engine == 'sqlite':
            if not args.db or not args.allow_table or args.jdbc_jar or args.pgjdbc_jar:
                raise ValueError('SQLite requires --db and --allow-table')
            service=Service(SQLiteAdapter(args.db,args.allow_table))
        else:
            if not args.jdbc_jar or not args.pgjdbc_jar or args.db or args.allow_table:
                raise ValueError('JDBC requires both JAR paths and operator environment configuration')
            service=JdbcService(args.jdbc_jar,args.pgjdbc_jar)
        if args.source_key is not None:
            service=ContextService(service,args.source_key)
        if args.glossary is not None:
            if args.source_key is None:
                raise ValueError('Glossary requires a configured source key')
            service=GlossaryService(service,Glossary.load(args.glossary,args.source_key))
        if args.command=='mcp-serve':
            from .mcp_bridge import serve
            serve(service)
            return 0
        if args.request=='-': raw=sys.stdin.buffer.read(MAX_INPUT+1)
        else:
            with open(args.request,'rb') as f: raw=f.read(MAX_INPUT+1)
        request=decode(raw)
        response=service.call(request)
        try:
            output=encode(response)
        except (ValueError, TypeError, UnicodeError):
            response=error(request,'RESULT_LIMIT','Response cannot be encoded within wire limits')
            output=encode(response)
        print(output.decode('ascii'))
        return 0 if response['ok'] else 1
    except (ValueError, OSError, sqlite3.Error, NaviError, ImportError) as exc:
        # Do not echo file paths or connection details.
        if args.command=='call':
            print(json.dumps({'version':VERSION,'request_id':None,'ok':False,'error':{'code':'INVALID_ARGUMENT','message':'Invalid request or local configuration'}}))
        else:
            print('Command failed. Check local configuration, dependencies and whether the demo file already exists.',file=sys.stderr)
        return 2
