"""Explicit, local synthetic SQLite write sandbox. Never an agent/MCP operation."""
from __future__ import annotations
from contextlib import closing
import json
import os
from pathlib import Path
import re
import sqlite3
import time

from .change_plan import fingerprint
from .change_review import ChangeReviewService, reference, _detached, _actual, _param, now
from .core import NaviError, SQLiteAdapter, quote_identifier
from .metadata import source_key
from .wire import decode
from .write_recovery import (RECEIPT_TABLE,RECEIPT_SELECT,receipt_args,expected_receipt,
                             evidence_from_flags,reconcile)

PROFILE='sqlite-local-apply/0.1-draft'
APP_ID=0x44424E57
TABLE='write_items'
DDL="""CREATE TABLE write_items (
    id INTEGER PRIMARY KEY,
    label TEXT NOT NULL UNIQUE,
    amount INTEGER NOT NULL CHECK(amount >= 0)
) STRICT"""
COLUMNS=('id','label','amount')
RECEIPT_DDL="""CREATE TABLE dbnavi_write_receipts (
    plan_id TEXT NOT NULL PRIMARY KEY,
    attempt_id TEXT NOT NULL UNIQUE,
    plan_digest TEXT NOT NULL,
    source_binding TEXT NOT NULL,
    write_policy_fingerprint TEXT NOT NULL
) STRICT"""


def denied():
    return NaviError('SQL_DENIED','Local sandbox apply is not allowed for this source, plan or state')


def init_write_demo(path):
    path=Path(path)
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    os.close(fd)
    try:
        with closing(sqlite3.connect(path.resolve().as_uri()+'?mode=rw',uri=True)) as c,c:
            c.execute('PRAGMA trusted_schema=OFF')
            c.execute('PRAGMA journal_mode=DELETE')
            c.execute('PRAGMA synchronous=FULL')
            c.execute(f'PRAGMA application_id={APP_ID}')
            c.execute('PRAGMA user_version=2')
            c.execute(DDL)
            c.execute(RECEIPT_DDL)
            c.executemany('INSERT INTO write_items VALUES(?,?,?)',[(1,'Demo A',12000),(2,'Demo B',8000)])
    except BaseException:
        path.unlink(missing_ok=True)
        raise


def _schema(c):
    # Exact version-2 fixture, including the receipt table and unique indexes.
    if (c.execute('PRAGMA application_id').fetchone()[0]!=APP_ID or
            c.execute('PRAGMA user_version').fetchone()[0]!=2):
        raise denied()
    rows=c.execute('SELECT type,name,tbl_name,sql FROM sqlite_schema ORDER BY type,name').fetchall()
    expected={
        ('index','sqlite_autoindex_write_items_1',TABLE,None),
        ('index','sqlite_autoindex_dbnavi_write_receipts_1',RECEIPT_TABLE,None),
        ('index','sqlite_autoindex_dbnavi_write_receipts_2',RECEIPT_TABLE,None),
        ('table',TABLE,TABLE,' '.join(DDL.split())),
        ('table',RECEIPT_TABLE,RECEIPT_TABLE,' '.join(RECEIPT_DDL.split()))
    }
    actual={(kind,name,table,' '.join(sql.split()) if sql is not None else None)
            for kind,name,table,sql in rows}
    if actual!=expected or len(rows)!=len(expected):
        raise denied()
    if any(c.execute('PRAGMA main.foreign_key_list('+name+')').fetchall()
           for name in (TABLE,RECEIPT_TABLE)):
        raise denied()


def _identity(path):
    p=Path(path).resolve(strict=True)
    if not p.is_file():
        raise denied()
    st=p.stat()
    if not st.st_ino:
        raise denied()
    return fingerprint({'path':str(p),'device':str(st.st_dev),'inode':str(st.st_ino),'app_id':APP_ID,'schema_version':2})


class SandboxPolicy:
    """A second operator-selected policy, independent of planning permissions."""
    def __init__(self,raw,key):
        self.key=source_key(key)
        d=decode(raw,32768)
        if not isinstance(d,dict) or set(d)!= {'profile','source_key','revision','sandbox_only','update_columns'}:
            raise denied()
        cols=d['update_columns']
        if (d['profile']!=PROFILE or d['source_key']!=self.key or d['sandbox_only'] is not True or
                not isinstance(d['revision'],str) or not re.fullmatch(r'[A-Za-z0-9_.-]{1,128}',d['revision']) or
                not isinstance(cols,list) or not 1<=len(cols)<=2 or
                not all(isinstance(x,str) and x in ('label','amount') for x in cols) or len(set(cols))!=len(cols)):
            raise denied()
        self.columns=frozenset(cols)
        self.digest=fingerprint(d)

    @classmethod
    def load(cls,path,key):
        with Path(path).open('rb') as f:
            return cls(f.read(32769),key)

    def bind(self,path):
        path=Path(path).resolve(strict=True)
        identity=_identity(path)
        with closing(sqlite3.connect(path.as_uri()+'?mode=ro',uri=True,timeout=1.5)) as c:
            c.execute('PRAGMA trusted_schema=OFF')
            c.execute('PRAGMA query_only=ON')
            c.execute('BEGIN')
            _schema(c)
        if _identity(path)!=identity:
            raise denied()
        return (identity,self.digest)


def _check_plan(p,policy,allowed):
    if (p['dialect']!='sqlite' or p['target_id']!=[policy.key,None,'main','table',TABLE] or
            TABLE not in allowed or p['operation']!='update' or p['max_rows']!=1 or
            [k['column'] for k in p['keys']]!=['id'] or
            not p['changes'] or not {x['column'] for x in p['changes']}<=policy.columns):
        raise denied()


def _runtime_value(v):
    return None if v['type']=='null' else _param(v)


def _record_result(review,draft,policy,path):
    if not isinstance(review,ChangeReviewService) or review.binding!=policy.bind(path):
        raise denied()
    row,a=review.store.apply_record(reference(draft),review.key,review.policy,review.binding)
    return {'profile':PROFILE,'plan_id':row['plan_id'],'plan_digest':row['plan_digest'],
            'review_state':row['state'],'apply_state':a['apply_state'],'attempt_id':a['attempt_id'],
            'started_at':a['started_at'],'finished_at':a['finished_at'],'outcome_code':a['outcome_code'],
            'retry_permitted':False,'sandbox_only':True,
            'affected_rows':1 if a['apply_state']=='APPLIED' else 0 if a['apply_state'] in ('READY','ROLLED_BACK') else None}


def apply_status(review,draft,policy,path):
    return _record_result(review,_detached(draft),policy,path)


def _run_locked(path,identity,p,policy,allowed,receipt):
    """Returns (durable outcome, fixed code); no raw database errors escape."""
    conn=None
    committing=False
    try:
        if _identity(path)!=identity or now()>=p['expires_at']:
            raise denied()
        conn=sqlite3.connect(path.as_uri()+'?mode=rw',uri=True,timeout=1.5,isolation_level=None)
        conn.execute('PRAGMA trusted_schema=OFF')
        conn.execute('PRAGMA foreign_keys=ON')
        conn.execute('PRAGMA synchronous=FULL')
        # No WAL or unsafe journal modes in the local sandbox.
        if conn.execute('PRAGMA journal_mode').fetchone()[0]!='delete':
            raise denied()
        conn.setlimit(sqlite3.SQLITE_LIMIT_LENGTH,1048576)
        conn.setlimit(sqlite3.SQLITE_LIMIT_ATTACHED,0)
        conn.execute('BEGIN IMMEDIATE')
        deadline=time.monotonic()+5
        conn.set_progress_handler(lambda:int(time.monotonic()>=deadline),1000)
        if _identity(path)!=identity:
            raise denied()
        _schema(conn)
        _check_plan(p,policy,allowed)
        adapter=SQLiteAdapter(path,list(allowed))
        d=adapter._describe(conn,TABLE,adapter._objects(conn))
        metadata=fingerprint({'target_id':p['target_id'],'dialect':'sqlite','columns':[
            {k:c[k] for k in ('name','native_type','nullable','primary_key_position')} for c in d['columns']]})
        if metadata!=p['metadata_fingerprint'] or now()>=p['expires_at']:
            raise denied()
        q=quote_identifier
        select='SELECT id,label,amount FROM main.write_items WHERE id=?'
        key=_param(p['keys'][0]['value'])
        changes={x['column']:x for x in p['changes']}
        rows=conn.execute(select,(key,)).fetchmany(2)
        if len(rows)!=1:
            raise denied()
        old=dict(zip(COLUMNS,rows[0]))
        if _actual(old['id'])!=p['keys'][0]['value'] or any(
                _actual(old[n])!=x['expected_old'] for n,x in changes.items()):
            raise denied()
        # Deny writes outside the exact authorized table/columns, including triggers.
        def authorize(action,a,b,database,origin):
            if action==sqlite3.SQLITE_SELECT and origin is None:
                return sqlite3.SQLITE_OK
            if action==sqlite3.SQLITE_READ and a==TABLE and database=='main' and origin is None and b in COLUMNS:
                return sqlite3.SQLITE_OK
            if action==sqlite3.SQLITE_UPDATE and a==TABLE and b in changes and database=='main' and origin is None:
                return sqlite3.SQLITE_OK
            if action==sqlite3.SQLITE_INSERT and a==RECEIPT_TABLE and database=='main' and origin is None:
                return sqlite3.SQLITE_OK
            return sqlite3.SQLITE_DENY
        conn.set_authorizer(authorize)
        sql='UPDATE OR ABORT main.write_items SET '+','.join(q(n)+'=?' for n in changes)+' WHERE id=?'
        if now()>=p['expires_at']:
            raise denied()
        cur=conn.execute(sql,tuple(_runtime_value(x['new_value']) for x in changes.values())+(key,))
        if cur.rowcount!=1 or conn.total_changes!=1:
            raise denied()
        after=conn.execute(select,(key,)).fetchmany(2)
        want={**old,**{n:_runtime_value(x['new_value']) for n,x in changes.items()}}
        if len(after)!=1 or any(_actual(after[0][i])!=_actual(want[n]) for i,n in enumerate(COLUMNS)):
            raise denied()
        # A UNIQUE conflict on either ID rolls back the business UPDATE too.
        cur=conn.execute("INSERT OR ABORT INTO main.dbnavi_write_receipts "
                         "(plan_id,attempt_id,plan_digest,source_binding,write_policy_fingerprint) VALUES(?,?,?,?,?)",
                         receipt_args(receipt))
        if cur.rowcount!=1 or conn.total_changes!=2:
            raise denied()
        conn.set_authorizer(None)
        conn.set_progress_handler(None,0)
        if _identity(path)!=identity or now()>=p['expires_at'] or time.monotonic()>=deadline:
            raise denied()
        committing=True
        conn.commit()
        return 'APPLIED','COMMITTED'
    except (NaviError,sqlite3.Error,OSError,ValueError,TypeError,KeyError) as exc:
        if conn is not None:
            try:
                conn.set_authorizer(None);conn.set_progress_handler(None,0)
                conn.rollback()
            except sqlite3.Error:
                return 'COMMIT_UNKNOWN','COMMIT_UNKNOWN'
        if committing:
            return 'COMMIT_UNKNOWN','COMMIT_UNKNOWN'
        # No source commit was attempted and rollback succeeded.
        return 'ROLLED_BACK','STALE_OR_DENIED' if isinstance(exc,NaviError) else 'CONSTRAINT_OR_QUERY_FAILED'
    finally:
        if conn is not None:
            conn.close()


def apply_change(review,draft,policy,path,allowed,input_stream,output_stream,*,enabled=False):
    if enabled is not True or not input_stream.isatty():
        raise denied()
    def confirm(text):
        output_stream.write(text+'\n')
        output_stream.write('Apply exactly one approved synthetic UPDATE. Type APPLY to commit: ')
        output_stream.flush()
        return input_stream.readline(32).rstrip('\r\n')
    return apply_with_confirmation(review,draft,policy,path,allowed,confirm,enabled=enabled)


def apply_with_confirmation(review,draft,policy,path,allowed,confirm,*,enabled=False):
    """Trusted local operator UI callback; retain all source/registry gates."""
    if enabled is not True or not callable(confirm):
        raise denied()
    path=Path(path).resolve(strict=True)
    draft=_detached(draft)
    p=draft['plan']
    _check_plan(p,policy,allowed)
    status=_record_result(review,draft,policy,path)
    if status['review_state']!='APPROVED' or status['apply_state']!='READY':
        raise denied()
    # Revalidate and show exact draft without holding a database lock while
    # the human is deciding. Revalidation under the write lock follows.
    if review._fresh(p) is not None:
        raise denied()
    if confirm(json.dumps({'sandbox':True,'draft':draft},ensure_ascii=True,indent=2))!='APPLY':
        return {**status,'apply_state':'CANCELLED'}
    if policy.bind(path)!=review.binding:
        raise denied()
    ref=reference(draft)
    reservation=review.store.reserve_apply(ref,review.key,review.policy,review.binding)
    attempt=reservation['attempt_id']
    # A crash after reserve leaves APPLYING. It is deliberately not retryable.
    receipt=expected_receipt(ref,attempt,review.binding)
    outcome,code=_run_locked(path,review.binding[0],p,policy,allowed,receipt)
    try:
        receipt=review.store.finish_apply(ref,review.key,review.binding,attempt,outcome,code)
    except (NaviError,sqlite3.Error,OSError):
        return {**status,**reservation,'apply_state':'COMMIT_UNKNOWN',
                'affected_rows':None,'outcome_code':'COMMIT_UNKNOWN'}
    # Report the exact timestamps written by the durable registry transaction.
    return {**status,**reservation,**receipt,
            'affected_rows':1 if outcome=='APPLIED' else 0 if outcome=='ROLLED_BACK' else None}


def reconcile_change(review,draft,policy,path):
    path=Path(path).resolve(strict=True)
    def check(receipt):
        identity=receipt['source_binding']
        if _identity(path)!=identity:
            raise denied()
        try:
            with closing(sqlite3.connect(path.as_uri()+'?mode=ro',uri=True,timeout=1.5)) as c:
                c.execute('PRAGMA trusted_schema=OFF')
                c.execute('PRAGMA query_only=ON')
                c.execute('BEGIN')
                _schema(c)
                flags=c.execute(RECEIPT_SELECT,receipt_args(receipt)+
                                (receipt['plan_id'],receipt['attempt_id'])).fetchall()
                if _identity(path)!=identity:
                    raise denied()
                return evidence_from_flags(flags)
        except sqlite3.Error:
            raise NaviError('SOURCE_UNAVAILABLE','SQLite source receipt could not be verified') from None
    return reconcile(review,draft,lambda d:apply_status(review,d,policy,path),check)
