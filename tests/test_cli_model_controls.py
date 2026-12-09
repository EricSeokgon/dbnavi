"""CLI runtime-control plumbing with a synthetic source and local HTTP fixture.

The canned model responses verify host behavior, not model accuracy.
"""
import copy
from contextlib import redirect_stderr, redirect_stdout
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

from dbnavi import cli
from dbnavi.core import Service, VERSION
from dbnavi.llm import LocalChatModel


PLAN = {'kind': 'select', 'table': 'orders', 'columns': ['id', 'amount'],
        'filters': [], 'order_by': {'column': 'amount', 'direction': 'desc'},
        'reason': 'Synthetic fixture response'}


class Terminal(io.StringIO):
    def isatty(self):
        return True


class CLIModelControlsTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.db = Path(temporary.name) / 'demo.sqlite'
        cli.init_demo(self.db)
        self.received = []
        self.plans = [copy.deepcopy(PLAN)]
        case = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
                case.received.append((self.path, body))
                plan = case.plans[min(len(case.received) - 1, len(case.plans) - 1)]
                raw = json.dumps({'model': body['model'], 'choices': [{
                    'finish_reason': 'stop',
                    'message': {'role': 'assistant', 'content': json.dumps(plan)}}]}).encode()
                self.send_response(200)
                self.send_header('Content-Type', 'application/json')
                self.send_header('Content-Length', str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def log_message(self, *args):
                pass

        self.server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        self.thread = threading.Thread(target=self.server.serve_forever,
                                       kwargs={'poll_interval': 0.01}, daemon=True)
        self.thread.start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.thread.join)
        self.addCleanup(self.server.shutdown)
        self.url = f'http://127.0.0.1:{self.server.server_port}/v1/chat/completions'

    def argv(self, *options, consent=True):
        args = ['ask', 'Show id and amount from orders sorted by amount descending.',
                '--db', str(self.db), '--allow-table', 'orders', '--table', 'orders',
                '--model', 'fixture-model', '--llm-url', self.url]
        if consent:
            args.append('--allow-metadata-to-model')
        return args + list(options)

    def invoke(self, *options, consent=True, input_stream=None):
        output, errors = io.StringIO(), io.StringIO()
        with (redirect_stdout(output), redirect_stderr(errors),
              patch.object(cli.sys, 'stdin', input_stream or io.StringIO()),
              patch.dict('os.environ', {'DBNAVI_RELATIONAL_READ': '0'})):
            status = cli.main(self.argv(*options, consent=consent))
        return status, json.loads(output.getvalue()), errors.getvalue()

    def test_defaults_keep_model_timeout_and_omit_reasoning_field(self):
        with patch('dbnavi.llm.http.client.HTTPConnection', wraps=HTTPConnection) as connection:
            status, result, _ = self.invoke()
        self.assertEqual(status, 0)
        self.assertEqual(result['status'], 'proposed')
        self.assertFalse(result['executed'])
        self.assertEqual(result['request']['params']['timeout_ms'], 1500)
        connection.assert_called_once()
        self.assertEqual(connection.call_args.kwargs['timeout'], 20)
        self.assertEqual(len(self.received), 1)
        path, body = self.received[0]
        self.assertEqual(path, '/v1/chat/completions')
        self.assertNotIn('reasoning_effort', body)
        self.assertEqual(body['max_tokens'], 1024)
        self.assertEqual(body['temperature'], 0)
        self.assertFalse(body['stream'])

    def test_explicit_model_controls_leave_database_timeout_independent(self):
        with patch('dbnavi.llm.http.client.HTTPConnection', wraps=HTTPConnection) as connection:
            status, result, _ = self.invoke('--llm-timeout', '180', '--reasoning-effort', 'none',
                                            '--timeout-ms', '3200')
        self.assertEqual(status, 0)
        self.assertEqual(result['request']['params']['timeout_ms'], 3200)
        self.assertEqual(result['request']['params']['sql'],
                         'SELECT id, amount FROM orders ORDER BY amount DESC')
        self.assertFalse(result['executed'])
        self.assertEqual(connection.call_args.kwargs['timeout'], 180)
        self.assertEqual(self.received[0][1]['reasoning_effort'], 'none')
        self.assertEqual(self.received[0][1]['max_tokens'], 1024)

    def test_invalid_timeout_bounds_fail_before_source_or_model_construction(self):
        for timeout in ('0', '-1', '601'):
            with (self.subTest(timeout=timeout), patch.object(cli, 'SQLiteAdapter') as sqlite_source,
                  patch.object(cli, 'JdbcService') as jdbc_source,
                  patch.object(cli, 'LocalChatModel') as model):
                status, result, _ = self.invoke('--llm-timeout', timeout)
                self.assertEqual(status, 2)
                self.assertEqual(result['error']['code'], 'INVALID_ARGUMENT')
                sqlite_source.assert_not_called()
                jdbc_source.assert_not_called()
                model.assert_not_called()
        self.assertFalse(self.received)

    def test_noninteger_timeout_and_unknown_effort_fail_during_parsing(self):
        for options in (('--llm-timeout', '1.5'), ('--llm-timeout', 'none'),
                        ('--reasoning-effort', 'auto')):
            with (self.subTest(options=options), redirect_stderr(io.StringIO()),
                  patch.object(cli, 'SQLiteAdapter') as sqlite_source,
                  patch.object(cli, 'JdbcService') as jdbc_source,
                  patch.object(cli, 'LocalChatModel') as model,
                  self.assertRaises(SystemExit) as raised):
                cli.main(self.argv(*options))
            self.assertEqual(raised.exception.code, 2)
            sqlite_source.assert_not_called()
            jdbc_source.assert_not_called()
            model.assert_not_called()
        self.assertFalse(self.received)

    def test_metadata_consent_is_required_before_control_validation_or_activity(self):
        for timeout in ('180', '0'):
            with (self.subTest(timeout=timeout),
                  patch.object(cli, 'validate_model_controls') as validate,
                  patch.object(cli, 'SQLiteAdapter') as sqlite_source,
                  patch.object(cli, 'JdbcService') as jdbc_source,
                  patch.object(cli, 'LocalChatModel') as model):
                status, result, _ = self.invoke('--llm-timeout', timeout,
                                                '--reasoning-effort', 'none', consent=False)
                self.assertEqual(status, 2)
                self.assertIn('--allow-metadata-to-model', result['error']['message'])
                validate.assert_not_called()
                sqlite_source.assert_not_called()
                jdbc_source.assert_not_called()
                model.assert_not_called()
        self.assertFalse(self.received)

    def test_explicit_repair_reuses_model_controls_and_database_limits(self):
        self.plans.append({**copy.deepcopy(PLAN), 'columns': ['id']})
        dispatched = []

        class FailFirstRead(Service):
            def call(self, request):
                if request['method'] == 'query.read':
                    dispatched.append(copy.deepcopy(request))
                    if len(dispatched) == 1:
                        return {'version': VERSION, 'request_id': request['request_id'], 'ok': False,
                                'error': {'code': 'QUERY_FAILED', 'message': 'Synthetic failure'}}
                return super().call(request)

        with (patch.object(cli, 'Service', FailFirstRead),
              patch.object(cli, 'LocalChatModel', wraps=LocalChatModel) as model,
              patch('dbnavi.llm.http.client.HTTPConnection', wraps=HTTPConnection) as connection):
            status, result, review = self.invoke(
                '--llm-timeout', '180', '--reasoning-effort', 'none', '--timeout-ms', '3200',
                '--execute', '--repair-on-failure',
                input_stream=Terminal('EXECUTE\nREPLAN\nEXECUTE\n'))
        self.assertEqual(status, 0)
        self.assertEqual(result['status'], 'executed')
        self.assertEqual(result['repair']['status'], 'reviewed_new_proposal')
        self.assertEqual(result['repair']['attempts'], 1)
        model.assert_called_once_with(self.url, 'fixture-model', timeout=180, reasoning_effort='none')
        self.assertEqual(connection.call_count, 2)
        self.assertTrue(all(call.kwargs['timeout'] == 180 for call in connection.call_args_list))
        self.assertEqual(len(self.received), 2)
        self.assertTrue(all(body['reasoning_effort'] == 'none' for _, body in self.received))
        self.assertEqual(len(dispatched), 2)
        self.assertEqual([request['params']['timeout_ms'] for request in dispatched], [3200, 3200])
        self.assertIn('REPLAN', review)
        diagnostic = json.loads(self.received[1][1]['messages'][1]['content'])['diagnostic']
        self.assertEqual(diagnostic['previous_error_code'], 'QUERY_FAILED')

    def test_controls_are_not_exposed_by_change_proposal_command(self):
        output = io.StringIO()
        with redirect_stdout(output), self.assertRaises(SystemExit) as raised:
            cli.main(['propose-change', '--help'])
        self.assertEqual(raised.exception.code, 0)
        self.assertNotIn('--llm-timeout', output.getvalue())
        self.assertNotIn('--reasoning-effort', output.getvalue())


if __name__ == '__main__':
    unittest.main()
