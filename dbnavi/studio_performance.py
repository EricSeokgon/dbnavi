"""Non-executing structured explain and local plan presentation.

The ordinary StudioClient and AI metadata facade retain their four-method
contract. This separate controller dispatches only the existing query.explain
extension after explicit capability discovery and scoped validation.
"""
from __future__ import annotations

from dataclasses import dataclass
import json
import re
from uuid import uuid4

from .audit import AuditedService, AuditStore, MAX_HISTORY
from .core import NaviError, VERSION, bounded_int
from .diagnostics import analyze_explain, history_stats
from .relational import bounds, table_names, compile_query, ident
from .studio_client import StudioClient, MAX_ROWS, display_text, unavailable
from .wire import decode, encode, ERROR_CODES

PROFILE='query-explain/0.1-draft'
MAX_REQUEST=32768
NODE=re.compile(r'^(?P<indent> *)(?P<arrow>-> *)?(?P<label>[^()\r\n]+?) +\(cost=[0-9]')


def invalid():
    return NaviError('INVALID_ARGUMENT','Expected a structured relational explain request')


def count_template(name,relation=None):
    name=ident(name)
    join=None
    if relation is not None:
        if relation.source!=name or relation.target==name or relation.implicit_target:
            raise invalid()
        join={'table':ident(relation.target),'constraint_id':relation.constraint_id,
              'pairs':[{'from_column':ident(a),'to_column':ident(b)} for a,b in relation.pairs]}
    return {'table':name,'join':join,'columns':[],
            'aggregates':[{'function':'count','column':None}],
            'filters':[],'max_rows':100,'timeout_ms':5000}


def parse_request(text):
    """Accept params only; never accept raw SQL, method or caller options."""
    try:
        params=decode(text.encode('utf-8'),MAX_REQUEST)
    except (ValueError,TypeError,AttributeError,UnicodeError):
        raise invalid() from None
    rows,_=bounds(params)
    if rows>MAX_ROWS:
        raise invalid()
    table_names(params)
    return params


@dataclass(frozen=True)
class PlanLine:
    index:int
    parent:int|None
    text:str


@dataclass(frozen=True)
class PlanSnapshot:
    params:bytes
    result:bytes
    lines:tuple[PlanLine,...]
    hierarchy:str

    @property
    def native(self):
        return decode(self.result,524288)

    @property
    def diagnostics(self):
        return analyze_explain(self.native)


def _sqlite_lines(rows):
    ids={}
    for i,row in enumerate(rows):
        node,parent,_,_=row
        if node<0 or parent<0 or node in ids:
            raise invalid()
        ids[node]=i
    parents=[None if row[1]==0 else ids.get(row[1]) for row in rows]
    # Unknown references (e.g. clipped native output) or cycles cannot be
    # represented as a reliable tree. Preserve all rows in a flat listing.
    valid=all(r[1]==0 or r[1] in ids for r in rows)
    if valid:
        for i in range(len(rows)):
            seen={i}
            p=parents[i]
            while p is not None:
                if p in seen:
                    valid=False
                    break
                seen.add(p)
                p=parents[p]
            if not valid:break
    if not valid:
        parents=[None]*len(rows)
    return tuple(PlanLine(i,parents[i],display_text(r[-1],1024)) for i,r in enumerate(rows)),(
        'sqlite_native_parent_ids' if valid else 'flat_unresolved_parent_ids')


def _postgres_lines(rows):
    # Text EXPLAIN has no formal node IDs. Only recognized cost-bearing lines
    # are considered nodes; other lines remain detail under a preceding node.
    # Indentation is a presentation heuristic, not a parsed optimizer AST.
    stack=[]
    lines=[]
    for i,(raw,) in enumerate(rows):
        m=NODE.match(raw)
        if m:
            depth=len(m.group('indent'))+(len(m.group('arrow') or ''))
            while stack and stack[-1][0]>=depth:
                stack.pop()
            parent=stack[-1][1] if stack else None
            stack.append((depth,i))
        else:
            indent=len(raw)-len(raw.lstrip(' '))
            parent=next((j for d,j in reversed(stack) if d<indent),None)
        lines.append(PlanLine(i,parent,display_text(raw.strip() or '(blank)',1024)))
    return tuple(lines),'postgresql_text_indentation_heuristic'


def snapshot(params,result,dialect):
    d=analyze_explain(result)
    if (d['dialect']!=dialect or type(result.get('elapsed_ms')) is not int or result['elapsed_ms']<0
            or not isinstance(result.get('columns'),list)
            or len(result['columns'])!=(4 if dialect=='sqlite' else 1)
            or any(not isinstance(c,dict) or set(c)!={'name'} or not isinstance(c['name'],str)
                   for c in result['columns'])):
        raise invalid()
    lines,hierarchy=(_sqlite_lines(result['rows']) if dialect=='sqlite' else _postgres_lines(result['rows']))
    return PlanSnapshot(encode(params,MAX_REQUEST),encode(result,524288),lines,hierarchy)


def compare(baseline,current):
    a,b=baseline.native,current.native
    if a['dialect']!=b['dialect'] or a['plan_format']!=b['plan_format']:
        raise invalid()
    da,db=baseline.diagnostics,current.diagnostics
    same_request=decode(baseline.params,MAX_REQUEST)==decode(current.params,MAX_REQUEST)
    # Python bool/int equality must not collapse distinct typed JSON parameters.
    same_request=same_request and baseline.params==current.params
    return {'scope':'same_workspace_returned_plan_labels_only',
            'same_request':same_request,'same_returned_plan_rows':a['rows']==b['rows'],
            'baseline_plan_lines':a['row_count'],'current_plan_lines':b['row_count'],
            'baseline_truncated':a['truncated'],'current_truncated':b['truncated'],
            'node_counts':[{'kind':k,'baseline':v,'current':db['node_counts'][k],
                            'delta':db['node_counts'][k]-v} for k,v in da['node_counts'].items()],
            'runtime_comparison_performed':False,'recommended_winner':None}


class StudioPerformance:
    def __init__(self,client):
        if not isinstance(client,StudioClient):
            raise ValueError('Expected Studio read client')
        self.client=client
        self.reset()

    def reset(self):
        self.current=None
        self.baseline=None

    @property
    def enabled(self):
        return self.client is not None and self.client.dialect is not None and self.client.explain_available is True

    @property
    def has_audit(self):
        return self.client is not None and type(self.client.service) is AuditedService and type(self.client.service.store) is AuditStore

    def explain(self,text):
        self.current=None
        if not self.enabled:
            raise NaviError('METHOD_UNSUPPORTED','Enable and discover query.explain first')
        p=parse_request(text)
        # Canonicalize key ordering for exact typed request comparison only.
        p=decode(json.dumps(p,sort_keys=True,ensure_ascii=True,allow_nan=False).encode('ascii'),MAX_REQUEST)
        names=table_names(p)
        old={o.name:o for o in self.client.objects}
        if not set(names)<=old.keys():
            raise NaviError('OBJECT_NOT_FOUND','Selected table is not visible')
        fresh=StudioClient(self.client.service)
        dialect,objects=fresh.refresh()
        if not fresh.explain_available or dialect!=self.client.dialect:
            raise NaviError('METHOD_UNSUPPORTED','Current source no longer offers explain')
        current={o.name:o for o in objects}
        if any(current.get(n)!=old[n] for n in names):
            raise NaviError('OBJECT_NOT_FOUND','Selected object changed; refresh source')
        descriptions={}
        for name in names:
            t=fresh.describe(name)
            descriptions[name]={'columns':[{'name':c.name,'native_type':c.native_type} for c in t.columns],
                'foreign_keys':[{'constraint_id':cid,'position':pos,'from_column':a,
                                  'to_table':target,'to_column':b} for cid,pos,a,target,b in t.foreign_keys]}
        # Shape and declared FK check only. Backend recompiles independently
        # against live metadata. No SQL generated here is ever dispatched.
        compile_query(p,descriptions,dialect)
        req={'version':VERSION,'request_id':str(uuid4()),'method':'query.explain','params':p}
        try:
            r=decode(encode(self.client.service.call(req)),1048576)
        except (ValueError,TypeError,UnicodeError,RecursionError):
            raise unavailable() from None
        if (not isinstance(r,dict) or r.get('version')!=VERSION or r.get('request_id')!=req['request_id']
                or type(r.get('ok')) is not bool
                or set(r)!={'version','request_id','ok','result' if r['ok'] else 'error'}):
            raise unavailable()
        if not r['ok']:
            e=r.get('error')
            code=e.get('code') if isinstance(e,dict) else None
            raise NaviError(code if isinstance(code,str) and code in ERROR_CODES else 'SOURCE_UNAVAILABLE',
                            'Explain could not be verified')
        self.current=snapshot(p,r['result'],dialect)
        return self.current

    def pin(self):
        if self.current is None:
            raise invalid()
        self.baseline=self.current

    def comparison(self):
        if self.baseline is None or self.current is None:
            raise invalid()
        return compare(self.baseline,self.current)

    def statistics(self,limit=100):
        if not self.has_audit:
            raise NaviError('METHOD_UNSUPPORTED','Configure a separate local audit file in the saved profile or direct Studio')
        limit=bounded_int(limit,'limit',1,MAX_HISTORY)
        history=self.client.service.store.history(limit)
        # Window is the last N stored events across the configured file.
        # It may include multiple sources. Never attribute it to this connection.
        history_stats(history)  # Validate the entire window before classifying it.
        events=history['events']
        grouped=lambda ops:history_stats({**history,'events':[e for e in events if e['operation'] in ops]})
        return {'scope':'configured_local_audit_file_latest_events_not_source_scoped',
                'window_event_count':len(events),
                'reads':grouped(('query.read','query.relational')),
                'explain':grouped(('query.explain',))}
