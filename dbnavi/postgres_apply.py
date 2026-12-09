"""Local synthetic PostgreSQL apply, using a separate trusted JDBC worker."""
from __future__ import annotations
import json
import os
from pathlib import Path
import re
import subprocess

from .change_plan import fingerprint
from .change_review import ChangeReviewService, reference, _detached
from .core import NaviError
from .metadata import source_key
from .wire import JdbcService, decode, encode
from .write_recovery import expected_receipt,reconcile

PROFILE='postgres-local-apply/0.1-draft'
HEX=re.compile(r'[0-9a-f]{64}')


def denied():
    return NaviError('SQL_DENIED','PostgreSQL synthetic sandbox apply is not allowed')


class PostgresSandboxPolicy:
    def __init__(self,raw,key,jdbc):
        if not isinstance(jdbc,JdbcService):
            raise denied()
        self.key=source_key(key)
        d=decode(raw,32768)
        if (not isinstance(d,dict) or set(d)!={'profile','source_key','revision','sandbox_only','update_columns'}
                or d['profile']!=PROFILE or d['source_key']!=self.key or d['sandbox_only'] is not True
                or d['update_columns']!=['amount'] or not isinstance(d['revision'],str)
                or not re.fullmatch(r'[A-Za-z0-9_.-]{1,128}',d['revision'])):
            raise denied()
        self.digest=fingerprint(d)
        self.command=[*jdbc.command[:-1],'io.dbnavi.PostgresSandboxMain']

    @classmethod
    def load(cls,path,key,jdbc):
        with Path(path).open('rb') as fh:
            return cls(fh.read(32769),key,jdbc)

    def _worker(self,action,payload=None):
        env=os.environ.copy()
        if action in ('inspect','receipt'):
            env={k:v for k,v in env.items() if not k.startswith('DBNAVI_WRITE_DB_')}
        try:
            r=subprocess.run([*self.command,action],input=encode(payload,32768) if payload is not None else b'',
                             capture_output=True,timeout=20,check=False,env=env)
            if r.returncode!=0:
                raise ValueError()
            return decode(r.stdout,4096)
        except (OSError,ValueError,TypeError,UnicodeError,subprocess.TimeoutExpired):
            if action=='apply':
                return {'apply_state':'COMMIT_UNKNOWN','outcome_code':'COMMIT_UNKNOWN'}
            raise NaviError('SOURCE_UNAVAILABLE','PostgreSQL sandbox identity could not be verified') from None

    def bind(self,path=None):
        r=self._worker('inspect')
        identity=r.get('identity') if isinstance(r,dict) else None
        if not isinstance(identity,str) or not HEX.fullmatch(identity):
            raise denied()
        return (identity,self.digest)

    def run(self,p,binding,receipt):
        r=self._worker('apply',{'identity':binding[0],'receipt':receipt,
                               'id':p['keys'][0]['value']['value'],
                               'old_amount':p['changes'][0]['expected_old']['value'],
                               'new_amount':p['changes'][0]['new_value']['value'],
                               'expires_at':p['expires_at']})
        valid={('APPLIED','COMMITTED'),('ROLLED_BACK','STALE_OR_DENIED'),
               ('ROLLED_BACK','CONSTRAINT_OR_QUERY_FAILED'),('COMMIT_UNKNOWN','COMMIT_UNKNOWN')}
        if isinstance(r,dict):
            state,code=r.get('apply_state'),r.get('outcome_code')
            if isinstance(state,str) and isinstance(code,str) and (state,code) in valid:
                return state,code
        return 'COMMIT_UNKNOWN','COMMIT_UNKNOWN'


def _check_plan(p,policy):
    if (p['dialect']!='postgresql' or p['target_id']!=[policy.key,'dbnavi_test','dbnavi_write_demo','table','write_items']
            or p['operation']!='update' or p['max_rows']!=1 or len(p['keys'])!=1 or len(p['changes'])!=1
            or p['keys'][0]['column']!='id' or p['keys'][0]['value']['type']!='int64'
            or p['changes'][0]['column']!='amount' or p['changes'][0]['expected_old']['type']!='int64'
            or p['changes'][0]['new_value']['type']!='int64'):
        raise denied()
    # The worker separately verifies the fixed physical schema and exact values.
    expected=fingerprint({'target_id':p['target_id'],'dialect':'postgresql','columns':[
        {'name':'id','native_type':'bigint','nullable':False,'primary_key_position':1},
        {'name':'label','native_type':'text','nullable':False,'primary_key_position':0},
        {'name':'amount','native_type':'bigint','nullable':False,'primary_key_position':0}]})
    if p['metadata_fingerprint']!=expected:
        raise denied()


def _status(review,draft,policy):
    if not isinstance(review,ChangeReviewService) or review.binding!=policy.bind():
        raise denied()
    row,a=review.store.apply_record(reference(draft),review.key,review.policy,review.binding)
    return {'profile':PROFILE,'plan_id':row['plan_id'],'plan_digest':row['plan_digest'],
            'review_state':row['state'],'apply_state':a['apply_state'],'attempt_id':a['attempt_id'],
            'started_at':a['started_at'],'finished_at':a['finished_at'],'outcome_code':a['outcome_code'],
            'retry_permitted':False,'sandbox_only':True,
            'affected_rows':1 if a['apply_state']=='APPLIED' else 0 if a['apply_state'] in ('READY','ROLLED_BACK') else None}


def apply_status(review,draft,policy):
    return _status(review,_detached(draft),policy)


def apply_change(review,draft,policy,input_stream,output_stream,*,enabled=False):
    if enabled is not True or not input_stream.isatty():
        raise denied()
    def confirm(text):
        output_stream.write(text+'\n')
        output_stream.write('Apply exactly one approved synthetic UPDATE. Type APPLY to commit: ')
        output_stream.flush()
        return input_stream.readline(32).rstrip('\r\n')
    return apply_with_confirmation(review,draft,policy,confirm,enabled=enabled)


def apply_with_confirmation(review,draft,policy,confirm,*,enabled=False):
    """Trusted local operator UI callback; retain all source/registry gates."""
    if enabled is not True or not callable(confirm):
        raise denied()
    draft=_detached(draft);p=draft['plan']
    _check_plan(p,policy)
    status=_status(review,draft,policy)
    if status['review_state']!='APPROVED' or status['apply_state']!='READY' or review._fresh(p) is not None:
        raise denied()
    if confirm(json.dumps({'sandbox':True,'draft':draft},ensure_ascii=True,indent=2))!='APPLY':
        return {**status,'apply_state':'CANCELLED'}
    if policy.bind()!=review.binding:
        raise denied()
    ref=reference(draft)
    reservation=review.store.reserve_apply(ref,review.key,review.policy,review.binding)
    attempt=reservation['attempt_id']
    receipt=expected_receipt(ref,attempt,review.binding)
    outcome,code=policy.run(p,review.binding,receipt)
    try:
        receipt=review.store.finish_apply(ref,review.key,review.binding,attempt,outcome,code)
    except (NaviError,OSError):
        return {**status,**reservation,'apply_state':'COMMIT_UNKNOWN','outcome_code':'COMMIT_UNKNOWN','affected_rows':None}
    return {**status,**reservation,**receipt,
            'affected_rows':1 if outcome=='APPLIED' else 0 if outcome=='ROLLED_BACK' else None}


def reconcile_change(review,draft,policy):
    def check(receipt):
        r=policy._worker('receipt',receipt)
        evidence=r.get('evidence') if isinstance(r,dict) else None
        if evidence not in ('MATCHED','ABSENT','MISMATCH'):
            raise NaviError('SOURCE_UNAVAILABLE','PostgreSQL source receipt could not be verified')
        return evidence
    return reconcile(review,draft,lambda d:apply_status(review,d,policy),check)
