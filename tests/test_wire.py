import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from dbnavi.cli import init_demo
from dbnavi.core import VERSION
from dbnavi.wire import JdbcService, decode, encode, MAX_INPUT

ROOT=Path(__file__).resolve().parents[1]
JAR=ROOT/'java-core/build/dbnavi-wire.jar'
def request(method,params=None):
    return {'version':VERSION,'request_id':'공통-😀','method':method,'params':params or {}}

class WireTests(unittest.TestCase):
    def test_unicode_roundtrip(self):
        self.assertEqual(decode(encode(request('schema.describe',{'name':'한글 😀'}))),request('schema.describe',{'name':'한글 😀'}))
    def test_duplicate_key(self):
        for raw in [b'{"x":1,"x":2}',b'{"x":{"a":0,"a":1}}']:
            with self.subTest(raw=raw),self.assertRaises(ValueError):decode(raw)
    def test_bad_numbers(self):
        for raw in [b'NaN',b'Infinity',b'1e999',b'9223372036854775808',b'01']:
            with self.subTest(raw=raw),self.assertRaises(ValueError):decode(raw)
    def test_bad_utf8_and_surrogates(self):
        for raw in [b'"\xc0\xaf"',b'"\\ud800"']:
            with self.subTest(raw=raw),self.assertRaises(ValueError):decode(raw)
    def test_limit_depth(self):
        with self.assertRaises(ValueError):decode(b'['*40+b'0'+b']'*40)
    def test_limit_size(self):
        with self.assertRaises(ValueError):decode(b' '* (MAX_INPUT+1))
    def test_encode_rejects_large_integer(self):
        with self.assertRaises(ValueError):encode(2**64)
    def test_bridge_timeout_redacted(self):
        with tempfile.TemporaryDirectory() as td:
            path=Path(td)/'mock.jar';path.touch();s=JdbcService(path)
            with patch('dbnavi.wire.subprocess.run',side_effect=subprocess.TimeoutExpired('secret',20)):
                r=s.call(request('schema.list'));self.assertEqual(r['error']['code'],'QUERY_TIMEOUT');self.assertNotIn('secret',str(r))
    def test_bridge_wrong_correlation_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            path=Path(td)/'mock.jar';path.touch();s=JdbcService(path)
            data={'version':VERSION,'request_id':'wrong','ok':True,'result':{}}
            with patch('dbnavi.wire.subprocess.run',return_value=subprocess.CompletedProcess([],0,encode(data),b'')):
                self.assertEqual(s.call(request('schema.list'))['error']['code'],'SOURCE_UNAVAILABLE')
    def test_bridge_invalid_request_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            path=Path(td)/'mock.jar';path.touch();s=JdbcService(path)
            with patch('dbnavi.wire.subprocess.run') as runner:
                r=s.call(request('query.read',{'sql':'SELECT 1','parameters':[2**64]}));self.assertEqual(r['error']['code'],'INVALID_ARGUMENT');runner.assert_not_called()

@unittest.skipUnless(JAR.is_file(),'Build Java wire JAR with java-core/build-wire.sh')
class CrossEngineTests(unittest.TestCase):
    def setUp(self):
        self.t=tempfile.TemporaryDirectory();self.addCleanup(self.t.cleanup)
        self.db=Path(self.t.name)/'demo.sqlite';init_demo(self.db)
        self.env={**os.environ,'DBNAVI_JDBC_URL':'jdbc:postgresql://127.0.0.1:5432/disposable','DBNAVI_DB_USER':'test_reader','DBNAVI_DB_PASSWORD':'unused_fixture','DBNAVI_DB_SCHEMA':'dbnavi_demo','DBNAVI_ALLOWED_TABLES':'customers,orders'}
        self.py=[sys.executable,'-m','dbnavi','call','--db',str(self.db),'--allow-table','customers','--allow-table','orders']
        self.java=['java','-jar',str(JAR)]
    def run_engine(self,command,raw):
        r=subprocess.run(command,input=raw,capture_output=True,env=self.env,cwd=ROOT,timeout=20)
        result=decode(r.stdout,1048577)
        import jsonschema
        jsonschema.validate(result,json.loads((ROOT/'spec/response.schema.json').read_text()))
        return result
    def both(self,req,expected=None):
        out=[self.run_engine(cmd,encode(req)) for cmd in [self.py,self.java]]
        for r in out:
            self.assertEqual(r['request_id'],req['request_id'])
            if expected is None:self.assertTrue(r['ok'],r)
            else:self.assertEqual(r['error']['code'],expected,r)
        return out
    def test_capability_contract(self):
        a,b=self.both(request('capabilities.get'));self.assertEqual(a['result']['dialect'],'sqlite');self.assertEqual(b['result']['dialect'],'postgresql')
        for k in ['operations','read_only','write_supported','limits']:self.assertEqual(a['result'][k],b['result'][k])
    def test_version_rejected(self):self.both({**request('schema.list'),'version':'99'},'VERSION_UNSUPPORTED')
    def test_write_method_rejected(self):self.both(request('change.apply'),'METHOD_UNSUPPORTED')
    def test_write_sql_rejected(self):self.both(request('query.read',{'sql':'DELETE FROM customers'}),'SQL_DENIED')
    def test_unknown_params_rejected(self):self.both(request('schema.list',{'dsn':'untrusted'}),'INVALID_ARGUMENT')
    def test_limits_rejected(self):self.both(request('query.read',{'sql':'SELECT * FROM customers','max_rows':1001}),'INVALID_ARGUMENT')
    def test_boolean_limit_rejected(self):self.both(request('query.read',{'sql':'SELECT * FROM customers','max_rows':True}),'INVALID_ARGUMENT')
    def test_hidden_table_denied(self):self.both(request('query.read',{'sql':'SELECT * FROM private_notes'}),'SQL_DENIED')
    def test_duplicate_wire_rejected(self):
        for cmd in [self.py,self.java]:
            r=self.run_engine(cmd,b'{"x":1,"x":2}');self.assertFalse(r['ok']);self.assertEqual(r['error']['code'],'INVALID_ARGUMENT')
    def test_real_java_subprocess_bridge(self):
        with patch.dict(os.environ,self.env):
            r=JdbcService(JAR).call(request('capabilities.get'));self.assertTrue(r['ok'],r);self.assertEqual(r['result']['dialect'],'postgresql')
