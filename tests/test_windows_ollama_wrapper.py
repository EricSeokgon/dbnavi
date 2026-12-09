"""Windows wrapper integration against a fake HTTP server, never an LLM.

All generated reports are temporary test fixtures and are not model evidence.
"""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import threading
import unittest

ROOT = Path(__file__).resolve().parents[1]
SHELLS = [path for name in ('powershell', 'pwsh') if (path := shutil.which(name))]


@unittest.skipUnless(os.name == 'nt' and SHELLS, 'Windows PowerShell integration runs in Windows CI')
class WindowsOllamaWrapperTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.model = 'dbnavi-ci-fixture:4k'
        self.calls = []
        self.loaded = False
        case = self

        class Handler(BaseHTTPRequestHandler):
            def respond(self):
                body = (json.loads(self.rfile.read(int(self.headers.get('Content-Length', 0))))
                        if self.command == 'POST' else None)
                case.calls.append((self.path, body))
                entry = {'name': case.model, 'model': case.model, 'digest': 'a' * 64,
                         'size': 18000000000,
                         'details': {'format': 'gguf', 'parameter_size': '27B', 'quantization_level': 'Q4_K_M'}}
                if self.path == '/api/chat':
                    case.loaded = True
                replies = {
                    '/api/version': {'version': 'test-fixture-0'},
                    '/api/tags': {'models': [entry]},
                    '/api/show': {'details': entry['details'], 'parameters': 'num_ctx 4096',
                                  'model_info': {'general.architecture': 'fixture'},
                                  'thinking': {'values': [False, 'low'], 'default': 'low'}},
                    '/api/status': {'cloud': {'disabled': True, 'source': 'env'}},
                    '/api/ps': {'models': [{**entry, 'size_vram': 5000000000, 'context_length': 4096}]
                                if case.loaded else []},
                    '/api/chat': {'model': case.model, 'done': True, 'done_reason': 'load'},
                    '/v1/chat/completions': {
                        'model': case.model, 'choices': [{'finish_reason': 'stop', 'message': {
                            'role': 'assistant', 'content': '{"kind":"clarify","reason":"CI HTTP fixture only"}'}}],
                        'usage': {'prompt_tokens': 10, 'completion_tokens': 5, 'total_tokens': 15}},
                }
                raw = json.dumps(replies.get(self.path, {})).encode()
                self.send_response(200 if self.path in replies else 404)
                self.send_header('Content-Length', str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            do_GET = respond
            do_POST = respond

            def log_message(self, *args):
                pass

        self.server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.endpoint = f'http://127.0.0.1:{self.server.server_port}/v1/chat/completions'

    def run_wrapper(self, output, *extra, shell=None):
        return subprocess.run([shell or SHELLS[0], '-NoProfile', '-NonInteractive', '-File',
                               str(ROOT / 'scripts/verify_local_ollama.ps1'),
                               '-Model', self.model, '-Endpoint', self.endpoint,
                               '-OutputDirectory', str(output), *extra],
                              cwd=ROOT, capture_output=True, text=True, errors='replace', timeout=90)

    def test_default_collects_only_preflight_in_each_installed_shell(self):
        for index, shell in enumerate(SHELLS):
            with self.subTest(shell=Path(shell).name):
                output = Path(self.directory.name) / f'preflight-{index}'
                result = self.run_wrapper(output, shell=shell)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                report = json.loads((output / 'preflight.json').read_text(encoding='utf-8'))
                self.assertEqual(report['status'], 'metadata_collected')
                self.assertFalse(report['load']['requested'])
                self.assertEqual(report['hardware']['schema'], 'dbnavi.hardware/v1')
                self.assertFalse((output / 'evaluation').exists())
        self.assertNotIn('/api/chat', [path for path, _ in self.calls])
        self.assertNotIn('/v1/chat/completions', [path for path, _ in self.calls])

    def test_explicit_load_and_evaluation_write_distinct_evidence(self):
        output = Path(self.directory.name) / 'evaluation'
        result = self.run_wrapper(output, '-LoadModel', '-Evaluate', '-CaseLimit', '2',
                                  '-ReasoningEffort', 'none', '-TimeoutSeconds', '10')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        report = json.loads((output / 'preflight.json').read_text(encoding='utf-8'))
        self.assertEqual(report['status'], 'ready_for_fixture_evaluation')
        self.assertEqual(report['load']['timeout_seconds'], 10)
        self.assertEqual(report['loaded_after']['selected'][0]['size_vram_bytes'], 5000000000)
        self.assertTrue((output / 'evaluation/report.json').is_file())
        self.assertTrue((output / 'evaluation/summary.md').is_file())
        self.assertTrue((output / 'evaluation/attempts.jsonl').is_file())
        prompts = [body for path, body in self.calls if path == '/v1/chat/completions']
        self.assertTrue(prompts)
        self.assertTrue(all(body.get('reasoning_effort') == 'none' for body in prompts))
        self.assertTrue(all(body['model'] == self.model for body in prompts))

    def test_existing_directory_rejected_without_http(self):
        output = Path(self.directory.name) / 'existing'
        output.mkdir()
        marker = output / 'keep.txt'
        marker.write_text('original', encoding='utf-8')
        result = self.run_wrapper(output)
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(marker.read_text(), 'original')
        self.assertEqual(self.calls, [])


if __name__ == '__main__':
    unittest.main()
