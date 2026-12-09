"""Dedicated Studio operator workflow, actual synthetic SQLite and fake model."""
from contextlib import closing
import copy
import io
import json
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest
from unittest.mock import Mock,patch

from dbnavi.change_plan import ChangePlanService,ChangePolicy,fingerprint
from dbnavi.change_review import ChangeReviewService,ChangeReviewStore,init_change_store,reference
from dbnavi.cli import main,init_demo
from dbnavi.core import NaviError,Service,SQLiteAdapter,VERSION
from dbnavi.llm import DEFAULT_ENDPOINT
from dbnavi.metadata import ContextService
from dbnavi.sqlite_apply import SandboxPolicy,init_write_demo,apply_change
from dbnavi.studio_change import StudioChange

ROOT=Path(__file__).resolve().parents[1]
KEY='47a0a450-5e83-4f93-961d-0754f72b7bad'
MODEL={'kind':'update','keys':{'id':{'type':'int64','value':'1'}},
       'expected_old':{'amount':{'type':'int64','value':'12000'}},
       'new_values':{'amount':{'type':'int64','value':'15000'}}}


class StudioChangeTests(unittest.TestCase):
    def setUp(self):
        td=tempfile.TemporaryDirectory();self.addCleanup(td.cleanup)
        self.root=Path(td.name)
        self.source=self.root/'write.sqlite';init_write_demo(self.source)
        self.state=self.root/'review.sqlite';init_change_store(self.state)
        self.saved=self.root/'draft.json'
        self.store=ChangeReviewStore(self.state)
        self.policy=SandboxPolicy.load(ROOT/'examples/write-sandbox-policy.example.json',KEY)
        self.planning=ChangePolicy.load(ROOT/'examples/change-policy.write-demo.example.json',KEY)
        self.adapter=SQLiteAdapter(self.source,['write_items'])
        self.core=Service(self.adapter)
        self.review=ChangeReviewService(ChangePlanService(ContextService(self.core,KEY),self.planning),
                                        self.store,self.policy.bind(self.source))
        self.model=Mock();self.model.complete.return_value=copy.deepcopy(MODEL)
        self.factory=Mock(return_value=self.model)
        self.c=self.controller()

    def controller(self,enabled=True):
        return StudioChange(self.review,self.policy,self.source,enabled=enabled,model_factory=self.factory)

    def amounts(self):
        with closing(sqlite3.connect(self.source)) as c:
            return c.execute('SELECT id,amount FROM write_items ORDER BY id').fetchall()

    def change_amount(self,value):
        with closing(sqlite3.connect(self.source)) as c,c:
            c.execute('UPDATE write_items SET amount=? WHERE id=1',(value,))

    def registered(self,old='12000',new='15000'):
        self.assertEqual(self.c.manual('1',old,new),'proposed')
        r=self.c.register(self.c.candidate_text,self.saved,confirmed=True)
        self.assertEqual(r['apply']['review_state'],'DRAFT')
        return r

    def pending(self,old='12000',new='15000'):
        self.registered(old,new)
        r=self.c.preview()
        self.assertEqual(r['review']['state'],'PREVIEWED')
        self.assertEqual(self.c.request_approval()['apply']['review_state'],'APPROVAL_PENDING')
        return r

    def approved(self,old='12000',new='15000'):
        self.pending(old,new)
        r=self.c.decide(lambda text:'APPROVE')
        self.assertEqual(r['apply']['review_state'],'APPROVED')
        return r

    def test_manual_metadata_only_and_exact_registration(self):
        before=self.source.read_bytes()
        with patch.object(self.adapter,'query',side_effect=AssertionError('no row access')):
            self.assertEqual(self.c.manual('1','12000','15000'),'proposed')
        self.assertEqual(self.store.write_history()['events'],[])
        self.assertEqual(before,self.source.read_bytes())
        shown=self.c.candidate_text
        for text,confirmed in ((shown+' ',True),(shown,False),(shown,1)):
            with self.assertRaises(NaviError):self.c.register(text,self.saved,confirmed=confirmed)
        self.assertFalse(self.saved.exists())
        self.assertEqual(self.store.write_history()['events'],[])
        r=self.c.register(shown,self.saved,confirmed=True)
        self.assertTrue(self.saved.is_file())
        self.assertEqual(r['apply']['review_state'],'DRAFT')
        self.assertEqual(before,self.source.read_bytes())
        self.assertEqual(json.loads(self.saved.read_text())['result'],r['draft'])

    def test_full_commit_cancel_and_reload(self):
        r=self.pending()
        self.assertTrue(r['review']['row_state_verified'])
        self.assertEqual(r['review']['preview']['changes'][0]['before']['value'],'12000')
        self.assertEqual(r['review']['preview']['changes'][0]['after']['value'],'15000')
        self.assertEqual(r['review']['preview']['matched_row_count'],1)
        with self.assertRaises(NaviError):self.c.apply(lambda _: 'APPLY')
        self.assertEqual(self.c.decide(lambda _: 'CANCEL')['apply']['review_state'],'APPROVAL_PENDING')
        def approve(text):
            data=json.loads(text)
            self.assertEqual(data['draft'],json.loads(self.saved.read_text())['result'])
            self.assertEqual(data['preview']['changes'][0]['before']['value'],'12000')
            return 'APPROVE'
        self.assertEqual(self.c.decide(approve)['apply']['review_state'],'APPROVED')
        self.assertEqual(self.amounts(),[(1,12000),(2,8000)])
        self.assertEqual(self.c.apply(lambda _: 'CANCEL')['apply']['apply_state'],'CANCELLED')
        self.assertEqual(self.amounts(),[(1,12000),(2,8000)])
        def apply(text):
            self.assertEqual(json.loads(text)['draft'],json.loads(self.saved.read_text())['result'])
            return 'APPLY'
        self.assertEqual(self.c.apply(apply)['apply']['apply_state'],'APPLIED')
        self.assertEqual(self.amounts(),[(1,15000),(2,8000)])
        self.assertEqual(self.c.reconcile()['last_action']['evidence'],'MATCHED')
        again=self.controller()
        self.assertEqual(again.load(self.saved)['apply']['apply_state'],'APPLIED')
        with self.assertRaises(NaviError):again.apply(lambda _: 'APPLY')
        self.assertEqual(self.amounts(),[(1,15000),(2,8000)])

    def test_read_only_option_and_rejected_plan(self):
        self.c=self.controller(enabled=False)
        self.pending()
        self.assertEqual(self.c.decide(lambda _: 'REJECT')['apply']['review_state'],'REJECTED')
        with self.assertRaises(NaviError):self.c.decide(lambda _: 'APPROVE')
        with self.assertRaises(NaviError):self.c.apply(lambda _: 'APPLY')
        self.assertEqual(self.amounts(),[(1,12000),(2,8000)])

    def test_approved_review_only_cannot_apply(self):
        self.c=self.controller(enabled=False)
        self.approved()
        cb=Mock(return_value='APPLY')
        with self.assertRaises(NaviError):self.c.apply(cb)
        cb.assert_not_called()
        self.assertEqual(self.c.refresh()['apply']['apply_state'],'READY')
        self.assertEqual(self.amounts(),[(1,12000),(2,8000)])

    def test_actual_old_mismatch(self):
        self.registered(old='10000')
        r=self.c.preview()
        self.assertEqual(r['review']['stale_reason'],'OLD_VALUE_MISMATCH')
        self.assertEqual(r['apply']['review_state'],'STALE')
        self.assertFalse(r['review']['row_state_verified'])
        self.assertEqual(self.c.request_approval()['apply']['review_state'],'STALE')
        self.assertEqual(self.amounts(),[(1,12000),(2,8000)])

    def test_drift_during_approval(self):
        self.pending()
        def decide(_):
            self.change_amount(13000)
            return 'APPROVE'
        r=self.c.decide(decide)
        self.assertEqual(r['apply']['review_state'],'STALE')
        self.assertEqual(self.amounts(),[(1,13000),(2,8000)])

    def test_drift_during_apply_rolls_back(self):
        self.approved()
        def confirm(_):
            self.change_amount(13500)
            return 'APPLY'
        r=self.c.apply(confirm)
        self.assertEqual(r['apply']['apply_state'],'ROLLED_BACK')
        self.assertEqual(self.amounts(),[(1,13500),(2,8000)])
        self.assertEqual(self.c.reconcile()['last_action']['evidence'],'ABSENT')
        with self.assertRaises(NaviError):self.c.apply(lambda _: 'APPLY')

    def test_no_overwrite_and_tamper_rejected(self):
        self.c.manual('1','12000','15000')
        self.saved.write_text('untouched',encoding='utf-8')
        with self.assertRaises(FileExistsError):self.c.register(self.c.candidate_text,self.saved,confirmed=True)
        self.assertEqual(self.saved.read_text(),'untouched')
        self.assertEqual(self.store.write_history()['events'],[])
        self.saved.unlink()
        self.approved()
        original=self.saved.read_bytes()
        altered=json.loads(original)
        altered['result']['plan']['changes'][0]['new_value']['value']='16000'
        altered['result']['plan_digest']=fingerprint(altered['result']['plan'])
        self.saved.write_text(json.dumps(altered),encoding='utf-8')
        with self.assertRaises(NaviError):self.c.apply(lambda _: 'APPLY')
        with self.assertRaises(NaviError):self.controller().load(self.saved)
        self.saved.write_bytes(original)
        self.assertEqual(self.c.refresh()['apply']['review_state'],'APPROVED')
        self.assertEqual(self.amounts(),[(1,12000),(2,8000)])

    def test_missing_draft_during_confirmation_blocks_dispatch(self):
        self.approved()
        def confirm(_):
            self.saved.unlink()
            return 'APPLY'
        with self.assertRaises(OSError):self.c.apply(confirm)
        self.assertEqual(self.amounts(),[(1,12000),(2,8000)])
        self.assertEqual(self.store.write_history()['events'][0]['apply_state'],'READY')

    def test_lost_receipt_reconciles_without_retry(self):
        self.approved()
        with patch.object(self.store,'finish_apply',side_effect=NaviError('SOURCE_UNAVAILABLE','lost acknowledgment')):
            self.assertEqual(self.c.apply(lambda _: 'APPLY')['apply']['apply_state'],'COMMIT_UNKNOWN')
        self.assertEqual(self.amounts(),[(1,15000),(2,8000)])
        r=self.c.reconcile()
        self.assertTrue(r['last_action']['reconciled'])
        self.assertEqual(r['apply']['outcome_code'],'RECONCILED_COMMIT')
        with self.assertRaises(NaviError):self.c.apply(lambda _: 'APPLY')

    def test_ai_candidate_no_rows_or_registration_and_scope(self):
        with self.assertRaises(NaviError):
            self.c.propose('id 1 amount 12000 to 15000',DEFAULT_ENDPOINT,'fake-model')
        self.factory.assert_not_called()
        with patch.object(self.adapter,'query',side_effect=AssertionError('no source rows')):
            self.assertEqual(self.c.propose('id 1 amount 12000 to 15000',DEFAULT_ENDPOINT,
                                            'fake-model',consent=True),'proposed')
        self.assertEqual(self.store.write_history()['events'],[])
        self.assertEqual(self.amounts(),[(1,12000),(2,8000)])
        self.assertNotIn('Demo A',json.dumps(self.model.complete.call_args.args[1]))
        self.model.complete.return_value={'kind':'clarify'}
        self.assertEqual(self.c.propose('change amount',DEFAULT_ENDPOINT,'fake-model',consent=True),'clarification_required')
        with self.assertRaises(NaviError):self.c.register(self.c.candidate_text,self.saved,confirmed=True)
        self.model.complete.return_value={'kind':'update','keys':MODEL['keys'],
            'expected_old':{'label':{'type':'text','value':'Demo A'}},
            'new_values':{'label':{'type':'text','value':'Changed'}}}
        with self.assertRaises(NaviError):
            self.c.propose('change label',DEFAULT_ENDPOINT,'fake-model',consent=True)

    def test_expiry_and_ordinary_read_contract(self):
        r=self.approved()
        with patch('dbnavi.change_review.now',return_value=r['draft']['plan']['expires_at']):
            self.assertEqual(self.c.refresh()['apply']['review_state'],'EXPIRED')
            with self.assertRaises(NaviError):self.c.apply(lambda _: 'APPLY')
        d=r['draft']
        result=self.review.call({'version':VERSION,'request_id':'test','method':'change.apply','params':reference(d)})
        self.assertEqual(result['error']['code'],'METHOD_UNSUPPORTED')
        result=self.core.call({'version':VERSION,'request_id':'test','method':'query.read','params':{'sql':'UPDATE write_items SET amount=0'}})
        self.assertEqual(result['error']['code'],'SQL_DENIED')
        with self.assertRaises(NaviError):
            apply_change(self.review,d,self.policy,self.source,{'write_items'},io.StringIO('APPLY\n'),
                         io.StringIO(),enabled=True)

    def test_cli_separate_launch_and_source_gate(self):
        common=['--db',str(self.source),'--allow-table','write_items','--source-key',KEY,
                '--change-policy',str(ROOT/'examples/change-policy.write-demo.example.json'),
                '--write-policy',str(ROOT/'examples/write-sandbox-policy.example.json'),
                '--change-state-db',str(self.state)]
        with patch('dbnavi.studio_change_panel.launch',return_value=0) as launch,patch.object(sys,'stderr',io.StringIO()):
            self.assertEqual(main(['studio-change',*common]),0)
            self.assertFalse(launch.call_args.args[0].enabled)
            self.assertEqual(main(['studio-change',*common,'--enable-sandbox-write']),0)
            self.assertTrue(launch.call_args.args[0].enabled)
            ordinary=self.root/'ordinary.sqlite';init_demo(ordinary)
            invalid=list(common);invalid[1]=str(ordinary)
            self.assertNotEqual(main(['studio-change',*invalid]),0)
            self.assertNotEqual(main(['studio-change',*common,'--allow-table','other']),0)
            self.assertEqual(launch.call_count,2)
        with patch.object(sys,'stderr',io.StringIO()),self.assertRaises(SystemExit):
            main(['studio','--db',str(self.source),'--allow-table','write_items','--enable-sandbox-write'])

    def test_constraint_failure_preserves_business_row(self):
        self.approved(new='-1')
        r=self.c.apply(lambda _: 'APPLY')
        self.assertEqual(r['apply']['apply_state'],'ROLLED_BACK')
        self.assertEqual(r['apply']['outcome_code'],'CONSTRAINT_OR_QUERY_FAILED')
        self.assertEqual(self.amounts(),[(1,12000),(2,8000)])
        self.assertEqual(self.c.reconcile()['last_action']['evidence'],'ABSENT')
