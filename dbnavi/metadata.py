"""Opt-in, read-only semantic metadata profile over an existing Core Read service."""
from __future__ import annotations
import re
from uuid import UUID
from .core import VERSION, MAX_RESULT_BYTES
from .wire import encode, error

PROFILE = 'metadata-context/0.1-draft'
OPERATION = 'metadata.context'


def source_key(value):
    """An operator-owned stable, non-nil canonical UUID, never supplied by an AI call."""
    if not isinstance(value, str):
        raise ValueError('Source key must be a canonical UUID')
    key = UUID(value)
    if key.int == 0 or str(key) != value:
        raise ValueError('Source key must be a non-nil canonical UUID')
    return value


def _name(value, nullable=False):
    if nullable and value is None:
        return None
    if not isinstance(value, str) or not value or '\x00' in value:
        raise ValueError('Invalid metadata identifier')
    value.encode('utf-8')
    return value


def object_id(key, obj):
    """Lossless structured identity, not a permanent object incarnation identifier."""
    return [source_key(key), _name(obj['catalog'], True), _name(obj['schema'], True),
            _name(obj['kind']), _name(obj['name'])]


def type_hint(dialect, native):
    """Never infer a runtime value's type from a declared column type."""
    if not isinstance(native, str):
        raise ValueError('Invalid native type')
    if dialect == 'sqlite':
        s = native.upper()
        # SQLite affinity precedence is intentional, including FLOATING POINT -> integer.
        family = ('integer' if 'INT' in s else
                  'string' if any(t in s for t in ('CHAR', 'CLOB', 'TEXT')) else
                  'binary' if not s or 'BLOB' in s else
                  'float' if any(t in s for t in ('REAL', 'FLOA', 'DOUB')) else 'numeric')
        return {'family': family, 'basis': 'sqlite_affinity', 'runtime_type_guaranteed': False}
    if dialect == 'postgresql':
        known = {'smallint':'integer','integer':'integer','bigint':'integer',
                 'boolean':'boolean','text':'string','character varying':'string',
                 'character':'string','real':'float','double precision':'float',
                 'bytea':'binary','numeric':'decimal','decimal':'decimal',
                 'date':'date','time without time zone':'time',
                 'time with time zone':'time_with_timezone',
                 'timestamp without time zone':'timestamp',
                 'timestamp with time zone':'timestamp_with_timezone',
                 'uuid':'uuid','json':'json','jsonb':'json'}
        # PostgreSQL format_type emits these exact built-in spellings. Preserve the
        # original declaration; hints are not query support or type identity claims.
        normalized = re.sub(r'\(\d+(?:,\s*-?\d+)?\)', '', native)
        family = known.get(normalized, 'unknown')
        return {'family': family, 'basis': 'native_declaration_hint' if family != 'unknown' else 'unknown',
                'runtime_type_guaranteed': False}
    return {'family':'unknown','basis':'unknown','runtime_type_guaranteed':False}


def _description(value):
    if value is not None and not isinstance(value, str):
        raise ValueError('Invalid metadata description')
    return {'text':value,'provenance':'database_catalog' if value is not None else 'unknown',
            'trust':'untrusted_data'}


class ContextService:
    """Optional gateway extension. No query calls, new DB privileges, or write operations."""
    context_enabled = True

    def __init__(self, backend, key):
        self.backend = backend
        self.key = source_key(key)

    def call(self, request):
        if not isinstance(request, dict) or request.get('method') != OPERATION:
            response = self.backend.call(request)
            if (isinstance(request, dict) and request.get('method') == 'capabilities.get'
                    and response.get('ok') is True):
                result = response['result']
                return {**response, 'result':{**result,
                    'operations':[*result['operations'], OPERATION],
                    'features':{**result.get('features', {}), 'semantic_metadata':True},
                    'profiles':list(dict.fromkeys([*result.get('profiles', []), PROFILE])), 'source_key':self.key}}
            return response
        rid = request.get('request_id')
        if set(request) != {'version','request_id','method','params'} or not isinstance(rid,str) or not 1 <= len(rid) <= 128:
            return error(request,'INVALID_ARGUMENT','Invalid request envelope')
        if request['version'] != VERSION:
            return error(request,'VERSION_UNSUPPORTED','Unsupported interface version')
        p = request['params']
        if not isinstance(p,dict) or set(p) != {'name'}:
            return error(request,'INVALID_ARGUMENT','Expected only the object name')
        try:
            if len(_name(p['name'])) > 512:
                raise ValueError('Name too long')
        except (ValueError, UnicodeError):
            return error(request,'INVALID_ARGUMENT','Invalid object name')

        # Reuse the backend's existing authorization and object visibility checks.
        describe = self.backend.call({**request,'method':'schema.describe'})
        if not describe['ok']:
            return describe
        cap = self.backend.call({**request,'method':'capabilities.get','params':{}})
        if not cap['ok']:
            return cap
        try:
            d, c = describe['result'], cap['result']
            obj, dialect = d['object'], _name(c['dialect'])
            oid = object_id(self.key, obj)
            columns = []
            for col in d['columns']:
                name = _name(col['name'])
                columns.append({'column_id':[*oid,name], 'name':name,
                    'native_type':col['native_type'], 'type_hint':type_hint(dialect,col['native_type']),
                    'nullable':col['nullable'],'primary_key_position':col['primary_key_position'],
                    'description':_description(col.get('description')), 'sensitivity':'unknown'})
            # SQLite and PostgreSQL expose same-schema visible declared FK targets.
            # Unsupported adapters must not be interpreted as having no relations.
            relationships = []
            supported = dialect in {'sqlite','postgresql'} and c.get('features',{}).get('relationships') is True
            if supported:
                for fk in d.get('foreign_keys', []):
                    target = {**obj,'name':_name(fk['to_table'])}
                    relationships.append({'constraint_id':fk['constraint_id'],'position':fk['position'],
                        'from_column_id':[*oid,_name(fk['from_column'])],
                        'to_object_id':object_id(self.key,target),
                        'to_column':_name(fk['to_column'], True),
                        'provenance':'declared_foreign_key'})
            result = {'profile':PROFILE,'source_key':self.key,'dialect':dialect,
                      'object_id':oid,'object':obj,'description':_description(d.get('description')),
                      'columns':columns,'relationships':relationships,
                      'relationship_coverage':'visible_declared_only' if supported else 'unsupported',
                      'metadata_trust':'untrusted_data','snapshot_consistency':'not_guaranteed'}
        except (ValueError, KeyError, TypeError, AttributeError, UnicodeError):
            return error(request,'SOURCE_UNAVAILABLE','Backend metadata could not be normalized')
        try:
            encode(result, MAX_RESULT_BYTES)
        except (ValueError, TypeError, UnicodeError, RecursionError):
            return error(request,'RESULT_LIMIT','Metadata context exceeds encoding or size limits')
        return {'version':VERSION,'request_id':rid,'ok':True,'result':result}
