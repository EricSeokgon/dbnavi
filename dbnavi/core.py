"""Transport-independent draft interface and restricted SQLite adapter."""
from __future__ import annotations
import base64
import json
import math
import sqlite3
import time
from contextlib import closing
from pathlib import Path
from typing import Protocol

VERSION = '0.1.0-draft'
MAX_ROWS = 1000
MAX_SQL_BYTES = 16384
MAX_RESULT_BYTES = 262144
MAX_TIMEOUT_MS = 5000

class NaviError(Exception):
    def __init__(self, code: str, message: str):
        self.code, self.message = code, message
        super().__init__(message)


def require(condition: bool, message: str) -> None:
    if not condition:
        raise NaviError('INVALID_ARGUMENT', message)


def bounded_int(value, name, low, high):
    require(type(value) is int and low <= value <= high, f'{name} must be an integer between {low} and {high}')
    return value


def fields(params, required=(), optional=()):
    require(isinstance(params, dict), 'params must be an object')
    require(set(required) <= params.keys() <= set(required) | set(optional), 'Missing or unknown parameters')


def quote_identifier(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def encode_value(value):
    if isinstance(value, bytes):
        return {'type': 'binary', 'encoding': 'base64', 'value': base64.b64encode(value).decode('ascii')}
    if type(value) is int and abs(value) > 9007199254740991:
        return {'type': 'int64', 'value': str(value)}
    if isinstance(value, float) and not math.isfinite(value):
        return {'type': 'float64', 'value': str(value)}
    return value


class Adapter(Protocol):
    def capabilities(self) -> dict: ...
    def list_objects(self) -> dict: ...
    def describe(self, name: str) -> dict: ...
    def query(self, sql: str, parameters: list, max_rows: int, timeout_ms: int) -> dict: ...


class SQLiteAdapter:
    """Local, operator-configured read-only file; not a multi-tenant sandbox."""
    FUNCTIONS = frozenset('abs avg coalesce count date datetime glob hex ifnull instr julianday length like lower ltrim max min nullif printf replace round rtrim strftime substr substring sum time total trim typeof unicode upper'.split())

    def __init__(self, path: str | Path, allowed_tables: list[str], relational_read: bool=False):
        self.path = Path(path).resolve()
        require(bool(allowed_tables) and all(isinstance(x, str) and x and '\x00' not in x for x in allowed_tables), 'Explicit table allowlist is required')
        self.allowed = frozenset(allowed_tables)
        self.relational_enabled = relational_read is True

    def _connect(self, timeout_ms=1500):
        conn = sqlite3.connect(self.path.as_uri() + '?mode=ro', uri=True, timeout=timeout_ms / 1000)
        try:
            conn.execute('PRAGMA query_only=ON')
            conn.execute('PRAGMA trusted_schema=OFF')
            conn.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, 1048576)
            conn.setlimit(sqlite3.SQLITE_LIMIT_SQL_LENGTH, MAX_SQL_BYTES)
            conn.setlimit(sqlite3.SQLITE_LIMIT_ATTACHED, 0)
            conn.enable_load_extension(False) if hasattr(conn, 'enable_load_extension') else None
            return conn
        except BaseException:
            conn.close()
            raise

    def capabilities(self):
        result = {'source_id':'local', 'dialect':'sqlite', 'operations':['capabilities.get','schema.list','schema.describe','query.read'], 'read_only':True, 'write_supported':False, 'limits':{'max_rows':MAX_ROWS,'max_timeout_ms':MAX_TIMEOUT_MS,'max_result_bytes':MAX_RESULT_BYTES,'max_sql_bytes':MAX_SQL_BYTES}, 'features':{'parameter_binding':True,'relationships':True,'transactions_write':False,'column_policy':False,'semantic_metadata':False}}
        if self.relational_enabled:
            from .relational import PROFILE, METHOD
            result['operations'].extend((METHOD,'query.explain'))
            result['profiles']=[PROFILE,'query-explain/0.1-draft']
            result['features']['relational_read']=True
            result['features']['query_explain']=True
        return result

    def _objects(self, conn):
        # Intentionally only ordinary physical tables; no views, shadow or virtual tables.
        return sorted(row[1] for row in conn.execute('PRAGMA main.table_list') if row[0] == 'main' and row[2] == 'table' and row[1] in self.allowed and not row[1].lower().startswith('sqlite_'))

    def list_objects(self):
        with closing(self._connect()) as conn:
            return {'source_id':'local','objects':[{'catalog':None,'schema':'main','name':n,'kind':'table'} for n in self._objects(conn)]}

    def _describe(self, conn, name, allowed):
        if name not in allowed:
            raise NaviError('OBJECT_NOT_FOUND','Object not found or not allowed')
        q = quote_identifier(name)
        cols = [{'name':r[1],'native_type':r[2], 'nullable':False if r[3] else (None if r[5] else True), 'primary_key_position':r[5], 'description':None} for r in conn.execute(f'PRAGMA main.table_info({q})')]
        foreign = [{'constraint_id':r[0],'position':r[1],'from_column':r[3],'to_table':r[2],'to_column':r[4]} for r in conn.execute(f'PRAGMA main.foreign_key_list({q})') if r[2] in allowed]
        return {'source_id':'local','object':{'catalog':None,'schema':'main','name':name,'kind':'table'},'columns':cols,'foreign_keys':foreign,'description':None}

    def describe(self, name):
        with closing(self._connect()) as conn:
            return self._describe(conn,name,self._objects(conn))

    def relational(self, plan):
        from .relational import bounds
        if not self.relational_enabled:
            raise NaviError('METHOD_UNSUPPORTED','Relational read is not enabled')
        rows,timeout=bounds(plan)
        return self.query(None,[],rows,timeout,_relational=plan)

    def explain(self, plan):
        from .relational import bounds
        if not self.relational_enabled:
            raise NaviError('METHOD_UNSUPPORTED','Query explain is not enabled')
        # max_rows is the relational query bound; plan output is independently bounded.
        _,timeout=bounds(plan)
        return self.query(None,[],200,timeout,_relational=plan,_explain=True)

    def query(self, sql, parameters, max_rows, timeout_ms, *, _relational=None, _explain=False):
        deadline = time.monotonic() + timeout_ms / 1000
        denied = False
        with closing(self._connect(timeout_ms)) as conn:
            conn.execute('BEGIN')  # fix schema/allowlist snapshot before untrusted SQL
            allowed = frozenset(self._objects(conn))
            guards=0
            if _relational is not None:
                from .relational import compile_query, table_names
                names=table_names(_relational)
                descriptions={n:self._describe(conn,n,allowed) for n in names}
                sql,parameters,guards=compile_query(_relational,descriptions,'sqlite')
                allowed=frozenset(names)
                if _explain:
                    # Only internally compiled relational SQL can reach this branch.
                    sql='EXPLAIN QUERY PLAN '+sql
                    guards=0
            elif _explain:
                raise NaviError('INVALID_ARGUMENT','Explain requires a structured relational plan')
            def authorize(action, a, b, database, origin):
                nonlocal denied
                if action == sqlite3.SQLITE_SELECT:
                    return sqlite3.SQLITE_OK
                # SQLite emits an empty-column read with database=None for COUNT(*)
                # and some query plans; origin may be a CTE. No attachments or
                # virtual/view objects are allowed, and all reads remain allowlisted.
                if action == sqlite3.SQLITE_READ and a in allowed and (database == 'main' or (database is None and b == '')):
                    return sqlite3.SQLITE_OK
                if action == sqlite3.SQLITE_FUNCTION and (b or '').lower() in self.FUNCTIONS:
                    return sqlite3.SQLITE_OK
                denied = True
                return sqlite3.SQLITE_DENY
            conn.set_authorizer(authorize)
            conn.set_progress_handler(lambda: int(time.monotonic() >= deadline), 1000)
            try:
                cur = conn.execute(sql, parameters)  # execute rejects multiple statements
                if cur.description is None:
                    raise NaviError('SQL_DENIED','Only result-producing read queries are supported')
                columns = [{'name':x[0]} for x in (cur.description[:-guards] if guards else cur.description)]
                rows, truncated = [], False
                total_bytes = len(json.dumps(columns, ensure_ascii=True))
                if total_bytes > MAX_RESULT_BYTES:
                    raise NaviError('RESULT_LIMIT','Result metadata exceeds size limit')
                for raw in cur:
                    if time.monotonic() >= deadline:
                        raise NaviError('QUERY_TIMEOUT','Query exceeded time budget')
                    if len(rows) >= max_rows:
                        truncated = True
                        break
                    if guards and any(raw[-guards:]):
                        raise NaviError('QUERY_FAILED','Non-integer aggregate input in SQLite dynamic storage')
                    row = [encode_value(x) for x in (raw[:-guards] if guards else raw)]
                    size = len(json.dumps(row, ensure_ascii=True, allow_nan=False)) + 2
                    if total_bytes + size > MAX_RESULT_BYTES:
                        truncated = True
                        break
                    rows.append(row)
                    total_bytes += size
                if time.monotonic() >= deadline:
                    raise NaviError('QUERY_TIMEOUT','Query exceeded time budget')
                result={'source_id':'local','dialect':'sqlite','columns':columns,'rows':rows,'row_count':len(rows),'truncated':truncated,'elapsed_ms':round((time.monotonic() - (deadline - timeout_ms / 1000))*1000)}
                if _explain:
                    result.update(profile='query-explain/0.1-draft',plan_format='sqlite_query_plan',
                                  analyze=False,execution_performed=False)
                return result
            except sqlite3.Error as exc:
                if denied or 'not authorized' in str(exc).lower() or 'prohibited' in str(exc).lower():
                    raise NaviError('SQL_DENIED','Statement, function or object denied by policy') from None
                if time.monotonic() >= deadline or 'interrupted' in str(exc).lower():
                    raise NaviError('QUERY_TIMEOUT','Query exceeded time budget') from None
                raise NaviError('QUERY_FAILED','Read query could not be executed; check SQL and parameters') from None


class Service:
    def __init__(self, adapter: Adapter):
        self.adapter = adapter

    def call(self, request):
        request_id = request.get('request_id') if isinstance(request, dict) else None
        if not isinstance(request_id, str) or not 1 <= len(request_id) <= 128:
            request_id = None
        envelope = {'version':VERSION, 'request_id':request_id}
        try:
            require(isinstance(request, dict) and set(request) == {'version','request_id','method','params'}, 'Invalid request envelope')
            require(request_id is not None,'request_id must be a nonempty string of at most 128 characters')
            if request['version'] != VERSION:
                raise NaviError('VERSION_UNSUPPORTED','Unsupported interface version')
            method, p = request['method'], request['params']
            require(isinstance(method,str) and 1 <= len(method) <= 128 and '\x00' not in method,'Invalid method')
            require(isinstance(p,dict),'params must be an object')
            if method == 'capabilities.get':
                fields(p); result = self.adapter.capabilities()
            elif method == 'schema.list':
                fields(p); result = self.adapter.list_objects()
            elif method == 'schema.describe':
                fields(p, ('name',)); require(isinstance(p['name'],str) and 1 <= len(p['name']) <= 512 and '\x00' not in p['name'],'Invalid object name'); result = self.adapter.describe(p['name'])
            elif method == 'query.explain':
                if not getattr(self.adapter,'relational_enabled',False):
                    raise NaviError('METHOD_UNSUPPORTED','Query explain is not enabled')
                result=self.adapter.explain(p)
            elif method == 'query.relational':
                if not getattr(self.adapter,'relational_enabled',False):
                    raise NaviError('METHOD_UNSUPPORTED','Relational read is not enabled')
                result=self.adapter.relational(p)
            elif method == 'query.read':
                fields(p, ('sql',), ('parameters','max_rows','timeout_ms'))
                sql = p['sql']; require(isinstance(sql,str) and 1 <= len(sql.encode('utf-8')) <= MAX_SQL_BYTES and '\x00' not in sql, 'Invalid SQL length or encoding')
                args = p.get('parameters',[])
                require(isinstance(args,list) and len(args)<=100 and all(x is None or type(x) in (str,int,float,bool) for x in args), 'parameters must be an array of at most 100 JSON scalars')
                require(all(not isinstance(x,float) or math.isfinite(x) for x in args), 'Non-finite parameters are not allowed')
                require(all(type(x) is not int or -(2**63) <= x < 2**63 for x in args), 'Integer parameter out of range')
                require(len(json.dumps(args, ensure_ascii=True))<=MAX_RESULT_BYTES,'Parameter size exceeds limit')
                result = self.adapter.query(sql,args,bounded_int(p.get('max_rows',100),'max_rows',1,MAX_ROWS),bounded_int(p.get('timeout_ms',1500),'timeout_ms',1,MAX_TIMEOUT_MS))
            else:
                raise NaviError('METHOD_UNSUPPORTED','Operation is not supported by this implementation')
            return {**envelope,'ok':True,'result':result}
        except NaviError as exc:
            return {**envelope,'ok':False,'error':{'code':exc.code,'message':exc.message}}
        except (UnicodeError, OverflowError):
            return {**envelope,'ok':False,'error':{'code':'INVALID_ARGUMENT','message':'Unsupported input encoding or size'}}
        except sqlite3.Error:
            return {**envelope,'ok':False,'error':{'code':'SOURCE_UNAVAILABLE','message':'Configured source could not be accessed'}}
