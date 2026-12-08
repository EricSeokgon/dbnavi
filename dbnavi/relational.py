"""Structured opt-in relational read profile. No user-supplied SQL fragments."""
from __future__ import annotations
import math
import re
from .core import NaviError, bounded_int, MAX_ROWS, MAX_TIMEOUT_MS, quote_identifier

PROFILE='relational-read/0.1-draft'
METHOD='query.relational'
ID=re.compile(r'[a-z_][a-z0-9_]{0,62}')
OPS=frozenset(('=','<>','<','<=','>','>='))
FUNCTIONS=frozenset(('count','sum','avg','min','max'))
INTS=frozenset(('INT','INTEGER','TINYINT','SMALLINT','MEDIUMINT','BIGINT','INT2','INT8','UNSIGNED BIG INT'))
TEXT=re.compile(r'(?:TEXT|CHAR|VARCHAR|CHARACTER|CHARACTER VARYING)(?:\([0-9]+\))?')


def deny():
    return NaviError('SQL_DENIED','Relational plan is outside the supported visible-object policy')


def invalid():
    return NaviError('INVALID_ARGUMENT','Invalid relational plan')


def exact(value,keys):
    if not isinstance(value,dict) or set(value)!=set(keys):
        raise invalid()
    return value


def ident(value):
    if not isinstance(value,str) or not ID.fullmatch(value):
        raise invalid()
    return value


def seq(value,limit):
    if not isinstance(value,list) or len(value)>limit:
        raise invalid()
    return value


def scalar(value):
    if type(value) is str:
        try:
            return '\x00' not in value and len(value.encode('utf-8'))<=1024
        except UnicodeError:
            return False
    if type(value) is int:
        return -(2**63)<=value<2**63
    if type(value) is float:
        return math.isfinite(value)
    return type(value) is bool


def family(native,dialect):
    if not isinstance(native,str):
        return None
    if dialect=='sqlite':
        t=native.upper().strip()
        return 'integer' if t in INTS else 'text' if TEXT.fullmatch(t) else None
    return ('integer' if native in ('smallint','integer','bigint') else
            'text' if re.fullmatch(r'(?:text|character|character varying)(?:\([0-9]+\))?',native) else None)


def bounds(p):
    exact(p,('table','join','columns','aggregates','filters','max_rows','timeout_ms'))
    return (bounded_int(p['max_rows'],'max_rows',1,MAX_ROWS),
            bounded_int(p['timeout_ms'],'timeout_ms',1,MAX_TIMEOUT_MS))


def table_names(p):
    bounds(p)
    left=ident(p['table'])
    if p['join'] is None:
        return [left]
    j=exact(p['join'],('table','constraint_id','pairs'))
    right=ident(j['table'])
    if right==left or type(j['constraint_id']) is not int or not 0<=j['constraint_id']<=4294967295:
        raise invalid()
    return [left,right]


def compile_query(p,descriptions,dialect):
    """Validate against fresh metadata; return trusted SQLite SQL and guard count.

    Also used by the AI planner for shape/metadata checks in either dialect.
    PostgreSQL independently recompiles the request in Java.
    """
    names=table_names(p)
    if any(n not in descriptions for n in names):
        raise deny()
    columns={n:{c['name']:family(c['native_type'],dialect) for c in descriptions[n]['columns']} for n in names}
    aliases={n:('l' if i==0 else 'r') for i,n in enumerate(names)}
    def ref(v,integer=False):
        exact(v,('table','column'))
        t,c=ident(v['table']),ident(v['column'])
        fam=columns.get(t,{}).get(c)
        if fam is None or (integer and fam!='integer'):
            raise deny()
        return (t,c,fam)
    def q(r):
        return aliases[r[0]]+'.'+quote_identifier(r[1])
    def table(n):
        return 'main.'+quote_identifier(n)+' AS '+aliases[n]
    joins=''
    if len(names)==2:
        j=p['join']
        supplied=[]
        for pair in seq(j['pairs'],16):
            exact(pair,('from_column','to_column'))
            supplied.append((ident(pair['from_column']),ident(pair['to_column'])))
        actual=sorted((e for e in descriptions[names[0]].get('foreign_keys',[]) if
                       e['constraint_id']==j['constraint_id'] and e['to_table']==names[1]),key=lambda e:e['position'])
        if (not supplied or len(actual)!=len(supplied) or
                [e['position'] for e in actual]!=list(range(len(actual))) or
                [(e['from_column'],e['to_column']) for e in actual]!=supplied):
            raise deny()
        cond=[]
        for a,b in supplied:
            left=ref({'table':names[0],'column':a})
            right=ref({'table':names[1],'column':b})
            if left[2]!=right[2]:
                raise deny()
            cond.append(q(left)+' = '+q(right))
        joins=' INNER JOIN '+table(names[1])+' ON '+' AND '.join(cond)
    refs=[ref(x) for x in seq(p['columns'],16)]
    if len(set(refs))!=len(refs):
        raise invalid()
    aggs=seq(p['aggregates'],8)
    if not refs and not aggs:
        raise invalid()
    projections=[q(r)+' AS c'+str(i+1) for i,r in enumerate(refs)]
    guards=[]
    for i,a in enumerate(aggs):
        exact(a,('function','column'))
        fn=a['function']
        if not isinstance(fn,str) or fn not in FUNCTIONS:
            raise invalid()
        if a['column'] is None:
            if fn!='count':
                raise invalid()
            arg='*'
        else:
            arg=q(ref(a['column'],fn!='count'))
            if fn!='count':
                # Dynamic SQLite storage classes can contradict the declared type.
                # Reject a returned group with a non-integer, non-NULL input.
                guards.append("COUNT(CASE WHEN typeof("+arg+") NOT IN ('integer','null') THEN 1 END)")
        projections.append(fn.upper()+'('+arg+') AS a'+str(i+1))
    cond=[]
    params=[]
    for v in seq(p['filters'],8):
        exact(v,('column','op','value'))
        op=v['op']
        if not isinstance(op,str) or op not in OPS or not scalar(v['value']):
            raise invalid()
        cond.append(q(ref(v['column']))+' '+op+' ?')
        params.append(v['value'])
    sql='SELECT '+', '.join(projections+guards)+' FROM '+table(names[0])+joins
    if cond:
        sql+=' WHERE '+' AND '.join(cond)
    if aggs and refs:
        sql+=' GROUP BY '+', '.join(map(q,refs))
    if refs:
        sql+=' ORDER BY '+', '.join('c'+str(i+1) for i in range(len(refs)))
    return sql,params,len(guards)
