"""Bounded JSON transport and operator-configured Java subprocess bridge (preview)."""
from __future__ import annotations
import json
import math
import os
from pathlib import Path
import subprocess
from .core import VERSION
from . import external_process

MAX_INPUT = 524288
MAX_OUTPUT = 1048576
MAX_DEPTH = 32
ERROR_CODES = {'INVALID_ARGUMENT','VERSION_UNSUPPORTED','METHOD_UNSUPPORTED','OBJECT_NOT_FOUND','SQL_DENIED','QUERY_TIMEOUT','QUERY_FAILED','RESULT_LIMIT','SOURCE_UNAVAILABLE'}

def request_id(request):
    value = request.get('request_id') if isinstance(request, dict) else None
    return value if isinstance(value, str) and 1 <= len(value) <= 128 else None

def error(request, code, message):
    return {'version': VERSION, 'request_id': request_id(request), 'ok': False, 'error': {'code': code, 'message': message}}

def _pairs(items):
    result = {}
    for k, v in items:
        if k in result:
            raise ValueError('Duplicate JSON key')
        result[k] = v
    return result

def _int(value):
    if len(value) > 128:
        raise ValueError('Number too long')
    n = int(value)
    if not -(2**63) <= n < 2**63:
        raise ValueError('Integer out of range')
    return n

def _float(value):
    if len(value) > 128:
        raise ValueError('Number too long')
    n = float(value)
    if not math.isfinite(n):
        raise ValueError('Non-finite number')
    return n

def _constant(value):
    raise ValueError('Non-JSON number')

def _validate(value, depth=0):
    if depth > MAX_DEPTH:
        raise ValueError('JSON nesting limit')
    if isinstance(value, str):
        value.encode('utf-8', errors='strict')
    elif type(value) is int and not -(2**63) <= value < 2**63:
        raise ValueError('Integer out of range')
    elif isinstance(value, float) and not math.isfinite(value):
        raise ValueError('Non-finite number')
    elif isinstance(value, list):
        for v in value:
            _validate(v, depth+1)
    elif isinstance(value, dict):
        for k, v in value.items():
            if not isinstance(k, str):
                raise ValueError('JSON object keys must be strings')
            k.encode('utf-8', errors='strict')
            _validate(v, depth+1)

def decode(raw: bytes, limit=MAX_INPUT):
    if len(raw) > limit:
        raise ValueError('JSON exceeds size limit')
    try:
        result = json.loads(raw.decode('utf-8-sig'), object_pairs_hook=_pairs,
                            parse_int=_int, parse_float=_float, parse_constant=_constant)
        _validate(result)
        return result
    except RecursionError as exc:
        raise ValueError('JSON nesting limit') from exc

def encode(value, limit=MAX_OUTPUT):
    _validate(value)
    raw = json.dumps(value, ensure_ascii=True, allow_nan=False, separators=(',', ':')).encode('ascii')
    if len(raw) > limit:
        raise ValueError('JSON exceeds size limit')
    return raw

class JdbcService:
    """Local trusted executable and classpath chosen by operator, never by an agent."""
    def __init__(self, wire_jar, driver_jar=None, java='java', *, read_config=None):
        jar = Path(wire_jar).resolve(strict=True)
        if not jar.is_file():
            raise ValueError('Invalid wire JAR')
        paths = [str(jar)]
        if driver_jar is not None:
            driver = Path(driver_jar).resolve(strict=True)
            if not driver.is_file():
                raise ValueError('Invalid JDBC driver JAR')
            paths.append(str(driver))
        # Reject classpath separators embedded in paths.
        if any(os.pathsep in p for p in paths):
            raise ValueError('Invalid classpath')
        self.command = [java, '-cp', os.pathsep.join(paths), 'io.dbnavi.WireMain']
        self._read_config = None
        if read_config is not None:
            keys={'DBNAVI_JDBC_URL','DBNAVI_DB_USER','DBNAVI_DB_PASSWORD','DBNAVI_DB_SCHEMA','DBNAVI_ALLOWED_TABLES'}
            if (not isinstance(read_config,dict) or set(read_config) not in (keys,keys|{'DBNAVI_RELATIONAL_READ'})
                    or any(not isinstance(v,str) or '\x00' in v for v in read_config.values())
                    or read_config.get('DBNAVI_RELATIONAL_READ','0') not in ('0','1')):
                raise ValueError('Invalid isolated read configuration')
            self._read_config=dict(read_config)

    def _environment(self):
        if self._read_config is None:
            return {k:v for k,v in os.environ.items() if not k.upper().startswith('DBNAVI_WRITE_DB_')}
        # A managed session never falls back to another profile or ambient writer settings.
        env={k:v for k,v in os.environ.items() if not k.upper().startswith(('DBNAVI_','PG'))}
        env.update(self._read_config)
        return env

    def call(self, request):
        try:
            raw = encode(request, MAX_INPUT)
        except (ValueError, TypeError, UnicodeError, RecursionError):
            return error(None, 'INVALID_ARGUMENT', 'Invalid or oversized JSON request')
        try:
            if external_process.is_frozen_windows():
                process = external_process.run_external(self.command, input=raw,
                                                        timeout=20, env=self._environment())
            else:
                process = subprocess.run(self.command, input=raw, capture_output=True, timeout=20, check=False,
                                         env=self._environment())
            if process.returncode != 0:
                raise ValueError('Child failed')
            response = decode(process.stdout, MAX_OUTPUT+1)
            if not isinstance(response, dict) or response.get('version') != VERSION or response.get('request_id') != request_id(request) or type(response.get('ok')) is not bool:
                raise ValueError('Invalid response envelope')
            expected = {'version','request_id','ok','result' if response['ok'] else 'error'}
            if set(response) != expected or not isinstance(response['result' if response['ok'] else 'error'], dict):
                raise ValueError('Invalid response envelope')
            if response['ok'] and response['request_id'] is None:
                raise ValueError('Invalid success ID')
            if not response['ok']:
                e = response['error']
                if set(e) != {'code','message'} or e['code'] not in ERROR_CODES or not isinstance(e['message'], str) or not e['message']:
                    raise ValueError('Invalid error envelope')
            return response
        except subprocess.TimeoutExpired:
            return error(request, 'QUERY_TIMEOUT', 'Local engine exceeded process time budget')
        except (OSError, ValueError, TypeError, UnicodeError):
            return error(request, 'SOURCE_UNAVAILABLE', 'Local JDBC engine could not be accessed')
