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
from dbnavi.sqlite_apply import SandboxPolicy,init_write_demo,apply_change,apply_status,reconcile_change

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
        self.assertEqual(r['started_at'],status['started_at'])
        self.assertEqual(r['finished_at'],status['finished_at'])
        jsonschema.validate(r,json.loads((EXT/'status.schema.json').read_text()))
        jsonschema.validate(status,json.loads((EXT/'status.schema.json').read_text()))
        with self.assertRaises(NaviError):self.apply(d)
        self.assertNotIn(b'Demo A',self.state.read_bytes())
        self.assertEqual(reconcile_change(self.review,d,self.policy,self.path)['evidence'],'MATCHED')
        with closing(sqlite3.connect(self.path)) as c:
            receipt=c.execute('SELECT plan_id,attempt_id,plan_digest FROM dbnavi_write_receipts').fetchone()
        self.assertEqual(receipt,(d['plan']['plan_id'],r['attempt_id'],d['plan_digest']))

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
        recovered=reconcile_change(self.review,d,self.policy,self.path)
        self.assertTrue(recovered['reconciled'])
        self.assertEqual(recovered['status']['apply_state'],'APPLIED')
        self.assertEqual(recovered['status']['outcome_code'],'RECONCILED_COMMIT')
        self.assertFalse(reconcile_change(self.review,d,self.policy,self.path)['reconciled'])
        self.assertEqual(self.rows()[0][2],15000)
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

    def test_cli_full_workflow_and_terminal_gate(self):
        from dbnavi.cli import main
        import sys
        def cli(*args,answer=None):
            stdout=io.StringIO();stderr=io.StringIO()
            stdin=Terminal(answer) if answer is not None else io.StringIO()
            with patch.object(sys,'stdout',stdout),patch.object(sys,'stderr',stderr),patch.object(sys,'stdin',stdin):
                rc=main([str(x) for x in args])
            return rc,json.loads(stdout.getvalue()) if stdout.getvalue().strip() else None
        source=self.root/'cli-write.sqlite';state=self.root/'cli-state.sqlite'
        self.assertEqual(cli('init-write-demo','--db',source)[0],0)
        self.assertEqual(cli('init-change-store','--change-state-db',state)[0],0)
        common=['--db',source,'--allow-table','write_items','--source-key',KEY,
                '--change-policy',ROOT/'examples/change-policy.write-demo.example.json',
                '--write-policy',ROOT/'examples/write-sandbox-policy.example.json',
                '--change-state-db',state]
        rc,r=cli('call',*common,'--request',EXT/'plan.example.json')
        self.assertEqual(rc,0,r)
        saved=self.root/'draft.json';saved.write_text(json.dumps(r))
        d=r['result']
        req=self.root/'request.json'
        for method,params,want in [
            ('change.preview',{'draft':d},'PREVIEWED'),
            ('change.request_approval',reference(d),'APPROVAL_PENDING')]:
            req.write_text(json.dumps({'version':VERSION,'request_id':'cli-test','method':method,'params':params}))
            rc,r=cli('call',*common,'--request',req)
            self.assertEqual(rc,0,r)
            self.assertEqual(r['result']['state'],want)
        rc,r=cli('review-change',*common,'--draft',saved,answer='APPROVE\n')
        self.assertEqual(rc,0,r);self.assertEqual(r['state'],'APPROVED')
        self.assertNotEqual(cli('apply-change',*common,'--draft',saved,'--enable-sandbox-write')[0],0)
        rc,r=cli('apply-change',*common,'--draft',saved,'--enable-sandbox-write',answer='APPLY\n')
        self.assertEqual(rc,0,r);self.assertEqual(r['apply_state'],'APPLIED')
        rc,s=cli('apply-status',*common,'--draft',saved)
        self.assertEqual(rc,0,s);self.assertEqual(s['attempt_id'],r['attempt_id'])
        self.assertEqual(s['finished_at'],r['finished_at'])
        with closing(sqlite3.connect(source)) as c:
            self.assertEqual(c.execute('SELECT amount FROM write_items ORDER BY id').fetchall(),[(15000,),(8000,)])

    def test_change_during_final_confirmation(self):
        d=self.approve()
        test=self
        class Drift(Terminal):
            def readline(self,*args):
                with closing(sqlite3.connect(test.path)) as c,c:
                    c.execute('UPDATE write_items SET amount=13500 WHERE id=1')
                return super().readline(*args)
        r=apply_change(self.review,d,self.policy,self.path,{'write_items'},Drift('APPLY\n'),
                       io.StringIO(),enabled=True)
        self.assertEqual(r['apply_state'],'ROLLED_BACK')
        self.assertEqual(self.rows()[0][2],13500)


    def test_missing_receipt_does_not_infer_commit_or_rollback(self):
        d=self.approve()
        self.store.reserve_apply(reference(d),KEY,self.review.policy,self.review.binding)
        # An unrelated operator writes the same amount. It is not our receipt.
        with closing(sqlite3.connect(self.path)) as c,c:
            c.execute('UPDATE write_items SET amount=15000 WHERE id=1')
        r=reconcile_change(self.review,d,self.policy,self.path)
        self.assertEqual(r['evidence'],'ABSENT')
        self.assertEqual(r['status']['apply_state'],'APPLYING')
        self.assertFalse(r['reconciled'])
        self.assertFalse(r['source_write_performed'])

    def test_unique_receipt_conflict_rolls_back_business_update(self):
        d=self.approve()
        from uuid import uuid4
        with closing(sqlite3.connect(self.path)) as c,c:
            c.execute('INSERT INTO dbnavi_write_receipts VALUES(?,?,?,?,?)',
                      (d['plan']['plan_id'],str(uuid4()),d['plan_digest'],*self.review.binding))
        r=self.apply(d)
        self.assertEqual(r['apply_state'],'ROLLED_BACK')
        self.assertEqual(self.rows()[0][2],12000)
        self.assertEqual(reconcile_change(self.review,d,self.policy,self.path)['evidence'],'MISMATCH')
        with closing(sqlite3.connect(self.path)) as c:
            self.assertEqual(c.execute('SELECT count(*) FROM dbnavi_write_receipts').fetchone()[0],1)

    def test_rollback_has_no_receipt_and_history_has_no_values(self):
        import jsonschema
        p=copy.deepcopy(self.params);p['new_values']['amount']['value']='-1'
        d=self.approve(p);r=self.apply(d)
        self.assertEqual(r['apply_state'],'ROLLED_BACK')
        with closing(sqlite3.connect(self.path)) as c:
            self.assertEqual(c.execute('SELECT count(*) FROM dbnavi_write_receipts').fetchone()[0],0)
        h=self.store.write_history()
        self.assertEqual(h['events'][0]['apply_state'],'ROLLED_BACK')
        self.assertEqual(h['events'][0]['plan_id'],d['plan']['plan_id'])
        self.assertEqual(h['state_freshness'],'stored_not_revalidated')
        jsonschema.validate(h,json.loads((ROOT/'spec/extensions/write-recovery/history.schema.json').read_text()))
        for secret in ('Demo A','expected_old','new_values','amount'):
            self.assertNotIn(secret,json.dumps(h))
        with self.assertRaises(NaviError):self.store.write_history(101)

    def test_recover_expired_unknown_commit(self):
        from dbnavi.sqlite_apply import _run_locked as actual
        d=self.approve()
        def lose(*args):
            self.assertEqual(actual(*args),('APPLIED','COMMITTED'))
            return 'COMMIT_UNKNOWN','COMMIT_UNKNOWN'
        with patch('dbnavi.sqlite_apply._run_locked',side_effect=lose):
            self.assertEqual(self.apply(d)['apply_state'],'COMMIT_UNKNOWN')
        with patch('dbnavi.change_review.now',return_value=d['plan']['expires_at']):
            r=reconcile_change(self.review,d,self.policy,self.path)
            self.assertEqual(r['status']['review_state'],'EXPIRED')
            self.assertEqual(r['status']['apply_state'],'APPLIED')
        self.assertEqual(self.rows()[0][2],15000)

    def test_recovery_cli_and_old_fixture_rejection(self):
        from dbnavi.cli import main
        import sys
        import jsonschema
        d=self.approve()
        with patch.object(self.store,'finish_apply',side_effect=NaviError('SOURCE_UNAVAILABLE','test')):
            self.assertEqual(self.apply(d)['apply_state'],'COMMIT_UNKNOWN')
        saved=self.root/'saved.json'
        saved.write_text(json.dumps({'ok':True,'result':d}))
        common=['--db',str(self.path),'--allow-table','write_items','--source-key',KEY,
                '--change-policy',str(ROOT/'examples/change-policy.write-demo.example.json'),
                '--write-policy',str(ROOT/'examples/write-sandbox-policy.example.json'),
                '--change-state-db',str(self.state),'--draft',str(saved)]
        out=io.StringIO()
        with patch.object(sys,'stdout',out),patch.object(sys,'stderr',io.StringIO()),patch.object(sys,'stdin',io.StringIO()):
            self.assertEqual(main(['reconcile-change',*common]),0)
        result=json.loads(out.getvalue())
        self.assertEqual(result['status']['apply_state'],'APPLIED')
        jsonschema.validate(result,json.loads((ROOT/'spec/extensions/write-recovery/result.schema.json').read_text()))
        out=io.StringIO()
        with patch.object(sys,'stdout',out):
            self.assertEqual(main(['write-history','--change-state-db',str(self.state)]),0)
        self.assertEqual(json.loads(out.getvalue())['events'][0]['outcome_code'],'RECONCILED_COMMIT')
        with closing(sqlite3.connect(self.path)) as c,c:
            c.execute('PRAGMA user_version=1')
        with self.assertRaises(NaviError):self.policy.bind(self.path)
