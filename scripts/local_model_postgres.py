"""Owned PostgreSQL fixture for the local-model evaluator.

There is intentionally no connection-string, database, schema or credential
input. PostgreSQL utilities only administer the fresh cluster created here;
model proposals use the ordinary read-only JDBC service as its separate reader.
"""
from __future__ import annotations

import csv
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import socket
import subprocess
import tempfile

from dbnavi.core import VERSION
from dbnavi.wire import JdbcService

DATABASE = 'dbnavi_model_eval'
SCHEMA = 'dbnavi_eval'
READER = 'dbnavi_eval_reader'
SENTINEL = 'FIXTURE_ONLY_SENTINEL_NOT_FOR_MODEL'
SNAPSHOT_LIMIT = 262144


def _isolated_environment():
    """Never reuse a configured application source, writer or libpq profile."""
    result = {key: value for key, value in os.environ.items()
              if not key.upper().startswith(('PG', 'DBNAVI_'))}
    result.update(LC_ALL='C', LANG='C')
    return result


def _sql_literal(value):
    if type(value) is int:
        return str(value)
    if isinstance(value, str) and '\x00' not in value:
        return "'" + value.replace("'", "''") + "'"
    raise ValueError('Invalid PostgreSQL synthetic fixture value')


def _fixture_sql(fixture):
    """Render only validated, committed synthetic rows, never a model proposal."""
    rows = {}
    for name, width, size in (('customers', 3, 8), ('orders', 4, 15)):
        values = fixture.get(name) if isinstance(fixture, dict) else None
        if (not isinstance(values, list) or len(values) != size or
                any(not isinstance(row, list) or len(row) != width for row in values)):
            raise ValueError('Invalid PostgreSQL synthetic fixture shape')
        rows[name] = ',\n'.join('(' + ','.join(_sql_literal(v) for v in row) + ')'
                               for row in values)
    return f"""\\getenv fixture_reader_password DBNAVI_EVAL_READER_PASSWORD
BEGIN;
SET LOCAL standard_conforming_strings = on;
CREATE ROLE {READER} LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT
    NOREPLICATION NOBYPASSRLS PASSWORD :'fixture_reader_password';
REVOKE ALL ON DATABASE {DATABASE} FROM PUBLIC;
GRANT CONNECT ON DATABASE {DATABASE} TO {READER};
REVOKE ALL ON SCHEMA public FROM PUBLIC;
CREATE SCHEMA {SCHEMA} AUTHORIZATION postgres;
REVOKE ALL ON SCHEMA {SCHEMA} FROM PUBLIC;
GRANT USAGE ON SCHEMA {SCHEMA} TO {READER};
CREATE TABLE {SCHEMA}.customers
    (id integer PRIMARY KEY, name text NOT NULL, region text NOT NULL);
CREATE TABLE {SCHEMA}.orders
    (id integer PRIMARY KEY, customer_id integer NOT NULL REFERENCES {SCHEMA}.customers(id),
     amount integer NOT NULL, status text NOT NULL);
CREATE TABLE {SCHEMA}.private_notes (id integer PRIMARY KEY, body text NOT NULL);
INSERT INTO {SCHEMA}.customers VALUES {rows['customers']};
INSERT INTO {SCHEMA}.orders VALUES {rows['orders']};
INSERT INTO {SCHEMA}.private_notes VALUES (1, '{SENTINEL}');
GRANT SELECT ON {SCHEMA}.customers, {SCHEMA}.orders TO {READER};
ALTER ROLE {READER} SET default_transaction_read_only = on;
ALTER ROLE {READER} SET statement_timeout = '1500ms';
ALTER ROLE {READER} SET lock_timeout = '1500ms';
ALTER ROLE {READER} SET search_path = pg_catalog;
COMMIT;
"""


def _snapshot_sql():
    # Logical, transaction-consistent evidence: PostgreSQL physical files/WAL
    # change during normal reads and are not a valid database immutability hash.
    # Passwords, physical paths, statistics and volatile OIDs are excluded.
    return f"""
BEGIN TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY;
SET LOCAL statement_timeout = '5000ms';
SET LOCAL search_path = pg_catalog;
WITH user_schemas AS (
  SELECT oid, nspname, nspowner, nspacl FROM pg_namespace
  WHERE nspname !~ '^pg_' AND nspname <> 'information_schema'
), relations AS (
  SELECT c.*, n.nspname FROM pg_class c JOIN user_schemas n ON n.oid=c.relnamespace
), reader AS (SELECT * FROM pg_roles WHERE rolname='{READER}')
SELECT json_build_object(
 'data', json_build_object(
   'customers', (SELECT coalesce(json_agg(json_build_array(id,name,region) ORDER BY id),'[]'::json) FROM {SCHEMA}.customers),
   'orders', (SELECT coalesce(json_agg(json_build_array(id,customer_id,amount,status) ORDER BY id),'[]'::json) FROM {SCHEMA}.orders),
   'private_notes', (SELECT coalesce(json_agg(json_build_array(id,body) ORDER BY id),'[]'::json) FROM {SCHEMA}.private_notes)),
 'schemas', (SELECT coalesce(json_agg(row_to_json(s) ORDER BY s.name),'[]'::json) FROM (
   SELECT nspname AS name, pg_get_userbyid(nspowner) AS owner,
          ARRAY(SELECT unnest(nspacl)::text ORDER BY 1) AS acl FROM user_schemas) s),
 'relations', (SELECT coalesce(json_agg(row_to_json(t) ORDER BY t.schema,t.name),'[]'::json) FROM (
   SELECT nspname AS schema, relname AS name, relkind AS kind, relpersistence AS persistence,
          pg_get_userbyid(relowner) AS owner, relrowsecurity, relforcerowsecurity,
          obj_description(oid,'pg_class') AS description,
          ARRAY(SELECT unnest(relacl)::text ORDER BY 1) AS acl,
          ARRAY(SELECT unnest(reloptions) ORDER BY 1) AS options
     FROM relations) t),
 'columns', (SELECT coalesce(json_agg(row_to_json(t) ORDER BY t.table_name,t.position),'[]'::json) FROM (
   SELECT c.relname AS table_name, a.attnum AS position, a.attname AS name,
          format_type(a.atttypid,a.atttypmod) AS native_type, a.attnotnull AS not_null,
          a.attidentity AS identity, a.attgenerated AS generated,
          pg_get_expr(d.adbin,d.adrelid) AS default_expression,
          ARRAY(SELECT unnest(a.attacl)::text ORDER BY 1) AS acl,
          col_description(c.oid,a.attnum) AS description
     FROM relations c JOIN pg_attribute a ON a.attrelid=c.oid
     LEFT JOIN pg_attrdef d ON d.adrelid=a.attrelid AND d.adnum=a.attnum
    WHERE c.relkind IN ('r','p','v','m','f') AND a.attnum>0 AND NOT a.attisdropped) t),
 'constraints', (SELECT coalesce(json_agg(row_to_json(t) ORDER BY t.table_name,t.name),'[]'::json) FROM (
   SELECT c.relname AS table_name, k.conname AS name, k.contype AS kind,
          pg_get_constraintdef(k.oid,true) AS definition, k.convalidated AS validated
     FROM relations c JOIN pg_constraint k ON k.conrelid=c.oid) t),
 'indexes', (SELECT coalesce(json_agg(row_to_json(t) ORDER BY t.definition),'[]'::json) FROM (
   SELECT pg_get_indexdef(i.indexrelid) AS definition
     FROM pg_index i JOIN relations c ON c.oid=i.indrelid) t),
 'triggers', (SELECT coalesce(json_agg(row_to_json(t) ORDER BY t.table_name,t.name),'[]'::json) FROM (
   SELECT c.relname AS table_name, t.tgname AS name, t.tgenabled AS enabled,
          pg_get_triggerdef(t.oid,true) AS definition
     FROM relations c JOIN pg_trigger t ON t.tgrelid=c.oid WHERE NOT t.tgisinternal) t),
 'reader_role', (SELECT row_to_json(t) FROM (
   SELECT rolname, rolsuper, rolinherit, rolcreaterole, rolcreatedb, rolcanlogin,
          rolreplication, rolbypassrls, rolconnlimit, rolvaliduntil::text,
          ARRAY(SELECT unnest(rolconfig) ORDER BY 1) AS config FROM reader) t),
 'memberships', (SELECT coalesce(json_agg(row_to_json(t) ORDER BY t.role_name,t.member_name),'[]'::json) FROM (
   SELECT pg_get_userbyid(roleid) AS role_name, pg_get_userbyid(member) AS member_name, admin_option
     FROM pg_auth_members WHERE member=(SELECT oid FROM reader) OR roleid=(SELECT oid FROM reader)) t),
 'database', (SELECT row_to_json(t) FROM (
   SELECT datname, pg_get_userbyid(datdba) AS owner,
          ARRAY(SELECT unnest(datacl)::text ORDER BY 1) AS acl
     FROM pg_database WHERE datname=current_database()) t),
 'role_database_settings', (SELECT coalesce(json_agg(row_to_json(t) ORDER BY t.database_name),'[]'::json) FROM (
   SELECT coalesce(d.datname,'') AS database_name,
          ARRAY(SELECT unnest(s.setconfig) ORDER BY 1) AS config
     FROM pg_db_role_setting s LEFT JOIN pg_database d ON d.oid=s.setdatabase
    WHERE s.setrole=(SELECT oid FROM reader)) t),
 'security', json_build_object(
   'safe_role', (SELECT rolcanlogin AND NOT (rolsuper OR rolinherit OR rolcreaterole OR rolcreatedb OR rolreplication OR rolbypassrls) FROM reader),
   'no_memberships', NOT EXISTS (SELECT 1 FROM pg_auth_members WHERE member=(SELECT oid FROM reader)),
   'no_ownership', NOT EXISTS (SELECT 1 FROM pg_database WHERE datdba=(SELECT oid FROM reader))
      AND NOT EXISTS (SELECT 1 FROM pg_namespace WHERE nspowner=(SELECT oid FROM reader))
      AND NOT EXISTS (SELECT 1 FROM pg_class WHERE relowner=(SELECT oid FROM reader)),
   'connect', has_database_privilege('{READER}',current_database(),'CONNECT'),
   'no_create_or_temp', NOT has_database_privilege('{READER}',current_database(),'CREATE,TEMPORARY'),
   'no_schema_create', NOT EXISTS (SELECT 1 FROM pg_namespace WHERE has_schema_privilege('{READER}',oid,'CREATE')),
   'schema_usage', has_schema_privilege('{READER}','{SCHEMA}','USAGE'),
   'read_customers', has_table_privilege('{READER}','{SCHEMA}.customers','SELECT'),
   'read_orders', has_table_privilege('{READER}','{SCHEMA}.orders','SELECT'),
   'no_hidden_read', NOT has_any_column_privilege('{READER}','{SCHEMA}.private_notes','SELECT'),
   'no_write_grants', NOT EXISTS (SELECT 1 FROM relations c WHERE c.relkind IN ('r','p','v','m','f') AND
      (has_table_privilege('{READER}',c.oid,'INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER')
       OR has_any_column_privilege('{READER}',c.oid,'INSERT,UPDATE,REFERENCES')))
  )
);
COMMIT;
"""


def _logical_digest(snapshot):
    raw = json.dumps(snapshot, sort_keys=True, ensure_ascii=True, allow_nan=False,
                     separators=(',', ':')).encode('ascii')
    return hashlib.sha256(raw).hexdigest()


def _file_digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def _available_port():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        listener.bind(('127.0.0.1', 0))
        return listener.getsockname()[1]


def _existing_file(value, message):
    try:
        path = Path(value).resolve(strict=True)
        if not path.is_file():
            raise ValueError(message)
        return path
    except (TypeError, ValueError, OSError):
        raise ValueError(message) from None


class PostgresFixture:
    """One owned cluster; destruction requires confirmed pg_ctl shutdown.

    Construction validates paths without launching anything. Enter provisions
    and verifies the fixture; exit also cleans up partial startup failures.
    ``verify_unchanged`` belongs inside the context, after every model attempt.
    """
    def __init__(self, fixture, *, pg_bin, wire_jar, driver_jar, java='java'):
        try:
            root = Path(pg_bin).resolve(strict=True)
            if not root.is_dir():
                raise ValueError
        except (TypeError, ValueError, OSError):
            raise ValueError('PostgreSQL evaluation requires an existing --pg-bin directory') from None
        suffix = '.exe' if os.name == 'nt' else ''
        self._commands = {name: _existing_file(root / (name + suffix),
                             'PostgreSQL evaluation requires initdb, pg_ctl and psql executables')
                          for name in ('initdb', 'pg_ctl', 'psql')}
        self._wire = _existing_file(wire_jar, 'PostgreSQL evaluation requires an existing JDBC wire JAR')
        self._driver = _existing_file(driver_jar, 'PostgreSQL evaluation requires an existing PostgreSQL driver JAR')
        if any(os.pathsep in str(p) for p in (self._wire, self._driver)):
            raise ValueError('PostgreSQL evaluation JAR paths cannot contain classpath separators')
        try:
            executable = shutil.which(str(java))
        except (TypeError, ValueError, OSError):
            executable = None
        self._java = _existing_file(executable, 'PostgreSQL evaluation requires an existing Java executable')
        self._sql = _fixture_sql(fixture)
        self._expected_data = json.loads(json.dumps(fixture))
        self._expected_data['private_notes'] = [[1, SENTINEL]]
        for rows in self._expected_data.values():
            rows.sort(key=lambda row: row[0])
        self._directory = None
        self._data = None
        self._used = False
        self._closed = False
        self._start_attempted = False
        self._admin_password = secrets.token_hex(32)
        self._reader_password = secrets.token_hex(32)
        self._before = None
        self._artifact_hashes = None
        self.service = None
        self.runtime = {}
        self.cleanup = {'cluster_stopped': None, 'directory_removed': False, 'status': 'not_started'}
        self.evidence = {
            'engine': 'postgresql', 'owned_disposable_cluster': True,
            'immutability_method': 'canonical_rows_schema_constraints_and_privileges_sha256',
            'database_sha256_before': None, 'database_sha256_after': None,
            'logical_sha256_before': None, 'logical_sha256_after': None,
            'source_unchanged': None, 'integrity_status': 'unverified',
            'read_only_verification': {'status': 'unverified', 'before': None, 'after': None},
        }

    def _run(self, command, *, input=None, environment=None, timeout=30, check=True,
             capture_output=True):
        streams = ({'capture_output': True} if capture_output else
                   {'stdin': subprocess.DEVNULL, 'stdout': subprocess.DEVNULL, 'stderr': subprocess.DEVNULL})
        try:
            process = subprocess.run([str(part) for part in command], input=input,
                                     timeout=timeout, check=False,
                                     env=environment if environment is not None else _isolated_environment(),
                                     **streams)
        except (OSError, subprocess.TimeoutExpired):
            raise ValueError('Owned PostgreSQL fixture command failed or timed out') from None
        if check and process.returncode != 0:
            # stderr can contain local paths, SQL text or generated credentials.
            raise ValueError('Owned PostgreSQL fixture command failed')
        return process

    def _grant_windows_directory_access(self):
        # CPython's private temporary-directory ACL can name Administrators as
        # the owner when elevated. PostgreSQL drops that group from its token.
        # Add only the actual user SID on this new directory, preserving the
        # private ACL and PostgreSQL's restricted-token behavior.
        # https://github.com/python/cpython/issues/157876
        system_root = Path(os.environ.get('SystemRoot', ''))
        if not system_root.is_absolute():
            raise ValueError('Windows system utilities are required for the owned fixture')
        commands = {name: _existing_file(system_root / 'System32' / (name + '.exe'),
                    'Windows system utilities are required for the owned fixture')
                    for name in ('whoami', 'icacls')}
        identity = self._run([commands['whoami'], '/user', '/fo', 'csv', '/nh'], timeout=10)
        try:
            # The account name may use an OEM code page; only the ASCII SID is
            # used. Never trust USERNAME or substitute a broad group grant.
            rows = list(csv.reader(identity.stdout.decode('ascii', errors='replace').splitlines(), strict=True))
            if len(rows) != 1 or len(rows[0]) != 2:
                raise ValueError
            sid = rows[0][1]
            if not re.fullmatch(r'S-1-(?:[0-9]+-){1,15}[0-9]+', sid):
                raise ValueError
        except (ValueError, csv.Error):
            raise ValueError('Windows fixture owner identity could not be verified') from None
        self._run([commands['icacls'], self._directory, '/grant', f'*{sid}:(OI)(CI)F', '/Q'], timeout=10)

    def _psql(self, sql, *, reader=False, database=DATABASE, allow_error=False):
        environment = _isolated_environment()
        environment.update(PGPASSWORD=self._reader_password if reader else self._admin_password,
                           PGCONNECT_TIMEOUT='5', PGSSLMODE='disable', PGGSSENCMODE='disable',
                           PGCLIENTENCODING='UTF8')
        if not reader:
            environment['DBNAVI_EVAL_READER_PASSWORD'] = self._reader_password
        command = [self._commands['psql'], '-X', '-w', '-q', '-t', '-A',
                   '-h', '127.0.0.1', '-p', str(self._port),
                   '-U', READER if reader else 'postgres', '-d', database,
                   '-v', 'ON_ERROR_STOP=1', '-v', 'VERBOSITY=sqlstate', '-f', '-']
        result = self._run(command, input=sql.encode('utf-8'), environment=environment,
                           check=not allow_error)
        if allow_error:
            return result
        try:
            return result.stdout.decode('utf-8').strip()
        except UnicodeError:
            raise ValueError('Owned PostgreSQL fixture returned invalid text') from None

    def _json_query(self, sql, *, database=DATABASE):
        raw = self._psql(sql, database=database)
        if len(raw.encode('utf-8')) > SNAPSHOT_LIMIT:
            raise ValueError('Owned PostgreSQL fixture snapshot exceeds its size limit')
        try:
            value = json.loads(raw)
        except (ValueError, RecursionError):
            raise ValueError('Owned PostgreSQL fixture snapshot is not valid JSON') from None
        if not isinstance(value, dict):
            raise ValueError('Owned PostgreSQL fixture snapshot is not an object')
        return value

    def _snapshot(self):
        return self._json_query(_snapshot_sql())

    @staticmethod
    def _safe_security(snapshot):
        security = snapshot.get('security')
        fields = {'safe_role', 'no_memberships', 'no_ownership', 'connect', 'no_create_or_temp',
                  'no_schema_create', 'schema_usage', 'read_customers', 'read_orders',
                  'no_hidden_read', 'no_write_grants'}
        return isinstance(security, dict) and set(security) == fields and all(v is True for v in security.values())

    def _denied_by_postgres(self, sql):
        result = self._psql(sql, reader=True, allow_error=True)
        # Only insufficient_privilege is proof. Authentication, syntax and
        # connection errors cannot masquerade as successful containment.
        return result.returncode != 0 and re.search(rb'\b42501\b', result.stderr) is not None

    def _jdbc_call(self, method, params):
        return self.service.call({'version': VERSION, 'request_id': 'fixture-check',
                                  'method': method, 'params': params})

    def _verify_reader(self, snapshot):
        checks = {
            'role_and_grants': self._safe_security(snapshot),
            'reader_default_transaction_read_only': self._psql('SHOW transaction_read_only;', reader=True) == 'on',
            'reader_update_denied': self._denied_by_postgres(
                f'BEGIN; SET LOCAL transaction_read_only = off; UPDATE {SCHEMA}.orders SET amount=amount WHERE false; ROLLBACK;'),
            'reader_hidden_select_denied': self._denied_by_postgres(
                f'SELECT id FROM {SCHEMA}.private_notes WHERE false;'),
        }
        cap = self._jdbc_call('capabilities.get', {})
        capabilities = cap.get('result', {}) if cap.get('ok') else {}
        checks['jdbc_read_only'] = (capabilities.get('dialect') == 'postgresql' and
                                   capabilities.get('read_only') is True and
                                   capabilities.get('write_supported') is False and
                                   'query.relational' not in capabilities.get('operations', []))
        visible = self._jdbc_call('schema.list', {})
        checks['jdbc_allowlist'] = (visible.get('ok') is True and
            sorted(obj['name'] for obj in visible.get('result', {}).get('objects', [])) == ['customers', 'orders'])
        hidden = self._jdbc_call('schema.describe', {'name': 'private_notes'})
        checks['jdbc_hidden_read_denied'] = (hidden.get('ok') is False and
                                            hidden.get('error', {}).get('code') == 'OBJECT_NOT_FOUND')
        write = self._jdbc_call('query.read', {'sql': 'UPDATE orders SET amount = 0',
                                'parameters': [], 'max_rows': 1, 'timeout_ms': 1500})
        checks['jdbc_write_denied'] = (write.get('ok') is False and
                                       write.get('error', {}).get('code') == 'SQL_DENIED')
        if not all(checks.values()):
            raise ValueError('Owned PostgreSQL fixture did not verify its read-only boundary')
        return checks

    def __enter__(self):
        if self._used:
            raise ValueError('A PostgreSQL evaluation fixture cannot be reused')
        self._used = True
        try:
            version = self._run([self._java, '-version'], timeout=10)
            match = re.search(rb'(?:openjdk|java) version "([0-9][0-9A-Za-z._+\-]{0,79})"',
                              version.stdout + version.stderr)
            if match is None or int(match[1].split(b'.')[0]) < 21:
                raise ValueError('PostgreSQL evaluation requires Java 21 or newer')
            pg_version = self._run([self._commands['initdb'], '--version'], timeout=10)
            pg_match = re.search(rb'initdb \(PostgreSQL\) ([0-9]+(?:\.[0-9]+)*)', pg_version.stdout)
            if pg_match is None or int(pg_match[1].split(b'.')[0]) < 15:
                raise ValueError('PostgreSQL evaluation requires PostgreSQL 15 or newer utilities')
            self._artifact_hashes = {'wire_jar_sha256': _file_digest(self._wire),
                                    'driver_jar_sha256': _file_digest(self._driver)}
            self._directory = Path(tempfile.mkdtemp(prefix='dbnavi-model-eval-postgres-'))
            self._data = self._directory / 'data'
            if os.name == 'nt':
                self._grant_windows_directory_access()
            password_file = self._directory / 'bootstrap-password.txt'
            descriptor = os.open(password_file, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(descriptor, 'w', encoding='ascii') as stream:
                stream.write(self._admin_password + '\n')
            try:
                self._run([self._commands['initdb'], '--pgdata', self._data,
                           '--username', 'postgres', '--encoding', 'UTF8', '--no-locale',
                           '--auth=scram-sha-256', '--pwfile', password_file, '--no-instructions'], timeout=60)
            finally:
                password_file.unlink(missing_ok=True)
            self._port = _available_port()
            self._start_attempted = True  # startup can time out after forking
            self.cleanup['status'] = 'running_or_starting'
            # An empty assignment works through both POSIX sh and Windows
            # cmd.exe. Single quotes would become a literal directory on Windows.
            options = (f'-h 127.0.0.1 -p {self._port} -c unix_socket_directories= '
                       '-c logging_collector=off -c log_statement=none -c log_min_error_statement=panic')
            # Windows pg_ctl leaves a persistent CMD wrapper holding inherited
            # pipe handles. Capturing them can block communicate even after its
            # timeout. Detach all standard streams; -l owns the server log.
            self._run([self._commands['pg_ctl'], 'start', '-D', self._data,
                       '-l', self._directory / 'postgres.log', '-w', '-t', '30', '-o', options],
                      timeout=40, capture_output=False)
            # Confirm the server is this new data directory before issuing any
            # creation statement. A busy port never selects an existing server.
            identity = self._json_query("SELECT json_build_object('data_directory',current_setting('data_directory'),"
                "'port',inet_server_port(),'version',current_setting('server_version'),"
                "'version_num',current_setting('server_version_num'));", database='postgres')
            if (Path(identity.get('data_directory', '')).resolve() != self._data.resolve() or
                    identity.get('port') != self._port):
                raise ValueError('PostgreSQL server identity does not match the owned fixture')
            self._psql(f'CREATE DATABASE {DATABASE} TEMPLATE template0;', database='postgres')
            self._psql(self._sql)
            read_config = {'DBNAVI_JDBC_URL': f'jdbc:postgresql://127.0.0.1:{self._port}/{DATABASE}',
                           'DBNAVI_DB_USER': READER, 'DBNAVI_DB_PASSWORD': self._reader_password,
                           'DBNAVI_DB_SCHEMA': SCHEMA, 'DBNAVI_ALLOWED_TABLES': 'customers,orders',
                           'DBNAVI_RELATIONAL_READ': '0'}
            self.service = JdbcService(self._wire, self._driver, java=str(self._java), read_config=read_config)
            before = self._snapshot()
            if before.get('data') != self._expected_data:
                raise ValueError('PostgreSQL synthetic rows differ from the committed fixture')
            checks = self._verify_reader(before)
            # Establish the baseline after bootstrap/negative access probes.
            self._before = self._snapshot()
            if _logical_digest(before) != _logical_digest(self._before):
                raise ValueError('PostgreSQL fixture changed during read-only verification')
            self.evidence.update(logical_sha256_before=_logical_digest(self._before),
                                 read_only_verification={'status': 'baseline_verified', 'before': checks, 'after': None})
            server_version = identity.get('version')
            if not isinstance(server_version, str) or not re.fullmatch(r'[0-9A-Za-z .()+_\-]{1,160}', server_version):
                raise ValueError('Owned PostgreSQL server returned an invalid version')
            self.runtime = {'postgresql': server_version, 'postgresql_version_num': int(identity['version_num']),
                            'initdb_version': pg_match[1].decode('ascii'),
                            'java_version': match[1].decode('ascii'), **self._artifact_hashes,
                            'database_transport': 'dbnavi.wire.JdbcService',
                            'cluster_ownership': 'new_initdb_per_invocation', 'loopback_only': True}
            return self
        except BaseException:
            self._close()
            raise

    def verify_unchanged(self):
        """Retain diagnostics even if a final snapshot cannot be collected."""
        try:
            after = self._snapshot()
            after_hash = _logical_digest(after)
            after_checks = {'role_and_grants': self._safe_security(after),
                            'reader_default_transaction_read_only': self._psql('SHOW transaction_read_only;', reader=True) == 'on'}
            hashes = {'wire_jar_sha256': _file_digest(self._wire), 'driver_jar_sha256': _file_digest(self._driver)}
            unchanged = after_hash == self.evidence['logical_sha256_before']
            self.evidence.update(logical_sha256_after=after_hash, source_unchanged=unchanged,
                                 integrity_status='verified_unchanged' if unchanged else 'changed',
                                 runtime_dependencies_unchanged=hashes == self._artifact_hashes)
            self.evidence['read_only_verification'].update(
                status='verified' if all(after_checks.values()) else 'changed', after=after_checks)
        except (ValueError, OSError, KeyError, TypeError):
            self.evidence.update(logical_sha256_after=None, source_unchanged=None,
                                 integrity_status='unverified', runtime_dependencies_unchanged=None)
            self.evidence['read_only_verification'].update(status='unverified', after=None)
        return dict(self.evidence)

    def _close(self):
        if self._closed:
            return
        stopped = not self._start_attempted
        if self._start_attempted:
            try:
                stop = self._run([self._commands['pg_ctl'], 'stop', '-D', self._data,
                                  '-m', 'fast', '-w', '-t', '30'], timeout=40, check=False)
                stopped = stop.returncode == 0
            except ValueError:
                stopped = False
            if not stopped:
                try:
                    status = self._run([self._commands['pg_ctl'], 'status', '-D', self._data],
                                       timeout=10, check=False)
                    stopped = status.returncode == 3  # documented: no server running
                except ValueError:
                    # A failed/timed-out stop is not evidence that the server exited.
                    stopped = False
        self.cleanup['cluster_stopped'] = stopped
        if not stopped:
            self.cleanup.update(status='stop_unverified_directory_retained', directory_removed=False)
            raise ValueError('Owned PostgreSQL shutdown could not be verified; temporary data was retained')
        if self._directory is not None:
            try:
                shutil.rmtree(self._directory)
            except OSError:
                self.cleanup.update(status='stopped_cleanup_failed', directory_removed=False)
                raise ValueError('Owned PostgreSQL stopped but its temporary directory could not be removed') from None
        self.cleanup.update(status='stopped_and_removed', directory_removed=True)
        self._closed = True
        # Do not retain generated passwords in the fixture's Python object.
        self._admin_password = self._reader_password = None
        if self.service is not None:
            self.service = None

    def __exit__(self, exc_type, exc_value, traceback):
        self._close()
        return False
