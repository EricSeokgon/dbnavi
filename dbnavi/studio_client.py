"""Small read-only host controller shared by the Studio GUI and its tests.

No direct database connections, model calls, filesystem persistence or mutation
methods. The existing backend remains responsible for native authorization.
"""
from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
import re
from uuid import uuid4

from .core import VERSION, MAX_SQL_BYTES, MAX_TIMEOUT_MS, NaviError, bounded_int, quote_identifier
from .wire import ERROR_CODES, decode, encode

MAX_OBJECTS = 500
MAX_COLUMNS = 128
MAX_ROWS = 200
MAX_CELL_CHARS = 512
METHODS = frozenset(('capabilities.get', 'schema.list', 'schema.describe', 'query.read'))
REQUIRED = METHODS
SAFE_IDENT = re.compile(r'[a-z_][a-z0-9_]{0,62}')
ERROR_TEXT = {
    'INVALID_ARGUMENT': 'Check the SQL, bind values and configured limits.',
    'VERSION_UNSUPPORTED': 'The configured engine uses an incompatible interface version.',
    'METHOD_UNSUPPORTED': 'This operation is not supported by the configured engine.',
    'OBJECT_NOT_FOUND': 'The object is no longer visible or allowed. Refresh the source.',
    'SQL_DENIED': 'The configured read-only policy denied this operation.',
    'QUERY_TIMEOUT': 'The operation exceeded its time budget.',
    'QUERY_FAILED': 'The read failed. Check supported SQL, types and bind values.',
    'RESULT_LIMIT': 'The result or metadata exceeds the Studio display budget.',
    'SOURCE_UNAVAILABLE': 'The configured source or local audit store is unavailable.',
}


def unavailable():
    return NaviError('SOURCE_UNAVAILABLE', ERROR_TEXT['SOURCE_UNAVAILABLE'])


def limit():
    return NaviError('RESULT_LIMIT', ERROR_TEXT['RESULT_LIMIT'])


def public_error(exc):
    code = exc.code if isinstance(exc, NaviError) else 'SOURCE_UNAVAILABLE'
    code = code if isinstance(code, str) and code in ERROR_CODES else 'SOURCE_UNAVAILABLE'
    return code + ' — ' + ERROR_TEXT[code]


def _string(value, cap=512):
    if not isinstance(value, str) or not value or len(value) > cap or '\x00' in value:
        raise unavailable()
    try:
        value.encode('utf-8')
    except UnicodeError:
        raise unavailable() from None
    return value


def display_text(value, max_chars=MAX_CELL_CHARS):
    """Escape controls, bidi formatting and other nonprinting characters."""
    if value is None:
        return 'null'
    text = str(value)
    result = []
    used = 0
    for ch in text:
        part = ch if ch.isprintable() else ('\\u%04x' % ord(ch) if ord(ch) <= 65535 else '\\U%08x' % ord(ch))
        if used + len(part) > max_chars:
            result.append(' … [clipped]')
            break
        result.append(part)
        used += len(part)
    return ''.join(result)


def display_cell(value):
    # JSON strings stay quoted, so null/empty strings/leading whitespace and
    # numbers can be distinguished. Typed values are not cast to float.
    return display_text(json.dumps(value, ensure_ascii=False, allow_nan=False,
                                   separators=(',', ':')))


@dataclass(frozen=True)
class ObjectInfo:
    name: str
    schema: str | None
    catalog: str | None
    kind: str = 'table'


@dataclass(frozen=True)
class ColumnInfo:
    name: str
    native_type: str
    nullable: bool | None
    pk_position: int
    description: str | None


@dataclass(frozen=True)
class TableInfo:
    object: ObjectInfo
    columns: tuple[ColumnInfo, ...]
    foreign_keys: tuple[tuple[int, int, str, str, str | None], ...]


@dataclass(frozen=True)
class QueryGrid:
    columns: tuple[str, ...]
    rows: tuple[tuple[str, ...], ...]
    row_count: int
    truncated: bool
    elapsed_ms: int


def _object(value):
    if not isinstance(value, dict) or value.get('kind') != 'table':
        raise unavailable()
    for field in ('schema', 'catalog'):
        if value.get(field) is not None:
            _string(value[field])
    return ObjectInfo(_string(value.get('name')), value.get('schema'), value.get('catalog'))


def parse_parameters(text):
    try:
        value = decode(text.encode('utf-8'), 65536)
    except (ValueError, TypeError, AttributeError, UnicodeError):
        raise NaviError('INVALID_ARGUMENT', 'Invalid JSON bind values') from None
    if not isinstance(value, list) or len(value) > 100 or any(
            x is not None and type(x) not in (str, int, float, bool) for x in value):
        raise NaviError('INVALID_ARGUMENT', 'Expected at most 100 JSON scalar bind values')
    return value


class StudioClient:
    """Serial-use controller: exactly four existing read interface methods."""
    def __init__(self, service, *, protected_paths=()):
        self.service = service
        # Host-owned local configuration, never sent through the read interface.
        self.protected_paths = tuple(Path(path).resolve() for path in protected_paths)
        self.dialect = None
        self.objects = ()
        self.explain_available=False

    def _call(self, method, params):
        if method not in METHODS:
            raise NaviError('METHOD_UNSUPPORTED', 'Studio is read-only')
        rid = str(uuid4())
        request = {'version': VERSION, 'request_id': rid, 'method': method, 'params': params}
        return self._dispatch(request)

    def _dispatch(self,request):
        if (not isinstance(request,dict) or set(request)!={'version','request_id','method','params'}
                or request['version']!=VERSION or request['method'] not in METHODS
                or not isinstance(request['request_id'],str) or not isinstance(request['params'],dict)):
            raise NaviError('INVALID_ARGUMENT','Invalid Studio read request')
        rid=request['request_id']
        try:
            response = decode(encode(self.service.call(request)), 1048576)
        except (ValueError, TypeError, UnicodeError, RecursionError, AttributeError):
            raise unavailable() from None
        if (not isinstance(response, dict) or response.get('version') != VERSION
                or response.get('request_id') != rid or type(response.get('ok')) is not bool):
            raise unavailable()
        if not response['ok']:
            error = response.get('error')
            code = error.get('code') if isinstance(error, dict) else None
            code = code if isinstance(code, str) and code in ERROR_CODES else 'SOURCE_UNAVAILABLE'
            raise NaviError(code, ERROR_TEXT[code])
        result = response.get('result')
        if not isinstance(result, dict):
            raise unavailable()
        return result

    def refresh(self):
        # A failed refresh invalidates prior objects rather than retaining a
        # potentially misleading authorized snapshot.
        self.dialect, self.objects = None, ()
        self.explain_available=False
        cap = self._call('capabilities.get', {})
        operations = cap.get('operations')
        if (cap.get('read_only') is not True or cap.get('write_supported') is not False
                or cap.get('dialect') not in ('sqlite', 'postgresql')
                or not isinstance(operations, list)
                or any(not isinstance(op, str) for op in operations)
                or not REQUIRED <= set(operations)):
            raise NaviError('SQL_DENIED', 'Studio requires the supported read-only contract')
        raw = self._call('schema.list', {}).get('objects')
        if not isinstance(raw, list):
            raise unavailable()
        if len(raw) > MAX_OBJECTS:
            raise limit()
        objects = tuple(_object(obj) for obj in raw)
        if len({obj.name for obj in objects}) != len(objects):
            raise unavailable()
        self.dialect = cap['dialect']
        self.objects = objects
        profiles=cap.get('profiles',[])
        self.explain_available=('query.explain' in operations and isinstance(profiles,list)
                                and 'query-explain/0.1-draft' in profiles)
        return self.dialect, objects

    def describe(self, name):
        selected = next((o for o in self.objects if o.name == name), None)
        if self.dialect is None or selected is None:
            raise NaviError('OBJECT_NOT_FOUND', 'Select a visible table')
        result = self._call('schema.describe', {'name': name})
        if _object(result.get('object')) != selected:
            raise unavailable()
        raw = result.get('columns')
        if not isinstance(raw, list) or not raw:
            raise unavailable()
        if len(raw) > MAX_COLUMNS:
            raise limit()
        columns = []
        for col in raw:
            if not isinstance(col, dict):
                raise unavailable()
            nullable, pk = col.get('nullable'), col.get('primary_key_position')
            description = col.get('description')
            if ((nullable is not None and type(nullable) is not bool)
                    or type(pk) is not int or not 0 <= pk <= MAX_COLUMNS
                    or (description is not None and not isinstance(description, str))):
                raise unavailable()
            native_type = col.get('native_type')
            # SQLite permits an empty declared type.
            if not isinstance(native_type, str) or len(native_type) > 512:
                raise unavailable()
            columns.append(ColumnInfo(_string(col.get('name')), native_type, nullable, pk, description))
        if len({col.name for col in columns}) != len(columns):
            raise unavailable()
        edges = result.get('foreign_keys', [])
        if not isinstance(edges, list):
            raise unavailable()
        if len(edges) > MAX_OBJECTS:
            raise limit()
        fks = []
        visible = {o.name for o in self.objects}
        names = {c.name for c in columns}
        for edge in edges:
            if not isinstance(edge, dict):
                raise unavailable()
            cid, pos = edge.get('constraint_id'), edge.get('position')
            a, table, b = edge.get('from_column'), edge.get('to_table'), edge.get('to_column')
            if (type(cid) is not int or cid < 0 or type(pos) is not int or pos < 0
                    or not isinstance(a, str) or a not in names
                    or not isinstance(table, str) or table not in visible
                    or (b is not None and not isinstance(b, str))):
                raise unavailable()
            fks.append((cid, pos, a, table, b))
        return TableInfo(selected, tuple(columns), tuple(fks))

    def select_template(self, table):
        if not isinstance(table, TableInfo) or table.object not in self.objects:
            raise NaviError('OBJECT_NOT_FOUND', 'Select and describe a visible table')
        names = [table.object.name, *(c.name for c in table.columns)]
        if self.dialect == 'postgresql':
            if not all(SAFE_IDENT.fullmatch(n) for n in names):
                raise NaviError('METHOD_UNSUPPORTED', 'Unsupported identifier in restricted PostgreSQL SQL')
            q = lambda n: n
        elif self.dialect == 'sqlite':
            q = quote_identifier
        else:
            raise unavailable()
        return 'SELECT ' + ', '.join(q(c.name) for c in table.columns) + '\nFROM ' + q(table.object.name)

    def query(self, sql, parameters_json='[]', max_rows=100, timeout_ms=1500):
        request={'version':VERSION,'request_id':str(uuid4()),'method':'query.read',
                 'params':{'sql':sql,'parameters':parse_parameters(parameters_json),
                           'max_rows':max_rows,'timeout_ms':timeout_ms}}
        return self.query_request(request)

    def query_request(self,request):
        """Execute an exact reviewed query.read envelope through the normal service."""
        if (not isinstance(request,dict) or request.get('method')!='query.read'
                or not isinstance(request.get('params'),dict)
                or set(request['params'])!={'sql','parameters','max_rows','timeout_ms'}):
            raise NaviError('INVALID_ARGUMENT','Expected an exact read query request')
        p=request['params']
        sql,max_rows,timeout_ms=p['sql'],p['max_rows'],p['timeout_ms']
        parameters_json=json.dumps(p['parameters'],ensure_ascii=True,allow_nan=False)
        parse_parameters(parameters_json)
        if self.dialect is None:
            raise unavailable()
        max_rows = bounded_int(max_rows, 'max_rows', 1, MAX_ROWS)
        timeout_ms = bounded_int(timeout_ms, 'timeout_ms', 1, MAX_TIMEOUT_MS)
        if not isinstance(sql, str) or not sql.strip() or '\x00' in sql:
            raise NaviError('INVALID_ARGUMENT', 'Enter one supported read query')
        try:
            if len(sql.encode('utf-8')) > MAX_SQL_BYTES:
                raise NaviError('INVALID_ARGUMENT', 'SQL exceeds the byte limit')
        except UnicodeError:
            raise NaviError('INVALID_ARGUMENT', 'Invalid SQL encoding') from None
        result=self._dispatch(request)
        cols, rows = result.get('columns'), result.get('rows')
        count, truncated, elapsed = result.get('row_count'), result.get('truncated'), result.get('elapsed_ms')
        if (result.get('dialect') != self.dialect or not isinstance(cols, list) or not cols
                or not isinstance(rows, list) or type(count) is not int or count != len(rows)
                or count > max_rows or type(truncated) is not bool or type(elapsed) is not int or elapsed < 0):
            raise unavailable()
        if len(cols) > MAX_COLUMNS:
            raise limit()
        headers = tuple(display_text(_string(c.get('name'), 4096), 128)
                        for c in cols if isinstance(c, dict))
        if len(headers) != len(cols):
            raise unavailable()
        if any(not isinstance(row, list) or len(row) != len(headers) for row in rows):
            raise unavailable()
        return QueryGrid(headers, tuple(tuple(display_cell(cell) for cell in row) for row in rows),
                         count, truncated, elapsed)
