"""Bounded local chat transport with optional runtime controls and metrics.

``complete`` keeps returning the decoded plan. ``last_call_metrics`` contains
only bounded transport metadata for the most recent attempt, including failures;
it never contains prompts, response content, reasoning text, or backend errors.
Missing or malformed optional usage fields remain None, without token estimates.
"""
from __future__ import annotations
import http.client
import re
import time
from urllib.parse import urlsplit
from .core import NaviError
from .wire import decode, encode, ERROR_CODES

MAX_PROMPT_BYTES=65536
MAX_RESPONSE_BYTES=131072
DEFAULT_ENDPOINT='http://127.0.0.1:11434/v1/chat/completions'
DEFAULT_TIMEOUT_SECONDS=20
MAX_TIMEOUT_SECONDS=600
REASONING_EFFORTS=frozenset(('off','none','low','medium','high','xhigh'))
FINISH_REASONS=frozenset(('stop','length','tool_calls','function_call','content_filter'))
MODEL_NAME=re.compile(r'[A-Za-z0-9_.:/-]{1,128}')


def _metrics():
    return dict.fromkeys(('elapsed_ms','http_status','returned_model','finish_reason',
                          'prompt_tokens','completion_tokens','total_tokens','reasoning_tokens','error_code'))


def _token_count(value):
    return value if type(value) is int and 0<=value<2**63 else None


def validate_model_controls(timeout, reasoning_effort):
    """Validate host-selected controls without creating a connection or reading metadata."""
    if (type(timeout) is not int or not 1<=timeout<=MAX_TIMEOUT_SECONDS
            or (reasoning_effort is not None and
                (not isinstance(reasoning_effort,str) or reasoning_effort not in REASONING_EFFORTS))):
        raise NaviError('INVALID_ARGUMENT','Invalid local model configuration')


class LocalChatModel:
    """Only a literal loopback HTTP endpoint chosen by the local operator.

    Loopback does not prove the downstream model is offline. Operators must
    independently verify the server and its forwarding/logging behavior.

    Existing defaults remain timeout=20 seconds and max_tokens=1024. Longer
    timeouts (up to 600 seconds) and token budgets (128..8192) are explicit
    operator choices. An omitted reasoning_effort is not
    sent; a supplied value still requires support from the chosen local server.
    Instances are serial-use: last_call_metrics is replaced before each call.
    """
    def __init__(self, endpoint, model, timeout=DEFAULT_TIMEOUT_SECONDS, *, max_tokens=1024, reasoning_effort=None):
        try:
            url=urlsplit(endpoint)
            if (url.scheme!='http' or not re.fullmatch(r'(127\.0\.0\.1|\[::1\]):[0-9]{1,5}',url.netloc)
                    or url.path!='/v1/chat/completions' or url.query or url.fragment
                    or not 1<=url.port<=65535):
                raise ValueError()
        except (ValueError,TypeError,AttributeError):
            raise NaviError('INVALID_ARGUMENT','Use an explicit literal loopback chat completions endpoint') from None
        validate_model_controls(timeout,reasoning_effort)
        if (not isinstance(model,str) or not MODEL_NAME.fullmatch(model)
                or type(max_tokens) is not int or not 128<=max_tokens<=8192):
            raise NaviError('INVALID_ARGUMENT','Invalid local model configuration')
        self.host=url.hostname
        self.port=url.port
        self.path=url.path
        self.model=model
        self.timeout=timeout
        self.max_tokens=max_tokens
        self.reasoning_effort=reasoning_effort
        self.last_call_metrics=_metrics()

    def _capture_metrics(self,parsed):
        if not isinstance(parsed,dict):return
        model=parsed.get('model')
        if isinstance(model,str) and MODEL_NAME.fullmatch(model):
            self.last_call_metrics['returned_model']=model
        usage=parsed.get('usage')
        if isinstance(usage,dict):
            for name in ('prompt_tokens','completion_tokens','total_tokens'):
                self.last_call_metrics[name]=_token_count(usage.get(name))
            details=usage.get('completion_tokens_details')
            if isinstance(details,dict):
                self.last_call_metrics['reasoning_tokens']=_token_count(details.get('reasoning_tokens'))
        choices=parsed.get('choices')
        if isinstance(choices,list) and len(choices)==1 and isinstance(choices[0],dict):
            reason=choices[0].get('finish_reason')
            if isinstance(reason,str) and reason in FINISH_REASONS:
                self.last_call_metrics['finish_reason']=reason

    def complete(self, system, payload):
        self.last_call_metrics=_metrics()
        started=time.monotonic_ns()
        conn=None
        try:
            try:
                content=encode(payload,MAX_PROMPT_BYTES).decode('ascii')
                request={'model':self.model,'messages':[{'role':'system','content':system},
                    {'role':'user','content':content}],'stream':False,'temperature':0,
                    'max_tokens':self.max_tokens,'response_format':{'type':'json_object'}}
                if self.reasoning_effort is not None:
                    request['reasoning_effort']=self.reasoning_effort
                body=encode(request,MAX_PROMPT_BYTES*2)
            except (ValueError,TypeError,UnicodeError,RecursionError):
                raise NaviError('RESULT_LIMIT','AI context exceeds transport limit') from None
            # Connect directly, without proxy environment variables, redirects,
            # DNS hostnames, credentials or arbitrary request paths.
            conn=http.client.HTTPConnection(self.host,self.port,timeout=self.timeout)
            conn.request('POST',self.path,body=body,headers={'Content-Type':'application/json','Accept':'application/json'})
            reply=conn.getresponse()
            self.last_call_metrics['http_status']=(reply.status if type(reply.status) is int
                                                   and 100<=reply.status<=599 else None)
            if reply.status!=200:
                raise NaviError('SOURCE_UNAVAILABLE','Local model rejected the request')
            if reply.getheader('Content-Encoding','identity').lower()!='identity':
                raise NaviError('SOURCE_UNAVAILABLE','Unsupported model response encoding')
            raw=reply.read(MAX_RESPONSE_BYTES+1)
            if len(raw)>MAX_RESPONSE_BYTES:
                raise NaviError('RESULT_LIMIT','Model response exceeds size limit')
            try:
                parsed=decode(raw,MAX_RESPONSE_BYTES)
                self._capture_metrics(parsed)
                choices=parsed['choices']
                if not isinstance(choices,list) or len(choices)!=1:
                    raise ValueError()
                choice=choices[0]
                msg=choice['message']
                if (choice.get('finish_reason')!='stop' or msg.get('role')!='assistant'
                        or msg.get('tool_calls') or msg.get('function_call')
                        or not isinstance(msg.get('content'),str)):
                    raise ValueError()
                return decode(msg['content'].encode('utf-8'),32768)
            except (KeyError,TypeError,ValueError,AttributeError,UnicodeError,RecursionError):
                raise NaviError('QUERY_FAILED','Local model did not return a complete structured plan') from None
        except TimeoutError:
            self.last_call_metrics['error_code']='QUERY_TIMEOUT'
            raise NaviError('QUERY_TIMEOUT','Local model response timed out') from None
        except (OSError,http.client.HTTPException):
            self.last_call_metrics['error_code']='SOURCE_UNAVAILABLE'
            raise NaviError('SOURCE_UNAVAILABLE','Local model could not be accessed') from None
        except NaviError as exc:
            self.last_call_metrics['error_code']=exc.code if exc.code in ERROR_CODES else 'SOURCE_UNAVAILABLE'
            raise
        finally:
            self.last_call_metrics['elapsed_ms']=max(0,(time.monotonic_ns()-started+500000)//1000000)
            if conn is not None:
                try:
                    conn.close()
                except (OSError,http.client.HTTPException):
                    pass
