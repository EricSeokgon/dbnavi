"""Studio's AI controller uses fake models and actual synthetic read adapters."""
from pathlib import Path
import json
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from dbnavi.audit import AuditStore,AuditedService,init_audit
from dbnavi.cli import init_demo
from dbnavi.core import NaviError,Service,SQLiteAdapter
from dbnavi.llm import DEFAULT_ENDPOINT
from dbnavi.studio_client import StudioClient
from dbnavi.studio_ai import StudioAssistant
from dbnavi.studio_ai_panel import AIQueryPanel, SERVER_DEFAULT_EFFORT

QUESTION='고객 1의 주문 ID와 금액을 조회해줘'
PLAN={'kind':'select','table':'orders','columns':['id','amount'],
      'filters':[{'column':'customer_id','op':'=','value':1}],
      'order_by':{'column':'id','direction':'asc'},'reason':'Synthetic query'}
REVISED={**PLAN,'columns':['id']}


class StudioAITests(unittest.TestCase):
    def setUp(self):
        td=tempfile.TemporaryDirectory();self.addCleanup(td.cleanup)
        self.path=Path(td.name)/'demo.sqlite';init_demo(self.path)
        self.adapter=SQLiteAdapter(self.path,['customers','orders'],relational_read=True)
        self.core=Service(self.adapter)
        self.backend=Mock(wraps=self.core)
        self.client=StudioClient(self.backend)
        self.client.refresh()
        self.model=Mock()
        self.model.complete.return_value=PLAN
        self.factory=Mock(return_value=self.model)
        self.assistant=StudioAssistant(self.client,self.factory)
        self.backend.reset_mock()

    def generate(self,**kwargs):
        return self.assistant.generate(QUESTION,kwargs.pop('tables',('orders',)),DEFAULT_ENDPOINT,
                                       'fake-model',consent=kwargs.pop('consent',True),**kwargs)

    def execute(self):
        return self.assistant.execute(self.assistant.review_text,confirmed=True)

    def fail_read(self,code):
        def call(request):
            if request['method']=='query.read':
                return {'version':request['version'],'request_id':request['request_id'],'ok':False,
                        'error':{'code':code,'message':'private backend diagnostic'}}
            return self.core.call(request)
        self.backend.call.side_effect=call

    def panel_without_widgets(self):
        """Real Tcl variables exercise input guards without claiming a Tk display test."""
        try:
            import tkinter as tk
        except ImportError:
            self.skipTest('Tkinter is unavailable')
        try:
            interpreter=tk.Tcl()
        except tk.TclError:
            self.skipTest('A Tcl interpreter is unavailable')
        panel=AIQueryPanel.__new__(AIQueryPanel)
        panel.app=SimpleNamespace(root=interpreter,busy=False,closed=False,client=self.client)
        panel.resetting=False
        panel.assistant=self.assistant
        panel.names=('orders',)
        panel.question=Mock();panel.question.get.return_value=QUESTION
        panel.tables=Mock();panel.tables.curselection.return_value=(0,)
        for name,value in (('endpoint',DEFAULT_ENDPOINT),('model','fake-model'),('rows','100'),
                           ('timeout','1500'),('llm_timeout','20'),('reasoning_effort',SERVER_DEFAULT_EFFORT)):
            setattr(panel,name,tk.StringVar(master=interpreter,value=value))
        panel.consent=tk.BooleanVar(master=interpreter,value=True)
        panel.status=tk.StringVar(master=interpreter,value='')
        panel.readiness=tk.StringVar(master=interpreter,value='')
        panel._review=Mock();panel._clear_grid=Mock();panel.controls=Mock()
        for variable in (panel.llm_timeout,panel.reasoning_effort):
            variable.trace_add('write',panel._changed)
        return panel

    def test_metadata_only_scope_then_exact_reviewed_execution(self):
        before=self.path.read_bytes()
        with patch.object(self.adapter,'query',side_effect=AssertionError('planning must not read rows')):
            self.assertEqual(self.generate(),'proposed')
        self.assertEqual(self.path.read_bytes(),before)
        self.factory.assert_called_once_with(DEFAULT_ENDPOINT,'fake-model',timeout=20,reasoning_effort=None)
        payload=self.model.complete.call_args.args[1]
        self.assertEqual([t['table'] for t in payload['context']['tables']],['orders'])
        self.assertFalse(payload['context']['relational_read'])
        self.assertNotIn('customers',json.dumps(payload))
        self.assertNotIn('Demo A',json.dumps(payload))
        self.assertEqual([c.args[0]['method'] for c in self.backend.call.call_args_list],
                         ['capabilities.get','schema.list','schema.describe'])
        shown=self.assistant.review_text
        self.assertEqual(json.loads(shown)['llm_timeout_seconds'],20)
        self.assertIsNone(json.loads(shown)['reasoning_effort'])
        proposal=json.loads(shown)['proposal']
        self.assertEqual(proposal['request']['params']['parameters'],[1])
        self.assertTrue(self.assistant.can_run)
        grid=self.execute()
        self.assertEqual(grid.rows,(('1','12000'),('2','8000')))
        self.assertEqual(self.backend.call.call_args.args[0],proposal['request'])
        self.assertEqual(self.model.complete.call_count,1)
        self.assertFalse(self.assistant.can_run)
        with self.assertRaises(NaviError):self.execute()
        self.assertEqual(self.path.read_bytes(),before)

    def test_explicit_model_controls_preserve_positional_db_limits_and_exact_review(self):
        self.assertEqual(self.assistant.generate(QUESTION,('orders',),DEFAULT_ENDPOINT,'fake-model',7,2300,
            consent=True,llm_timeout_seconds=180,reasoning_effort='none'),'proposed')
        self.factory.assert_called_once_with(DEFAULT_ENDPOINT,'fake-model',timeout=180,reasoning_effort='none')
        settings=self.assistant.settings
        self.assertEqual((settings.llm_timeout_seconds,settings.reasoning_effort),(180,'none'))
        shown=json.loads(self.assistant.review_text)
        self.assertEqual((shown['llm_timeout_seconds'],shown['reasoning_effort']),(180,'none'))
        params=shown['proposal']['request']['params']
        self.assertEqual(set(params),{'sql','parameters','max_rows','timeout_ms'})
        self.assertEqual((params['max_rows'],params['timeout_ms']),(7,2300))
        self.execute()
        self.assertEqual(self.backend.call.call_args.args[0],shown['proposal']['request'])

    def test_invalid_model_controls_rejected_before_injected_factory_or_source(self):
        cases=({'llm_timeout_seconds':0},{'llm_timeout_seconds':601},{'llm_timeout_seconds':True},
               {'llm_timeout_seconds':20.0},{'llm_timeout_seconds':'180'},
               {'reasoning_effort':'unsupported'},{'reasoning_effort':''},{'reasoning_effort':False})
        for kwargs in cases:
            with self.subTest(kwargs=kwargs),self.assertRaises(NaviError) as caught:
                self.generate(**kwargs)
            self.assertEqual(caught.exception.code,'INVALID_ARGUMENT')
            self.assertIsNone(self.assistant.settings)
        self.backend.call.assert_not_called()
        self.factory.assert_not_called()
        self.assertFalse(self.assistant.can_run)

    def test_headless_panel_default_none_and_changed_control_execution_guard(self):
        for name,value in (('llm_timeout','180'),('reasoning_effort','none')):
            with self.subTest(control=name):
                panel=self.panel_without_widgets()
                self.assertEqual(panel._inputs()[-2:],(20,None))
                self.generate()
                self.assertTrue(panel._same_inputs())
                self.backend.reset_mock();self.factory.reset_mock()
                # Widgets are disabled while busy, but a programmatic edit can still occur.
                panel.app.busy=True
                getattr(panel,name).set(value)
                self.assertTrue(self.assistant.can_run)
                panel.app.busy=False
                self.assertFalse(panel._same_inputs())
                if name=='reasoning_effort':
                    self.assertEqual(panel._inputs()[-1],'none')
                # Even if a widget edit notification was missed, execution rechecks both controls.
                panel.execute()
                self.assertFalse(self.assistant.can_run)
                self.assertFalse(panel.consent.get())
                self.assertIsNone(self.assistant.settings)
                self.backend.call.assert_not_called()
                self.factory.assert_not_called()

    def test_headless_panel_control_edit_clears_proposal_and_consent(self):
        for name,value in (('llm_timeout','180'),('reasoning_effort','none')):
            with self.subTest(control=name):
                panel=self.panel_without_widgets()
                self.generate()
                self.backend.reset_mock();self.factory.reset_mock()
                getattr(panel,name).set(value)
                self.assertEqual(self.assistant.state,'empty')
                self.assertFalse(panel.consent.get())
                panel._review.assert_called_once_with('')
                self.backend.call.assert_not_called()
                self.factory.assert_not_called()

    def test_headless_panel_generation_passes_model_controls_as_keywords(self):
        for label,effort in ((SERVER_DEFAULT_EFFORT,None),('none','none')):
            with self.subTest(effort=label):
                panel=self.panel_without_widgets()
                panel.llm_timeout.set('180')
                panel.reasoning_effort.set(label)
                panel.consent.set(True)
                panel._submit=Mock(side_effect=lambda _message,work,_done:work())
                self.factory.reset_mock()
                panel.generate()
                self.factory.assert_called_once_with(DEFAULT_ENDPOINT,'fake-model',timeout=180,
                                                     reasoning_effort=effort)
                self.assertFalse(panel.consent.get())
                self.assertTrue(self.assistant.can_run)
                self.assertEqual(self.assistant.settings.timeout_ms,1500)

    def test_headless_panel_busy_restores_reasoning_selector_to_readonly(self):
        panel=self.panel_without_widgets()
        panel.app.client=self.client
        panel.llm_timeout_entry=Mock()
        panel.entries=[panel.llm_timeout_entry]
        for name in ('reasoning_effort_box','consent_box','generate_button','repair_button','run_button','clear_button'):
            setattr(panel,name,Mock())
        panel.app.busy=True
        AIQueryPanel.controls(panel)
        panel.llm_timeout_entry.configure.assert_called_with(state='disabled')
        panel.reasoning_effort_box.configure.assert_called_with(state='disabled')
        panel.app.busy=False
        AIQueryPanel.controls(panel)
        panel.llm_timeout_entry.configure.assert_called_with(state='normal')
        panel.reasoning_effort_box.configure.assert_called_with(state='readonly')

    def test_consent_and_scope_rejected_before_model_or_source(self):
        for kwargs in ({'consent':False},{'tables':()},{'tables':['private_notes']},
                       {'tables':['orders','orders']},{'tables':['orders']*5},{'max_rows':201}):
            with self.subTest(kwargs=kwargs),self.assertRaises(NaviError):
                self.generate(**kwargs)
        self.backend.call.assert_not_called()
        self.factory.assert_not_called()
        self.assertFalse(self.assistant.can_run)

    def test_non_loopback_model_endpoint_rejected(self):
        assistant=StudioAssistant(self.client)
        with self.assertRaises(NaviError):
            assistant.generate(QUESTION,['orders'],'https://example.org/v1/chat/completions','model',consent=True)
        self.backend.call.assert_not_called()

    def test_reject_raw_sql_hidden_table_and_relational_output(self):
        for candidate in ({**PLAN,'sql':'DELETE FROM orders'},
                          {**PLAN,'table':'private_notes'},
                          {**PLAN,'table':'customers','columns':['name'],'filters':[]},
                          {'kind':'relational','plan':{},'reason':'unsupported GUI profile'}):
            self.model.complete.return_value=candidate
            with self.assertRaises(NaviError):self.generate()
            self.assertFalse(self.assistant.can_run)
        self.assertNotIn('query.read',[c.args[0]['method'] for c in self.backend.call.call_args_list])

    def test_clarify_never_authorizes_execution(self):
        self.model.complete.return_value={'kind':'clarify','reason':'Need a customer identifier'}
        self.assertEqual(self.generate(),'clarification_required')
        self.assertFalse(self.assistant.can_run)
        self.assertFalse(self.assistant.can_repair)
        with self.assertRaises(NaviError):self.execute()

    def test_exact_display_and_separate_confirmation_required(self):
        self.generate()
        self.backend.reset_mock()
        shown=self.assistant.review_text
        for text,confirmed in ((shown+' ',True),(shown,False),(shown,1)):
            with self.assertRaises(NaviError):
                self.assistant.execute(text,confirmed=confirmed)
        self.backend.call.assert_not_called()
        self.assertTrue(self.assistant.can_run)
        self.execute()
        self.assertEqual(self.backend.call.call_count,1)

    def test_scope_revoked_before_planning_or_execution(self):
        self.adapter.allowed=frozenset(['customers'])
        with self.assertRaises(NaviError):self.generate()
        self.model.complete.assert_not_called()
        self.adapter.allowed=frozenset(['orders','customers'])
        self.generate()
        self.adapter.allowed=frozenset(['customers'])
        with self.assertRaises(NaviError):self.execute()
        self.assertFalse(self.assistant.can_repair)
        self.assertFalse(self.assistant.can_run)

    def test_query_failure_one_explicit_distinct_replan_and_second_review(self):
        self.generate(llm_timeout_seconds=180,reasoning_effort='none')
        self.fail_read('QUERY_FAILED')
        with self.assertRaises(NaviError):self.execute()
        self.assertTrue(self.assistant.can_repair)
        self.assertEqual(self.assistant.diagnostic()['error_code'],'QUERY_FAILED')
        with self.assertRaises(NaviError):self.assistant.replan()
        self.assertEqual(self.model.complete.call_count,1)
        self.model.complete.return_value=REVISED
        self.assertEqual(self.assistant.replan(consent=True),'proposed')
        self.assertEqual(len(self.factory.call_args_list),2)
        for call in self.factory.call_args_list:
            self.assertEqual(call.args,(DEFAULT_ENDPOINT,'fake-model'))
            self.assertEqual(call.kwargs,{'timeout':180,'reasoning_effort':'none'})
        shown=json.loads(self.assistant.review_text)
        self.assertEqual((shown['llm_timeout_seconds'],shown['reasoning_effort']),(180,'none'))
        self.assertEqual(shown['proposal']['request']['params']['timeout_ms'],1500)
        payload=self.model.complete.call_args.args[1]
        self.assertEqual(payload['diagnostic']['previous_error_code'],'QUERY_FAILED')
        self.assertNotIn('private backend diagnostic',json.dumps(payload))
        self.assertNotIn('SELECT id, amount',json.dumps(payload))
        self.assertTrue(self.assistant.can_run)
        self.assertFalse(self.assistant.can_repair)
        # No automatic dispatch after proposing a correction.
        self.assertEqual(sum(c.args[0]['method']=='query.read' for c in self.backend.call.call_args_list),1)
        with self.assertRaises(NaviError):self.execute()
        self.assertFalse(self.assistant.can_repair)
        self.assertEqual(self.model.complete.call_count,2)

    def test_unchanged_replan_consumed_without_execution(self):
        self.generate();self.fail_read('QUERY_FAILED')
        with self.assertRaises(NaviError):self.execute()
        self.assertEqual(self.assistant.replan(consent=True),'unchanged')
        self.assertFalse(self.assistant.can_run)
        self.assertFalse(self.assistant.can_repair)

    def test_nonrepairable_failures_and_clear(self):
        for code in ('SQL_DENIED','OBJECT_NOT_FOUND','QUERY_TIMEOUT','SOURCE_UNAVAILABLE','RESULT_LIMIT'):
            self.backend.call.side_effect=None
            self.generate()
            self.fail_read(code)
            with self.assertRaises(NaviError):self.execute()
            self.assertFalse(self.assistant.can_repair)
            with self.assertRaises(NaviError):self.assistant.replan(consent=True)
        self.assistant.clear()
        self.assertEqual(self.assistant.review_text,'')
        self.assertFalse(self.assistant.can_run)
        self.assertIsNone(self.assistant.settings)

    def test_existing_audit_wrapper_preserved(self):
        path=self.path.parent/'audit.sqlite';init_audit(path)
        store=AuditStore(path)
        client=StudioClient(AuditedService(self.core,store,'cli'))
        client.refresh()
        a=StudioAssistant(client,self.factory)
        a.generate(QUESTION,['orders'],DEFAULT_ENDPOINT,'fake-model',consent=True)
        self.assertEqual(store.history()['events'],[])
        a.execute(a.review_text,confirmed=True)
        event=store.history()['events'][0]
        self.assertEqual(event['status'],'succeeded')
        # Studio reuses the existing cli audit transport; this is not independent approval.
        self.assertEqual(event['review'],'not_recorded')
        self.assertNotIn(QUESTION,json.dumps(event))
