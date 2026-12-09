"""Collect bounded local Ollama evidence; optionally load an installed model.

No model pull, arbitrary URL, database access, prompt, log-file read, or server
configuration change is performed. A local endpoint is not proof of no egress.
The optional native empty-chat load is kept separate from accuracy evaluation.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import http.client
import json
from pathlib import Path
import re
import time

from dbnavi.core import NaviError
from dbnavi.llm import DEFAULT_ENDPOINT, LocalChatModel, MODEL_NAME
from dbnavi.wire import decode, encode

SCHEMA = 'dbnavi.ollama-preflight/v1'
MAX_METADATA_BYTES = 2 * 1024 * 1024
HARDWARE_SCHEMA = 'dbnavi.hardware/v1'
_PATHS = frozenset(('/api/version', '/api/tags', '/api/show', '/api/ps', '/api/chat', '/api/status'))
_DIGEST = re.compile(r'(?:sha256:)?[0-9a-f]{64}')
_LEVEL = re.compile(r'[a-z][a-z0-9_\-]{0,31}')


class PreflightError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def _utc():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


def _text(value, limit=128):
    if not isinstance(value, str) or len(value) > limit:
        return None
    return value if all(ord(c) >= 32 and ord(c) != 127 for c in value) else None


def _integer(value):
    return value if type(value) is int and 0 <= value < 2**63 else None


def _model_name(value):
    if not isinstance(value, str) or not MODEL_NAME.fullmatch(value):
        return None
    return value if not value.startswith('/') and '://' not in value else None


def _canonical(name):
    return name if ':' in name.rsplit('/', 1)[-1] else name + ':latest'


def _hash(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=True, sort_keys=True,
                                    separators=(',', ':'), allow_nan=False).encode()).hexdigest()


def _details(value):
    value = value if isinstance(value, dict) else {}
    return {key: _text(value.get(key)) for key in
            ('format', 'family', 'parameter_size', 'quantization_level')}


def _thinking(value):
    """Use the server's explicit controls, never infer them from a model name."""
    if not isinstance(value, dict) or not isinstance(value.get('values'), list):
        return None
    levels = value['values']
    if not 1 <= len(levels) <= 16:
        return None
    if any(type(x) is not bool and not (isinstance(x, str) and _LEVEL.fullmatch(x)) for x in levels):
        return None
    typed = [(type(x).__name__, x) for x in levels]
    default = value.get('default')
    if len(set(typed)) != len(typed) or (type(default).__name__, default) not in typed:
        return None
    return {'values': list(levels), 'default': default}


def _numeric_parameters(value):
    """Only public sampling/context numbers; never export raw Modelfile text."""
    result = {}
    allowed = {'num_ctx', 'num_predict', 'seed', 'temperature', 'top_k', 'top_p',
               'min_p', 'repeat_penalty', 'presence_penalty', 'frequency_penalty'}
    if not isinstance(value, str):
        return result
    for line in value.splitlines():
        fields = line.split()
        if len(fields) != 2 or fields[0] not in allowed:
            continue
        if not re.fullmatch(r'-?[0-9]{1,10}(?:\.[0-9]{1,10})?', fields[1]):
            continue
        result[fields[0]] = float(fields[1]) if '.' in fields[1] else int(fields[1])
    return result


def _model_config(show):
    info = show.get('model_info')
    info = info if isinstance(info, dict) else {}
    architecture = _text(info.get('general.architecture'), 64)
    thinking = _thinking(show.get('thinking'))
    values = thinking['values'] if thinking else []
    non_thinking = ('none' if any(x is False for x in values)
                    else 'off' if 'off' in values else None)
    maximum = info.get(architecture + '.context_length') if architecture else None
    return {
        'details': _details(show.get('details')),
        'architecture': architecture,
        'architecture_context_length': _integer(maximum),
        'serving_context_length': _integer(show.get('serving_context_length')),
        'parameters': _numeric_parameters(show.get('parameters')),
        'thinking': thinking,
        'suggested_non_thinking_effort': non_thinking,
        'capabilities': [x for x in show.get('capabilities', [])
                         if isinstance(x, str) and re.fullmatch(r'[a-z_\-]{1,40}', x)][:16]
                        if isinstance(show.get('capabilities'), list) else [],
        'requires': _text(show.get('requires'), 64),
        'model_info_sha256': _hash(info),
        'template_sha256': _hash(show.get('template')),
        'system_sha256': _hash(show.get('system')),
        'parameters_sha256': _hash(show.get('parameters')),
        'messages_sha256': _hash(show.get('messages')),
    }


def _is_remote(value):
    return bool(value.get('remote_host') or value.get('remote_model'))


def _selected(tags, requested):
    models = tags.get('models')
    if not isinstance(models, list) or len(models) > 4096:
        raise PreflightError('INVALID_METADATA', 'Model inventory is malformed or too large')
    matching = [item for item in models if isinstance(item, dict) and any(
        _model_name(item.get(key)) and _canonical(item[key]) == _canonical(requested)
        for key in ('name', 'model'))]
    if len(matching) != 1:
        raise PreflightError('MODEL_NOT_INSTALLED', 'Requested model must have one installed local tag')
    selected = matching[0]
    if _is_remote(selected) or re.search(r'(^|[-:/])cloud($|[-:/])', requested, re.I):
        raise PreflightError('REMOTE_MODEL_DENIED', 'This evaluation requires an installed local model')
    digest = selected.get('digest')
    if not isinstance(digest, str) or not _DIGEST.fullmatch(digest):
        raise PreflightError('INVALID_METADATA', 'Installed model must expose a complete digest')
    size = _integer(selected.get('size'))
    if not size:
        raise PreflightError('INVALID_METADATA', 'Installed model size is missing')
    return selected, {'name': _model_name(selected.get('name')),
                      'model': _model_name(selected.get('model')),
                      'digest': digest, 'size_bytes': size,
                      'details': _details(selected.get('details'))}


def _running(reply, requested):
    models = reply.get('models')
    if not isinstance(models, list) or len(models) > 4096:
        raise PreflightError('INVALID_METADATA', 'Running-model inventory is malformed')
    found = []
    for item in models:
        if not isinstance(item, dict) or not any(_model_name(item.get(key)) and
                _canonical(item[key]) == _canonical(requested) for key in ('name', 'model')):
            continue
        digest = item.get('digest')
        found.append({'name': _model_name(item.get('name')),
                      'model': _model_name(item.get('model')),
                      'digest': digest if isinstance(digest, str) and _DIGEST.fullmatch(digest) else None,
                      'size_bytes': _integer(item.get('size')),
                      'size_vram_bytes': _integer(item.get('size_vram')),
                      'context_length': _integer(item.get('context_length')),
                      'runner': _text(item.get('runner'), 64)})
    return {'running_model_count': len(models), 'selected': found}


def read_hardware(path):
    if path is None:
        return None
    with Path(path).open('rb') as stream:
        raw = stream.read(65540)
    if raw.startswith(b'\xef\xbb\xbf'):
        raw = raw[3:]
    try:
        source = decode(raw, 65536)
    except (ValueError, UnicodeError, RecursionError):
        raise PreflightError('INVALID_HARDWARE', 'Hardware input must be bounded JSON') from None
    if not isinstance(source, dict) or source.get('schema') != HARDWARE_SCHEMA:
        raise PreflightError('INVALID_HARDWARE', 'Unsupported hardware input schema')
    total, free = _integer(source.get('ram_total_bytes')), _integer(source.get('ram_free_bytes'))
    if total is not None and free is not None and free > total:
        raise PreflightError('INVALID_HARDWARE', 'Free RAM exceeds total RAM')
    gpus = source.get('gpus')
    if not isinstance(gpus, list) or len(gpus) > 8 or any(not isinstance(g, dict) for g in gpus):
        raise PreflightError('INVALID_HARDWARE', 'Invalid GPU inventory')
    observed = _text(source.get('observed_at_utc'), 64)
    if observed is not None and not re.fullmatch(r'[0-9TZ:+.\-]+', observed):
        observed = None
    return {'schema': HARDWARE_SCHEMA, 'observed_at_utc': observed,
            'cpu_name': _text(source.get('cpu_name'), 256),
            'ram_total_bytes': total, 'ram_free_bytes': free,
            'gpus': [{'name': _text(g.get('name'), 256),
                      'driver_version': _text(g.get('driver_version'), 64),
                      'memory_total_mib': _integer(g.get('memory_total_mib')),
                      'memory_free_mib': _integer(g.get('memory_free_mib'))} for g in gpus]}


class OllamaProbe:
    def __init__(self, endpoint, model, timeout):
        config = LocalChatModel(endpoint, model, timeout)
        if not _model_name(model):
            raise PreflightError('INVALID_ARGUMENT', 'Invalid local model tag')
        self.host, self.port, self.timeout = config.host, config.port, timeout

    def call(self, path, payload=None):
        if path not in _PATHS:
            raise PreflightError('INVALID_ARGUMENT', 'Unsupported preflight endpoint')
        conn = http.client.HTTPConnection(self.host, self.port, timeout=self.timeout)
        try:
            body = encode(payload, 8192) if payload is not None else None
            conn.request('POST' if payload is not None else 'GET', path, body=body,
                         headers={'Accept': 'application/json', 'Content-Type': 'application/json'})
            reply = conn.getresponse()
            if reply.status != 200:
                raise PreflightError('HTTP_REJECTED', 'Local Ollama endpoint rejected the request')
            if reply.getheader('Content-Encoding', 'identity').lower() != 'identity':
                raise PreflightError('INVALID_METADATA', 'Unsupported metadata encoding')
            raw = reply.read(MAX_METADATA_BYTES + 1)
            parsed = decode(raw, MAX_METADATA_BYTES)
            if not isinstance(parsed, dict):
                raise ValueError()
            return parsed
        except TimeoutError:
            raise PreflightError('QUERY_TIMEOUT', 'Local Ollama request timed out') from None
        except (OSError, http.client.HTTPException):
            raise PreflightError('SOURCE_UNAVAILABLE', 'Local Ollama could not be accessed') from None
        except (ValueError, TypeError, UnicodeError, RecursionError):
            raise PreflightError('INVALID_METADATA', 'Local Ollama returned invalid metadata') from None
        finally:
            conn.close()


def run_preflight(model, *, endpoint=DEFAULT_ENDPOINT, timeout=180, load_model=False,
                  hardware=None):
    probe = OllamaProbe(endpoint, model, timeout)
    report = {'schema': SCHEMA, 'observed_at_utc': _utc(), 'requested_model': model,
              'endpoint': endpoint, 'scope': 'runtime_only_no_accuracy_measurement',
              'status': 'collecting', 'server': None, 'selected_model': None,
              'model_config': None, 'remote_model_detected': None,
              'loaded_before': None, 'loaded_after': None,
              'load': {'requested': load_model, 'status': 'not_requested'},
              'hardware': hardware, 'cloud_status': {'observed': False, 'disabled': None, 'source': None},
              'policy': {'loopback_is_not_proof_of_no_egress': True,
                         'forwarding_independently_verified': False,
                         'retention_verified': False, 'logging_verified': False},
              'error': None}
    stage = 'server_version'
    try:
        version = probe.call('/api/version').get('version')
        if not isinstance(version, str) or not re.fullmatch(r'[0-9A-Za-z.+_\-]{1,64}', version):
            raise PreflightError('INVALID_METADATA', 'Server version is missing')
        report['server'] = {'version': version}
        stage = 'installed_model'
        _, report['selected_model'] = _selected(probe.call('/api/tags'), model)
        stage = 'model_configuration'
        show = probe.call('/api/show', {'model': model, 'verbose': False})
        report['remote_model_detected'] = _is_remote(show)
        if report['remote_model_detected']:
            raise PreflightError('REMOTE_MODEL_DENIED', 'This evaluation requires an installed local model')
        report['model_config'] = _model_config(show)
        # Experimental read-only API. Failure leaves policy unknown, not false.
        try:
            cloud = probe.call('/api/status').get('cloud')
            if (isinstance(cloud, dict) and type(cloud.get('disabled')) is bool
                    and cloud.get('source') in ('none', 'env', 'config', 'both')):
                report['cloud_status'] = {'observed': True, 'disabled': cloud['disabled'],
                                          'source': cloud['source']}
        except PreflightError:
            pass
        stage = 'running_models_before'
        report['loaded_before'] = _running(probe.call('/api/ps'), model)
        if load_model:
            stage = 'load_model'
            report['load'] = {'requested': True, 'status': 'loading', 'timeout_seconds': timeout,
                              'num_ctx': 4096, 'keep_alive': '5m'}
            started = time.monotonic_ns()
            try:
                loaded = probe.call('/api/chat', {'model': model, 'messages': [], 'stream': False,
                                                 'keep_alive': '5m', 'options': {'num_ctx': 4096}})
            finally:
                report['load']['elapsed_ms'] = (time.monotonic_ns() - started) // 1000000
            if loaded.get('done') is not True:
                raise PreflightError('LOAD_INCOMPLETE', 'Ollama did not confirm the empty-chat load')
            report['load'].update(status='completed',
                                  server_total_duration_ns=_integer(loaded.get('total_duration')),
                                  server_load_duration_ns=_integer(loaded.get('load_duration')))
            stage = 'running_models_after'
            report['loaded_after'] = _running(probe.call('/api/ps'), model)
            selected = report['loaded_after']['selected']
            if len(selected) != 1 or selected[0]['context_length'] != 4096:
                raise PreflightError('LOAD_NOT_CONFIRMED', 'Loaded model and 4096 context were not observed')
            # Manifest-list tag and selected runner digest can differ. Keep both
            # as observed; do not assert identity solely from digest equality.
            report['status'] = 'ready_for_fixture_evaluation'
        else:
            report['status'] = 'metadata_collected'
    except PreflightError as exc:
        report['status'] = 'error'
        if report['load'].get('status') == 'loading':
            report['load']['status'] = 'failed'
        report['error'] = {'stage': stage, 'code': exc.code, 'message': str(exc)}
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--model', required=True)
    parser.add_argument('--endpoint', default=DEFAULT_ENDPOINT)
    parser.add_argument('--timeout', type=int, default=180)
    parser.add_argument('--load-model', action='store_true')
    parser.add_argument('--hardware-file', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        # Validate everything and reserve a new output before any server call.
        OllamaProbe(args.endpoint, args.model, args.timeout)
        hardware = read_hardware(args.hardware_file)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        with args.output.open('x', encoding='utf-8', newline='\n') as output:
            report = run_preflight(args.model, endpoint=args.endpoint, timeout=args.timeout,
                                   load_model=args.load_model, hardware=hardware)
            json.dump(report, output, ensure_ascii=True, indent=2, allow_nan=False)
            output.write('\n')
    except FileExistsError:
        print('Preflight refused: output file already exists. Choose a new path.')
        return 2
    except (OSError, NaviError, PreflightError):
        print('Preflight configuration or output failed. Check the local endpoint, model, hardware JSON and output path.')
        return 2
    print('Preflight status:', report['status'])
    if report['error']:
        print('Stage:', report['error']['stage'], 'Code:', report['error']['code'])
    if report['server']:
        print('Ollama server version:', report['server']['version'])
    if report['model_config']:
        print('Advertised thinking:', json.dumps(report['model_config']['thinking'], ensure_ascii=True))
        print('Advertised non-thinking reasoning_effort:', report['model_config']['suggested_non_thinking_effort'])
    if report['loaded_after']:
        print('Loaded selected model:', json.dumps(report['loaded_after']['selected'], ensure_ascii=True))
    print('Accuracy has not been measured by this preflight. Report:', args.output)
    return 1 if report['status'] == 'error' else 0


if __name__ == '__main__':
    raise SystemExit(main())
