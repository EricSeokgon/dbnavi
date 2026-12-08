import copy
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch
from dbnavi.agent import QueryAgent, compile_plan, review_execute, build_context
from dbnavi.cli import init_demo
from dbnavi.core import Service, SQLiteAdapter, NaviError
from dbnavi.glossary import Glossary, GlossaryService
from dbnavi.metadata import ContextService

ROOT=Path(__file__).resolve().parents[1]
KEY='47a0a450-5e83-4f93-961d-0754f72b7bad'
PLAN={'kind':'select','table':'orders','columns':['id','amount'],
      'filters':[{'column':'customer_id','op':'=','value':1}],
      'order_by':{'column':'id','direction':'asc'},'reason':'조회 계획'}

class Terminal(io.StringIO):
    def isatty(self):
        return True

class AgentTests(unittest.TestCase):
    def setUp(self):
        td=tempfile.TemporaryDirectory();self.addCleanup(td.cleanup)
        path=Path(td.name)/'demo.sqlite';init_demo(path)
        self.core=Service(SQLiteAdapter(path,['customers','orders']))
        ctx=ContextService(self.core,KEY)
        self.service=GlossaryService(ctx,Glossary.load(ROOT/'examples/glossary.sqlite.example.json',KEY))
        self.model=Mock()
        self.model.complete.return_value=copy.deepcopy(PLAN)
        self.agent=QueryAgent(self.service,self.model)

    def plan(self,**kwargs):
        return self.agent.plan('고객 1의 주문금액',allow_metadata_to_model=True,**kwargs)

    def test_default_no_consent(self):
        with self.assertRaises(NaviError):
            self.agent.plan('test')
        self.model.complete.assert_not_called()

    def test_plan_only_and_context(self):
        with patch.object(self.core.adapter,'query',side_effect=AssertionError('row access during planning')):
            p=self.plan(tables=['orders'])
        self.assertFalse(p['executed'])
        self.assertEqual(p['request']['params']['sql'],'SELECT id, amount FROM orders WHERE customer_id = ? ORDER BY id ASC')
        self.assertEqual(p['request']['params']['parameters'],[1])
        payload=self.model.complete.call_args.args[1]
        self.assertEqual([x['table'] for x in payload['context']['tables']],['orders'])
        self.assertNotIn('private_notes',str(payload))
        self.assertNotIn('Demo A',str(payload))
        self.assertNotIn('demo-data-steward',str(payload))
        self.assertIn('주문금액',str(payload))
        self.assertEqual(payload['context']['tables'][0]['relations'],[])

    def test_compiler_binds_injection_as_value(self):
        plan=copy.deepcopy(PLAN)
        plan['filters'][0]['value']="1'; DELETE FROM orders; --"
        p=compile_plan(plan,build_context(self.service,['orders']))
        self.assertNotIn('DELETE',p['request']['params']['sql'])
        self.assertEqual(p['request']['params']['parameters'],[plan['filters'][0]['value']])

    def test_model_output_rejected(self):
        cases=[
            {**PLAN,'sql':'DELETE FROM orders'},
            {**PLAN,'table':'private_notes'},
            {**PLAN,'table':'orders;DELETE'},
            {**PLAN,'columns':['*']},
            {**PLAN,'columns':['missing']},
            {**PLAN,'columns':['amount','amount']},
            {**PLAN,'columns':[]},
            {**PLAN,'kind':'update'},
            {**PLAN,'filters':[{'column':'id','op':'OR','value':1}]},
            {**PLAN,'filters':[{'column':'id','op':'=','value':None}]},
            {**PLAN,'filters':[{'column':'id','op':'=','value':{'raw':'1'}}]},
            {**PLAN,'filters':[{'column':'id','op':'=','value':2**64}]},
            {**PLAN,'order_by':{'column':'id','direction':'DESC;DELETE'}},
        ]
        for value in cases:
            self.model.complete.return_value=value
            with self.subTest(value=value),self.assertRaises(NaviError) as cm:
                self.plan(tables=['orders'])
            self.assertEqual(cm.exception.code,'QUERY_FAILED')

    def test_clarification(self):
        self.model.complete.return_value={'kind':'clarify','reason':'집계는 현재 미지원'}
        p=self.plan()
        self.assertEqual(p['status'],'clarification_required')
        self.assertNotIn('request',p)

    def test_count_and_row_bounds(self):
        self.model.complete.return_value={'kind':'count','table':'orders','columns':[],'filters':[],'order_by':None,'reason':'건수'}
        p=self.plan(max_rows=3,timeout_ms=2000)
        self.assertEqual(p['request']['params'],{'sql':'SELECT COUNT(*) FROM orders','parameters':[],'max_rows':3,'timeout_ms':2000})

    def test_invisible_and_bad_limits_before_model(self):
        for kwargs in ({'tables':['private_notes']},{'tables':['orders','orders']},{'max_rows':1001},{'timeout_ms':0}):
            with self.assertRaises(NaviError):
                self.plan(**kwargs)
        self.model.complete.assert_not_called()

    def test_review_exact_request_and_run_once(self):
        proposal=self.plan()
        stream=io.StringIO()
        with patch.object(self.service,'call',wraps=self.service.call) as call:
            r=review_execute(self.service,proposal,Terminal('EXECUTE\n'),stream)
            call.assert_called_once_with(proposal['request'])
        self.assertEqual(r['status'],'executed')
        self.assertEqual(r['response']['result']['rows'],[[1,12000],[2,8000]])
        self.assertIn(proposal['request']['params']['sql'],stream.getvalue())

    def test_cancel_and_noninteractive_no_queries(self):
        p=self.plan()
        with patch.object(self.service,'call') as call:
            self.assertEqual(review_execute(self.service,p,Terminal('no\n'),io.StringIO())['status'],'cancelled')
            with self.assertRaises(NaviError):
                review_execute(self.service,p,io.StringIO('EXECUTE\n'),io.StringIO())
            call.assert_not_called()

    def test_execute_rechecks_backend_policy(self):
        p=self.plan()
        self.core.adapter.allowed=frozenset({'customers'})
        r=review_execute(self.service,p,Terminal('EXECUTE\n'),io.StringIO())
        self.assertEqual(r['status'],'execution_failed')
        self.assertEqual(r['response']['error']['code'],'SQL_DENIED')

    def test_schema_fixture(self):
        import jsonschema
        ext=ROOT/'spec/extensions/query-agent'
        schema=json.loads((ext/'plan.schema.json').read_text())
        jsonschema.validate(json.loads((ext/'plan.example.json').read_text()),schema)
        jsonschema.validate(PLAN,schema)

    def test_backend_failure_no_model(self):
        with patch.object(self.service,'call',return_value={'ok':False,'error':{'code':'SOURCE_UNAVAILABLE','message':'secret backend'}}):
            with self.assertRaises(NaviError) as cm:
                self.plan()
            self.assertNotIn('secret',str(cm.exception))
        self.model.complete.assert_not_called()
