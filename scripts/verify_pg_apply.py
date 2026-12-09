"""Actual PostgreSQL synthetic-only transaction and permission tests in CI."""
from contextlib import closing
import copy
import io
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from dbnavi.change_plan import ChangePlanService,ChangePolicy
from dbnavi.change_review import ChangeReviewService,ChangeReviewStore,init_change_store,reference
from dbnavi.core import VERSION,NaviError
from dbnavi.metadata import ContextService
from dbnavi.postgres_apply import PostgresSandboxPolicy,apply_change,apply_status,reconcile_change
from dbnavi.wire import JdbcService

ROOT=Path(__file__).resolve().parents[1]
KEY='47a0a450-5e83-4f93-961d-0754f72b7bad'
EXT=ROOT/'spec/extensions/postgres-local-apply'

class Terminal(io.StringIO):
    def isatty(self):return True

class PgApplyTests(unittest.TestCase):
    def setUp(self):
        td=tempfile.TemporaryDirectory();self.addCleanup(td.cleanup)
        env=patch.dict(os.environ,{'DBNAVI_DB_SCHEMA':'dbnavi_write_demo','DBNAVI_ALLOWED_TABLES':'write_items'})
        env.start();self.addCleanup(env.stop)
        self.path=Path(td.name)/'review.sqlite';init_change_store(self.path)
        self.jdbc=JdbcService(ROOT/'java-core/build/dbnavi-wire.jar',os.environ['PGJDBC_JAR'])
        self.policy=PostgresSandboxPolicy.load(ROOT/'examples/postgres-write-sandbox-policy.example.json',KEY,self.jdbc)
        self.planning=ChangePolicy.load(ROOT/'examples/change-policy.postgres-write-demo.example.json',KEY)
        self.review=ChangeReviewService(ChangePlanService(ContextService(self.jdbc,KEY),self.planning),
                                        ChangeReviewStore(self.path),self.policy.bind())
        self.params=json.loads((EXT/'plan.example.json').read_text())['params']
        self.psql('UPDATE dbnavi_write_demo.write_items SET amount=12000 WHERE id=1')
    def psql(self,sql,writer=True,ok=True):
        user=os.environ['DBNAVI_WRITE_DB_USER' if writer else 'DBNAVI_DB_USER']
        env={**os.environ,'PGPASSWORD':os.environ['DBNAVI_WRITE_DB_PASSWORD' if writer else 'DBNAVI_DB_PASSWORD']}
        r=subprocess.run(['psql','-X','-h','127.0.0.1','-U',user,'-d','dbnavi_test','-v','ON_ERROR_STOP=1',
                          '-c','BEGIN READ WRITE; '+sql+'; COMMIT;'],env=env,capture_output=True,text=True,timeout=15)
        self.assertEqual(r.returncode==0,ok,r.stderr)
        return r
    def call(self,method,params):
        r=self.review.call({'version':VERSION,'request_id':'pg-write-test','method':method,'params':params})
        self.assertTrue(r['ok'],r);return r['result']
    def approve(self,params=None):
        d=self.call('change.plan',params or self.params)
        self.assertEqual(self.call('change.preview',{'draft':d})['state'],'PREVIEWED')
        self.assertEqual(self.call('change.request_approval',reference(d))['state'],'APPROVAL_PENDING')
        self.assertEqual(self.review.review(d,Terminal('APPROVE\n'),io.StringIO())['state'],'APPROVED')
        return d
    def apply(self,d,answer='APPLY\n'):
        return apply_change(self.review,d,self.policy,Terminal(answer),io.StringIO(),enabled=True)
    def amounts(self):
        return self.call('query.read',{'sql':'SELECT id,amount FROM write_items ORDER BY id'})['rows']
    def test_commit_and_replay(self):
        import jsonschema
        d=self.approve();r=self.apply(d)
        self.assertEqual(r['apply_state'],'APPLIED',r)
        self.assertEqual(self.amounts(),[[1,15000],[2,8000]])
        status=apply_status(self.review,d,self.policy)
        self.assertEqual(status,r)
        self.assertEqual(reconcile_change(self.review,d,self.policy)['evidence'],'MATCHED')
        jsonschema.validate(r,json.loads((EXT/'status.schema.json').read_text()))
        with self.assertRaises(NaviError):self.apply(d)
    def test_constraint_rollback(self):
        p=copy.deepcopy(self.params);p['new_values']['amount']['value']='-1'
        d=self.approve(p)
        r=self.apply(d)
        self.assertEqual(r['apply_state'],'ROLLED_BACK',r)
        self.assertEqual(reconcile_change(self.review,d,self.policy)['evidence'],'ABSENT')
        self.assertEqual(r['outcome_code'],'CONSTRAINT_OR_QUERY_FAILED')
        self.assertEqual(self.amounts(),[[1,12000],[2,8000]])
    def test_drift_during_confirmation(self):
        d=self.approve();case=self
        class Drift(Terminal):
            def readline(self,*args):
                case.psql('UPDATE dbnavi_write_demo.write_items SET amount=13000 WHERE id=1')
                return super().readline(*args)
        r=apply_change(self.review,d,self.policy,Drift('APPLY\n'),io.StringIO(),enabled=True)
        self.assertEqual(r['apply_state'],'ROLLED_BACK',r)
        self.assertEqual(r['outcome_code'],'STALE_OR_DENIED')
        self.assertEqual(self.amounts(),[[1,13000],[2,8000]])
    def test_native_roles_and_read_contract(self):
        self.psql('UPDATE dbnavi_write_demo.write_items SET amount=0 WHERE id=1',writer=False,ok=False)
        self.psql('DELETE FROM dbnavi_write_demo.write_items WHERE id=1',ok=False)
        self.psql('INSERT INTO dbnavi_write_demo.write_items VALUES (9,\'test\',1)',ok=False)
        self.psql('UPDATE dbnavi_demo.customers SET name=\'denied\' WHERE id=1',ok=False)
        self.psql('CREATE TABLE dbnavi_write_demo.denied (id int)',ok=False)
        self.psql("UPDATE dbnavi_write_demo.dbnavi_write_receipts SET plan_digest='denied'",ok=False)
        self.psql('DELETE FROM dbnavi_write_demo.dbnavi_write_receipts',ok=False)
        self.psql('TRUNCATE dbnavi_write_demo.dbnavi_write_receipts',ok=False)
        self.psql("INSERT INTO dbnavi_write_demo.dbnavi_write_receipts VALUES ('a','b','c','d','e')",writer=False,ok=False)
        r=self.review.call({'version':VERSION,'request_id':'x','method':'query.read',
                            'params':{'sql':'UPDATE write_items SET amount=0'}})
        self.assertEqual(r['error']['code'],'SQL_DENIED')
    def test_explicit_confirmation_and_unknown_receipt(self):
        d=self.approve()
        self.assertEqual(self.apply(d,'NO\n')['apply_state'],'CANCELLED')
        self.assertEqual(self.amounts(),[[1,12000],[2,8000]])
        with patch.object(self.review.store,'finish_apply',side_effect=NaviError('SOURCE_UNAVAILABLE','test')):
            r=self.apply(d)
        self.assertEqual(r['apply_state'],'COMMIT_UNKNOWN',r)
        self.assertEqual(self.amounts(),[[1,15000],[2,8000]])
        self.assertEqual(apply_status(self.review,d,self.policy)['apply_state'],'APPLYING')
        # Evidence lookup uses reader credentials only.
        with patch.dict(os.environ,{'DBNAVI_WRITE_DB_PASSWORD':'unusable'}):
            recovered=reconcile_change(self.review,d,self.policy)
        self.assertTrue(recovered['reconciled'])
        self.assertEqual(recovered['status']['apply_state'],'APPLIED')
        self.assertEqual(recovered['status']['outcome_code'],'RECONCILED_COMMIT')
        self.assertFalse(reconcile_change(self.review,d,self.policy)['reconciled'])
        with self.assertRaises(NaviError):self.apply(d)
    def test_writer_credentials_required(self):
        d=self.approve()
        with patch.dict(os.environ,{'DBNAVI_WRITE_DB_USER':'dbnavi_reader'}):
            r=self.apply(d)
        self.assertEqual(r['apply_state'],'ROLLED_BACK',r)
        self.assertEqual(self.amounts(),[[1,12000],[2,8000]])

    def test_missing_receipt_keeps_unknown_even_if_row_matches(self):
        d=self.approve()
        self.review.store.reserve_apply(reference(d),KEY,self.review.policy,self.review.binding)
        self.psql('UPDATE dbnavi_write_demo.write_items SET amount=15000 WHERE id=1')
        r=reconcile_change(self.review,d,self.policy)
        self.assertEqual(r['evidence'],'ABSENT')
        self.assertEqual(r['status']['apply_state'],'APPLYING')
        self.assertFalse(r['reconciled'])

    def test_receipt_uniqueness_failure_rolls_back_update(self):
        from uuid import uuid4
        d=self.approve()
        vals=(d['plan']['plan_id'],str(uuid4()),d['plan_digest'],*self.review.binding)
        # All values are generated UUIDs/hex digests in a disposable CI fixture.
        self.psql("INSERT INTO dbnavi_write_demo.dbnavi_write_receipts VALUES ("+
                  ",".join("'"+v+"'" for v in vals)+")")
        r=self.apply(d)
        self.assertEqual(r['apply_state'],'ROLLED_BACK',r)
        self.assertEqual(self.amounts(),[[1,12000],[2,8000]])
        self.assertEqual(reconcile_change(self.review,d,self.policy)['evidence'],'MISMATCH')

    def test_ai_candidate_separate_review_and_apply(self):
        from unittest.mock import Mock
        from dbnavi.change_agent import ChangeAgent
        import jsonschema
        model=Mock()
        model.complete.return_value={'kind':'update','keys':self.params['keys'],
            'expected_old':self.params['expected_old'],'new_values':self.params['new_values']}
        agent=ChangeAgent(self.review.planner,self.policy,model)
        with patch.dict(os.environ,{'DBNAVI_WRITE_DB_PASSWORD':'unusable'}):
            result=agent.propose('id 1 amount 12000 to 15000',allow_metadata_to_model=True)
        jsonschema.validate(result,json.loads((ROOT/'spec/extensions/ai-change-agent/result.schema.json').read_text()))
        self.assertFalse(result['registered'])
        self.assertEqual(self.review.store.write_history()['events'],[])
        self.assertEqual(self.amounts(),[[1,12000],[2,8000]])
        payload=model.complete.call_args.args[1]
        self.assertEqual([c['name'] for c in payload['context']['update_columns']],['amount'])
        self.assertNotIn(KEY,json.dumps(payload))
        d=self.review.call(result['request'])['result']
        self.assertEqual(self.call('change.preview',{'draft':d})['state'],'PREVIEWED')
        self.assertEqual(self.call('change.request_approval',reference(d))['state'],'APPROVAL_PENDING')
        with self.assertRaises(NaviError):self.apply(d)
        self.assertEqual(self.review.review(d,Terminal('APPROVE\n'),io.StringIO())['state'],'APPROVED')
        self.assertEqual(self.amounts(),[[1,12000],[2,8000]])
        self.assertEqual(self.apply(d)['apply_state'],'APPLIED')
        self.assertEqual(self.amounts(),[[1,15000],[2,8000]])
        self.assertEqual(reconcile_change(self.review,d,self.policy)['evidence'],'MATCHED')

if __name__=='__main__':
    unittest.main(verbosity=2)
