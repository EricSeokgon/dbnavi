"""Operator-local change preview and review lifecycle. No source mutation or apply."""
from __future__ import annotations

from contextlib import closing, contextmanager
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import sqlite3
from uuid import UUID, uuid4

from .change_plan import ChangePlanService, digest_matches, fingerprint, PROFILE as PLAN_PROFILE
from .core import VERSION, NaviError, quote_identifier, bounded_int
from .wire import decode, encode, error

PROFILE='governed-change-review/0.1-draft'
METHODS=('change.preview','change.request_approval','change.status')
APP_ID=0x44424E52
MAX_DB_BYTES=64*1024*1024
HEX=re.compile(r'[0-9a-f]{64}')
IDENT=re.compile(r'[a-z_][a-z0-9_]{0,62}')
STAMP=re.compile(r'[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}\.[0-9]{3}Z')
ACTIVE=('DRAFT','PREVIEWED','APPROVAL_PENDING','APPROVED')
APPROVAL={'DRAFT':'NOT_REQUESTED','PREVIEWED':'NOT_REQUESTED','APPROVAL_PENDING':'PENDING',
          'APPROVED':'APPROVED','REJECTED':'REJECTED','EXPIRED':'EXPIRED','STALE':'STALE'}
DDL="""
CREATE TABLE change_reviews (
    plan_id TEXT PRIMARY KEY,
    source_key TEXT NOT NULL,
    plan_digest TEXT NOT NULL,
    policy_fingerprint TEXT NOT NULL,
    metadata_fingerprint TEXT NOT NULL,
    created_at TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    state TEXT NOT NULL CHECK(state IN ('DRAFT','PREVIEWED','APPROVAL_PENDING','APPROVED','REJECTED','EXPIRED','STALE')),
    verified_at TEXT,
    requested_at TEXT,
    decided_at TEXT,
    updated_at TEXT NOT NULL,
    stale_reason TEXT CHECK(stale_reason IN ('POLICY_CHANGED','METADATA_CHANGED','OBJECT_UNAVAILABLE','ROW_NOT_FOUND','ROW_AMBIGUOUS','OLD_VALUE_MISMATCH','KEY_MISMATCH','UNSUPPORTED_ACTUAL_VALUE'))
)
"""


APPLY_DDL="""
CREATE TABLE change_apply_registry (
    plan_id TEXT PRIMARY KEY,
    source_binding TEXT NOT NULL,
    write_policy_fingerprint TEXT NOT NULL,
    apply_state TEXT NOT NULL CHECK(apply_state IN ('READY','APPLYING','APPLIED','ROLLED_BACK','COMMIT_UNKNOWN')),
    attempt_id TEXT,
    started_at TEXT,
    finished_at TEXT,
    outcome_code TEXT
)
"""


def now():
    return datetime.now(timezone.utc).isoformat(timespec='milliseconds').replace('+00:00','Z')


def _invalid():
    return NaviError('INVALID_ARGUMENT','Invalid change review request')


def _denied():
    return NaviError('SQL_DENIED','Change review is not allowed in the current state')


def _unavailable():
    return NaviError('SOURCE_UNAVAILABLE','Local change review store is unavailable')


def _fields(v,keys):
    if not isinstance(v,dict) or set(v)!=set(keys):
        raise _invalid()


def _id(v):
    if not isinstance(v,str):
        raise _invalid()
    try:
        u=UUID(v)
        if u.int==0 or str(u)!=v:
            raise ValueError()
    except ValueError:
        raise _invalid() from None
    return v


def _hex(v):
    if not isinstance(v,str) or not HEX.fullmatch(v):
        raise _invalid()
    return v


def _stamp(v):
    if not isinstance(v,str) or not STAMP.fullmatch(v):
        raise _invalid()
    try:
        datetime.fromisoformat(v)
    except ValueError:
        raise _invalid() from None
    return v


def init_change_store(path):
    """Explicit, exclusive creation of a local state database, never a source DB."""
    path=Path(path)
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    os.close(fd)
    try:
        with closing(sqlite3.connect(path.resolve().as_uri()+'?mode=rw',uri=True)) as c,c:
            c.execute('PRAGMA trusted_schema=OFF')
            c.execute('PRAGMA synchronous=FULL')
            c.execute('PRAGMA journal_mode=DELETE')
            c.execute(f'PRAGMA application_id={APP_ID}')
            c.execute('PRAGMA user_version=2')
            c.execute(DDL)
            c.execute(APPLY_DDL)
    except BaseException:
        path.unlink(missing_ok=True)
        raise


class ChangeReviewStore:
    """Trusted operator-owned store of digests and decisions only, not plan values."""
    def __init__(self,path):
        self.path=Path(path).resolve(strict=True)
        if not self.path.is_file():
            raise _unavailable()
        try:
            with closing(self._open(False)):
                pass
        except (sqlite3.Error,OSError):
            raise _unavailable() from None

    def _open(self,write):
        c=sqlite3.connect(self.path.as_uri()+('?mode=rw' if write else '?mode=ro'),
                          uri=True,timeout=1.5)
        try:
            c.row_factory=sqlite3.Row
            c.execute('PRAGMA trusted_schema=OFF')
            version=c.execute('PRAGMA user_version').fetchone()[0]
            if (c.execute('PRAGMA application_id').fetchone()[0]!=APP_ID or version not in (1,2)):
                raise _unavailable()
            schema=c.execute("SELECT sql FROM sqlite_schema WHERE type='table' AND name='change_reviews'").fetchone()
            if schema is None or ' '.join(schema[0].split())!=' '.join(DDL.strip().split()):
                raise _unavailable()
            if version==2:
                apply_schema=c.execute("SELECT sql FROM sqlite_schema WHERE type='table' AND name='change_apply_registry'").fetchone()
                if apply_schema is None or ' '.join(apply_schema[0].split())!=' '.join(APPLY_DDL.strip().split()):
                    raise _unavailable()
            elif c.execute("SELECT 1 FROM sqlite_schema WHERE name='change_apply_registry'").fetchone():
                raise _unavailable()
            if c.execute("SELECT 1 FROM sqlite_schema WHERE type IN ('trigger','view') LIMIT 1").fetchone():
                raise _unavailable()
            if write:
                c.execute('PRAGMA synchronous=FULL')
                pages=MAX_DB_BYTES//c.execute('PRAGMA page_size').fetchone()[0]
                if c.execute('PRAGMA page_count').fetchone()[0]>pages or c.execute(f'PRAGMA max_page_count={pages}').fetchone()[0]!=pages:
                    raise _unavailable()
            else:
                c.execute('PRAGMA query_only=ON')
            return c
        except BaseException:
            c.close()
            raise

    @contextmanager
    def _transaction(self):
        try:
            with closing(self._open(True)) as c,c:
                c.execute('BEGIN IMMEDIATE')
                yield c
        except (sqlite3.Error,OSError):
            raise _unavailable() from None

    def register(self,draft,key,binding=None):
        p=draft['plan']
        if not digest_matches(draft) or p['source_key']!=key or p['state']!='DRAFT':
            raise _invalid()
        fields=(_id(p['plan_id']),_id(key),_hex(draft['plan_digest']),
                _hex(p['policy_fingerprint']),_hex(p['metadata_fingerprint']),
                _stamp(p['created_at']),_stamp(p['expires_at']))
        with self._transaction() as c:
            t=now()
            if not fields[-2]<=t<fields[-1]:
                raise _denied()
            c.execute("""INSERT INTO change_reviews(plan_id,source_key,plan_digest,policy_fingerprint,
                         metadata_fingerprint,created_at,expires_at,state,updated_at)
                         VALUES(?,?,?,?,?,?,?,'DRAFT',?)""",(*fields,t))
            if binding is not None:
                if c.execute('PRAGMA user_version').fetchone()[0]!=2:
                    raise NaviError('METHOD_UNSUPPORTED','Initialize a new version 2 review store for sandbox writes')
                source,write_policy=map(_hex,binding)
                c.execute("INSERT INTO change_apply_registry(plan_id,source_binding,write_policy_fingerprint,apply_state) VALUES(?,?,?,'READY')",
                          (fields[0],source,write_policy))

    def _binding(self,c,plan_id,binding):
        if c.execute('PRAGMA user_version').fetchone()[0]==1:
            if binding is not None:
                raise _denied()
            return None
        row=c.execute("SELECT * FROM change_apply_registry WHERE plan_id=?",(plan_id,)).fetchone()
        if row is None:
            if binding is not None:
                raise _denied()
            return None
        if binding is None or tuple(binding)!=(row['source_binding'],row['write_policy_fingerprint']):
            raise _denied()
        return dict(row)

    def _row(self,c,ref,key,policy,t,binding=None):
        _fields(ref,('plan_id','plan_digest'))
        row=c.execute("SELECT * FROM change_reviews WHERE plan_id=? AND source_key=? AND plan_digest=?",
                      (_id(ref['plan_id']),_id(key),_hex(ref['plan_digest']))).fetchone()
        if row is None:
            raise NaviError('OBJECT_NOT_FOUND','Change review not found or not allowed')
        r=dict(row)
        self._binding(c,r['plan_id'],binding)
        if r['state'] in ACTIVE:
            expired=r['expires_at']<=t
            changed=r['policy_fingerprint']!=policy
            if expired or changed:
                state='EXPIRED' if expired else 'STALE'
                reason=None if expired else 'POLICY_CHANGED'
                c.execute("UPDATE change_reviews SET state=?,stale_reason=?,updated_at=? WHERE plan_id=?",
                          (state,reason,t,r['plan_id']))
                r.update(state=state,stale_reason=reason,updated_at=t)
        return r

    def status(self,ref,key,policy,binding=None):
        with self._transaction() as c:
            return self._row(c,ref,key,policy,now(),binding)

    def transition(self,ref,key,policy,expected,new,*,reason=None,binding=None):
        allowed={('DRAFT','PREVIEWED'),('PREVIEWED','APPROVAL_PENDING'),
                 ('APPROVAL_PENDING','APPROVED'),('APPROVAL_PENDING','REJECTED'),
                 ('DRAFT','STALE'),('APPROVAL_PENDING','STALE')}
        if (expected,new) not in allowed:
            raise _denied()
        with self._transaction() as c:
            t=now()
            r=self._row(c,ref,key,policy,t,binding)
            if r['state'] in ('EXPIRED','STALE'):
                return r
            if r['state']!=expected:
                raise _denied()
            updates={'state':new,'updated_at':t}
            if new in ('PREVIEWED','APPROVED'):
                updates['verified_at']=t
            if new=='APPROVAL_PENDING':
                updates['requested_at']=t
            if new in ('APPROVED','REJECTED'):
                updates['decided_at']=t
            if new=='STALE':
                updates['stale_reason']=reason
            # Only fixed keys above; all data is bound. BEGIN IMMEDIATE serializes decisions.
            sql='UPDATE change_reviews SET '+','.join(k+'=?' for k in updates)+' WHERE plan_id=? AND state=?'
            cur=c.execute(sql,(*updates.values(),r['plan_id'],expected))
            if cur.rowcount!=1:
                raise _denied()
            r.update(updates)
            return r


    def apply_record(self,ref,key,policy,binding):
        with self._transaction() as c:
            row=self._row(c,ref,key,policy,now(),binding)
            a=self._binding(c,row['plan_id'],binding)
            if a is None:
                raise _denied()
            return row,a

    def reserve_apply(self,ref,key,policy,binding):
        # Commit consumption before any source write. Never recycle an attempt.
        with self._transaction() as c:
            t=now()
            row=self._row(c,ref,key,policy,t,binding)
            a=self._binding(c,row['plan_id'],binding)
            if row['state']!='APPROVED' or a is None or a['apply_state']!='READY':
                raise _denied()
            attempt=str(uuid4())
            cur=c.execute("UPDATE change_apply_registry SET apply_state='APPLYING',attempt_id=?,started_at=? WHERE plan_id=? AND apply_state='READY'",
                          (attempt,t,row['plan_id']))
            if cur.rowcount!=1:
                raise _denied()
            return {'attempt_id':attempt,'started_at':t}

    def finish_apply(self,ref,key,binding,attempt,state,code):
        if state not in ('APPLIED','ROLLED_BACK','COMMIT_UNKNOWN') or code not in (
                'COMMITTED','STALE_OR_DENIED','CONSTRAINT_OR_QUERY_FAILED','COMMIT_UNKNOWN'):
            raise _invalid()
        with self._transaction() as c:
            row=c.execute("SELECT plan_id FROM change_reviews WHERE plan_id=? AND source_key=? AND plan_digest=?",
                          (_id(ref['plan_id']),_id(key),_hex(ref['plan_digest']))).fetchone()
            if row is None or self._binding(c,row['plan_id'],binding) is None:
                raise _denied()
            finished=now()
            cur=c.execute("UPDATE change_apply_registry SET apply_state=?,finished_at=?,outcome_code=? WHERE plan_id=? AND attempt_id=? AND apply_state='APPLYING'",
                          (state,finished,code,row['plan_id'],_id(attempt)))
            if cur.rowcount!=1:
                raise _denied()
            return {'finished_at':finished,'apply_state':state,'outcome_code':code}


    def reconcile_apply(self,ref,key,policy,binding,attempt):
        """Trusted host only, after exact matching committed source evidence."""
        with self._transaction() as c:
            t=now()
            row=self._row(c,ref,key,policy,t,binding)
            a=self._binding(c,row['plan_id'],binding)
            if a is None or a['attempt_id']!=_id(attempt):
                raise _denied()
            if a['apply_state']=='APPLIED':
                return False
            if a['apply_state'] not in ('APPLYING','COMMIT_UNKNOWN'):
                raise _denied()
            cur=c.execute("""UPDATE change_apply_registry
                SET apply_state='APPLIED',finished_at=?,outcome_code='RECONCILED_COMMIT'
                WHERE plan_id=? AND attempt_id=? AND apply_state IN ('APPLYING','COMMIT_UNKNOWN')""",
                (t,row['plan_id'],attempt))
            if cur.rowcount!=1:
                raise _denied()
            return True

    def write_history(self,limit=20):
        """Bounded read-only local history; stored states, not live source evidence."""
        limit=bounded_int(limit,'limit',1,100)
        try:
            with closing(self._open(False)) as c:
                if c.execute('PRAGMA user_version').fetchone()[0]!=2:
                    raise NaviError('METHOD_UNSUPPORTED','Write history requires a version 2 review store')
                rows=[dict(r) for r in c.execute("""
                    SELECT r.plan_id,r.source_key,r.plan_digest,r.state AS review_state,
                           r.created_at,r.expires_at,r.verified_at,r.requested_at,r.decided_at,
                           a.apply_state,a.attempt_id,a.started_at,a.finished_at,a.outcome_code
                      FROM change_reviews r JOIN change_apply_registry a ON a.plan_id=r.plan_id
                     ORDER BY r.created_at DESC,r.plan_id DESC LIMIT ?""",(limit,))]
        except (sqlite3.Error,OSError):
            raise _unavailable() from None
        return {'profile':'write-history/0.1-draft','scope':'local_bound_plans_latest_created',
                'state_freshness':'stored_not_revalidated','events':rows}

    def bound_write_history(self,key,binding,limit=100):
        """Latest stored rows for a configured session binding, without revalidation.

        Filter before LIMIT so unrelated sessions cannot hide matching history.
        This does not expire reviews or read source rows/receipts.
        """
        limit=bounded_int(limit,'limit',1,100)
        key=_id(key)
        if not isinstance(binding,(tuple,list)) or len(binding)!=2:raise _invalid()
        source,policy=map(_hex,binding)
        try:
            with closing(self._open(False)) as c:
                if c.execute('PRAGMA user_version').fetchone()[0]!=2:
                    raise NaviError('METHOD_UNSUPPORTED','Write history requires a version 2 review store')
                c.setlimit(sqlite3.SQLITE_LIMIT_LENGTH,4096)
                rows=[dict(r) for r in c.execute("""
                    SELECT r.plan_id,r.source_key,r.plan_digest,r.state AS review_state,
                           r.created_at,r.expires_at,r.verified_at,r.requested_at,r.decided_at,
                           a.apply_state,a.attempt_id,a.started_at,a.finished_at,a.outcome_code
                      FROM change_reviews r JOIN change_apply_registry a ON a.plan_id=r.plan_id
                     WHERE r.source_key=? AND a.source_binding=? AND a.write_policy_fingerprint=?
                     ORDER BY r.created_at DESC,r.plan_id DESC LIMIT ?""",(key,source,policy,limit))]
        except (sqlite3.Error,OSError):
            raise _unavailable() from None
        return {'profile':'write-history/0.1-draft','scope':'local_bound_plans_latest_created',
                'state_freshness':'stored_not_revalidated','events':rows}


def reference(draft):
    return {'plan_id':draft['plan']['plan_id'],'plan_digest':draft['plan_digest']}


def _detached(v):
    # Copy a bounded JSON object before verification so caller data cannot be
    # mutated in-place between the check and the displayed local review.
    try:
        d=decode(encode(v,65536),65536)
        _fields(d,('profile','plan','plan_digest','persisted','write_supported'))
        if d['profile']!=PLAN_PROFILE or d['persisted'] is not False or d['write_supported'] is not False or not digest_matches(d):
            raise _invalid()
        _id(d['plan']['plan_id']);_hex(d['plan_digest'])
        return d
    except (ValueError,KeyError,TypeError,UnicodeError,RecursionError):
        raise _invalid() from None


def _actual(v):
    if v is None:
        return {'type':'null','value':None}
    if type(v) is int and -(2**63)<=v<2**63:
        return {'type':'int64','value':str(v)}
    if isinstance(v,dict) and set(v)=={'type','value'} and v.get('type')=='int64':
        n=v.get('value')
        if isinstance(n,str) and re.fullmatch(r'(?:0|-?[1-9][0-9]{0,18})',n) and -(2**63)<=int(n)<2**63:
            return {'type':'int64','value':n}
    if isinstance(v,str) and '\x00' not in v and len(v.encode('utf-8'))<=1024:
        return {'type':'text','value':v}
    return None


def _param(v):
    if v['type']=='int64':
        return int(v['value'])
    if v['type']=='text':
        return v['value']
    raise _invalid()


def _proposal_params(p):
    return {'operation':p['operation'],'target_id':p['target_id'],
            'keys':{k['column']:k['value'] for k in p['keys']},
            'expected_old':{x['column']:x['expected_old'] for x in p['changes']},
            'new_values':{x['column']:x['new_value'] for x in p['changes']},
            'max_rows':p['max_rows']}


def _static(p):
    return {k:v for k,v in p.items() if k not in ('plan_id','created_at','expires_at')}


class ChangeReviewService:
    """Local review wrapper. Only the explicit operator terminal can decide.

    Never exposes an approval credential or a source-write operation.
    """
    def __init__(self,planner,store,binding=None):
        if not isinstance(planner,ChangePlanService):
            raise ValueError('Change review requires a configured planning policy')
        self.planner=planner
        self.store=store
        self.key=planner.policy.key
        self.policy=planner.policy.policy_fingerprint
        self.binding=binding

    def _status(self,row,preview=None):
        return {'profile':PROFILE,'plan_id':row['plan_id'],'plan_digest':row['plan_digest'],
                'state':row['state'],'approval_status':APPROVAL[row['state']],
                'expires_at':row['expires_at'],'last_verified_at':row['verified_at'],
                'approval_requested_at':row['requested_at'],'decision_at':row['decided_at'],
                'stale_reason':row['stale_reason'],'preview':preview,
                'row_state_verified':preview is not None,
                'execution_performed':False,'write_supported':False,
                'approval_is_local_review_only':True,'side_effects_verified':False,
                'snapshot_consistency':'not_guaranteed'}

    def _ref_status(self,ref):
        return self.store.status(ref,self.key,self.policy,self.binding)

    def _move(self,ref,expected,new,reason=None):
        return self.store.transition(ref,self.key,self.policy,expected,new,reason=reason,binding=self.binding)

    def _fresh(self,p):
        r=self.planner.call({'version':VERSION,'request_id':str(uuid4()),'method':'change.plan',
                             'params':_proposal_params(p)})
        if not r['ok']:
            if r['error']['code'] in ('OBJECT_NOT_FOUND','SQL_DENIED'):
                return 'OBJECT_UNAVAILABLE'
            if r['error']['code']=='INVALID_ARGUMENT':
                return 'METADATA_CHANGED'
            raise NaviError('SOURCE_UNAVAILABLE','Current change policy or metadata could not be verified')
        if _static(r['result']['plan'])!=_static(p):
            return 'METADATA_CHANGED'
        return None

    def _verify(self,draft):
        """Recheck current metadata, then read the selected row, then recheck metadata.

        These are separate read-only operations; not an atomic transaction snapshot.
        """
        p=draft['plan']
        issue=self._fresh(p)
        if issue:
            return issue,None
        keys=p['keys']
        changes=p['changes']
        names=[k['column'] for k in keys]+[x['column'] for x in changes]
        table=p['target_id'][-1]
        if not all(isinstance(n,str) and IDENT.fullmatch(n) for n in [table,*names]):
            raise _invalid()
        # PostgreSQL's restricted compiler accepts simple identifiers only.
        # SQLite uses exact quoted identifiers and the fixed main schema.
        q=quote_identifier if p['dialect']=='sqlite' else lambda x:x
        relation='main.'+q(table) if p['dialect']=='sqlite' else q(table)
        sql='SELECT '+', '.join(map(q,names))+' FROM '+relation+' WHERE '+' AND '.join(q(k['column'])+' = ?' for k in keys)
        r=self.planner.call({'version':VERSION,'request_id':str(uuid4()),'method':'query.read',
                             'params':{'sql':sql,'parameters':[_param(k['value']) for k in keys],
                                       'max_rows':2,'timeout_ms':5000}})
        if not r['ok']:
            if r['error']['code'] in ('SQL_DENIED','OBJECT_NOT_FOUND'):
                return 'OBJECT_UNAVAILABLE',None
            raise NaviError(r['error']['code'],'Current row could not be verified')
        result=r['result']
        rows=result['rows']
        if (result['dialect']!=p['dialect'] or [c['name'] for c in result['columns']]!=names
                or type(result['row_count']) is not int or result['row_count']!=len(rows)
                or type(result['truncated']) is not bool):
            raise NaviError('SOURCE_UNAVAILABLE','Unexpected row verification response')
        if result['truncated'] or len(rows)>1:
            return 'ROW_AMBIGUOUS',None
        if len(rows)==0:
            return 'ROW_NOT_FOUND',None
        if not isinstance(rows[0],list) or len(rows[0])!=len(names):
            raise NaviError('SOURCE_UNAVAILABLE','Unexpected row verification response')
        actual=[_actual(v) for v in rows[0]]
        if any(v is None for v in actual):
            return 'UNSUPPORTED_ACTUAL_VALUE',None
        if actual[:len(keys)]!=[k['value'] for k in keys]:
            return 'KEY_MISMATCH',None
        before=actual[len(keys):]
        if before!=[c['expected_old'] for c in changes]:
            return 'OLD_VALUE_MISMATCH',None
        issue=self._fresh(p)
        if issue:
            return issue,None
        return None,{'matched_row_count':1,'keys':keys,
                     'changes':[{'column':c['column'],'before':b,'after':c['new_value']}
                                for c,b in zip(changes,before)]}

    def _verified_move(self,draft,expected,new):
        ref=reference(draft)
        row=self._ref_status(ref)
        if row['state'] in ('EXPIRED','STALE'):
            return self._status(row)
        if row['state']!=expected:
            raise _denied()
        issue,preview=self._verify(draft)
        if issue:
            return self._status(self._move(ref,expected,'STALE',issue))
        row=self._move(ref,expected,new)
        return self._status(row,preview if row['state']==new else None)

    def call(self,request):
        method=request.get('method') if isinstance(request,dict) else None
        try:
            if method=='change.plan':
                r=self.planner.call(request)
                if r['ok']:
                    # Only the digest/identity/state is saved; the full plan
                    # result retains persisted=false, as in the plan-only profile.
                    self.store.register(r['result'],self.key,self.binding)
                return r
            if method not in METHODS:
                r=self.planner.call(request)
                if method=='capabilities.get' and r.get('ok') is True and 'change.plan' in r['result'].get('operations',[]):
                    result=r['result']
                    return {**r,'result':{**result,'operations':[*result['operations'],*METHODS],
                        'profiles':list(dict.fromkeys([*result.get('profiles',[]),PROFILE])),
                        'features':{**result.get('features',{}),'change_preview':True,'local_change_review':True},
                        'write_supported':False}}
                return r
            _fields(request,('version','request_id','method','params'))
            rid=request['request_id']
            if not isinstance(rid,str) or not 1<=len(rid)<=128:
                raise _invalid()
            rid.encode('utf-8')
            if request['version']!=VERSION:
                raise NaviError('VERSION_UNSUPPORTED','Unsupported interface version')
            p=request['params']
            if method=='change.preview':
                _fields(p,('draft',))
                result=self._verified_move(_detached(p['draft']),'DRAFT','PREVIEWED')
            else:
                _fields(p,('plan_id','plan_digest'))
                ref={'plan_id':_id(p['plan_id']),'plan_digest':_hex(p['plan_digest'])}
                row=self._ref_status(ref)
                if method=='change.request_approval' and row['state'] not in ('EXPIRED','STALE'):
                    row=self._move(ref,'PREVIEWED','APPROVAL_PENDING')
                result=self._status(row)
            encode(result,65536)
            return {'version':VERSION,'request_id':rid,'ok':True,'result':result}
        except NaviError as exc:
            return error(request,exc.code,exc.message)
        except (ValueError,TypeError,KeyError,AttributeError,UnicodeError,RecursionError):
            return error(request,'INVALID_ARGUMENT','Invalid change review input or backend response')
        except (sqlite3.Error,OSError):
            return error(request,'SOURCE_UNAVAILABLE','Local change review store is unavailable')

    def review(self,draft,input_stream,output_stream):
        """Separate operator-only SDK/CLI entrypoint; never a JSON/MCP method."""
        if not input_stream.isatty():
            raise NaviError('INVALID_ARGUMENT','Interactive operator terminal required')
        def decide(text):
            output_stream.write(text+'\n')
            output_stream.write('Local review only. No write authority. Type APPROVE or REJECT; anything else cancels: ')
            output_stream.flush()
            return input_stream.readline(32).rstrip('\r\n')
        return self.review_with_decision(draft,decide)

    def review_with_decision(self,draft,decide):
        """Trusted local host UI callback, not a wire method or identity boundary.

        The callback must display the exact supplied JSON and obtain a human
        decision. No source transaction is held while awaiting that decision.
        """
        if not callable(decide):
            raise _denied()
        draft=_detached(draft)
        ref=reference(draft)
        row=self._ref_status(ref)
        if row['state'] in ('EXPIRED','STALE'):
            return self._status(row)
        if row['state']!='APPROVAL_PENDING':
            raise _denied()
        issue,preview=self._verify(draft)
        if issue:
            return self._status(self._move(ref,'APPROVAL_PENDING','STALE',issue))
        row=self._ref_status(ref)
        if row['state']!='APPROVAL_PENDING':
            return self._status(row)
        # Display the exact immutable draft plus actual observed values.
        answer=decide(json.dumps({'draft':draft,'preview':preview},ensure_ascii=True,indent=2))
        if answer=='APPROVE':
            # Recheck again AFTER human review, then atomically record decision.
            return self._verified_move(draft,'APPROVAL_PENDING','APPROVED')
        if answer=='REJECT':
            return self._status(self._move(ref,'APPROVAL_PENDING','REJECTED'))
        return self._status(self._ref_status(ref))
