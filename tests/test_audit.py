import io
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

from dbnavi.agent import review_execute
from dbnavi.audit import AuditStore, AuditedService, init_audit
from dbnavi.cli import init_demo
from dbnavi.core import Service, SQLiteAdapter, NaviError, VERSION

ROOT=Path(__file__).resolve().parents[1]

class Terminal(io.StringIO):
    def isatty(self): return True

class AuditTests(unittest.TestCase):
    def setUp(self):
        td=tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.root=Path(td.name)
        self.source=self.root/'demo.sqlite'
        init_demo(self.source)
        self.path=self.root/'history.sqlite'
        init_audit(self.path)
        self.store=AuditStore(self.path)
        self.core=Service(SQLiteAdapter(self.source,['orders','customers'],relational_read=True))
        self.svc=AuditedService(self.core,self.store,'cli')

    def request(self,sql='SELECT id, amount FROM orders ORDER BY id',parameters=None):
        return {'version':VERSION,'request_id':'secret-request-id','method':'query.read',
                'params':{'sql':sql,'parameters':parameters or [],'max_rows':2}}

    def latest(self):
        return self.store.history(1)['events'][0]

    def test_success_persisted_before_dispatch_and_result(self):
        request=self.request()
        def backend(r):
            self.assertEqual(self.latest()['status'],'started')
            self.assertIsNone(self.latest()['finished_at'])
            return self.core.call(r)
        with patch.object(self.svc,'backend',Mock(call=backend)):
            result=self.svc.call(request)
        self.assertTrue(result['ok'])
        event=self.latest()
        self.assertEqual(event['status'],'succeeded')
        self.assertEqual(event['review'],'not_recorded')
        self.assertEqual(event['transport'],'cli')
        self.assertEqual(event['output_count'],2)
        self.assertTrue(event['truncated'])
        self.assertGreaterEqual(event['elapsed_ms'],0)
        self.assertTrue(event['finished_at'].endswith('Z'))
        self.assertEqual(AuditStore(self.path).history(1)['events'][0],event)

    def test_privacy_and_denial(self):
        r=self.svc.call(self.request('SELECT name FROM customers WHERE name = ?',['Demo A']))
        self.assertTrue(r['ok'])
        self.assertEqual(r['result']['rows'],[['Demo A']])
        r=self.svc.call(self.request("DELETE FROM orders /* sensitive literal */"))
        self.assertEqual(r['error']['code'],'SQL_DENIED')
        event=self.latest()
        self.assertEqual(event['status'],'denied')
        self.assertEqual(event['error_code'],'SQL_DENIED')
        serialized=json.dumps(self.store.history(),ensure_ascii=False)
        for secret in ('secret-request-id','Demo A','sensitive literal','SELECT name','DELETE FROM','customers'):
            self.assertNotIn(secret,serialized)
            self.assertNotIn(secret.encode(),self.path.read_bytes())

    def test_backend_error_is_redacted(self):
        self.svc.backend=Mock(call=Mock(return_value={'ok':False,'error':{'code':'QUERY_FAILED','message':'private backend text'}}))
        self.svc.call(self.request())
        event=self.latest()
        self.assertEqual(event['status'],'failed')
        self.assertEqual(event['error_code'],'QUERY_FAILED')
        self.assertNotIn('private backend text',str(event))

    def test_unexpected_backend_failure_is_unknown(self):
        self.svc.backend=Mock(call=Mock(side_effect=RuntimeError('private failure')))
        r=self.svc.call(self.request())
        self.assertFalse(r['ok'])
        self.assertEqual(self.latest()['status'],'unknown')
        self.assertNotIn('private failure',str(r))

    def test_start_failure_blocks_backend(self):
        with patch.object(self.store,'start',side_effect=NaviError('SOURCE_UNAVAILABLE','secret')),patch.object(self.core,'call') as call:
            r=self.svc.call(self.request())
            call.assert_not_called()
        self.assertFalse(r['ok'])
        self.assertIn('not dispatched',r['error']['message'])
        self.assertEqual(self.store.history()['events'],[])

    def test_completion_failure_withholds_rows(self):
        with patch.object(self.store,'finish',side_effect=sqlite3.OperationalError('secret')):
            r=self.svc.call(self.request())
        self.assertFalse(r['ok'])
        self.assertNotIn('result',r)
        self.assertIn('may have completed',r['error']['message'])
        self.assertEqual(self.latest()['status'],'started')
        self.assertIsNone(self.latest()['finished_at'])

    def test_review_confirm_and_cancel(self):
        svc=AuditedService(self.core,self.store,'ai_cli')
        p={'profile':'query-agent/0.1-draft','status':'proposed','executed':False,
           'reason':'private natural language reason','request':self.request()}
        with patch.object(self.core,'call',wraps=self.core.call) as call:
            r=review_execute(svc,p,Terminal('no\n'),io.StringIO())
            self.assertEqual(r['status'],'cancelled')
            call.assert_not_called()
        self.assertEqual(self.latest()['review'],'cancelled')
        self.assertEqual(self.latest()['status'],'cancelled')
        r=review_execute(svc,p,Terminal('EXECUTE\n'),io.StringIO())
        self.assertTrue(r['executed'])
        self.assertEqual(self.latest()['review'],'confirmed')
        self.assertEqual(self.latest()['status'],'succeeded')
        self.assertNotIn('private natural language reason',str(self.store.history()))

    def test_review_start_failure_not_dispatched(self):
        svc=AuditedService(self.core,self.store,'ai_cli')
        p={'status':'proposed','request':self.request()}
        with patch.object(self.store,'start',side_effect=NaviError('SOURCE_UNAVAILABLE','secret')),patch.object(self.core,'call') as call:
            r=review_execute(svc,p,Terminal('EXECUTE\n'),io.StringIO())
            call.assert_not_called()
        self.assertEqual(r['status'],'execution_failed')
        self.assertFalse(r['executed'])

    def test_metadata_not_logged_and_history_bounds(self):
        self.svc.call({'version':VERSION,'request_id':'meta','method':'capabilities.get','params':{}})
        self.assertEqual(self.store.history()['events'],[])
        self.svc.call(self.request());self.svc.call(self.request())
        self.assertEqual(len(self.store.history(1)['events']),1)
        self.assertGreater(self.store.history(2)['events'][0]['seq'],self.store.history(2)['events'][1]['seq'])
        for limit in (0,101,True):
            with self.assertRaises(NaviError): self.store.history(limit)

    def test_relational_and_explain_operations(self):
        fixture=json.loads((ROOT/'spec/extensions/relational-read/sqlite.example.json').read_text())
        self.assertTrue(self.svc.call(fixture)['ok'])
        self.assertTrue(self.svc.call({**fixture,'method':'query.explain'})['ok'])
        self.assertEqual([e['operation'] for e in self.store.history()['events']],['query.explain','query.relational'])
        self.assertEqual(self.latest()['status'],'succeeded')

    def test_existing_source_is_not_initialized(self):
        before=self.source.read_bytes()
        with self.assertRaises(FileExistsError):init_audit(self.source)
        with self.assertRaises(NaviError):AuditStore(self.source)
        self.assertEqual(self.source.read_bytes(),before)

    def test_missing_or_tampered_store_rejected(self):
        missing=self.root/'missing.sqlite'
        with self.assertRaises(FileNotFoundError):AuditStore(missing)
        self.assertFalse(missing.exists())
        with sqlite3.connect(self.path) as c:
            c.execute("CREATE VIEW extra AS SELECT * FROM query_history")
        with self.assertRaises(NaviError):AuditStore(self.path)

    def test_history_schema(self):
        import jsonschema
        self.svc.call(self.request())
        schema=json.loads((ROOT/'spec/extensions/local-audit/history.schema.json').read_text())
        jsonschema.validate(self.store.history(),schema)

    def test_cli_init_call_history_and_same_source_rejected(self):
        def run(*args):
            return subprocess.run([sys.executable,'-m','dbnavi',*map(str,args)],cwd=ROOT,
                                  capture_output=True,text=True,timeout=15)
        path=self.root/'cli-audit.sqlite'
        self.assertEqual(run('init-audit','--audit-db',path).returncode,0)
        request=self.root/'request.json'
        request.write_text(json.dumps(self.request()),encoding='utf-8')
        r=run('call','--db',self.source,'--allow-table','orders','--audit-db',path,'--request',request)
        self.assertEqual(r.returncode,0,r.stderr)
        h=run('history','--audit-db',path,'--limit',1)
        self.assertEqual(h.returncode,0,h.stderr)
        self.assertEqual(json.loads(h.stdout)['events'][0]['status'],'succeeded')
        bad=run('call','--db',self.source,'--allow-table','orders','--audit-db',self.source,'--request',request)
        self.assertNotEqual(bad.returncode,0)
        self.assertFalse(json.loads(bad.stdout)['ok'])
