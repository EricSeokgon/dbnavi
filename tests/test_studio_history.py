"""Local history validation and original-draft recovery, without source replay."""
from contextlib import closing
import copy
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import Mock,patch
from uuid import uuid4

from dbnavi.audit import AuditStore,AuditedService,init_audit
from dbnavi.change_plan import ChangePlanService,ChangePolicy
from dbnavi.change_review import ChangeReviewService,ChangeReviewStore,init_change_store,reference
from dbnavi.cli import init_demo
from dbnavi.core import NaviError,Service,SQLiteAdapter
from dbnavi.metadata import ContextService
from dbnavi.sqlite_apply import SandboxPolicy,init_write_demo
from dbnavi.studio_change import StudioChange
from dbnavi.studio_client import StudioClient
from dbnavi.studio_history import (StudioHistory,validate_query_history,validate_change_event,
    QUERY_SCOPE,CHANGE_SCOPE,QUERY_EVENT_FIELDS,CHANGE_EVENT_FIELDS)

ROOT=Path(__file__).resolve().parents[1]
KEY='47a0a450-5e83-4f93-961d-0754f72b7bad'


class QueryHistoryTests(unittest.TestCase):
    def setUp(self):
        td=tempfile.TemporaryDirectory();self.addCleanup(td.cleanup)
        self.root=Path(td.name)
        self.source=self.root/'demo.sqlite';init_demo(self.source)
        self.path=self.root/'audit.sqlite';init_audit(self.path)
        self.store=AuditStore(self.path)
        self.core=Service(SQLiteAdapter(self.source,['customers','orders']))
        self.service=AuditedService(self.core,self.store,'cli')
        self.client=StudioClient(self.service);self.client.refresh()
        self.h=StudioHistory(self.client)

    def record(self,operation='query.read',transport='cli',status='succeeded'):
        event=self.store.start(operation,transport,'not_recorded')
        if status!='started':self.store.finish(event,status,7,1,False)
        return event

    def native(self):
        self.record()
        return self.store.history()

    def test_disabled_without_exact_configured_audit_wrapper(self):
        client=StudioClient(self.core)
        h=StudioHistory(client)
        self.assertFalse(h.enabled)
        with patch.object(self.core,'call') as call,self.assertRaises(NaviError):h.history()
        call.assert_not_called()
        self.assertFalse(StudioHistory(StudioClient(Mock(store=self.store))).enabled)

    def test_file_scoped_local_metadata_and_no_source_dispatch(self):
        self.client.query('SELECT name FROM customers WHERE name = ?','["Demo A"]')
        self.record('query.explain','mcp')
        before=self.source.read_bytes(),self.path.read_bytes()
        with patch.object(self.service,'call',side_effect=AssertionError('no source dispatch')):
            report=self.h.history()
        self.assertEqual(report['scope'],QUERY_SCOPE)
        self.assertEqual(report['state_freshness'],'stored_not_revalidated')
        self.assertEqual(len(report['events']),2)
        self.assertEqual(report['statistics']['operation_counts']['query.explain'],1)
        self.assertEqual(set(report['events'][0]),set(QUERY_EVENT_FIELDS))
        for secret in ('SELECT','Demo A','customers',str(self.source),str(self.path)):
            self.assertNotIn(secret,json.dumps(report))
        self.assertEqual(before,(self.source.read_bytes(),self.path.read_bytes()))

    def test_started_and_detached_window_remain_historical(self):
        self.record();self.record(status='started')
        report=self.h.history(1)
        self.assertEqual(report['events'][0]['status'],'started')
        self.assertIsNone(report['statistics']['success_rate_percent'])
        report['events'][0]['operation']='private'
        self.assertEqual(self.h.history(1)['events'][0]['operation'],'query.read')
        self.client.dialect=None
        self.assertTrue(self.h.enabled)
        self.assertEqual(len(self.h.history()['events']),2)

    def test_limit_rejected_before_store_read(self):
        with patch.object(self.store,'history') as history:
            for limit in (0,101,True,1.0,'20',None):
                with self.subTest(limit=limit),self.assertRaises(NaviError):self.h.history(limit)
        history.assert_not_called()

    def test_unknown_or_missing_metadata_fields_fail_closed(self):
        native=self.native()
        for field in QUERY_EVENT_FIELDS:
            value=copy.deepcopy(native);del value['events'][0][field]
            with self.subTest(field=field),self.assertRaises(NaviError):validate_query_history(value)
        for value in ({**native,'sql':'secret'},
                      {**native,'events':[{**native['events'][0],'sql':'secret'}]}):
            with self.assertRaises(NaviError):validate_query_history(value)

    def test_strict_enums_integer_and_boolean_types(self):
        native=self.native()
        changes={'seq':[True,-1,2**63], 'operation':['DELETE',[]], 'transport':['gui',{}],
                 'review':['approved',1], 'status':['committed',False],
                 'elapsed_ms':[True,-1,1.0,2**63], 'output_count':[True,1001,-1],
                 'truncated':[1,'false'], 'error_code':['secret error',[]]}
        for field,values in changes.items():
            for invalid in values:
                value=copy.deepcopy(native);value['events'][0][field]=invalid
                with self.subTest(field=field,value=invalid),self.assertRaises(NaviError):
                    validate_query_history(value)

    def test_uuid_and_calendar_timestamp_validation(self):
        native=self.native()
        for field,invalid in (('event_id','00000000-0000-0000-0000-000000000000'),
                              ('event_id','secret\nidentifier'),
                              ('started_at','2026-02-30T12:00:00.000Z'),
                              ('finished_at','2026-12-09T12:00:00Z'),
                              ('finished_at',None)):
            value=copy.deepcopy(native);value['events'][0][field]=invalid
            with self.subTest(field=field),self.assertRaises(NaviError):validate_query_history(value)

    def test_malicious_raw_truncation_not_coerced_to_true(self):
        self.record()
        for invalid in (2,-1,'private text'):
            with closing(sqlite3.connect(self.path)) as c,c:
                c.execute('PRAGMA ignore_check_constraints=ON')
                c.execute('UPDATE query_history SET truncated=?',(invalid,))
            with self.subTest(value=invalid),self.assertRaises(NaviError):self.h.history()

    def test_oversized_local_cells_are_bounded_before_display(self):
        self.record()
        with closing(sqlite3.connect(self.path)) as c,c:
            c.execute('UPDATE query_history SET error_code=?',('secret'*2000,))
        with self.assertRaises(NaviError) as cm:self.h.history()
        self.assertNotIn('secret',str(cm.exception))

    def test_order_duplicates_and_envelope_budget(self):
        self.record();self.record()
        native=self.store.history()
        for events in (native['events'][::-1],native['events']*2):
            with self.assertRaises(NaviError):validate_query_history({**native,'events':events})
        with self.assertRaises(NaviError):validate_query_history(native,1)
        value=copy.deepcopy(native);value['events'][0]['event_id']='x'*140000
        with self.assertRaises(NaviError):validate_query_history(value)


class ChangeHistoryTests(unittest.TestCase):
    def setUp(self):
        td=tempfile.TemporaryDirectory();self.addCleanup(td.cleanup)
        self.root=Path(td.name)
        self.source=self.root/'write.sqlite';init_write_demo(self.source)
        self.state=self.root/'review.sqlite';init_change_store(self.state)
        self.saved=self.root/'draft.json'
        self.store=ChangeReviewStore(self.state)
        self.policy=SandboxPolicy.load(ROOT/'examples/write-sandbox-policy.example.json',KEY)
        planning=ChangePolicy.load(ROOT/'examples/change-policy.write-demo.example.json',KEY)
        self.adapter=SQLiteAdapter(self.source,['write_items'])
        self.core=Service(self.adapter)
        self.review=ChangeReviewService(ChangePlanService(ContextService(self.core,KEY),planning),
                                        self.store,self.policy.bind(self.source))
        self.c=StudioChange(self.review,self.policy,self.source,enabled=True)

    def register(self):
        self.c.manual('1','12000','15000')
        return self.c.register(self.c.candidate_text,self.saved,confirmed=True)

    def approve(self):
        result=self.register();self.c.preview();self.c.request_approval();self.c.decide(lambda _:'APPROVE')
        return result['draft']

    def event(self):
        return self.c.history()['events'][0]

    def test_binding_filter_precedes_limit_and_cli_history_unchanged(self):
        original=self.register()['draft']['plan']['plan_id']
        binding=self.review.binding
        with closing(sqlite3.connect(self.state)) as c,c:
            for i in range(105):
                uid=str(uuid4());key=KEY if i%3 else str(uuid4())
                source=binding[0] if i%3!=1 else 'a'*64
                policy=binding[1] if i%3!=2 else 'b'*64
                c.execute("""INSERT INTO change_reviews(plan_id,source_key,plan_digest,policy_fingerprint,
                    metadata_fingerprint,created_at,expires_at,state,updated_at)
                    VALUES(?,?,?,?,?,? ,?,'DRAFT',?)""",
                    (uid,key,'c'*64,'d'*64,'e'*64,'2099-01-01T00:00:00.000Z',
                     '2099-01-02T00:00:00.000Z','2099-01-01T00:00:00.000Z'))
                c.execute("INSERT INTO change_apply_registry(plan_id,source_binding,write_policy_fingerprint,apply_state) VALUES(?,?,?,'READY')",
                          (uid,source,policy))
        self.assertNotIn(original,{e['plan_id'] for e in self.store.write_history(100)['events']})
        report=self.c.history(1)
        self.assertEqual(report['scope'],CHANGE_SCOPE)
        self.assertEqual(report['events'][0]['plan_id'],original)
        self.assertEqual(set(report['events'][0]),set(CHANGE_EVENT_FIELDS))

    def test_listing_local_only_even_with_unavailable_source_and_expired_record(self):
        self.register()
        with closing(sqlite3.connect(self.state)) as c,c:
            c.execute("UPDATE change_reviews SET expires_at='2000-01-01T00:00:00.000Z'")
        before=self.source.read_bytes(),self.state.read_bytes()
        with patch.object(self.policy,'bind',side_effect=AssertionError('no source inspection')),\
             patch.object(self.review,'call',side_effect=AssertionError('no source dispatch')):
            report=self.c.history()
        self.assertEqual(report['events'][0]['review_state'],'DRAFT')
        self.assertEqual(report['state_freshness'],'stored_not_revalidated')
        self.assertEqual(before,(self.source.read_bytes(),self.state.read_bytes()))
        self.source.unlink()
        self.assertEqual(len(self.c.history()['events']),1)

    def test_invalid_limit_or_session_binding_fails_closed(self):
        for limit in (0,101,True,'10'):
            with self.subTest(limit=limit),self.assertRaises(NaviError):self.c.history(limit)
        for binding in (None,('short','b'*64),('a'*64,),{'source':'a'*64}):
            with self.subTest(binding=binding),patch.object(self.review,'binding',binding),self.assertRaises(NaviError):
                self.c.history()

    def test_malformed_or_oversized_change_metadata_is_not_displayed(self):
        self.register()
        valid=self.event()
        for field,invalid in (('outcome_code','private error'),('plan_digest','no'),
                              ('created_at','2026-02-30T00:00:00.000Z'),('attempt_id',str(uuid4())),
                              ('source_key','not a uuid'),('apply_state',[])):
            with self.subTest(field=field),self.assertRaises(NaviError):
                validate_change_event({**valid,field:invalid})
        with self.assertRaises(NaviError):validate_change_event({**valid,'old_value':'private'})
        with closing(sqlite3.connect(self.state)) as c,c:
            c.execute('UPDATE change_reviews SET verified_at=?',('secret'*2000,))
        with self.assertRaises(NaviError) as cm:self.c.history()
        self.assertNotIn('secret',str(cm.exception))

    def test_ready_receipt_check_preserves_active_workspace_and_hides_values(self):
        self.register();selected=self.event()
        before=(self.c.draft,self.c.saved_path,copy.deepcopy(self.c.report),self.c.candidate_text)
        source=self.source.read_bytes()
        report=self.c.recover_history(selected,self.saved)
        self.assertEqual(report['evidence'],'NOT_ATTEMPTED')
        self.assertFalse(report['retry_permitted'])
        self.assertFalse(report['source_write_performed'])
        self.assertEqual(before,(self.c.draft,self.c.saved_path,self.c.report,self.c.candidate_text))
        self.assertEqual(source,self.source.read_bytes())
        for private in ('expected_old','new_value','12000','15000',str(self.saved)):
            self.assertNotIn(private,json.dumps(report))

    def test_wrong_missing_or_tampered_original_never_checks_receipt(self):
        self.register();selected=self.event()
        with patch('dbnavi.studio_change.sqlite_apply.reconcile_change') as reconcile:
            for event,path in (({**selected,'plan_id':str(uuid4())},self.saved),
                               ({**selected,'plan_digest':'a'*64},self.saved),
                               ({**selected,'source_key':str(uuid4())},self.saved),
                               (selected,self.root/'missing.json')):
                with self.subTest(path=path),self.assertRaises((NaviError,OSError)):
                    self.c.recover_history(event,path)
            content=json.loads(self.saved.read_text())
            content['result']['plan']['changes'][0]['new_value']['value']='12345'
            self.saved.write_text(json.dumps(content))
            with self.assertRaises(NaviError):self.c.recover_history(selected,self.saved)
        reconcile.assert_not_called()

    def test_matching_lost_ack_reconciles_once_without_replay(self):
        self.approve()
        with patch.object(self.store,'finish_apply',side_effect=NaviError('SOURCE_UNAVAILABLE','lost ack')):
            self.assertEqual(self.c.apply(lambda _:'APPLY')['apply']['apply_state'],'COMMIT_UNKNOWN')
        selected=self.event()
        self.c.clear();self.c.manual('2','8000','9000')
        active=(self.c.candidate_text,self.c._request,self.c._planned)
        source=self.source.read_bytes()
        with patch('dbnavi.sqlite_apply._run_locked',side_effect=AssertionError('no source retry')):
            report=self.c.recover_history(selected,self.saved)
            self.assertTrue(report['reconciled'])
            self.assertEqual(report['status']['outcome_code'],'RECONCILED_COMMIT')
            self.assertFalse(self.c.recover_history(selected,self.saved)['reconciled'])
        self.assertEqual(active,(self.c.candidate_text,self.c._request,self.c._planned))
        self.assertEqual(source,self.source.read_bytes())

    def test_absent_receipt_never_infers_rollback_or_permits_retry(self):
        draft=self.approve()
        self.store.reserve_apply(reference(draft),KEY,self.review.policy,self.review.binding)
        selected=self.event();source=self.source.read_bytes()
        with patch('dbnavi.sqlite_apply._run_locked',side_effect=AssertionError('no replay')):
            report=self.c.recover_history(selected,self.saved)
        self.assertEqual(report['evidence'],'ABSENT')
        self.assertEqual(report['status']['apply_state'],'APPLYING')
        self.assertFalse(report['reconciled']);self.assertFalse(report['retry_permitted'])
        self.assertEqual(source,self.source.read_bytes())

    def test_mismatched_receipt_remains_unresolved_without_source_write(self):
        draft=self.approve()
        attempt=self.store.reserve_apply(reference(draft),KEY,self.review.policy,self.review.binding)
        with closing(sqlite3.connect(self.source)) as c,c:
            c.execute('INSERT INTO dbnavi_write_receipts VALUES(?,?,?,?,?)',
                      (draft['plan']['plan_id'],attempt['attempt_id'],'f'*64,*self.review.binding))
        selected=self.event();before=self.source.read_bytes(),self.state.read_bytes()
        report=self.c.recover_history(selected,self.saved)
        self.assertEqual(report['evidence'],'MISMATCH')
        self.assertEqual(report['status']['apply_state'],'APPLYING')
        self.assertFalse(report['reconciled']);self.assertFalse(report['retry_permitted'])
        self.assertEqual(before,(self.source.read_bytes(),self.state.read_bytes()))

    def test_recovery_rechecks_live_binding_but_history_stays_session_scoped(self):
        self.register();selected=self.event()
        self.source.rename(self.root/'previous.sqlite');init_write_demo(self.source)
        before=self.source.read_bytes(),self.state.read_bytes()
        self.assertEqual(self.c.history()['events'][0]['plan_id'],selected['plan_id'])
        with patch('dbnavi.studio_change.sqlite_apply.reconcile_change') as reconcile,self.assertRaises(NaviError):
            self.c.recover_history(selected,self.saved)
        reconcile.assert_not_called()
        self.assertEqual(before,(self.source.read_bytes(),self.state.read_bytes()))


if __name__=='__main__':
    unittest.main()
