import contextlib
import copy
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

from dbnavi.core import NaviError
from scripts.ollama_preflight import (HARDWARE_SCHEMA, MAX_METADATA_BYTES,
                                      OllamaProbe, PreflightError, main,
                                      read_hardware, run_preflight)


class OllamaPreflightTests(unittest.TestCase):
    def setUp(self):
        self.model = 'dbnavi-eval:4k'
        self.loaded = False
        self.calls = []
        self.status = {}
        self.raw = {}
        self.tags = {'models': [{'name': self.model, 'model': self.model,
                                'digest': 'a' * 64, 'size': 18000000000,
                                'details': {'format': 'gguf', 'quantization_level': 'Q4_K_M'}}]}
        self.show = {'model_info': {'general.architecture': 'qwen35', 'qwen35.context_length': 262144},
                     'details': {'format': 'gguf', 'family': 'qwen35', 'parameter_size': '27.3B'},
                     'thinking': {'values': [False, 'low', 'medium', 'xhigh'], 'default': 'medium'},
                     'parameters': 'num_ctx 4096\ntemperature 0.7\nstop "secret stop string"',
                     'system': 'private system content', 'template': 'private template content',
                     'modelfile': 'FROM C:\\Users\\private\\models\\secret',
                     'messages': [{'role': 'user', 'content': 'private message'}],
                     'capabilities': ['completion', 'thinking']}
        self.running = {'models': [{'name': self.model, 'model': self.model,
                                    'digest': 'b' * 64, 'size': 18000000000,
                                    'size_vram': 5000000000, 'context_length': 4096}]}
        case = self

        class Handler(BaseHTTPRequestHandler):
            def respond(self):
                body = json.loads(self.rfile.read(int(self.headers.get('Content-Length', '0')))) \
                       if self.command == 'POST' else None
                case.calls.append((self.command, self.path, body))
                payloads = {'/api/version': {'version': '0.40.21'}, '/api/tags': case.tags,
                            '/api/show': case.show,
                            '/api/status': {'cloud': {'disabled': True, 'source': 'env'}},
                            '/api/ps': case.running if case.loaded else {'models': []},
                            '/api/chat': {'model': case.model, 'done': True, 'done_reason': 'load',
                                          'load_duration': 123, 'total_duration': 456}}
                if self.path == '/api/chat':
                    case.loaded = True
                raw = case.raw.get(self.path, json.dumps(payloads.get(self.path, {})).encode())
                status = case.status.get(self.path, 200)
                self.send_response(status)
                if status == 302:
                    self.send_header('Location', 'http://127.0.0.1:1/other')
                self.send_header('Content-Length', str(len(raw)))
                self.end_headers()
                try:
                    self.wfile.write(raw)
                except OSError:
                    pass

            do_GET = respond
            do_POST = respond

            def log_message(self, *args):
                pass

        self.server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.endpoint = f'http://127.0.0.1:{self.server.server_port}/v1/chat/completions'

    def run_probe(self, **kwargs):
        return run_preflight(self.model, endpoint=self.endpoint, **kwargs)

    def test_default_only_collects_metadata_and_hashes_private_config(self):
        report = self.run_probe()
        self.assertEqual(report['status'], 'metadata_collected')
        self.assertFalse(report['load']['requested'])
        self.assertNotIn('/api/chat', [path for _, path, _ in self.calls])
        self.assertEqual(report['model_config']['suggested_non_thinking_effort'], 'none')
        self.assertEqual(report['model_config']['parameters'], {'num_ctx': 4096, 'temperature': 0.7})
        self.assertTrue(report['cloud_status']['disabled'])
        self.assertFalse(report['policy']['forwarding_independently_verified'])
        text = json.dumps(report)
        for secret in ('private system', 'private template', 'private message', 'secret stop', 'C:\\Users'):
            self.assertNotIn(secret, text)

    def test_explicit_load_empty_chat_and_observed_gpu_evidence(self):
        report = self.run_probe(load_model=True)
        self.assertEqual(report['status'], 'ready_for_fixture_evaluation')
        loads = [body for _, path, body in self.calls if path == '/api/chat']
        self.assertEqual(loads, [{'model': self.model, 'messages': [], 'stream': False,
                                  'keep_alive': '5m', 'options': {'num_ctx': 4096}}])
        loaded = report['loaded_after']['selected'][0]
        self.assertEqual(loaded['size_vram_bytes'], 5000000000)
        self.assertEqual(loaded['digest'], 'b' * 64)
        self.assertEqual(report['selected_model']['digest'], 'a' * 64)
        self.assertEqual(report['load']['server_load_duration_ns'], 123)
        self.assertIn('no_accuracy', report['scope'])

    def test_named_off_and_unknown_controls_are_not_inferred(self):
        self.show['thinking'] = {'values': ['off', 'low', 'high', 'xhigh'], 'default': 'high'}
        self.assertEqual(self.run_probe()['model_config']['suggested_non_thinking_effort'], 'off')
        self.show.pop('thinking')
        self.assertIsNone(self.run_probe()['model_config']['suggested_non_thinking_effort'])
        for invalid in ({'values': [0, 'high'], 'default': 'high'},
                        {'values': [False, False], 'default': False},
                        {'values': ['low'], 'default': 'high'}):
            self.show['thinking'] = invalid
            self.assertIsNone(self.run_probe()['model_config']['thinking'])

    def test_cloud_tag_or_show_never_loaded(self):
        for location in ('tags', 'show'):
            with self.subTest(location=location):
                target = self.tags['models'][0] if location == 'tags' else self.show
                target['remote_host'] = 'https://cloud.example/secret'
                self.calls.clear()
                report = self.run_probe(load_model=True)
                self.assertEqual(report['error']['code'], 'REMOTE_MODEL_DENIED')
                self.assertNotIn('/api/chat', [path for _, path, _ in self.calls])
                self.assertNotIn('cloud.example', json.dumps(report))
                del target['remote_host']

    def test_absent_or_ambiguous_model_no_load(self):
        original = copy.deepcopy(self.tags)
        for models in ([], original['models'] * 2):
            self.tags['models'] = models
            report = self.run_probe(load_model=True)
            self.assertEqual(report['error']['code'], 'MODEL_NOT_INSTALLED')
        self.assertNotIn('/api/chat', [path for _, path, _ in self.calls])

    def test_optional_cloud_status_failure_remains_unknown(self):
        self.status['/api/status'] = 404
        report = self.run_probe()
        self.assertEqual(report['status'], 'metadata_collected')
        self.assertEqual(report['cloud_status'], {'observed': False, 'disabled': None, 'source': None})
        self.status.clear()
        self.raw['/api/status'] = b'{"cloud":{"disabled":true,"source":"unknown"}}'
        self.assertFalse(self.run_probe()['cloud_status']['observed'])

    def test_load_failure_and_context_mismatch_are_not_success(self):
        self.status['/api/chat'] = 500
        self.raw['/api/chat'] = b'{"error":"private host path"}'
        report = self.run_probe(load_model=True)
        self.assertEqual(report['load']['status'], 'failed')
        self.assertEqual(report['status'], 'error')
        self.assertNotIn('private host', json.dumps(report))
        self.status.clear()
        self.raw.clear()
        self.running['models'][0]['context_length'] = 32768
        report = self.run_probe(load_model=True)
        self.assertEqual(report['error']['code'], 'LOAD_NOT_CONFIRMED')

    def test_endpoint_policy_redirect_and_size_bound(self):
        with self.assertRaises(NaviError):
            OllamaProbe('http://localhost:11434/v1/chat/completions', self.model, 20)
        self.assertEqual(self.calls, [])
        self.status['/api/version'] = 302
        self.assertEqual(self.run_probe()['error']['code'], 'HTTP_REJECTED')
        self.assertEqual(len(self.calls), 1)
        self.status.clear()
        self.raw['/api/version'] = b' ' * (MAX_METADATA_BYTES + 1)
        self.assertEqual(self.run_probe()['error']['code'], 'INVALID_METADATA')

    def test_hardware_allowlist_and_utf8_bom(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'hardware.json'
            value = {'schema': HARDWARE_SCHEMA, 'observed_at_utc': '2026-12-09T00:00:00Z',
                     'cpu_name': 'Synthetic CPU', 'ram_total_bytes': 32 * 1024**3,
                     'ram_free_bytes': 16 * 1024**3,
                     'gpus': [{'name': 'Synthetic GPU', 'driver_version': '000.00',
                               'memory_total_mib': 8192, 'memory_free_mib': 6000,
                               'processes': 'private process list'}],
                     'user_name': 'private operator'}
            path.write_text(json.dumps(value), encoding='utf-8-sig')
            clean = read_hardware(path)
            self.assertEqual(clean['ram_total_bytes'], value['ram_total_bytes'])
            self.assertNotIn('private', json.dumps(clean))
            value['ram_free_bytes'] = 64 * 1024**3
            path.write_text(json.dumps(value), encoding='utf-8')
            with self.assertRaises(PreflightError):
                read_hardware(path)

    def test_existing_output_refused_before_any_http(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'preflight.json'
            path.write_text('original', encoding='utf-8')
            with contextlib.redirect_stdout(io.StringIO()):
                result = main(['--model', self.model, '--endpoint', self.endpoint,
                               '--output', str(path), '--load-model'])
            self.assertEqual(result, 2)
            self.assertEqual(self.calls, [])
            self.assertEqual(path.read_text(), 'original')


if __name__ == '__main__':
    unittest.main()
