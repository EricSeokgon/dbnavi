"""Local AI readiness using Tcl variables and widget stubs; no native-display claim."""
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from dbnavi.core import NaviError
from dbnavi.llm import DEFAULT_ENDPOINT
from dbnavi.studio_ai_panel import AIInputError, AIQueryPanel, CONSENT_HINT, SELECT_TABLES_HINT


class StudioAIReadinessTests(unittest.TestCase):
    def setUp(self):
        try:
            import tkinter as tk
        except ImportError:
            self.skipTest('Tkinter is unavailable')
        try:
            interpreter=tk.Tcl()
        except tk.TclError:
            self.skipTest('A Tcl interpreter is unavailable')
        network=patch('dbnavi.llm.http.client.HTTPConnection')
        self.http=network.start();self.addCleanup(network.stop)
        completion=patch('dbnavi.llm.LocalChatModel.complete')
        self.complete=completion.start();self.addCleanup(completion.stop)
        self.client=SimpleNamespace(dialect='sqlite',call=Mock(),query=Mock())
        panel=AIQueryPanel.__new__(AIQueryPanel)
        panel.app=SimpleNamespace(root=interpreter,busy=False,closed=False,client=self.client,
                                  objects=Mock(),_submit=Mock(),status=tk.StringVar(master=interpreter))
        panel.app.objects.selection.return_value=('source-orders',)
        panel.resetting=False
        panel.names=('orders','customers','products','regions','notes')
        panel.tables=Mock();panel.tables.curselection.return_value=(0,)
        panel.question=Mock();panel.question.get.return_value='List order amounts.'
        panel.assistant=Mock(can_run=False,can_repair=False,settings=None,review_text='',state='empty')
        panel.assistant.generate.return_value='proposed'
        def clear_assistant():
            panel.assistant.can_run=False
            panel.assistant.can_repair=False
            panel.assistant.settings=None
            panel.assistant.review_text=''
            panel.assistant.state='empty'
        panel.assistant.clear.side_effect=clear_assistant
        for name,value in (('endpoint',DEFAULT_ENDPOINT),('model','fixture-model'),('rows','100'),
                           ('timeout','1500'),('llm_timeout','180'),('reasoning_effort','none')):
            setattr(panel,name,tk.StringVar(master=interpreter,value=value))
        panel.consent=tk.BooleanVar(master=interpreter,value=False)
        panel.readiness=tk.StringVar(master=interpreter)
        panel.status=tk.StringVar(master=interpreter,value='Completed read status')
        panel.result_status=tk.StringVar(master=interpreter,value='Existing result status')
        panel.entries=[Mock(),Mock()]
        for name in ('reasoning_effort_box','consent_box','generate_button','repair_button','run_button','clear_button'):
            setattr(panel,name,Mock())
        panel._review=Mock();panel._clear_grid=Mock()
        for variable in (panel.endpoint,panel.model,panel.rows,panel.timeout,panel.llm_timeout,panel.reasoning_effort):
            variable.trace_add('write',panel._changed)
        panel.consent.trace_add('write',lambda *_:panel.controls())
        self.panel=panel

    def assert_no_io(self):
        self.panel.app._submit.assert_not_called()
        self.panel.assistant.generate.assert_not_called()
        self.panel.assistant.model_factory.assert_not_called()
        self.client.call.assert_not_called()
        self.client.query.assert_not_called()
        self.http.assert_not_called()
        self.complete.assert_not_called()

    def test_actual_ai_selection_controls_generate_independently_of_explorer(self):
        panel=self.panel
        self.assertEqual(panel.app.objects.selection(),('source-orders',))
        for selected,ready in (((),False),((0,),True),((0,1,2,3),True),((0,1,2,3,4),False)):
            with self.subTest(selected=selected):
                panel.tables.curselection.return_value=selected
                panel.consent.set(True)
                panel.controls()
                panel.generate_button.configure.assert_called_with(state='normal' if ready else 'disabled')
                self.assertEqual(panel._readiness()[0],ready)
                if ready:
                    self.assertEqual(panel._inputs()[1],tuple(panel.names[i] for i in selected))
                else:
                    self.assertEqual(panel.readiness.get(),SELECT_TABLES_HINT)
                    panel.generate()
                    self.assertEqual(panel.status.get(),SELECT_TABLES_HINT)
                    self.assertFalse(panel.consent.get())
                self.assertEqual(panel.tables.curselection(),selected)
        panel.tables.selection_set.assert_not_called()
        panel.tables.selection_clear.assert_not_called()
        self.assert_no_io()

    def test_valid_inputs_require_fresh_consent_and_schedule_only_on_request(self):
        panel=self.panel
        panel.controls()
        panel.generate_button.configure.assert_called_with(state='disabled')
        self.assertEqual(panel.readiness.get(),CONSENT_HINT)
        panel.generate()
        self.assert_no_io()
        panel.consent.set(True)
        panel.generate_button.configure.assert_called_with(state='normal')
        self.assert_no_io()
        panel.generate()
        self.assertFalse(panel.consent.get())
        panel.app._submit.assert_called_once()
        panel.assistant.generate.assert_not_called()
        worker=panel.app._submit.call_args.args[1]
        self.assertEqual(worker(),(True,'proposed'))
        panel.assistant.generate.assert_called_once_with('List order amounts.',('orders',),DEFAULT_ENDPOINT,
            'fixture-model',100,1500,consent=True,llm_timeout_seconds=180,reasoning_effort='none')
        self.http.assert_not_called()
        self.client.call.assert_not_called()

    def test_invalid_local_fields_have_specific_guidance_before_worker(self):
        panel=self.panel
        cases=(('question','','Enter a question'),('question','   ','Enter a question'),
               ('question','x'*2001,'Enter a question'),('question','x\x00y','Enter a question'),
               ('model','','local model name'),('model','bad model','local model name'),
               ('model','x'*129,'local model name'),('endpoint','','local chat-completions endpoint'),
               ('endpoint','http://example.org:11434/v1/chat/completions','literal 127.0.0.1'),
               ('endpoint','http://localhost:11434/v1/chat/completions','literal 127.0.0.1'),
               ('endpoint','http://127.0.0.1:11434/api/chat','literal 127.0.0.1'),
               ('rows','0','Rows must'),('rows','201','Rows must'),('rows','bad','Rows must'),
               ('timeout','0','DB timeout must'),('timeout','5001','DB timeout must'),('timeout','1.5','DB timeout must'),
               ('llm_timeout','0','Model timeout must'),('llm_timeout','601','Model timeout must'),
               ('llm_timeout','bad','Model timeout must'),('reasoning_effort','unsupported','listed reasoning effort'))
        for field,value,hint in cases:
            with self.subTest(field=field,value=value):
                if field=='question':
                    previous=panel.question.get.return_value
                    panel.question.get.return_value=value
                else:
                    previous=getattr(panel,field).get()
                    getattr(panel,field).set(value)
                panel.consent.set(True)
                panel.controls()
                panel.generate_button.configure.assert_called_with(state='disabled')
                self.assertIn(hint,panel.readiness.get())
                with self.assertRaises(AIInputError):panel._inputs()
                panel.generate()
                self.assertIn(hint,panel.status.get())
                self.assertFalse(panel.consent.get())
                self.assert_no_io()
                if field=='question':panel.question.get.return_value=previous
                else:getattr(panel,field).set(previous)

    def test_valid_bounds_and_ipv6_use_existing_policy_without_io(self):
        panel=self.panel
        for rows,db_ms,model_s in ((1,1,1),(200,5000,600)):
            panel.rows.set(str(rows));panel.timeout.set(str(db_ms));panel.llm_timeout.set(str(model_s))
            panel.endpoint.set('http://[::1]:11434/v1/chat/completions')
            panel.consent.set(True)
            self.assertEqual(panel._inputs()[4:],(rows,db_ms,model_s,'none'))
            self.assertTrue(panel._readiness()[0])
            panel.generate_button.configure.assert_called_with(state='normal')
        self.assert_no_io()

    def test_busy_disconnected_and_closed_never_schedule_generation(self):
        panel=self.panel
        panel.consent.set(True)
        panel.app.busy=True
        panel.controls()
        panel.generate_button.configure.assert_called_with(state='disabled')
        panel.reasoning_effort_box.configure.assert_called_with(state='disabled')
        self.assertIn('Wait',panel.readiness.get())
        panel.generate()
        panel.app.busy=False
        panel.app.client=None
        panel.controls()
        panel.generate_button.configure.assert_called_with(state='disabled')
        self.assertIn('Connect a source',panel.readiness.get())
        panel.generate()
        self.assertIn('Connect a source',panel.status.get())
        panel.app.client=self.client
        panel.consent.set(True)
        panel.reasoning_effort_box.configure.assert_called_with(state='readonly')
        panel.app.closed=True
        self.assertFalse(panel._readiness()[0])
        panel.generate()
        self.assert_no_io()

    def test_readiness_updates_preserve_completed_status_and_exact_review(self):
        panel=self.panel
        panel.assistant.review_text='Existing exact review'
        panel.assistant.state='executed'
        panel.controls()
        self.assertEqual(panel.readiness.get(),CONSENT_HINT)
        panel.consent.set(True)
        self.assertEqual(panel.status.get(),'Completed read status')
        self.assertEqual(panel.result_status.get(),'Existing result status')
        self.assertEqual(panel.assistant.review_text,'Existing exact review')
        panel.assistant.clear.assert_not_called()
        panel._review.assert_not_called()
        panel._clear_grid.assert_not_called()
        self.assert_no_io()

    def test_input_and_scope_edits_clear_stale_proposal_and_consent(self):
        panel=self.panel
        for change in ('model','selection'):
            with self.subTest(change=change):
                panel.assistant.can_run=True
                panel.assistant.can_repair=True
                panel.assistant.settings=object()
                panel.consent.set(True)
                if change=='model':panel.model.set('another-model')
                else:
                    panel.tables.curselection.return_value=(1,)
                    panel._changed()
                self.assertFalse(panel.assistant.can_run)
                self.assertFalse(panel.assistant.can_repair)
                self.assertIsNone(panel.assistant.settings)
                self.assertFalse(panel.consent.get())
                panel._review.assert_called_with('')
                panel.generate_button.configure.assert_called_with(state='disabled')
                self.assertEqual(panel.readiness.get(),CONSENT_HINT)
        self.assert_no_io()

    def test_local_validator_exception_text_is_not_displayed(self):
        panel=self.panel
        with patch('dbnavi.studio_ai_panel.LocalChatModel',side_effect=NaviError('INVALID_ARGUMENT','private value')):
            panel.consent.set(True)
            panel.controls()
            panel.generate()
        self.assertIn('literal 127.0.0.1',panel.readiness.get())
        self.assertNotIn('private value',panel.readiness.get()+panel.status.get())
        self.assert_no_io()


if __name__=='__main__':
    unittest.main()
