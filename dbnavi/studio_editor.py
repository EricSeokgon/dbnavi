"""Local SQL presentation and bounded in-memory editor state, not a SQL parser."""
from __future__ import annotations
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
import json
import re

from .core import NaviError, MAX_SQL_BYTES, quote_identifier
from .studio_client import QueryGrid, SAFE_IDENT, parse_parameters, MAX_ROWS, display_text
from .studio_sql_files import SqlFileSnapshot
from .core import bounded_int, MAX_TIMEOUT_MS

MAX_TABS=5
KEYWORDS=frozenset('SELECT FROM WHERE JOIN INNER LEFT RIGHT FULL OUTER CROSS ON AS AND OR NOT NULL IS IN LIKE BETWEEN GROUP BY HAVING ORDER ASC DESC LIMIT OFFSET DISTINCT UNION ALL WITH CASE WHEN THEN ELSE END COUNT SUM AVG MIN MAX EXISTS TRUE FALSE'.split())
_WORD=re.compile(r'[\w$]+',re.UNICODE)
_DOLLAR=re.compile(r'\$(?:[A-Za-z_][A-Za-z_0-9]*)?\$')
_NUMBER=re.compile(r'(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?')
_NUMERIC=re.compile(r'-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?')


@dataclass(frozen=True)
class Token:
    start:int
    end:int
    kind:str


def _check(sql):
    if not isinstance(sql,str) or '\x00' in sql:
        raise NaviError('INVALID_ARGUMENT','Invalid editor text')
    try:
        if len(sql.encode('utf-8'))>MAX_SQL_BYTES:
            raise NaviError('INVALID_ARGUMENT','Editor SQL exceeds byte limit')
    except UnicodeError:
        raise NaviError('INVALID_ARGUMENT','Invalid editor encoding') from None


def lex(sql):
    """Return presentation spans and whether conservative formatting is supported.

    Quotes and comments are opaque. Ambiguous dialect features are not rewritten.
    The backend alone validates SQL; the lexer never grants read permission.
    """
    _check(sql)
    tokens=[]
    i=0
    n=len(sql)
    safe=True
    while i<n:
        start=i
        ch=sql[i]
        kind=None
        if sql.startswith('--',i):
            # CR handling can differ across dialects. Refuse normalization if present.
            j=sql.find('\n',i+2)
            i=n if j<0 else j
            if '\r' in sql[start:i]:safe=False
            kind='comment'
        elif sql.startswith('/*',i):
            j=sql.find('*/',i+2)
            if j<0:
                i=n;safe=False
            elif '/*' in sql[i+2:j]:
                i=n;safe=False
            else:
                i=j+2
            kind='comment'
        elif ch in ("'",'"',chr(96),'['):
            end=']' if ch=='[' else ch
            kind='string' if ch=="'" else 'identifier'
            i+=1
            closed=False
            while i<n:
                if sql[i]=='\\':
                    safe=False;i=n;break
                if sql[i]==end:
                    if ch!='[' and i+1<n and sql[i+1]==end:
                        i+=2;continue
                    i+=1;closed=True;break
                i+=1
            if not closed:safe=False
        elif ch=='$':
            match=_DOLLAR.match(sql,i)
            if match:
                end=sql.find(match.group(),match.end())
                i=n if end<0 else end+len(match.group())
                kind='string'
            else:
                i+=1
            safe=False
        elif ch in ':@':
            match=_WORD.match(sql,i+1)
            i=match.end() if match else i+1
            kind='parameter'
            safe=False
        elif ch=='?':
            i+=1
            kind='parameter'
        elif ch.isdigit() or (ch=='.' and i+1<n and sql[i+1].isdigit()):
            match=_NUMBER.match(sql,i)
            i=match.end() if match else i+1
            kind='number'
            if i<n and (sql[i].isalnum() or sql[i] in '_$'):
                safe=False
                word=_WORD.match(sql,i)
                if word:i=word.end()
        elif ch.isalpha() or ch=='_' or ord(ch)>=128:
            match=_WORD.match(sql,i)
            i=match.end() if match else i+1
            word=sql[start:i]
            if '$' in word or any(ord(c)>=128 for c in word):
                safe=False
            if word.upper() in KEYWORDS and word.isascii():
                kind='keyword'
            if i<n and sql[i]=='&' and word.upper()=='U':
                safe=False
        else:
            if ch=='\\' or (not ch.isspace() and ch not in '(),.;+-*/%<>=!|&~'):
                safe=False
            i+=1
        if kind:tokens.append(Token(start,i,kind))
    return tuple(tokens),safe


def normalize_keywords(sql):
    """Only uppercase recognized ASCII words; preserve all other characters."""
    tokens,safe=lex(sql)
    if not safe:
        raise NaviError('METHOD_UNSUPPORTED','Formatting unavailable for ambiguous lexical syntax')
    out=[]
    pos=0
    for token in tokens:
        if token.kind=='keyword':
            out.append(sql[pos:token.start])
            out.append(sql[token.start:token.end].upper())
            pos=token.end
    out.append(sql[pos:])
    return ''.join(out)


def completion_options(sql,cursor,objects,table,dialect):
    """Explicit metadata suggestions, not grammar inference."""
    tokens,safe=lex(sql)
    if type(cursor) is not int or not 0<=cursor<=len(sql):
        raise NaviError('INVALID_ARGUMENT','Invalid cursor')
    if not safe or any(t.start<cursor<=t.end and t.kind in ('string','identifier','comment','parameter') for t in tokens):
        return cursor,()
    prefix=re.search(r'[A-Za-z_][A-Za-z_0-9]*$',sql[:cursor])
    start=prefix.start() if prefix else cursor
    if (cursor<len(sql) and (sql[cursor].isalnum() or sql[cursor] in '_$')) or (
            start and (sql[start-1].isalnum() or sql[start-1] in ('_.:$@"'+chr(96)))):
        return cursor,()
    term=sql[start:cursor].casefold()
    names={obj.name for obj in objects}
    if table is not None and table.object in objects:
        names.update(c.name for c in table.columns)
    names={name for name in names if SAFE_IDENT.fullmatch(name) and name.casefold().startswith(term)}
    if dialect not in ('sqlite','postgresql'):
        return start,()
    values=tuple(quote_identifier(n) if dialect=='sqlite' else n for n in sorted(names)[:50])
    return start,values


def validate_input(sql,parameters,max_rows,timeout):
    _check(sql)
    if not sql.strip():
        raise NaviError('INVALID_ARGUMENT','Enter one supported read query')
    parse_parameters(parameters)
    try:
        if type(max_rows) not in (int,str) or type(timeout) not in (int,str):
            raise ValueError()
        rows=int(max_rows);ms=int(timeout)
    except (ValueError,TypeError):
        raise NaviError('INVALID_ARGUMENT','Enter integer limits') from None
    bounded_int(rows,'max_rows',1,MAX_ROWS)
    bounded_int(ms,'timeout_ms',1,MAX_TIMEOUT_MS)
    return rows,ms


@dataclass(eq=False)
class EditorState:
    name:str
    sql:str=''
    parameters:str='[]'
    rows:str='100'
    timeout:str='1500'
    grid:QueryGrid|None=None
    result_status:str='No query executed.'
    search:str=''
    sort_column:int|None=None
    descending:bool=False
    file_snapshot:SqlFileSnapshot|None=None
    saved_sql:str=''

    @property
    def dirty(self):
        return self.sql!=self.saved_sql

    @property
    def title(self):
        label=self.file_snapshot.path.name if self.file_snapshot is not None else self.name
        return display_text(label,36)+(' *' if self.dirty else '')

    def clear_result(self):
        self.grid=None
        self.result_status='No result to display.'
        self.search=''
        self.sort_column=None
        self.descending=False


class EditorTabs:
    def __init__(self):
        self._serial=0
        self.tabs=[]
        self.add()

    def add(self):
        if len(self.tabs)>=MAX_TABS:
            raise NaviError('RESULT_LIMIT','At most five query tabs')
        self._serial+=1
        state=EditorState('Query '+str(self._serial))
        self.tabs.append(state)
        return state

    def remove(self,state):
        if len(self.tabs)<=1 or state not in self.tabs:
            raise NaviError('INVALID_ARGUMENT','Keep at least one editor tab')
        self.tabs.remove(state)

    def clear_results(self):
        for state in self.tabs:state.clear_result()


def _sort_key(text):
    """Sort displayed cells only; clipped/unsupported tags are opaque text.

    Numbers use Decimal on the exact display representation (not float).
    Mixed types sort by fixed category; null last ascending, first descending.
    """
    try:
        value=json.loads(text,parse_float=Decimal,parse_int=Decimal,
                         parse_constant=lambda _:None)
    except (ValueError,TypeError,InvalidOperation):
        return (3,text.casefold())
    if value is None:return (4,'')
    if type(value) is bool:return (0,int(value))
    if isinstance(value,Decimal) and value.is_finite():return (1,value)
    if isinstance(value,dict) and value.get('type') in ('int64','decimal'):
        v=value.get('value')
        if isinstance(v,str) and len(v)<=512 and _NUMERIC.fullmatch(v):
            try:
                number=Decimal(v)
                if number.is_finite():return (1,number)
            except InvalidOperation:pass
    if isinstance(value,str):return (2,value.casefold())
    return (3,text.casefold())


def visible_rows(grid,search='',column=None,descending=False):
    if not isinstance(grid,QueryGrid) or not isinstance(search,str) or len(search)>512:
        raise NaviError('INVALID_ARGUMENT','Invalid result display filter')
    if column is not None and (type(column) is not int or not 0<=column<len(grid.columns)):
        raise NaviError('INVALID_ARGUMENT','Invalid sort column')
    term=search.casefold()
    rows=[r for r in grid.rows if not term or any(term in cell.casefold() for cell in r)]
    if column is not None:
        rows.sort(key=lambda r:_sort_key(r[column]),reverse=descending)
    return tuple(rows)
