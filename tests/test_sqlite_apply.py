import copy
from contextlib import closing
import io
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from dbnavi.change_plan import ChangePlanService,ChangePolicy
from dbnavi.change_review import ChangeReviewService,ChangeReviewStore,init_change_store,reference
from dbnavi.core import NaviError,Service,SQLiteAdapter,VERSION
from dbnavi.metadata import ContextService
from dbnavi.sqlite_apply import SandboxPolicy,init_write_demo,apply_change,apply_status

ROOT=Path(__file__).resolve().parents[1]
KEY='47a0a450-5e83-4f93-961d-0754f72b7bad'
EXT=ROOT/'spec/extensions/sqlite-local-apply'

class Terminal(io.StringIO):
    def isatty(self):return True

class ApplyTests(unittest.TestCase):
    def setUp(self):
        td=tempfile.TemporaryDirectory();self.addCleanup(td.cleanup)
        self.root=Path(td.name)
        self.path=self.root/'write.sqlite';init_write_demo(self.path)
        self.state=self.root/'state.sqlite';init_change_store(self.state)
        self.store=ChangeReviewStore(self.state)
        self.policy=SandboxPolicy.load(ROOT/'examples/write-sandbox-policy.example.json',KEY)
        self.planning=ChangePolicy.load(ROOT/'examples/change-policy.write-demo.example.json',KEY)
        self.core=Service(SQLiteAdapter(self.path,['write_items']))
        self.planner=ChangePlanService(ContextService(self.core,KEY),self.planning)
        self.review=ChangeReviewService(self.planner,self.store,self.policy.bind(self.path))
        self.params=json.loads((EXT/'plan.example.json').read_text())['params']

    def call(self,method,params,review=None):
        r=(review or self.review).call({'version':VERSION,'request_id':'write-test','method':method,'params':params})
        self.assertTrue(r['ok'],r)
        return r['result']

    def draft(self,params=None):
        return self.call('change.plan',params or self.params)

    def approve(self,params=None):
        d=self.draft(params)
        self.assertEqual(self.call('change.preview',{'draft':d})['state'],'PREVIEWED')
        self.assertEqual(self.call('change.request_approval',reference(d))['state'],'APPROVAL_PENDING')
        self.assertEqual(self.review.review(d,Terminal('APPROVE\n'),io.StringIO())['state'],'APPROVED')
        return d

    def apply(self,d,answer='APPLY\n',enabled=True):
        return apply_change(self.review,d,self.policy,self.path,{'write_items'},Terminal(answer),io.StringIO(),enabled=enabled)

    def status(self,d):
        return apply_status(self.review,d,self.policy,self.path)

    def rows(self):
        with closing(sqlite3.connect(self.path)) as c:
            return c.execute('SELECT id,label,amount FROM write_items ORDER BY id').fetchall()

    def test_commit_one_row_and_durable_replay_denial(self):
        import jsonschema
        d=self.approve()
        r=self.apply(d)
        self.assertEqual(r['apply_state'],'APPLIED')
        self.assertEqual(r['affected_rows'],1)
        self.assertEqual(self.rows(),[(1,'Demo A',15000),(2,'Demo B',8000)])
        status=self.status(d)
        self.assertEqual(status['apply_state'],'APPLIED')
        self.assertEqual(status['attempt_id'],r['attempt_id'])
        self.assertIsNotNone(status['finished_at'])
        jsonschema.validate(status,json.loads((EXT/'status.schema.json').read_text()))
        with self.assertRaises(NaviError):self.apply(d)
        self.assertNotIn(b'Demo A',self.state.read_bytes())

    def test_opt_in_cancel_and_no_unapproved_write(self):
        d=self.draft()
        with self.assertRaises(NaviError):self.apply(d)
        d=self.approve()
        with self.assertRaises(NaviError):self.apply(d,enabled=False)
        with self.assertRaises(NaviError):
            apply_change(self.review,d,self.policy,self.path,{'write_items'},io.StringIO('APPLY\n'),io.StringIO(),enabled=True)
        self.assertEqual(self.apply(d,'no\n')['apply_state'],'CANCELLED')
        self.assertEqual(self.status(d)['apply_state'],'READY')
        self.assertEqual(self.rows()[0][2],12000)

    def test_old_value_drift_under_lock(self):
        d=self.approve()
        with closing(sqlite3.connect(self.path)) as c,c:c.execute('UPDATE write_items SET amount=13000 WHERE id=1')
        r=self.apply(d)
        self.assertEqual(r['apply_state'],'ROLLED_BACK')
        self.assertEqual(self.rows()[0][2],13000)
        with self.assertRaises(NaviError):self.apply(d)

    def test_constraint_failure_rolls_back(self):
        p=copy.deepcopy(self.params)
        p['new_values']['amount']['value']='-1'
        r=self.apply(self.approve(p))
        self.assertEqual(r['apply_state'],'ROLLED_BACK')
        self.assertEqual(r['outcome_code'],'CONSTRAINT_OR_QUERY_FAILED')
        self.assertEqual(self.rows()[0][2],12000)

    def test_duplicate_label_rolls_back_all_columns(self):
        p=copy.deepcopy(self.params)
        p['expected_old']['label']={'type':'text','value':'Demo A'}
        p['new_values']['label']={'type':'text','value':'Demo B'}
        r=self.apply(self.approve(p))
        self.assertEqual(r['apply_state'],'ROLLED_BACK')
        self.assertEqual(self.rows()[0],(1,'Demo A',12000))

    def test_other_source_and_unbound_review_denied(self):
        d=self.approve()
        other=self.root/'other.sqlite';init_write_demo(other)
        with self.assertRaises(NaviError):
            apply_change(self.review,d,self.policy,other,{'write_items'},Terminal('APPLY\n'),io.StringIO(),enabled=True)
        ordinary=ChangeReviewService(self.planner,self.store)
        r=ordinary.call({'version':VERSION,'request_id':'x','method':'change.status','params':reference(d)})
        self.assertFalse(r['ok'])
        self.assertEqual(self.rows()[0][2],12000)

    def test_added_trigger_rejected(self):
        d=self.approve()
        with closing(sqlite3.connect(self.path)) as c,c:
            c.execute('CREATE TRIGGER extra AFTER UPDATE ON write_items BEGIN SELECT 1; END')
        with self.assertRaises(NaviError):self.apply(d)
        self.assertEqual(self.rows()[0][2],12000)

    def test_receipt_failure_after_commit_no_replay(self):
        d=self.approve()
        with patch.object(self.store,'finish_apply',side_effect=NaviError('SOURCE_UNAVAILABLE','test')):
            r=self.apply(d)
        self.assertEqual(r['apply_state'],'COMMIT_UNKNOWN')
        self.assertEqual(self.rows()[0][2],15000)
        self.assertEqual(self.status(d)['apply_state'],'APPLYING')
        with self.assertRaises(NaviError):self.apply(d)

    def test_reserved_attempt_cannot_be_reused(self):
        d=self.approve()
        self.store.reserve_apply(reference(d),KEY,self.review.policy,self.review.binding)
        with self.assertRaises(NaviError):self.apply(d)
        self.assertEqual(self.rows()[0][2],12000)
        self.assertEqual(self.status(d)['apply_state'],'APPLYING')

    def test_expiry_and_default_read_policy(self):
        d=self.approve()
        with patch('dbnavi.change_review.now',return_value=d['plan']['expires_at']):
            with self.assertRaises(NaviError):self.apply(d)
        self.assertEqual(self.rows()[0][2],12000)
        response=self.review.call({'version':VERSION,'request_id':'x','method':'change.apply','params':reference(d)})
        self.assertEqual(response['error']['code'],'METHOD_UNSUPPORTED')
        response=self.core.call({'version':VERSION,'request_id':'x','method':'query.read','params':{'sql':'UPDATE write_items SET amount=0'}})
        self.assertEqual(response['error']['code'],'SQL_DENIED')
