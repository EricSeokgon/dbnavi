import copy
from contextlib import closing
from datetime import datetime, timedelta
import io
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch, Mock

from dbnavi.change_plan import ChangePolicy, ChangePlanService, fingerprint
from dbnavi.change_review import ChangeReviewService, ChangeReviewStore, init_change_store, reference
from dbnavi.cli import init_demo
from dbnavi.core import NaviError, Service, SQLiteAdapter, VERSION
from dbnavi.metadata import ContextService

ROOT=Path(__file__).resolve().parents[1]
EXT=ROOT/'spec/extensions/governed-change-review'
KEY='47a0a450-5e83-4f93-961d-0754f72b7bad'

class Terminal(io.StringIO):
    def isatty(self): return True

class ReviewTests(unittest.TestCase):
    def setUp(self):
        td=tempfile.TemporaryDirectory();self.addCleanup(td.cleanup)
        self.root=Path(td.name)
        self.db=self.root/'demo.sqlite';init_demo(self.db)
        self.state=self.root/'review.sqlite';init_change_store(self.state)
        self.store=ChangeReviewStore(self.state)
        self.core=Service(SQLiteAdapter(self.db,['customers','orders']))
        self.policy=ChangePolicy.load(ROOT/'examples/change-policy.sqlite.example.json',KEY)
        self.planner=ChangePlanService(ContextService(self.core,KEY),self.policy)
        self.service=ChangeReviewService(self.planner,self.store)
        self.req=json.loads((ROOT/'spec/extensions/governed-write-plan/sqlite.example.json').read_text())

    def call(self,method,params,service=None):
        return (service or self.service).call({'version':VERSION,'request_id':'review-test','method':method,'params':params})

    def ok(self,method,params,service=None):
        r=self.call(method,params,service);self.assertTrue(r['ok'],r)
        if method in ('change.preview','change.request_approval','change.status'):
            import jsonschema
            jsonschema.validate(r['result'],json.loads((EXT/'result.schema.json').read_text()))
        return r['result']

    def plan(self,params=None):
        return self.ok('change.plan',params or self.req['params'])

    def preview(self,d):
        return self.ok('change.preview',{'draft':d})

    def pending(self,d):
        self.assertEqual(self.preview(d)['state'],'PREVIEWED')
        return self.ok('change.request_approval',reference(d))

    def update(self,sql,args=()):
        with closing(sqlite3.connect(self.db)) as c,c:
            c.execute(sql,args)

    def test_full_lifecycle_actual_before_value_and_no_mutation(self):
        before=self.db.read_bytes()
        d=self.plan()
        self.assertEqual(self.ok('change.status',reference(d))['state'],'DRAFT')
        p=self.preview(d)
        self.assertTrue(p['row_state_verified'])
        self.assertEqual(p['preview']['changes'],[{'column':'name','before':{'type':'text','value':'Demo A'},
                                                   'after':{'type':'text','value':'Demo A revised'}}])
        self.assertEqual(p['preview']['matched_row_count'],1)
        self.assertEqual(p['approval_status'],'NOT_REQUESTED')
        pending=self.ok('change.request_approval',reference(d))
        self.assertEqual(pending['approval_status'],'PENDING')
        self.assertFalse(pending['row_state_verified'])
        out=self.service.review(d,Terminal('APPROVE\n'),io.StringIO())
        self.assertEqual(out['state'],'APPROVED')
        self.assertEqual(out['approval_status'],'APPROVED')
        self.assertTrue(out['row_state_verified'])
        self.assertFalse(out['write_supported'])
        self.assertFalse(out['execution_performed'])
        self.assertEqual(before,self.db.read_bytes())
        reopened=ChangeReviewService(self.planner,ChangeReviewStore(self.state))
        status=self.ok('change.status',reference(d),reopened)
        self.assertEqual(status['state'],'APPROVED')
        self.assertFalse(status['row_state_verified']) # historical evidence only
        self.assertIsNotNone(status['last_verified_at'])
        self.assertIsNotNone(status['decision_at'])
        self.assertEqual(self.call('change.apply',reference(d))['error']['code'],'METHOD_UNSUPPORTED')
        self.assertNotIn(b'Demo A',self.state.read_bytes())

    def test_wrong_old_value_is_stale_without_leaking_actual(self):
        params=copy.deepcopy(self.req['params'])
        params['expected_old']['name']['value']='wrong expected'
        d=self.plan(params)
        r=self.preview(d)
        self.assertEqual(r['state'],'STALE')
        self.assertEqual(r['stale_reason'],'OLD_VALUE_MISMATCH')
        self.assertFalse(r['row_state_verified']);self.assertIsNone(r['preview'])
        self.assertNotIn('Demo A',str(r))
        self.assertEqual(self.ok('change.request_approval',reference(d))['state'],'STALE')

    def test_missing_row_and_dynamic_value(self):
        params=copy.deepcopy(self.req['params'])
        params['keys']['id']['value']='999'
        self.assertEqual(self.preview(self.plan(params))['stale_reason'],'ROW_NOT_FOUND')
        self.update('UPDATE customers SET name=? WHERE id=1',(b'binary',))
        self.assertEqual(self.preview(self.plan())['stale_reason'],'UNSUPPORTED_ACTUAL_VALUE')

    def test_row_changed_after_preview_or_during_review(self):
        d=self.plan();self.pending(d)
        self.update("UPDATE customers SET name='changed' WHERE id=1")
        r=self.service.review(d,Terminal('APPROVE\n'),io.StringIO())
        self.assertEqual(r['state'],'STALE')
        self.update("UPDATE customers SET name='Demo A' WHERE id=1")
        d=self.plan();self.pending(d)
        test=self
        class Changed(Terminal):
            def readline(self,*args):
                test.update("UPDATE customers SET name='changed again' WHERE id=1")
                return super().readline(*args)
        self.assertEqual(self.service.review(d,Changed('APPROVE\n'),io.StringIO())['state'],'STALE')

    def test_expired_before_and_during_review(self):
        d=self.plan()
        with patch('dbnavi.change_review.now',return_value=d['plan']['expires_at']):
            self.assertEqual(self.preview(d)['state'],'EXPIRED')
        d=self.plan();self.pending(d)
        with patch('dbnavi.change_review.now',return_value=d['plan']['expires_at']):
            self.assertEqual(self.service.review(d,Terminal('APPROVE\n'),io.StringIO())['state'],'EXPIRED')

    def test_tamper_recomputed_digest_and_unregistered_draft(self):
        d=self.plan()
        tampered=copy.deepcopy(d)
        tampered['plan']['changes'][0]['new_value']['value']='other'
        tampered['plan_digest']=fingerprint(tampered['plan'])
        self.assertEqual(self.call('change.preview',{'draft':tampered})['error']['code'],'OBJECT_NOT_FOUND')
        detached=self.planner.call(self.req)['result']
        self.assertEqual(self.call('change.preview',{'draft':detached})['error']['code'],'OBJECT_NOT_FOUND')
        tampered['plan_digest']=d['plan_digest']
        self.assertFalse(self.call('change.preview',{'draft':tampered})['ok'])

    def test_schema_and_policy_drift(self):
        d=self.plan()
        self.update('ALTER TABLE customers ADD COLUMN extra TEXT')
        self.assertEqual(self.preview(d)['stale_reason'],'METADATA_CHANGED')
        d=self.plan()
        document=json.loads((ROOT/'examples/change-policy.sqlite.example.json').read_text())
        document['revision']='other'
        new=ChangePlanService(self.planner.backend,ChangePolicy(json.dumps(document).encode(),KEY))
        result=self.ok('change.status',reference(d),ChangeReviewService(new,self.store))
        self.assertEqual(result['stale_reason'],'POLICY_CHANGED')

    def test_rejection_cancel_no_api_approval_and_no_reuse(self):
        d=self.plan()
        with self.assertRaises(NaviError):self.service.review(d,Terminal('APPROVE\n'),io.StringIO())
        self.pending(d)
        with self.assertRaises(NaviError):self.service.review(d,io.StringIO('APPROVE\n'),io.StringIO())
        for method in ('change.approve','change.apply'):
            self.assertEqual(self.call(method,reference(d))['error']['code'],'METHOD_UNSUPPORTED')
        self.assertFalse(self.call('change.request_approval',{**reference(d),'approved':True})['ok'])
        self.assertEqual(self.service.review(d,Terminal('cancel\n'),io.StringIO())['state'],'APPROVAL_PENDING')
        self.assertEqual(self.service.review(d,Terminal('REJECT\n'),io.StringIO())['state'],'REJECTED')
        with self.assertRaises(NaviError):self.service.review(d,Terminal('APPROVE\n'),io.StringIO())

    def test_two_reviewers_cannot_overwrite_terminal_decision(self):
        d=self.plan();self.pending(d)
        other=ChangeReviewService(self.planner,ChangeReviewStore(self.state))
        test=self
        class Race(Terminal):
            def readline(self,*args):
                other.review(d,Terminal('REJECT\n'),io.StringIO())
                return super().readline(*args)
        with self.assertRaises(NaviError):self.service.review(d,Race('APPROVE\n'),io.StringIO())
        self.assertEqual(test.ok('change.status',reference(d))['state'],'REJECTED')

    def test_access_revoked_before_preview(self):
        d=self.plan();self.core.adapter.allowed=frozenset(['orders'])
        self.assertEqual(self.preview(d)['stale_reason'],'OBJECT_UNAVAILABLE')

    def test_composite_key_null_and_large_integer(self):
        self.update('CREATE TABLE composite(a INTEGER,b INTEGER,n TEXT,PRIMARY KEY(b,a))')
        self.update('INSERT INTO composite VALUES(?,?,NULL)',(9007199254740993,2))
        target=[KEY,None,'main','table','composite']
        doc={'profile':'governed-write-plan/0.1-draft','source_key':KEY,'revision':'v1','ttl_seconds':300,
             'rules':[{'target_id':target,'update_columns':['n']}]}
        p=ChangePlanService(ContextService(Service(SQLiteAdapter(self.db,['composite'])),KEY),
                            ChangePolicy(json.dumps(doc).encode(),KEY))
        self.service=ChangeReviewService(p,self.store)
        params={'operation':'update','target_id':target,
                'keys':{'a':{'type':'int64','value':'9007199254740993'},'b':{'type':'int64','value':'2'}},
                'expected_old':{'n':{'type':'null','value':None}},
                'new_values':{'n':{'type':'text','value':'new'}},'max_rows':1}
        d=self.plan(params);r=self.preview(d)
        self.assertEqual(r['preview']['keys'][0]['column'],'b')
        self.assertEqual(r['preview']['changes'][0]['before'],{'type':'null','value':None})

    def test_backend_failure_does_not_approve(self):
        d=self.plan();self.pending(d)
        with patch.object(self.service,'_verify',side_effect=NaviError('SOURCE_UNAVAILABLE','unavailable')):
            with self.assertRaises(NaviError):self.service.review(d,Terminal('APPROVE\n'),io.StringIO())
        self.assertEqual(self.ok('change.status',reference(d))['state'],'APPROVAL_PENDING')

    def test_capabilities_opt_in_and_store_separation(self):
        cap=self.ok('capabilities.get',{})
        self.assertIn('change.preview',cap['operations'])
        self.assertFalse(cap['write_supported'])
        self.assertNotIn('change.apply',cap['operations'])
        with self.assertRaises(NaviError):ChangeReviewStore(self.db)
        with self.assertRaises(FileExistsError):init_change_store(self.db)

    def test_cli_plan_preview_pending_status(self):
        def run(*args):
            return subprocess.run([sys.executable,'-m','dbnavi',*map(str,args)],cwd=ROOT,
                                  capture_output=True,text=True,timeout=15)
        state=self.root/'other.sqlite'
        self.assertEqual(run('init-change-store','--change-state-db',state).returncode,0)
        args=['call','--db',self.db,'--allow-table','customers','--source-key',KEY,
              '--change-policy',ROOT/'examples/change-policy.sqlite.example.json','--change-state-db',state]
        plan=run(*args,'--request',ROOT/'spec/extensions/governed-write-plan/sqlite.example.json')
        self.assertEqual(plan.returncode,0,plan.stderr)
        d=json.loads(plan.stdout)['result']
        reqfile=self.root/'request.json'
        for method,params,want in [('change.preview',{'draft':d},'PREVIEWED'),
                                  ('change.request_approval',reference(d),'APPROVAL_PENDING'),
                                  ('change.status',reference(d),'APPROVAL_PENDING')]:
            reqfile.write_text(json.dumps({'version':VERSION,'request_id':'cli-review','method':method,'params':params}))
            r=run(*args,'--request',reqfile)
            self.assertEqual(r.returncode,0,r.stderr)
            self.assertEqual(json.loads(r.stdout)['result']['state'],want)
        saved=self.root/'draft.json';saved.write_text(plan.stdout)
        r=run('review-change','--db',self.db,'--allow-table','customers','--source-key',KEY,
              '--change-policy',ROOT/'examples/change-policy.sqlite.example.json','--change-state-db',state,'--draft',saved)
        self.assertNotEqual(r.returncode,0)
