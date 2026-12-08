"""Bounded local OpenAI-compatible chat transport; no cloud or proxy routing."""
from __future__ import annotations
import http.client
import re
from urllib.parse import urlsplit
from .core import NaviError
from .wire import decode, encode

MAX_PROMPT_BYTES=65536
MAX_RESPONSE_BYTES=131072
DEFAULT_ENDPOINT='http://127.0.0.1:11434/v1/chat/completions'


class LocalChatModel:
    """Only a literal loopback HTTP endpoint chosen by the local operator.

    Loopback does not prove the downstream model is offline. Operators must
    independently verify the server and its forwarding/logging behavior.
    """
    def __init__(self, endpoint, model, timeout=20):
        try:
            url=urlsplit(endpoint)
            if (url.scheme!='http' or not re.fullmatch(r'(127\.0\.0\.1|\[::1\]):[0-9]{1,5}',url.netloc)
                    or url.path!='/v1/chat/completions' or url.query or url.fragment
                    or not 1<=url.port<=65535):
                raise ValueError()
        except (ValueError,TypeError,AttributeError):
            raise NaviError('INVALID_ARGUMENT','Use an explicit literal loopback chat completions endpoint') from None
        if (not isinstance(model,str) or not re.fullmatch(r'[A-Za-z0-9_.:/-]{1,128}',model)
                or not isinstance(timeout,int) or isinstance(timeout,bool) or not 1<=timeout<=60):
            raise NaviError('INVALID_ARGUMENT','Invalid local model configuration')
        self.host=url.hostname
        self.port=url.port
        self.path=url.path
        self.model=model
        self.timeout=timeout

    def complete(self, system, payload):
        try:
            content=encode(payload,MAX_PROMPT_BYTES).decode('ascii')
            body=encode({'model':self.model,'messages':[{'role':'system','content':system},
                {'role':'user','content':content}],'stream':False,'temperature':0,
                'max_tokens':1024,'response_format':{'type':'json_object'}},MAX_PROMPT_BYTES*2)
        except (ValueError,TypeError,UnicodeError,RecursionError):
            raise NaviError('RESULT_LIMIT','AI context exceeds transport limit') from None
        # HTTPConnection connects directly, without proxy environment variables,
        # redirect following, DNS hostnames, credentials or arbitrary request paths.
        conn=http.client.HTTPConnection(self.host,self.port,timeout=self.timeout)
        try:
            conn.request('POST',self.path,body=body,headers={'Content-Type':'application/json','Accept':'application/json'})
            reply=conn.getresponse()
            if reply.status!=200:
                raise NaviError('SOURCE_UNAVAILABLE','Local model rejected the request')
            if reply.getheader('Content-Encoding','identity').lower()!='identity':
                raise NaviError('SOURCE_UNAVAILABLE','Unsupported model response encoding')
            raw=reply.read(MAX_RESPONSE_BYTES+1)
            if len(raw)>MAX_RESPONSE_BYTES:
                raise NaviError('RESULT_LIMIT','Model response exceeds size limit')
            try:
                parsed=decode(raw,MAX_RESPONSE_BYTES)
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
            raise NaviError('QUERY_TIMEOUT','Local model response timed out') from None
        except (OSError,http.client.HTTPException):
            raise NaviError('SOURCE_UNAVAILABLE','Local model could not be accessed') from None
        finally:
            conn.close()
