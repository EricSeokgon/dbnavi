import copy
import io
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

from dbnavi.agent import QueryAgent, review_execute
from dbnavi.audit import AuditStore, AuditedService, init_audit
from dbnavi.cli import init_demo
from dbnavi.core import Service, SQLiteAdapter, NaviError, VERSION
from dbnavi.diagnostics import classify_error, analyze_explain, history_stats, repair_eligible, repair_once

ROOT=Path(__file__).resolve().parents[1]
PLAN={'kind':'select','table':'orders','columns':['id'],'filters':[],
      'order_by':{'column':'id','direction':'asc'},'reason':'synthetic'}

class Terminal(io.StringIO):
    def isatty(self): return True

class DiagnosticTests(unittest.TestCase):
    def setUp(self):
        td=tempfile.TemporaryDirectory();self.addCleanup(td.cleanup)
        self.root=Path(td.name)
        self.db=self.root/'demo.sqlite';init_demo(self.db)
        self.core=Service(SQLiteAdapter(self.db,['orders','customers'],relational_read=True))
        self.audit=self.root/'audit.sqlite';init_audit(self.audit)
        self.store=AuditStore(self.audit)
        self.service=AuditedService(self.core,self.store,'ai_cli')
        self.model=Mock()
        self.model.complete.return_value=copy.deepcopy(PLAN)
        self.agent=QueryAgent(self.service,self.model)

    def failure(self,code='QUERY_FAILED'):
        proposal=self.agent.plan('synthetic question',['orders'],max_rows=2,allow_metadata_to_model=True)
        req=proposal['request']
        response={'version':VERSION,'request_id':req['request_id'],'ok':False,
                  'error':{'code':code,'message':'secret backend message'}}
        return {'status':'execution_failed','executed':True,'proposal':proposal,'response':response}

    def repair(self,prior,answer):
        return repair_once(self.agent,prior,'synthetic question',['orders'],Terminal(answer),io.StringIO(),allow_metadata_to_model=True)

    def test_error_classification(self):
        from dbnavi.wire import ERROR_CODES
        for code in ERROR_CODES:
            r=classify_error(code)
            self.assertFalse(r['automatic_retry'])
            self.assertEqual(r['one_shot_replan_candidate'],code=='QUERY_FAILED')
        with self.assertRaises(NaviError):classify_error('SECRET')

    def test_sqlite_plan_analysis(self):
        req=json.loads((ROOT/'spec/extensions/query-explain/sqlite.example.json').read_text())
        r=self.service.call(req);self.assertTrue(r['ok'],r)
        d=analyze_explain(r['result'])
        self.assertEqual(sum(d['node_counts'].values()),d['plan_lines'])
        self.assertFalse(d['actual_runtime_measured'])
        self.assertFalse(d['index_creation_performed'])
        self.assertGreater(d['node_counts']['scan']+d['node_counts']['index_access'],0)

    def test_pg_labels_and_redaction(self):
        r={'profile':'query-explain/0.1-draft','dialect':'postgresql','plan_format':'postgresql_explain_text',
           'analyze':False,'execution_performed':False,'truncated':True,'row_count':6,
           'rows':[['Seq Scan on sensitive_table (cost=0..10)'],[' -> Index Only Scan using private_idx'],
                   ['Hash Join  (cost=1..2)'],['Sort  (cost=1..2)'],['HashAggregate'],
                   ["Filter: secret = 'Seq Scan'"]]}
        d=analyze_explain(r)
        self.assertEqual(d['node_counts'],{'scan':1,'index_access':1,'sort_or_temp':1,'join':1,'aggregate':1,'other':1})
        self.assertIn('PARTIAL_PLAN',[h['code'] for h in d['hints']])
        for secret in ('private_idx','sensitive_table','secret =','cost='):
            self.assertNotIn(secret,str(d))

    def test_invalid_or_executing_plan_rejected(self):
        req=json.loads((ROOT/'spec/extensions/query-explain/sqlite.example.json').read_text())
        r=self.service.call(req)['result']
        for change in ({'analyze':True},{'execution_performed':True},{'row_count':999},{'rows':[[1,2,3,4]]}):
            with self.assertRaises(NaviError):analyze_explain({**r,**change})

    def test_stats_denominator_and_nearest_rank(self):
        rows=[('succeeded',10),('succeeded',30),('failed',50),('denied',70),
              ('cancelled',3),('started',None),('unknown',999)]
        h={'profile':'local-audit/0.1-draft','events':[{'operation':'query.read','status':s,'elapsed_ms':ms,'private':'omit'} for s,ms in rows]}
        d=history_stats(h)
        self.assertEqual(d['completed_classified_attempts'],4)
        self.assertEqual(d['success_rate_percent'],50.0)
        self.assertEqual(d['classified_attempt_latency'],{'sample_count':4,'mean_ms':40.0,'p95_ms':70,'max_ms':70})
        self.assertEqual(d['successful_latency']['sample_count'],2)
        self.assertNotIn('private',str(d))
        empty=history_stats(self.store.history())
        self.assertIsNone(empty['success_rate_percent'])
        self.assertIsNone(empty['successful_latency']['p95_ms'])

    def test_policy_timeout_and_unknown_not_repaired(self):
        for code in ('SQL_DENIED','OBJECT_NOT_FOUND','QUERY_TIMEOUT','SOURCE_UNAVAILABLE','RESULT_LIMIT','INVALID_ARGUMENT'):
            prior=self.failure(code)
            self.model.reset_mock()
            self.assertFalse(repair_eligible(prior))
            self.assertIs(self.repair(prior,'REPLAN\nEXECUTE\n'),prior)
            self.model.complete.assert_not_called()
        prior=self.failure();prior['executed']=False
        self.assertFalse(repair_eligible(prior))

    def test_mismatched_request_id_not_repaired(self):
        prior=self.failure()
        prior['response']['request_id']='different'
        self.assertFalse(repair_eligible(prior))

    def test_replan_requires_consent_and_terminal(self):
        prior=self.failure()
        self.model.reset_mock()
        with self.assertRaises(NaviError):
            repair_once(self.agent,prior,'synthetic question',['orders'],io.StringIO('REPLAN\n'),io.StringIO(),allow_metadata_to_model=True)
        with self.assertRaises(NaviError):
            repair_once(self.agent,prior,'synthetic question',['orders'],Terminal('REPLAN\n'),io.StringIO())
        self.model.complete.assert_not_called()

    def test_replan_no_automatic_execution(self):
        prior=self.failure()
        self.model.reset_mock()
        self.model.complete.return_value={**PLAN,'columns':['amount']}
        with patch.object(self.core.adapter,'query',side_effect=AssertionError('no automatic query')):
            r=self.repair(prior,'REPLAN\nNO\n')
        self.assertEqual(r['status'],'cancelled')
        self.assertEqual(r['repair']['attempts'],1)
        self.model.complete.assert_called_once()
        payload=self.model.complete.call_args.args[1]
        self.assertEqual(payload['diagnostic']['previous_error_code'],'QUERY_FAILED')
        self.assertNotIn('secret backend message',str(payload))
        self.assertNotIn('SELECT id',str(payload))
        self.assertNotIn('parameters',payload)
        self.assertEqual(self.store.history(1)['events'][0]['review'],'cancelled')

    def test_unchanged_repair_not_executed(self):
        prior=self.failure()
        with patch.object(self.core.adapter,'query',side_effect=AssertionError('same plan must not execute')):
            r=self.repair(prior,'REPLAN\nEXECUTE\n')
        self.assertEqual(r['repair']['status'],'unchanged')

    def test_second_review_executes_only_once(self):
        prior=self.failure()
        self.model.reset_mock()
        self.model.complete.return_value={**PLAN,'columns':['amount']}
        with patch.object(self.core.adapter,'query',wraps=self.core.adapter.query) as query:
            r=self.repair(prior,'REPLAN\nEXECUTE\n')
            query.assert_called_once()
        self.assertEqual(r['status'],'executed')
        self.assertEqual(r['response']['result']['rows'],[[12000],[8000]])
        self.model.complete.assert_called_once()
        self.assertEqual(self.store.history(1)['events'][0]['review'],'confirmed')

    def test_second_failure_does_not_loop(self):
        prior=self.failure()
        self.model.reset_mock()
        self.model.complete.return_value={**PLAN,'columns':['amount']}
        with patch.object(self.core.adapter,'query',side_effect=NaviError('QUERY_FAILED','test failure')) as query:
            r=self.repair(prior,'REPLAN\nEXECUTE\nREPLAN\nEXECUTE\n')
            query.assert_called_once()
        self.assertEqual(r['status'],'execution_failed')
        self.model.complete.assert_called_once()

    def test_cli_diagnose_stats_plan_analysis(self):
        def run(*args):
            return subprocess.run([sys.executable,'-m','dbnavi',*map(str,args)],cwd=ROOT,
                                  capture_output=True,text=True,timeout=15)
        d=run('diagnose','SQL_DENIED')
        self.assertEqual(d.returncode,0,d.stderr)
        self.assertFalse(json.loads(d.stdout)['one_shot_replan_candidate'])
        stats=run('stats','--audit-db',self.audit)
        self.assertEqual(stats.returncode,0,stats.stderr)
        self.assertEqual(json.loads(stats.stdout)['event_count'],0)
        req=json.loads((ROOT/'spec/extensions/query-explain/sqlite.example.json').read_text())
        response=self.root/'plan.json'
        response.write_text(json.dumps(self.service.call(req)))
        p=run('analyze-plan','--response',response)
        self.assertEqual(p.returncode,0,p.stderr)
        self.assertFalse(json.loads(p.stdout)['actual_runtime_measured'])
