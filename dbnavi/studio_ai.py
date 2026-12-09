"""Reviewed local AI reads for Studio; no model-facing execution capability."""
from __future__ import annotations
from dataclasses import dataclass
import json

from .agent import QueryAgent, PROFILE
from .core import NaviError, VERSION, bounded_int, MAX_TIMEOUT_MS
from .llm import LocalChatModel, DEFAULT_TIMEOUT_SECONDS, validate_model_controls
from .studio_client import StudioClient, SAFE_IDENT, MAX_ROWS, parse_parameters, METHODS, unavailable
from .diagnostics import classify_error
from .wire import encode, decode, ERROR_CODES

MAX_SELECTION=4


class _MetadataScope:
    """Read-only facade restricted to chosen schema objects; never dispatch a read query."""
    def __init__(self,client,tables):
        self.client=client
        self.expected={o.name:o for o in client.objects if o.name in tables}

    def call(self,request):
        method=request.get('method')
        if method not in ('capabilities.get','schema.list','schema.describe'):
            raise NaviError('SQL_DENIED','AI planning may only read selected metadata')
        if method=='schema.describe' and request.get('params',{}).get('name') not in self.expected:
            raise NaviError('SQL_DENIED','Metadata outside selected tables')
        result=self.client._dispatch(request)
        if method=='capabilities.get':
            if (result.get('read_only') is not True or result.get('write_supported') is not False
                    or result.get('dialect')!=self.client.dialect
                    or not set(METHODS)<=set(result.get('operations',[]))):
                raise unavailable()
            # This GUI increment uses select/count only, not the optional relational
            # or glossary extensions. No change or data operations reach the agent.
            result={'read_only':True,'write_supported':False,'dialect':self.client.dialect,
                    'operations':sorted(METHODS),'profiles':[]}
        elif method=='schema.list':
            raw=result.get('objects')
            if not isinstance(raw,list):
                raise unavailable()
            selected=[o for o in raw if isinstance(o,dict) and o.get('name') in self.expected]
            if len(selected)!=len(self.expected) or len({o['name'] for o in selected})!=len(selected):
                raise NaviError('OBJECT_NOT_FOUND','Selected objects changed; refresh source')
            for o in selected:
                e=self.expected[o['name']]
                if (o.get('catalog'),o.get('schema'),o.get('kind'))!=(e.catalog,e.schema,e.kind):
                    raise NaviError('OBJECT_NOT_FOUND','Selected object identity changed; refresh source')
            result={'objects':selected}
        return {'version':VERSION,'request_id':request['request_id'],'ok':True,'result':result}


@dataclass(frozen=True)
class Settings:
    question:str
    tables:tuple[str,...]
    endpoint:str
    model:str
    max_rows:int
    timeout_ms:int
    llm_timeout_seconds:int=DEFAULT_TIMEOUT_SECONDS
    reasoning_effort:str|None=None


class StudioAssistant:
    """One ephemeral proposal and at most one explicit correction per generation."""
    def __init__(self,client,model_factory=None):
        if not isinstance(client,StudioClient):
            raise ValueError('Expected Studio read client')
        self.client=client
        self.model_factory=model_factory or LocalChatModel
        self.clear()

    def clear(self):
        self.settings=None
        self.state='empty'
        self._candidate=None
        self._review=None
        self._previous_params=None
        self.error_code=None
        self.repair_used=False

    @property
    def review_text(self):
        return self._review or ''

    @property
    def can_run(self):
        return self.state=='proposed' and self._candidate is not None

    @property
    def can_repair(self):
        return (self.state=='execution_failed' and self.error_code=='QUERY_FAILED'
                and not self.repair_used and self.settings is not None)

    def _propose(self,repair=False):
        s=self.settings
        model=self.model_factory(s.endpoint,s.model,timeout=s.llm_timeout_seconds,
                                 reasoning_effort=s.reasoning_effort)
        agent=QueryAgent(_MetadataScope(self.client,s.tables),model)
        operation=agent.replan if repair else agent.plan
        proposal=operation(s.question,s.tables,s.max_rows,s.timeout_ms,allow_metadata_to_model=True)
        # Freeze the exact host-generated envelope. Never use editable GUI text as SQL.
        proposal=decode(encode(proposal,65536),65536)
        if (not isinstance(proposal,dict) or proposal.get('profile')!=PROFILE
                or proposal.get('executed') is not False
                or proposal.get('status') not in ('proposed','clarification_required')):
            raise unavailable()
        if proposal['status']=='proposed':
            r=proposal.get('request')
            if (not isinstance(r,dict) or r.get('version')!=VERSION or r.get('method')!='query.read'
                    or set(r)!={'version','request_id','method','params'}
                    or not isinstance(r.get('request_id'),str) or not isinstance(r.get('params'),dict)):
                raise unavailable()
            p=r['params']
            if (set(p)!={'sql','parameters','max_rows','timeout_ms'} or not isinstance(p['sql'],str)
                    or p['max_rows']!=s.max_rows or p['timeout_ms']!=s.timeout_ms):
                raise unavailable()
            parse_parameters(json.dumps(p['parameters'],ensure_ascii=True,allow_nan=False))
            params=encode(p)
            if repair and params==self._previous_params:
                self.state='unchanged'
                self._review='Correction returned the same request. No new execution is offered.'
                return self.state
            self._candidate=encode(r,65536)
        self.state=proposal['status']
        # Full question and exact request are displayed, ASCII escaped. Model reason
        # is explicitly untrusted. No raw model output, backend error or data rows.
        self._review=json.dumps({'question':s.question,'selected_tables':s.tables,
                                  'model':s.model,'endpoint':s.endpoint,
                                  'llm_timeout_seconds':s.llm_timeout_seconds,
                                  'reasoning_effort':s.reasoning_effort,
                                  'proposal':proposal},ensure_ascii=True,indent=2)
        return self.state

    def generate(self,question,tables,endpoint,model,max_rows=100,timeout_ms=1500,*,consent=False,
                 llm_timeout_seconds=DEFAULT_TIMEOUT_SECONDS,reasoning_effort=None):
        self.clear()
        if consent is not True:
            raise NaviError('INVALID_ARGUMENT','Explicit question and metadata consent required')
        validate_model_controls(llm_timeout_seconds,reasoning_effort)
        if (self.client.dialect is None or not isinstance(tables,(tuple,list))
                or not 1<=len(tables)<=MAX_SELECTION or any(not isinstance(t,str) or not SAFE_IDENT.fullmatch(t) for t in tables)
                or len(set(tables))!=len(tables) or not set(tables)<={o.name for o in self.client.objects}):
            raise NaviError('INVALID_ARGUMENT','Select one to four visible supported tables')
        if not isinstance(question,str) or not question.strip() or len(question)>2000 or '\x00' in question:
            raise NaviError('INVALID_ARGUMENT','Enter a question of at most 2000 characters')
        bounded_int(max_rows,'max_rows',1,MAX_ROWS)
        bounded_int(timeout_ms,'timeout_ms',1,MAX_TIMEOUT_MS)
        self.settings=Settings(question,tuple(tables),endpoint,model,max_rows,timeout_ms,
                               llm_timeout_seconds,reasoning_effort)
        try:
            return self._propose()
        except Exception:
            self.clear()
            raise

    def execute(self,reviewed_text,*,confirmed=False):
        if not self.can_run or reviewed_text!=self._review or confirmed is not True:
            raise NaviError('SQL_DENIED','Exact proposal and separate execution confirmation required')
        request=decode(self._candidate,65536)
        self._previous_params=encode(request['params'])
        self._candidate=None  # consume before dispatch, including an uncertain failure
        self.state='running'
        try:
            grid=self.client.query_request(request)
        except NaviError as exc:
            self.error_code=exc.code if exc.code in ERROR_CODES else 'SOURCE_UNAVAILABLE'
            self.state='execution_failed'
            raise
        except Exception:
            self.error_code='SOURCE_UNAVAILABLE'
            self.state='execution_failed'
            raise unavailable() from None
        self.state='executed'
        return grid

    def replan(self,*,consent=False):
        if not self.can_repair or consent is not True:
            raise NaviError('SQL_DENIED','One explicit correction is available only after QUERY_FAILED')
        self.repair_used=True
        self._candidate=None
        self._review=None
        self.error_code=None
        self.state='empty'
        try:
            return self._propose(repair=True)
        except Exception:
            self.state='proposal_failed'
            self._candidate=None
            self._review=None
            raise

    def diagnostic(self):
        if self.state!='execution_failed' or self.error_code is None:
            return None
        return classify_error(self.error_code)
