"""Opt-in local, privacy-minimized query history. Not a tamper-proof audit system."""
from __future__ import annotations

from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
import os
import sqlite3
import time
from uuid import uuid4

from .core import NaviError, bounded_int
from .wire import ERROR_CODES, error

PROFILE='local-audit/0.1-draft'
OPERATIONS=frozenset(('query.read','query.relational','query.explain'))
TRANSPORTS=frozenset(('cli','mcp','ai_cli','sdk'))
REVIEWS=frozenset(('not_recorded','confirmed','cancelled'))
TERMINAL=frozenset(('succeeded','denied','failed','cancelled','unknown'))
APP_ID=0x44424E41
SCHEMA_VERSION=1
MAX_DB_BYTES=64*1024*1024
MAX_HISTORY=100
DDL="""
CREATE TABLE query_history (
    seq INTEGER PRIMARY KEY,
    event_id TEXT NOT NULL UNIQUE,
    operation TEXT NOT NULL CHECK(operation IN ('query.read','query.relational','query.explain')),
    transport TEXT NOT NULL CHECK(transport IN ('cli','mcp','ai_cli','sdk')),
    review TEXT NOT NULL CHECK(review IN ('not_recorded','confirmed','cancelled')),
    started_at TEXT NOT NULL,
    finished_at TEXT,
    status TEXT NOT NULL CHECK(status IN ('started','succeeded','denied','failed','cancelled','unknown')),
    elapsed_ms INTEGER CHECK(elapsed_ms>=0),
    output_count INTEGER CHECK(output_count>=0 AND output_count<=1000),
    truncated INTEGER CHECK(truncated IN (0,1)),
    error_code TEXT
)
"""


def _now():
    return datetime.now(timezone.utc).isoformat(timespec='milliseconds').replace('+00:00','Z')


def _unavailable():
    return NaviError('SOURCE_UNAVAILABLE','Local audit store is unavailable; check operator configuration')


def init_audit(path):
    """Explicit exclusive creation only; never initialize an existing data file."""
    target=Path(path)
    fd=os.open(target,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    os.close(fd)
    try:
        with closing(sqlite3.connect(target.resolve().as_uri()+'?mode=rw',uri=True)) as c,c:
            c.execute('PRAGMA trusted_schema=OFF')
            c.execute('PRAGMA synchronous=FULL')
            c.execute('PRAGMA journal_mode=DELETE')
            c.execute('PRAGMA page_size=4096')
            c.execute(f'PRAGMA application_id={APP_ID}')
            c.execute(f'PRAGMA user_version={SCHEMA_VERSION}')
            c.execute(DDL)
    except BaseException:
        target.unlink(missing_ok=True)
        raise


class AuditStore:
    """A dedicated, trusted, operator-owned SQLite file, not a source DB."""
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
            if c.execute('PRAGMA application_id').fetchone()[0]!=APP_ID:
                raise _unavailable()
            if c.execute('PRAGMA user_version').fetchone()[0]!=SCHEMA_VERSION:
                raise _unavailable()
            schema=c.execute("SELECT sql FROM sqlite_schema WHERE type='table' AND name='query_history'").fetchone()
            if schema is None or ' '.join(schema[0].split())!=' '.join(DDL.strip().split()):
                raise _unavailable()
            # Never permit operator-provided triggers or views in this store.
            if c.execute("SELECT 1 FROM sqlite_schema WHERE type IN ('trigger','view') LIMIT 1").fetchone():
                raise _unavailable()
            if write:
                c.execute('PRAGMA synchronous=FULL')
                page_size=c.execute('PRAGMA page_size').fetchone()[0]
                pages=MAX_DB_BYTES//page_size
                if c.execute('PRAGMA page_count').fetchone()[0]>pages:
                    raise _unavailable()
                if c.execute(f'PRAGMA max_page_count={pages}').fetchone()[0]!=pages:
                    raise _unavailable()
            else:
                c.execute('PRAGMA query_only=ON')
            return c
        except BaseException:
            c.close()
            raise

    def start(self,operation,transport,review):
        if operation not in OPERATIONS or transport not in TRANSPORTS or review not in REVIEWS:
            raise ValueError('Invalid audit classification')
        event_id=str(uuid4())
        try:
            with closing(self._open(True)) as c,c:
                c.execute("""INSERT INTO query_history(event_id,operation,transport,review,started_at,status)
                             VALUES(?,?,?,?,?,'started')""",
                          (event_id,operation,transport,review,_now()))
        except (sqlite3.Error,OSError):
            raise _unavailable() from None
        return event_id

    def finish(self,event_id,status,elapsed_ms,output_count=None,truncated=None,error_code=None):
        if status not in TERMINAL or type(elapsed_ms) is not int or elapsed_ms<0:
            raise ValueError('Invalid audit outcome')
        if output_count is not None and (type(output_count) is not int or not 0<=output_count<=1000):
            raise ValueError('Invalid audit count')
        if truncated is not None and type(truncated) is not bool:
            raise ValueError('Invalid audit truncation')
        if error_code is not None and error_code not in ERROR_CODES:
            raise ValueError('Invalid audit error code')
        try:
            with closing(self._open(True)) as c,c:
                cur=c.execute("""UPDATE query_history SET finished_at=?,status=?,elapsed_ms=?,
                              output_count=?,truncated=?,error_code=?
                              WHERE event_id=? AND status='started'""",
                              (_now(),status,elapsed_ms,output_count,truncated,error_code,event_id))
                if cur.rowcount!=1:
                    raise _unavailable()
        except (sqlite3.Error,OSError):
            raise _unavailable() from None

    def history(self,limit=20):
        limit=bounded_int(limit,'limit',1,MAX_HISTORY)
        try:
            with closing(self._open(False)) as c:
                # LIMIT bounds rows, not bytes in a malicious local TEXT cell.
                c.setlimit(sqlite3.SQLITE_LIMIT_LENGTH,4096)
                rows=[dict(r) for r in c.execute("""SELECT seq,event_id,operation,transport,review,
                    started_at,finished_at,status,elapsed_ms,output_count,truncated,error_code
                    FROM query_history ORDER BY seq DESC LIMIT ?""",(limit,))]
        except (sqlite3.Error,OSError):
            raise _unavailable() from None
        for row in rows:
            if row['truncated'] is not None:
                if type(row['truncated']) is not int or row['truncated'] not in (0,1):
                    raise _unavailable()
                row['truncated']=bool(row['truncated'])
        return {'profile':PROFILE,'events':rows}


def _classification(response):
    """Only fixed enum and bounded scalar metadata may cross into the store."""
    if not isinstance(response,dict) or type(response.get('ok')) is not bool:
        return ('unknown',None,None,'SOURCE_UNAVAILABLE')
    if response['ok']:
        result=response.get('result')
        if not isinstance(result,dict):
            return ('unknown',None,None,'SOURCE_UNAVAILABLE')
        count=result.get('row_count')
        count=count if type(count) is int and 0<=count<=1000 else None
        flag=result.get('truncated')
        flag=flag if type(flag) is bool else None
        return ('succeeded',count,flag,None)
    err=response.get('error')
    code=err.get('code') if isinstance(err,dict) else None
    code=code if isinstance(code,str) and code in ERROR_CODES else 'QUERY_FAILED'
    status='denied' if code in ('SQL_DENIED','OBJECT_NOT_FOUND') else 'failed'
    return (status,None,None,code)


class AuditedService:
    """Wrap at the host boundary; no raw SQL, request IDs or data reach the store."""
    def __init__(self,backend,store,transport='sdk'):
        if transport not in TRANSPORTS:
            raise ValueError('Invalid audit transport')
        self.backend=backend
        self.store=store
        self.transport=transport
        self.context_enabled=getattr(backend,'context_enabled',False) is True
        self.glossary_enabled=getattr(backend,'glossary_enabled',False) is True

    def call(self,request):
        method=request.get('method') if isinstance(request,dict) else None
        if not isinstance(method,str) or method not in OPERATIONS:
            return self.backend.call(request)
        return self._perform(request,'not_recorded')[0]

    def reviewed_call(self,request,confirmed):
        """Called only by local interactive review. Return (response, dispatched)."""
        method=request.get('method') if isinstance(request,dict) else None
        if (self.transport!='ai_cli' or type(confirmed) is not bool or
                not isinstance(method,str) or method not in OPERATIONS):
            return error(request,'INVALID_ARGUMENT','Unsupported audit review request'),False
        return self._perform(request,'confirmed' if confirmed else 'cancelled')

    def _perform(self,request,review):
        started=time.monotonic()
        elapsed=lambda:max(0,round((time.monotonic()-started)*1000))
        try:
            event=self.store.start(request['method'],self.transport,review)
        except (NaviError,OSError,sqlite3.Error,ValueError):
            return error(request,'SOURCE_UNAVAILABLE','Audit start failed; query was not dispatched'),False
        dispatched=False
        if review=='cancelled':
            response=None
            outcome=('cancelled',None,None,None)
        else:
            dispatched=True
            try:
                response=self.backend.call(request)
                outcome=_classification(response)
                if outcome[0]=='unknown':
                    response=error(request,'SOURCE_UNAVAILABLE','Query outcome could not be verified')
            except Exception:
                # An unexpected backend failure is not proof that execution did not occur.
                outcome=('unknown',None,None,'SOURCE_UNAVAILABLE')
                response=error(request,'SOURCE_UNAVAILABLE','Query dispatch outcome is unknown')
        try:
            status,count,truncated,code=outcome
            self.store.finish(event,status,elapsed(),count,truncated,code)
        except (NaviError,OSError,sqlite3.Error,ValueError):
            message=('Query may have completed; audit completion failed; result withheld'
                     if dispatched else 'Audit cancellation record could not be completed')
            return error(request,'SOURCE_UNAVAILABLE',message),dispatched
        return response,dispatched
