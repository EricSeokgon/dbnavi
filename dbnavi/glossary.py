"""Opt-in, operator-managed business metadata. Never reads database rows."""
from __future__ import annotations
from pathlib import Path
import re
import time
import unicodedata
from .core import VERSION, MAX_RESULT_BYTES, NaviError
from .metadata import ContextService, object_id, source_key
from .wire import decode, encode, error

PROFILE = 'business-glossary/0.1-draft'
OPERATIONS = ('metadata.search','metadata.business_context')
MAX_FILE_BYTES = 65536
MAX_ENTRIES = 128
MAX_OBJECTS = 8
MAX_SEARCH_SECONDS = 15
MAX_MATCHES = 20


def _text(v, maximum):
    if not isinstance(v,str) or not 1 <= len(v) <= maximum or not v.strip() or '\x00' in v:
        raise ValueError('Invalid glossary text')
    v.encode('utf-8')
    return v


def _fields(v, keys):
    if not isinstance(v,dict) or set(v) != set(keys):
        raise ValueError('Invalid glossary fields')


def normalize(s):
    # Normalize only search text, never identifiers.
    return ' '.join(unicodedata.normalize('NFKC',s).casefold().split())


def _target(key, v):
    if not isinstance(v,list) or len(v) not in (5,6):
        raise ValueError('Invalid glossary target')
    if v[0] != key or v[3] != 'table':
        raise ValueError('Invalid target scope')
    expected=object_id(key,dict(zip(('catalog','schema','kind','name'),v[1:5])))
    if v[:5] != expected:
        raise ValueError('Invalid glossary target')
    for part in v[1:]:
        if part is not None:
            _text(part,512)
    if len(v)==6:
        _text(v[5],512)
    return tuple(v)


class Glossary:
    def __init__(self, raw, key):
        key=source_key(key)
        # Same bounded JSON rules as Core Read; duplicate keys are rejected.
        d=decode(raw,MAX_FILE_BYTES)
        _fields(d,('profile','source_key','revision','entries'))
        if d['profile'] != PROFILE or d['source_key'] != key:
            raise ValueError('Glossary profile or source mismatch')
        revision=_text(d['revision'],128)
        if not isinstance(d['entries'],list) or len(d['entries'])>MAX_ENTRIES:
            raise ValueError('Invalid glossary size')
        entries=[]
        seen=set()
        objects=set()
        for entry in d['entries']:
            _fields(entry,('term_id','term','aliases','definition','target_id','status','owner','reference'))
            tid=_text(entry['term_id'],128)
            if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,127}',tid) or tid in seen:
                raise ValueError('Duplicate or invalid glossary term ID')
            seen.add(tid)
            term=_text(entry['term'],256)
            aliases=entry['aliases']
            if not isinstance(aliases,list) or len(aliases)>16:
                raise ValueError('Invalid aliases')
            aliases=tuple(_text(a,128) for a in aliases)
            if len(set(map(normalize,aliases)))!=len(aliases) or any(not normalize(a) for a in aliases):
                raise ValueError('Duplicate or invalid aliases')
            definition=_text(entry['definition'],1024)
            target=_target(key,entry['target_id'])
            objects.add(target[:5])
            if entry['status'] not in ('approved','draft','retired'):
                raise ValueError('Invalid glossary status')
            owner=_text(entry['owner'],256)
            ref=_text(entry['reference'],256)
            if entry['status']=='approved':
                entries.append((tid,term,aliases,definition,target,owner,ref))
        if len(objects)>MAX_OBJECTS:
            raise ValueError('Too many glossary target objects')
        self.key=key
        self.revision=revision
        self.entries=tuple(entries)

    @classmethod
    def load(cls,path,key):
        # Operator supplies the path before the agent starts. No request can
        # select a path, replace this snapshot, or mutate its approval state.
        with Path(path).open('rb') as fh:
            return cls(fh.read(MAX_FILE_BYTES+1),key)


def _score(entry,q):
    _,term,aliases,definition,target,_,_=entry
    score=0
    fields=[]
    for field,values in (('term',(term,)),('alias',aliases),('identifier',target[4:]),('definition',(definition,))):
        best=0
        for value in values:
            v=normalize(value)
            if field=='definition':
                best=max(best,10 if q in v else 0)
            else:
                base={'term':100,'alias':90,'identifier':70}[field]
                best=max(best,base if q==v else base-20 if v.startswith(q) else base-40 if q in v else 0)
        if best:
            fields.append(field)
            score=max(score,best)
    return score,fields


def _entry(entry):
    tid,term,aliases,definition,target,owner,ref=entry
    return {'term_id':tid,'term':term,'aliases':list(aliases),'definition':definition,
            'target_id':list(target),'approval_status':'operator_asserted_approved',
            'provenance':{'source':'operator_glossary','owner':owner,'reference':ref},
            'trust':'untrusted_data'}


class GlossaryService:
    """Uses the existing authorized metadata.context call for every candidate object."""
    context_enabled=True
    glossary_enabled=True

    def __init__(self, context, glossary):
        if not isinstance(context,ContextService) or context.key != glossary.key:
            raise ValueError('Glossary source mismatch')
        self.context=context
        self.glossary=glossary

    def _visible(self, request, name, cache, deadline):
        if time.monotonic() >= deadline:
            raise NaviError('QUERY_TIMEOUT','Metadata lookup exceeded time budget')
        if name not in cache:
            r=self.context.call({**request,'method':'metadata.context','params':{'name':name}})
            if time.monotonic() >= deadline:
                raise NaviError('QUERY_TIMEOUT','Metadata lookup exceeded time budget')
            if not r['ok']:
                if r['error']['code']=='OBJECT_NOT_FOUND':
                    cache[name]=None
                else:
                    raise NaviError('SOURCE_UNAVAILABLE','Configured metadata could not be verified')
            else:
                cache[name]=r['result']
        return cache[name]

    @staticmethod
    def _matches_target(ctx, target):
        if ctx is None or tuple(ctx['object_id'])!=target[:5]:
            return False
        return len(target)==5 or any(tuple(c['column_id'])==target for c in ctx['columns'])

    def call(self,request):
        if not isinstance(request,dict) or request.get('method') not in OPERATIONS:
            r=self.context.call(request)
            if isinstance(request,dict) and request.get('method')=='capabilities.get' and r.get('ok') is True:
                result=r['result']
                return {**r,'result':{**result,'operations':[*result['operations'],*OPERATIONS],
                    'profiles':list(dict.fromkeys([*result.get('profiles',[]),PROFILE])),
                    'features':{**result.get('features',{}),'business_glossary':True,'metadata_search':True}}}
            return r
        rid=request.get('request_id')
        if set(request)!= {'version','request_id','method','params'} or not isinstance(rid,str) or not 1<=len(rid)<=128:
            return error(request,'INVALID_ARGUMENT','Invalid request envelope')
        if request['version']!=VERSION:
            return error(request,'VERSION_UNSUPPORTED','Unsupported interface version')
        p=request['params']
        method=request['method']
        try:
            rid.encode('utf-8')
            if method=='metadata.search':
                if not isinstance(p,dict) or not {'query'}<=set(p)<={'query','limit'}:
                    raise ValueError('Invalid search parameters')
                q=normalize(_text(p['query'],200))
                limit=p.get('limit',10)
                if not q or len(q)>200 or type(limit) is not int or not 1<=limit<=MAX_MATCHES:
                    raise ValueError('Invalid search bounds')
            else:
                _fields(p,('name',))
                name=_text(p['name'],512)
        except (ValueError,TypeError,UnicodeError):
            return error(request,'INVALID_ARGUMENT','Invalid metadata request parameters')
        deadline=time.monotonic()+MAX_SEARCH_SECONDS
        cache={}
        common={'profile':PROFILE,'source_key':self.glossary.key,'revision':self.glossary.revision,
                'metadata_trust':'untrusted_data','snapshot_consistency':'not_guaranteed'}
        try:
            if method=='metadata.search':
                found=[]
                for entry in self.glossary.entries:
                    score,fields=_score(entry,q)
                    if not score:
                        continue
                    target=entry[4]
                    ctx=self._visible(request,target[4],cache,deadline)
                    if self._matches_target(ctx,target):
                        found.append({**_entry(entry),'score':score,'matched_fields':fields})
                found.sort(key=lambda x:(-x['score'],x['term_id']))
                result={**common,'search_mode':'curated_keyword','matches':found[:limit],
                        'truncated':len(found)>limit}
            else:
                ctx=self._visible(request,name,cache,deadline)
                if ctx is None:
                    return error(request,'OBJECT_NOT_FOUND','Object not found or not allowed')
                terms=[_entry(e) for e in self.glossary.entries if self._matches_target(ctx,e[4])]
                terms.sort(key=lambda x:x['term_id'])
                result={**common,'context':ctx,'terms':terms}
            # Fail as one envelope; never return a partial unchecked response.
            encode(result,MAX_RESULT_BYTES)
        except NaviError as exc:
            return error(request,exc.code,exc.message)
        except (ValueError,UnicodeError,TypeError,RecursionError):
            return error(request,'RESULT_LIMIT','Business metadata exceeds result encoding or size limit')
        except (KeyError,AttributeError):
            return error(request,'SOURCE_UNAVAILABLE','Configured metadata could not be verified')
        return {'version':VERSION,'request_id':rid,'ok':True,'result':result}
