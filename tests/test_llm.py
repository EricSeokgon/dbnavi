import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import threading
import unittest
from unittest.mock import Mock,patch
from dbnavi.core import NaviError
from dbnavi.llm import LocalChatModel, MAX_RESPONSE_BYTES, MAX_PROMPT_BYTES

class LLMTests(unittest.TestCase):
    def setUp(self):
        self.received=[]
        self.status=200
        self.raw=None
        self.encoding=None
        case=self
        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                case.received.append((self.path,json.loads(self.rfile.read(int(self.headers['Content-Length'])))))
                raw=case.raw if case.raw is not None else json.dumps({'choices':[{'finish_reason':'stop',
                    'message':{'role':'assistant','content':'{"kind":"clarify","reason":"test"}'}}]}).encode()
                self.send_response(case.status)
                self.send_header('Content-Type','application/json')
                if case.encoding is not None:
                    self.send_header('Content-Encoding',case.encoding)
                if case.status==302:
                    self.send_header('Location','http://127.0.0.1:1/elsewhere')
                self.send_header('Content-Length',str(len(raw)))
                self.end_headers()
                try:
                    self.wfile.write(raw)
                except OSError:
                    pass
            def log_message(self,*args):
                pass
        self.server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True)
        self.thread.start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.url=f'http://127.0.0.1:{self.server.server_port}/v1/chat/completions'
        self.model=LocalChatModel(self.url,'demo-model')

    def test_local_transport(self):
        self.assertEqual(self.model.complete('system',{'question':'질문'}),{'kind':'clarify','reason':'test'})
        path,body=self.received[0]
        self.assertEqual(path,'/v1/chat/completions')
        self.assertFalse(body['stream'])
        self.assertEqual(json.loads(body['messages'][1]['content']),{'question':'질문'})
        self.assertNotIn('tools',body)
        self.assertEqual(self.model.timeout,20)
        self.assertEqual(body['max_tokens'],1024)
        self.assertEqual(body['temperature'],0)
        self.assertEqual(body['response_format'],{'type':'json_object'})
        self.assertNotIn('reasoning_effort',body)
        metrics=self.model.last_call_metrics
        self.assertEqual(metrics['http_status'],200)
        self.assertEqual(metrics['finish_reason'],'stop')
        self.assertIsNone(metrics['returned_model'])
        self.assertIsNone(metrics['error_code'])
        self.assertIsNone(metrics['total_tokens'])
        self.assertIs(type(metrics['elapsed_ms']),int)
        self.assertGreaterEqual(metrics['elapsed_ms'],0)

    def test_endpoint_policy(self):
        for url in ['https://127.0.0.1:80/v1/chat/completions','http://localhost:80/v1/chat/completions',
                    'http://127.0.0.1.evil.example:80/v1/chat/completions','http://192.0.2.1:80/v1/chat/completions',
                    'http://user@127.0.0.1:80/v1/chat/completions','http://127.0.0.1:80/other',
                    'http://127.0.0.1:80/v1/chat/completions?x=1']:
            with self.subTest(url=url),self.assertRaises(NaviError):
                LocalChatModel(url,'model')

    def test_redirect_never_followed(self):
        self.status=302
        with self.assertRaises(NaviError) as cm:
            self.model.complete('system',{})
        self.assertEqual(cm.exception.code,'SOURCE_UNAVAILABLE')
        self.assertEqual(len(self.received),1)

    def test_malformed_or_tool_output(self):
        for raw in [b'not JSON',b'{"choices":[]}',b'{"choices":[{"finish_reason":"length","message":{"role":"assistant","content":"{}"}}]}',
                    b'{"choices":[{"finish_reason":"stop","message":{"role":"assistant","content":"{}","tool_calls":[{}]}}]}',
                    b'{"choices":[{"finish_reason":"stop","message":{"role":"assistant","content":"{\"x\":1,\"x\":2}"}}]}']:
            self.raw=raw
            with self.subTest(raw=raw),self.assertRaises(NaviError) as cm:
                self.model.complete('system',{})
            self.assertEqual(cm.exception.code,'QUERY_FAILED')
            self.assertEqual(self.model.last_call_metrics['error_code'],'QUERY_FAILED')
            self.assertEqual(self.model.last_call_metrics['http_status'],200)

    def test_response_limit(self):
        self.raw=b' '* (MAX_RESPONSE_BYTES+1)
        with self.assertRaises(NaviError) as cm:
            self.model.complete('system',{})
        self.assertEqual(cm.exception.code,'RESULT_LIMIT')
        self.assertEqual(self.model.last_call_metrics['error_code'],'RESULT_LIMIT')

    def response(self,**updates):
        result={'model':'qwen3.8:27b-q4_K_M','choices':[{'finish_reason':'stop',
            'message':{'role':'assistant','content':'{"kind":"clarify","reason":"private response text"}',
                       'reasoning':'private reasoning text'}}],
            'usage':{'prompt_tokens':90,'completion_tokens':20,'total_tokens':110,
                     'completion_tokens_details':{'reasoning_tokens':7}}}
        result.update(updates)
        self.raw=json.dumps(result).encode()

    def test_explicit_evaluation_options_and_usage(self):
        model=LocalChatModel(self.url,'qwen3.8:27b-q4_K_M',300,max_tokens=4096,reasoning_effort='none')
        self.response()
        plan=model.complete('private system',{'question':'private question'})
        self.assertEqual(plan,{'kind':'clarify','reason':'private response text'})
        body=self.received[-1][1]
        self.assertEqual(body['max_tokens'],4096)
        self.assertEqual(body['reasoning_effort'],'none')
        self.assertFalse(body['stream'])
        metrics=model.last_call_metrics
        self.assertEqual(metrics['returned_model'],'qwen3.8:27b-q4_K_M')
        self.assertEqual([metrics[k] for k in ('prompt_tokens','completion_tokens','total_tokens','reasoning_tokens')],
                         [90,20,110,7])
        self.assertEqual(set(metrics),{'elapsed_ms','http_status','returned_model','finish_reason',
            'prompt_tokens','completion_tokens','total_tokens','reasoning_tokens','error_code'})
        self.assertNotIn('private',json.dumps(metrics))

    def test_configuration_bounds_and_effort_whitelist(self):
        cases=({'timeout':0},{'timeout':601},{'timeout':True},{'timeout':20.0},
               {'max_tokens':127},{'max_tokens':8193},{'max_tokens':True},{'max_tokens':'1024'},
               {'reasoning_effort':'auto'},{'reasoning_effort':True},{'reasoning_effort':[]})
        for options in cases:
            with self.subTest(options=options),self.assertRaises(NaviError) as cm:
                LocalChatModel(self.url,'demo-model',**options)
            self.assertEqual(cm.exception.code,'INVALID_ARGUMENT')
        self.assertFalse(self.received)
        for timeout,tokens in ((1,128),(600,8192)):
            model=LocalChatModel(self.url,'demo-model',timeout,max_tokens=tokens)
            self.assertEqual((model.timeout,model.max_tokens),(timeout,tokens))
        for effort in ('off','none','low','medium','high','xhigh'):
            model=LocalChatModel(self.url,'demo-model',reasoning_effort=effort)
            model.complete('system',{})
            self.assertEqual(self.received[-1][1]['reasoning_effort'],effort)

    def test_missing_and_malformed_optional_usage_is_never_inferred(self):
        self.response(usage={'prompt_tokens':90,'completion_tokens':20})
        self.model.complete('system',{})
        self.assertIsNone(self.model.last_call_metrics['total_tokens'])
        self.assertIsNone(self.model.last_call_metrics['reasoning_tokens'])
        for usage in (None,[],{'prompt_tokens':True,'completion_tokens':-1,'total_tokens':'110',
                              'completion_tokens_details':{'reasoning_tokens':1.5}}):
            self.response(model='private\nmodel text',usage=usage)
            self.model.complete('system',{})
            metrics=self.model.last_call_metrics
            self.assertIsNone(metrics['returned_model'])
            self.assertTrue(all(metrics[k] is None for k in
                ('prompt_tokens','completion_tokens','total_tokens','reasoning_tokens')))
            self.assertIsNone(metrics['error_code'])

    def test_error_metrics_replace_previous_success_without_backend_text(self):
        self.response();self.model.complete('system',{})
        successful=self.model.last_call_metrics
        self.status=503;self.raw=b'{"error":"private server error"}'
        with self.assertRaises(NaviError) as cm:self.model.complete('system',{})
        metrics=self.model.last_call_metrics
        self.assertIsNot(successful,metrics)
        self.assertEqual(metrics['error_code'],'SOURCE_UNAVAILABLE')
        self.assertEqual(metrics['http_status'],503)
        self.assertIsNone(metrics['prompt_tokens'])
        self.assertIsNone(metrics['returned_model'])
        self.assertIsNone(metrics['finish_reason'])
        self.assertNotIn('private',str(cm.exception)+json.dumps(metrics))
        self.status=200;self.raw=b'private malformed response'
        with self.assertRaises(NaviError):self.model.complete('system',{})
        self.assertEqual(self.model.last_call_metrics['error_code'],'QUERY_FAILED')
        self.assertIsNone(self.model.last_call_metrics['prompt_tokens'])

    def test_truncated_and_thinking_content_still_fail_strict_json(self):
        self.response(choices=[{'finish_reason':'length','message':{'role':'assistant','content':'{}'}}])
        with self.assertRaises(NaviError):self.model.complete('system',{})
        self.assertEqual(self.model.last_call_metrics['finish_reason'],'length')
        self.assertEqual(self.model.last_call_metrics['total_tokens'],110)
        self.assertEqual(self.model.last_call_metrics['error_code'],'QUERY_FAILED')
        for content in ('<think>private reasoning</think>{"kind":"clarify"}',
                        '```json\n{"kind":"clarify"}\n```'):
            self.response(choices=[{'finish_reason':'stop','message':{'role':'assistant','content':content}}])
            with self.subTest(content=content),self.assertRaises(NaviError):self.model.complete('system',{})
            self.assertNotIn('private',json.dumps(self.model.last_call_metrics))

    def test_local_limit_error_resets_metrics_before_http(self):
        self.response();self.model.complete('system',{})
        count=len(self.received)
        with self.assertRaises(NaviError):self.model.complete('system',{'large':'x'*MAX_PROMPT_BYTES})
        metrics=self.model.last_call_metrics
        self.assertEqual(len(self.received),count)
        self.assertEqual(metrics['error_code'],'RESULT_LIMIT')
        self.assertIsNone(metrics['http_status'])
        self.assertIsNone(metrics['prompt_tokens'])
        self.assertIs(type(metrics['elapsed_ms']),int)

    def test_timeout_and_connection_failures_are_timed_and_sanitized(self):
        for error,code in ((TimeoutError('private timeout'),'QUERY_TIMEOUT'),
                           (OSError('private network failure'),'SOURCE_UNAVAILABLE')):
            conn=Mock();conn.request.side_effect=error
            with self.subTest(code=code),patch('dbnavi.llm.http.client.HTTPConnection',return_value=conn),\
                 patch('dbnavi.llm.time.monotonic_ns',side_effect=(1000000000,1007000000)),\
                 self.assertRaises(NaviError) as cm:
                self.model.complete('system',{})
            metrics=self.model.last_call_metrics
            self.assertEqual(metrics['error_code'],code)
            self.assertEqual(metrics['elapsed_ms'],7)
            self.assertIsNone(metrics['http_status'])
            self.assertNotIn('private',str(cm.exception)+json.dumps(metrics))
            conn.close.assert_called_once_with()

    def test_unsupported_encoding_metrics_do_not_parse_body(self):
        self.response();self.encoding='gzip'
        with self.assertRaises(NaviError) as cm:self.model.complete('system',{})
        self.assertEqual(cm.exception.code,'SOURCE_UNAVAILABLE')
        metrics=self.model.last_call_metrics
        self.assertEqual(metrics['http_status'],200)
        self.assertIsNone(metrics['returned_model'])
        self.assertIsNone(metrics['prompt_tokens'])
