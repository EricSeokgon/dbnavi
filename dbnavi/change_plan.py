"""Detached, metadata-only change proposals. This module has no mutation path."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import json
from pathlib import Path
import re
from types import MappingProxyType
from uuid import uuid4

from .core import VERSION, NaviError, MAX_RESULT_BYTES
from .metadata import source_key
from .wire import decode, encode, error

PROFILE='governed-write-plan/0.1-draft'
METHOD='change.plan'
MAX_POLICY_BYTES=65536
MAX_COLUMNS=8
ID=re.compile(r'[a-z_][a-z0-9_]{0,62}')
INT=re.compile(r'(?:0|-?[1-9][0-9]{0,18})')


def _invalid():
    return NaviError('INVALID_ARGUMENT','Invalid structured change plan')


def _denied():
    return NaviError('SQL_DENIED','Change proposal is outside the configured planning policy')


def _fields(v,keys):
    if not isinstance(v,dict) or set(v)!=set(keys):
        raise _invalid()


def _ident(v):
    if not isinstance(v,str) or not ID.fullmatch(v):
        raise _invalid()
    return v


def _target(v,key):
    if not isinstance(v,list) or len(v)!=5 or v[0]!=key or v[3]!='table':
        raise _invalid()
    for part in v[1:3]:
        if part is not None and (not isinstance(part,str) or not 1<=len(part)<=512 or '\x00' in part):
            raise _invalid()
        if part is not None:
            part.encode('utf-8')
    _ident(v[4])
    return tuple(v)


def fingerprint(value):
    """DBNavi draft canonical JSON digest; not RFC 8785, a signature or a secret."""
    encode(value,MAX_RESULT_BYTES)
    raw=json.dumps(value,sort_keys=True,ensure_ascii=True,allow_nan=False,
                   separators=(',',':')).encode('ascii')
    return hashlib.sha256(raw).hexdigest()


class ChangePolicy:
    """Trusted operator configuration, loaded once per host process."""
    def __init__(self,raw,key):
        self.key=source_key(key)
        d=decode(raw,MAX_POLICY_BYTES)
        _fields(d,('profile','source_key','revision','ttl_seconds','rules'))
        if d['profile']!=PROFILE or d['source_key']!=self.key:
            raise _invalid()
        revision=d['revision']
        if not isinstance(revision,str) or not re.fullmatch(r'[A-Za-z0-9_.-]{1,128}',revision):
            raise _invalid()
        ttl=d['ttl_seconds']
        if type(ttl) is not int or not 30<=ttl<=600:
            raise _invalid()
        if not isinstance(d['rules'],list) or not 1<=len(d['rules'])<=16:
            raise _invalid()
        rules={}
        for rule in d['rules']:
            _fields(rule,('target_id','update_columns'))
            target=_target(rule['target_id'],self.key)
            columns=rule['update_columns']
            if not isinstance(columns,list) or not 1<=len(columns)<=16:
                raise _invalid()
            names=tuple(_ident(n) for n in columns)
            if len(set(names))!=len(names) or target in rules:
                raise _invalid()
            rules[target]=frozenset(names)
        self.revision=revision
        self.ttl_seconds=ttl
        self.rules=MappingProxyType(rules)
        self.policy_fingerprint=fingerprint(d)

    @classmethod
    def load(cls,path,key):
        with Path(path).open('rb') as fh:
            return cls(fh.read(MAX_POLICY_BYTES+1),key)


def _value(value,column,dialect,*,key=False):
    """Check a deliberately narrow portable typed-value subset."""
    _fields(value,('type','value'))
    tag,v=value['type'],value['value']
    native=column['native_type']
    if dialect=='sqlite':
        t=native.upper().strip()
        bits=64 if t in ('INTEGER','INT','BIGINT','SMALLINT') else None
        is_text=t=='TEXT'
    else:
        bits={'smallint':16,'integer':32,'bigint':64}.get(native)
        is_text=native=='text'
    if bits is None and not is_text:
        raise _denied()
    if tag=='null':
        if v is not None or key or column['nullable'] is not True:
            raise _denied()
    elif tag=='int64':
        if bits is None or not isinstance(v,str) or not INT.fullmatch(v):
            raise _denied()
        n=int(v)
        if not -(2**(bits-1))<=n<2**(bits-1):
            raise _denied()
    elif tag=='text':
        if not is_text or not isinstance(v,str) or '\x00' in v or len(v.encode('utf-8'))>1024:
            raise _denied()
    else:
        raise _denied()
    return {'type':tag,'value':v}


def _timestamp(value):
    return value.isoformat(timespec='milliseconds').replace('+00:00','Z')


def digest_matches(result):
    """Check detached content consistency only. An attacker can recompute a digest."""
    try:
        return (isinstance(result,dict) and isinstance(result.get('plan_digest'),str)
                and hmac.compare_digest(result['plan_digest'],fingerprint(result['plan'])))
    except (KeyError,TypeError,ValueError,UnicodeError,RecursionError):
        return False


class ChangePlanService:
    """Metadata-only extension, requiring a separate local planning policy.

    No plan store, approval, preview, apply, raw SQL or database write credential.
    """
    def __init__(self,backend,policy):
        self.backend=backend
        self.policy=policy
        self.context_enabled=getattr(backend,'context_enabled',False) is True
        self.glossary_enabled=getattr(backend,'glossary_enabled',False) is True

    def _metadata(self,request,method,params):
        r=self.backend.call({**request,'method':method,'params':params})
        if not isinstance(r,dict) or r.get('ok') is not True:
            e=r.get('error',{}) if isinstance(r,dict) else {}
            code=e.get('code') if isinstance(e,dict) else None
            if code not in ('OBJECT_NOT_FOUND','QUERY_TIMEOUT','RESULT_LIMIT','SQL_DENIED'):
                code='SOURCE_UNAVAILABLE'
            raise NaviError(code,'Authorized metadata could not be verified')
        return r['result']

    def _capable(self,c):
        return (c.get('source_key')==self.policy.key and
                c.get('read_only') is True and c.get('write_supported') is False and
                c.get('dialect') in ('sqlite','postgresql') and
                'metadata.context' in c.get('operations',[]))

    def call(self,request):
        method=request.get('method') if isinstance(request,dict) else None
        if method!=METHOD:
            # This wrapper can never activate another change operation.
            if isinstance(method,str) and method.startswith('change.'):
                return error(request,'METHOD_UNSUPPORTED','Only detached change planning is implemented')
            r=self.backend.call(request)
            if method=='capabilities.get' and r.get('ok') is True and self._capable(r['result']):
                result=r['result']
                return {**r,'result':{**result,'operations':[*result['operations'],METHOD],
                    'profiles':list(dict.fromkeys([*result.get('profiles',[]),PROFILE])),
                    'features':{**result.get('features',{}),'change_planning':True},
                    'write_supported':False}}
            return r
        rid=request.get('request_id')
        try:
            _fields(request,('version','request_id','method','params'))
            if not isinstance(rid,str) or not 1<=len(rid)<=128:
                raise _invalid()
            rid.encode('utf-8')
            if request['version']!=VERSION:
                raise NaviError('VERSION_UNSUPPORTED','Unsupported interface version')
            p=request['params']
            _fields(p,('operation','target_id','keys','expected_old','new_values','max_rows'))
            if p['operation']!='update' or type(p['max_rows']) is not int or p['max_rows']!=1:
                raise _denied()
            target=_target(p['target_id'],self.policy.key)
            allowed=self.policy.rules.get(target)
            if allowed is None:
                raise _denied()
            for field in ('keys','expected_old','new_values'):
                values=p[field]
                if not isinstance(values,dict) or not 1<=len(values)<=MAX_COLUMNS:
                    raise _invalid()
                for name in values:
                    _ident(name)
            if set(p['expected_old'])!=set(p['new_values']) or not set(p['new_values'])<=allowed:
                raise _denied()
            # Bound the untrusted request before any backend access.
            try:
                encode(p,32768)
            except (ValueError,TypeError,UnicodeError,RecursionError):
                raise _invalid() from None
            cap=self._metadata(request,'capabilities.get',{})
            if not self._capable(cap):
                raise _denied()
            ctx=self._metadata(request,'metadata.context',{'name':target[4]})
            if tuple(ctx['object_id'])!=target or ctx['dialect']!=cap['dialect']:
                raise _denied()
            raw_columns=ctx['columns']
            if not isinstance(raw_columns,list) or not 1<=len(raw_columns)<=256:
                raise NaviError('RESULT_LIMIT','Unsupported metadata size for change planning')
            cols={}
            for c in raw_columns:
                name=c['name']
                if (not isinstance(name,str) or not name or name in cols or
                        not isinstance(c['native_type'],str) or
                        (c['nullable'] is not None and type(c['nullable']) is not bool) or
                        type(c['primary_key_position']) is not int or c['primary_key_position']<0):
                    raise NaviError('SOURCE_UNAVAILABLE','Invalid current metadata')
                cols[name]={k:c[k] for k in ('name','native_type','nullable','primary_key_position')}
            pk=sorted((c for c in cols.values() if c['primary_key_position']>0),
                      key=lambda c:c['primary_key_position'])
            pk_names=[c['name'] for c in pk]
            if (not pk or len(pk)>MAX_COLUMNS or
                    [c['primary_key_position'] for c in pk]!=list(range(1,len(pk)+1)) or
                    set(p['keys'])!=set(pk_names) or set(p['new_values'])&set(pk_names) or
                    not set(p['new_values'])<=cols.keys()):
                raise _denied()
            keys=[{'column':n,'value':_value(p['keys'][n],cols[n],ctx['dialect'],key=True)} for n in pk_names]
            changes=[]
            for n in sorted(p['new_values']):
                old=_value(p['expected_old'][n],cols[n],ctx['dialect'])
                new=_value(p['new_values'][n],cols[n],ctx['dialect'])
                if old==new:
                    raise _denied()
                changes.append({'column':n,'expected_old':old,'new_value':new})
            # This is a limited metadata fingerprint, not a complete schema
            # revision, transaction snapshot, or evidence of current row values.
            metadata=fingerprint({'target_id':list(target),'dialect':ctx['dialect'],
                                  'columns':list(cols.values())})
            now=datetime.now(timezone.utc)
            plan={'plan_id':str(uuid4()),'state':'DRAFT','source_key':self.policy.key,
                  'target_id':list(target),'dialect':ctx['dialect'],'operation':'update',
                  'keys':keys,'changes':changes,'max_rows':1,
                  'policy_revision':self.policy.revision,'policy_fingerprint':self.policy.policy_fingerprint,
                  'metadata_fingerprint':metadata,'created_at':_timestamp(now),
                  'expires_at':_timestamp(now+timedelta(seconds=self.policy.ttl_seconds)),
                  'row_state_verified':False,'approval_required':True,'execution_performed':False}
            result={'profile':PROFILE,'plan':plan,'plan_digest':fingerprint(plan),
                    'persisted':False,'write_supported':False}
            encode(result,MAX_RESULT_BYTES)
            return {'version':VERSION,'request_id':rid,'ok':True,'result':result}
        except NaviError as e:
            return error(request,e.code,e.message)
        except (ValueError,TypeError,UnicodeError,RecursionError):
            return error(request,'INVALID_ARGUMENT','Invalid change plan encoding or values')
        except (KeyError,AttributeError):
            return error(request,'SOURCE_UNAVAILABLE','Authorized metadata could not be verified')
