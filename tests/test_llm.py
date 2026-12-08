import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import threading
import unittest
from dbnavi.core import NaviError
from dbnavi.llm import LocalChatModel, MAX_RESPONSE_BYTES

class LLMTests(unittest.TestCase):
    def setUp(self):
        self.received=[]
        self.status=200
        self.raw=None
        case=self
        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                case.received.append((self.path,json.loads(self.rfile.read(int(self.headers['Content-Length'])))))
                raw=case.raw if case.raw is not None else json.dumps({'choices':[{'finish_reason':'stop',
                    'message':{'role':'assistant','content':'{"kind":"clarify","reason":"test"}'}}]}).encode()
                self.send_response(case.status)
                self.send_header('Content-Type','application/json')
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

    def test_response_limit(self):
        self.raw=b' '* (MAX_RESPONSE_BYTES+1)
        with self.assertRaises(NaviError) as cm:
            self.model.complete('system',{})
        self.assertEqual(cm.exception.code,'RESULT_LIMIT')
