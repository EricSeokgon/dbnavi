import copy
from contextlib import closing
import io
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import Mock,patch
from dbnavi.change_agent import ChangeAgent
from dbnavi.change_plan import ChangePlanService,ChangePolicy
from dbnavi.change_review import ChangeReviewService,ChangeReviewStore,init_change_store,reference
from dbnavi.cli import init_demo,main
from dbnavi.core import Service,SQLiteAdapter,NaviError,VERSION
from dbnavi.metadata import ContextService
from dbnavi.sqlite_apply import SandboxPolicy,init_write_demo,apply_change,reconcile_change

ROOT=Path(__file__).resolve().parents[1]
KEY='47a0a450-5e83-4f93-961d-0754f72b7bad'
PLAN={'kind':'update','keys':{'id':{'type':'int64','value':'1'}},
      'expected_old':{'amount':{'type':'int64','value':'12000'}},
      'new_values':{'amount':{'type':'int64','value':'15000'}}}
QUESTION='id 1의 amount를 12000에서 15000으로 변경해줘'

class Terminal(io.StringIO):
    def isatty(self):return True

class ChangeAgentTests(unittest.TestCase):
    def setUp(self):
        td=tempfile.TemporaryDirectory();self.addCleanup(td.cleanup)
        self.root=Path(td.name)
        self.db=self.root/'sandbox.sqlite';init_write_demo(self.db)
        self.core=Service(SQLiteAdapter(self.db,['write_items']))
        self.policy=SandboxPolicy.load(ROOT/'examples/write-sandbox-policy.example.json',KEY)
        self.planning=ChangePolicy.load(ROOT/'examples/change-policy.write-demo.example.json',KEY)
        self.planner=ChangePlanService(ContextService(self.core,KEY),self.planning)
        self.model=Mock();self.model.complete.return_value=copy.deepcopy(PLAN)
        self.agent=ChangeAgent(self.planner,self.policy,self.model,self.db)

    def propose(self,**kwargs):
        return self.agent.propose(QUESTION,allow_metadata_to_model=True,**kwargs)

    def rows(self):
        with closing(sqlite3.connect(self.db)) as c:
            return c.execute('SELECT id,label,amount FROM write_items ORDER BY id').fetchall()

    def test_consent_before_model_or_source(self):
        with patch.object(self.policy,'bind') as bind:
            with self.assertRaises(NaviError):self.agent.propose(QUESTION)
            bind.assert_not_called()
        self.model.complete.assert_not_called()

    def test_no_row_access_no_registration_and_minimal_context(self):
        import jsonschema
        before=self.db.read_bytes()
        with patch.object(self.core.adapter,'query',side_effect=AssertionError('row read forbidden')):
            p=self.propose()
        self.assertEqual(before,self.db.read_bytes())
        self.assertEqual(p['status'],'proposed')
        for key in ('registered','approval_granted','row_state_verified','execution_performed'):
            self.assertFalse(p[key])
        payload=self.model.complete.call_args.args[1]
        self.assertEqual(set(payload),{'question','context'})
        self.assertEqual(payload['context']['table'],'write_items')
        self.assertEqual({c['name'] for c in payload['context']['update_columns']},{'amount','label'})
        for secret in (KEY,'Demo A','source_binding','plan_digest','dbnavi_write_receipts','description'):
            self.assertNotIn(secret,json.dumps(payload))
        jsonschema.validate(p,json.loads((ROOT/'spec/extensions/ai-change-agent/result.schema.json').read_text()))

    def test_clarify_and_invalid_output(self):
        self.model.complete.return_value={'kind':'clarify'}
        p=self.propose();self.assertEqual(p['status'],'clarification_required');self.assertIsNone(p['request'])
        for v in [{**PLAN,'approved':True},{**PLAN,'table':'customers'},{**PLAN,'kind':'delete'},
                  {**PLAN,'keys':{}},{**PLAN,'expected_old':{}},{**PLAN,'new_values':{'id':{'type':'int64','value':'2'}}},
                  {**PLAN,'new_values':{'amount':{'type':'int64','value':'9223372036854775808'}}},
                  {**PLAN,'new_values':{'amount':{'type':'int64','value':'12000'}}},
                  {**PLAN,'new_values':{'amount':{'type':'text','value':'15000'}}},
                  {**PLAN,'sql':'UPDATE write_items SET amount=0'}]:
            with self.subTest(v=v):
                self.model.complete.return_value=v
                with self.assertRaises(NaviError):self.propose()
        self.assertEqual(self.rows()[0][2],12000)

    def test_policy_intersection(self):
        d=json.loads((ROOT/'examples/change-policy.write-demo.example.json').read_text())
        d['rules'][0]['update_columns']=['amount']
        planner=ChangePlanService(self.planner.backend,ChangePolicy(json.dumps(d).encode(),KEY))
        agent=ChangeAgent(planner,self.policy,self.model,self.db)
        p=agent.propose(QUESTION,allow_metadata_to_model=True)
        self.assertEqual(p['status'],'proposed')
        self.assertEqual([x['name'] for x in self.model.complete.call_args.args[1]['context']['update_columns']],['amount'])
        self.model.complete.return_value={'kind':'update','keys':PLAN['keys'],
            'expected_old':{'label':{'type':'text','value':'Demo A'}},
            'new_values':{'label':{'type':'text','value':'changed'}}}
        with self.assertRaises(NaviError):agent.propose(QUESTION,allow_metadata_to_model=True)

    def test_hidden_source_and_schema_drift_fail_closed(self):
        ordinary=self.root/'ordinary.sqlite';init_demo(ordinary)
        agent=ChangeAgent(self.planner,self.policy,self.model,ordinary)
        with self.assertRaises(NaviError):agent.propose(QUESTION,allow_metadata_to_model=True)
        self.model.complete.assert_not_called()
        def drift(*args):
            with closing(sqlite3.connect(self.db)) as c,c:
                c.execute('ALTER TABLE write_items ADD COLUMN extra TEXT')
            return PLAN
        self.model.complete.side_effect=drift
        with self.assertRaises(NaviError):self.propose()

    def test_separate_registration_review_apply_and_receipt(self):
        result=self.propose()
        self.assertEqual(self.rows()[0][2],12000)
        path=self.root/'review.sqlite';init_change_store(path)
        store=ChangeReviewStore(path)
        review=ChangeReviewService(self.planner,store,self.policy.bind(self.db))
        self.assertEqual(store.write_history()['events'],[])
        draft=review.call(result['request'])['result']
        def call(method,params):
            r=review.call({'version':VERSION,'request_id':'test','method':method,'params':params})
            self.assertTrue(r['ok'],r);return r['result']
        self.assertEqual(call('change.status',reference(draft))['state'],'DRAFT')
        self.assertEqual(call('change.preview',{'draft':draft})['state'],'PREVIEWED')
        self.assertEqual(call('change.request_approval',reference(draft))['state'],'APPROVAL_PENDING')
        self.assertEqual(self.rows()[0][2],12000)
        with self.assertRaises(NaviError):
            apply_change(review,draft,self.policy,self.db,{'write_items'},Terminal('APPLY\n'),io.StringIO(),enabled=True)
        self.assertEqual(review.review(draft,Terminal('APPROVE\n'),io.StringIO())['state'],'APPROVED')
        self.assertEqual(self.rows()[0][2],12000)
        r=apply_change(review,draft,self.policy,self.db,{'write_items'},Terminal('APPLY\n'),io.StringIO(),enabled=True)
        self.assertEqual(r['apply_state'],'APPLIED')
        self.assertEqual(self.rows(),[(1,'Demo A',15000),(2,'Demo B',8000)])
        self.assertEqual(reconcile_change(review,draft,self.policy,self.db)['evidence'],'MATCHED')

    def test_wrong_old_value_rejected_in_preview(self):
        self.model.complete.return_value=copy.deepcopy(PLAN)
        self.model.complete.return_value['expected_old']['amount']['value']='11111'
        p=self.propose()
        path=self.root/'review.sqlite';init_change_store(path)
        svc=ChangeReviewService(self.planner,ChangeReviewStore(path),self.policy.bind(self.db))
        draft=svc.call(p['request'])['result']
        r=svc.call({'version':VERSION,'request_id':'test','method':'change.preview','params':{'draft':draft}})
        self.assertEqual(r['result']['state'],'STALE')
        self.assertEqual(r['result']['stale_reason'],'OLD_VALUE_MISMATCH')
        self.assertEqual(self.rows()[0][2],12000)

    def test_cli_proposal_only(self):
        import sys
        args=['propose-change',QUESTION,'--db',str(self.db),'--allow-table','write_items',
              '--source-key',KEY,'--change-policy',str(ROOT/'examples/change-policy.write-demo.example.json'),
              '--write-policy',str(ROOT/'examples/write-sandbox-policy.example.json'),
              '--model','synthetic-model','--allow-metadata-to-model']
        out=io.StringIO()
        with patch('dbnavi.cli.LocalChatModel',return_value=self.model),patch.object(sys,'stdout',out),patch.object(sys,'stderr',io.StringIO()):
            self.assertEqual(main(args),0)
        self.assertFalse(json.loads(out.getvalue())['registered'])
        self.assertEqual(self.rows()[0][2],12000)
        with patch.object(sys,'stderr',io.StringIO()),self.assertRaises(SystemExit):
            main([*args,'--execute'])
