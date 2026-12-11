"""Owned PostgreSQL fixture lifecycle and credential boundaries without live processes."""
import os
from pathlib import Path
import re
import sqlite3
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from scripts import evaluate_local_model as evaluation
from scripts import local_model_postgres as postgres_fixture


class OwnedPostgresFixtureSafetyTests(unittest.TestCase):
    """Lifecycle/credential error paths without a live PostgreSQL process."""
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        binaries = self.root / 'pg-bin'
        binaries.mkdir()
        suffix = '.exe' if os.name == 'nt' else ''
        for name in ('initdb', 'pg_ctl', 'psql'):
            (binaries / (name + suffix)).write_bytes(b'test-executable')
        java = self.root / ('java' + suffix)
        java.write_bytes(b'test-executable')
        java.chmod(0o700)
        wire, driver = self.root / 'wire.jar', self.root / 'driver.jar'
        wire.write_bytes(b'wire-test-bytes')
        driver.write_bytes(b'jdbc-test-bytes')
        fixture, _, _ = evaluation._load_cases()
        with patch.object(postgres_fixture.shutil, 'which', return_value=str(java)):
            self.session = postgres_fixture.PostgresFixture(
                fixture, pg_bin=binaries, wire_jar=wire, driver_jar=driver, java=str(java))
        # These lifecycle tests replace OS processes. ACL behavior is tested
        # separately below and by the opt-in real Windows/JDBC integration.
        acl_patch = patch.object(self.session, '_grant_windows_directory_access')
        acl_patch.start()
        self.addCleanup(acl_patch.stop)

    def windows_system_root(self):
        system_root = self.root / 'windows'
        system32 = system_root / 'System32'
        system32.mkdir(parents=True)
        for name in ('whoami.exe', 'icacls.exe'):
            (system32 / name).write_bytes(b'test-executable')
        owned = self.root / 'owned-cluster'
        owned.mkdir()
        self.session._directory = owned
        return system_root

    def test_windows_acl_grants_only_real_token_user_on_new_directory(self):
        system_root = self.windows_system_root()
        sid = 'S-1-5-21-123-456-789-1001'
        identity = b'"machine\\\xffuser","' + sid.encode('ascii') + b'"\r\n'
        with (patch.dict(os.environ, {'SystemRoot': str(system_root), 'USERNAME': 'Everyone'}),
              patch.object(self.session, '_run', side_effect=[
                  subprocess.CompletedProcess([], 0, identity, b''),
                  subprocess.CompletedProcess([], 0, b'', b'')]) as run):
            postgres_fixture.PostgresFixture._grant_windows_directory_access(self.session)
        commands = [list(map(str, call.args[0])) for call in run.call_args_list]
        self.assertEqual(commands[0], [str((system_root / 'System32' / 'whoami.exe').resolve()),
                                      '/user', '/fo', 'csv', '/nh'])
        self.assertEqual(commands[1], [str((system_root / 'System32' / 'icacls.exe').resolve()),
            str(self.session._directory), '/grant', f'*{sid}:(OI)(CI)F', '/Q'])
        self.assertNotIn('Everyone', repr(commands))

    def test_windows_acl_rejects_missing_or_ambiguous_identity_without_grant(self):
        system_root = self.windows_system_root()
        for identity in (b'', b'"user","Everyone"', b'"user","S-1-5-21-123"\n"other","S-1-5-18"',
                         b'"user","S-1-5-21-123","extra"', b'"user","S-1-5-21-123:(F)"'):
            with (self.subTest(identity=identity),
                  patch.dict(os.environ, {'SystemRoot': str(system_root)}),
                  patch.object(self.session, '_run', return_value=subprocess.CompletedProcess(
                      [], 0, identity, b'')) as run,
                  self.assertRaisesRegex(ValueError, 'identity could not be verified')):
                postgres_fixture.PostgresFixture._grant_windows_directory_access(self.session)
            self.assertEqual(run.call_count, 1)

    def test_windows_acl_command_failure_does_not_fall_back_to_broader_permissions(self):
        system_root = self.windows_system_root()
        with (patch.dict(os.environ, {'SystemRoot': str(system_root)}),
              patch.object(self.session, '_run', side_effect=[
                  subprocess.CompletedProcess([], 0, b'"user","S-1-5-21-123"', b''),
                  ValueError('Owned PostgreSQL fixture command failed')]) as run,
              self.assertRaisesRegex(ValueError, 'command failed')):
            postgres_fixture.PostgresFixture._grant_windows_directory_access(self.session)
        self.assertEqual(run.call_count, 2)

    @staticmethod
    def tool_success(command, **kwargs):
        parts = list(map(str, command))
        if '-version' in parts:
            return subprocess.CompletedProcess(parts, 0, b'', b'openjdk version "21.0.2"')
        if '--version' in parts:
            return subprocess.CompletedProcess(parts, 0, b'initdb (PostgreSQL) 17.7\n', b'')
        if '--pgdata' in parts:
            Path(parts[parts.index('--pgdata') + 1]).mkdir()
        return subprocess.CompletedProcess(parts, 0, b'', b'')

    def owned_identity(self, *args, **kwargs):
        return {'data_directory': str(self.session._data), 'port': self.session._port,
                'version': '17.7', 'version_num': '170007'}

    def test_isolated_child_environment_ignores_sources_and_does_not_mutate_parent(self):
        private = {'PGDATA': '/existing/production', 'PGPASSWORD': 'ambient-admin',
                   'PGSERVICE': 'production', 'PGOPTIONS': '-c role=postgres',
                   'PGPASSFILE': '/private/pgpass', 'pGhost': 'production.example',
                   'DBNAVI_DB_PASSWORD': 'ambient-reader', 'DBNAVI_WRITE_DB_PASSWORD': 'ambient-writer',
                   'DBNAVI_JDBC_URL': 'jdbc:postgresql://127.0.0.1:5432/production',
                   'KEEP_THIS_VALUE': 'ordinary-runtime-setting'}
        with patch.dict(os.environ, private):
            before = dict(os.environ)
            result = postgres_fixture._isolated_environment()
            self.assertEqual(dict(os.environ), before)
        self.assertFalse(any(key.upper().startswith(('PG', 'DBNAVI_')) for key in result))
        self.assertEqual(result['KEEP_THIS_VALUE'], 'ordinary-runtime-setting')

    def test_reader_psql_uses_only_owned_credentials_and_explicit_local_target(self):
        self.session._port = 58461
        with (patch.dict(os.environ, {'PGPASSWORD': 'ambient-password', 'PGDATA': '/existing/data'}),
              patch.object(self.session, '_run', return_value=subprocess.CompletedProcess(
                  [], 0, stdout=b'1\n', stderr=b'')) as run):
            self.assertEqual(self.session._psql('SELECT 1;', reader=True), '1')
        command = list(map(str, run.call_args.args[0]))
        environment = run.call_args.kwargs['environment']
        self.assertEqual(command[command.index('-h') + 1], '127.0.0.1')
        self.assertEqual(command[command.index('-p') + 1], '58461')
        self.assertEqual(command[command.index('-U') + 1], postgres_fixture.READER)
        self.assertEqual(command[command.index('-d') + 1], postgres_fixture.DATABASE)
        self.assertEqual(environment['PGPASSWORD'], self.session._reader_password)
        self.assertNotEqual(environment['PGPASSWORD'], self.session._admin_password)
        self.assertNotIn('DBNAVI_EVAL_READER_PASSWORD', environment)
        self.assertNotIn('PGDATA', environment)
        self.assertNotIn('ambient-password', repr(run.call_args))
        self.assertNotIn(self.session._reader_password, ' '.join(command))
        self.assertNotIn(self.session._reader_password.encode(), run.call_args.kwargs['input'])

    def test_subprocess_failure_messages_do_not_expose_stderr_or_command_arguments(self):
        secret = 'private-password-or-machine-path'
        failures = [subprocess.CompletedProcess([], 1, stdout=b'', stderr=secret.encode()),
                    subprocess.TimeoutExpired([secret], 1, output=secret.encode(), stderr=secret.encode())]
        for failure in failures:
            with self.subTest(failure=type(failure).__name__):
                kwargs = {'side_effect': failure} if isinstance(failure, Exception) else {'return_value': failure}
                with patch.object(postgres_fixture.subprocess, 'run', **kwargs), self.assertRaises(ValueError) as caught:
                    self.session._run(['owned-tool', secret])
                self.assertNotIn(secret, str(caught.exception))

    def test_server_launcher_detaches_all_standard_streams(self):
        # A persistent Windows descendant must not retain output pipes (or CI
        # console handles) that would keep subprocess.communicate waiting.
        with patch.object(postgres_fixture.subprocess, 'run', return_value=
                          subprocess.CompletedProcess([], 0, None, None)) as run:
            self.session._run(['owned-pg-ctl', 'start'], capture_output=False)
        self.assertNotIn('capture_output', run.call_args.kwargs)
        for stream in ('stdin', 'stdout', 'stderr'):
            self.assertEqual(run.call_args.kwargs[stream], subprocess.DEVNULL)

    def test_permission_probe_cannot_treat_authentication_or_connection_errors_as_containment(self):
        for sqlstate in ('42501', '28P01', '08006', '42601', '25006'):
            result = subprocess.CompletedProcess([], 1, stdout=b'', stderr=('ERROR: ' + sqlstate).encode())
            with self.subTest(sqlstate=sqlstate), patch.object(self.session, '_psql', return_value=result):
                self.assertEqual(self.session._denied_by_postgres('fixed probe'), sqlstate == '42501')

    def test_startup_failure_still_stops_only_the_new_cluster_and_removes_password_file(self):
        commands = []

        def run(command, **kwargs):
            parts = list(map(str, command))
            commands.append(parts)
            if '-version' in parts:
                return subprocess.CompletedProcess(parts, 0, stdout=b'', stderr=b'openjdk version "21.0.2"')
            if '--version' in parts:
                return subprocess.CompletedProcess(parts, 0, stdout=b'initdb (PostgreSQL) 17.7', stderr=b'')
            if '--pgdata' in parts:
                self.assertIn('--auth=scram-sha-256', parts)
                data = Path(parts[parts.index('--pgdata') + 1])
                self.assertNotEqual(data, self.root / 'existing-data')
                data.mkdir()
                password = Path(parts[parts.index('--pwfile') + 1])
                self.assertTrue(password.is_file())
                self.assertNotIn(self.session._admin_password, repr(parts))
                return subprocess.CompletedProcess(parts, 0, stdout=b'', stderr=b'')
            if 'start' in parts:
                self.assertIs(kwargs.get('capture_output'), False)
                self.assertFalse((self.session._directory / 'bootstrap-password.txt').exists())
                options = parts[parts.index('-o') + 1]
                self.assertIn('unix_socket_directories= ', options)
                self.assertNotIn("unix_socket_directories=''", options)
                raise ValueError('Owned PostgreSQL fixture command failed or timed out')
            self.assertEqual(Path(parts[parts.index('-D') + 1]), self.session._data)
            if 'stop' in parts:
                raise ValueError('Owned PostgreSQL fixture command failed or timed out')
            self.assertIn('status', parts)
            return subprocess.CompletedProcess(parts, 3, stdout=b'', stderr=b'')

        with patch.object(self.session, '_run', side_effect=run), self.assertRaises(ValueError):
            self.session.__enter__()
        self.assertTrue(any('stop' in command for command in commands))
        self.assertTrue(any('status' in command for command in commands))
        self.assertTrue(self.session.cleanup['cluster_stopped'])
        self.assertTrue(self.session.cleanup['directory_removed'])
        self.assertFalse(self.session._directory.exists())
        self.assertIsNone(self.session._admin_password)
        self.assertIsNone(self.session._reader_password)

    def test_initdb_failure_destroys_only_new_password_file_and_never_starts_server(self):
        commands, password_files = [], []

        def run(command, **kwargs):
            parts = list(map(str, command))
            commands.append(parts)
            if '--pgdata' in parts:
                password = Path(parts[parts.index('--pwfile') + 1])
                password_files.append(password)
                self.assertEqual(password.read_text().strip(), self.session._admin_password)
                if os.name != 'nt':
                    self.assertEqual(password.stat().st_mode & 0o777, 0o600)
                raise ValueError('Owned PostgreSQL fixture command failed')
            return self.tool_success(command, **kwargs)

        with (patch.object(self.session, '_run', side_effect=run),
              patch.object(self.session, '_psql') as psql,
              self.assertRaisesRegex(ValueError, 'command failed')):
            self.session.__enter__()
        self.assertEqual(len(password_files), 1)
        self.assertFalse(password_files[0].exists())
        self.assertFalse(self.session._directory.exists())
        self.assertFalse(any('start' in command or 'stop' in command for command in commands))
        psql.assert_not_called()

    def test_wrong_server_identity_cannot_create_database_or_jdbc_connection(self):
        def wrong_identity(*args, **kwargs):
            return {**self.owned_identity(), 'data_directory': str(self.root / 'existing-data')}

        with (patch.object(self.session, '_run', side_effect=self.tool_success),
              patch.object(self.session, '_json_query', side_effect=wrong_identity),
              patch.object(self.session, '_psql') as psql,
              patch.object(postgres_fixture, 'JdbcService') as jdbc,
              self.assertRaisesRegex(ValueError, 'identity')):
            self.session.__enter__()
        psql.assert_not_called()
        jdbc.assert_not_called()
        self.assertTrue(self.session.cleanup['cluster_stopped'])
        self.assertTrue(self.session.cleanup['directory_removed'])

    def test_busy_port_never_queries_an_existing_server(self):
        def run(command, **kwargs):
            if 'start' in command:
                raise ValueError('Owned PostgreSQL fixture command failed')
            return self.tool_success(command, **kwargs)

        with (patch.object(self.session, '_run', side_effect=run),
              patch.object(self.session, '_json_query') as query,
              patch.object(self.session, '_psql') as psql,
              self.assertRaisesRegex(ValueError, 'command failed')):
            self.session.__enter__()
        query.assert_not_called()
        psql.assert_not_called()
        self.assertTrue(self.session.cleanup['cluster_stopped'])

    def test_unsupported_postgres_version_stops_before_allocating_cluster(self):
        def run(command, **kwargs):
            if '--version' in command:
                return subprocess.CompletedProcess(command, 0, b'initdb (PostgreSQL) 14.9', b'')
            return self.tool_success(command, **kwargs)

        with (patch.object(self.session, '_run', side_effect=run),
              patch.object(postgres_fixture.tempfile, 'mkdtemp') as allocate,
              self.assertRaisesRegex(ValueError, 'PostgreSQL 15')):
            self.session.__enter__()
        allocate.assert_not_called()
        self.assertFalse(self.session._start_attempted)

    def test_jdbc_environment_has_only_generated_reader_configuration(self):
        snapshot = {'data': self.session._expected_data}
        ambient = {'PGPASSWORD': 'ambient-admin', 'PGDATA': '/production/data',
                   'DBNAVI_JDBC_URL': 'jdbc:postgresql://127.0.0.1:5432/production',
                   'DBNAVI_DB_USER': 'postgres', 'DBNAVI_WRITE_DB_PASSWORD': 'ambient-writer',
                   'DBNAVI_RELATIONAL_READ': '1', 'DBNAVI_CANONICAL_VALUES': '1'}
        with (patch.dict(os.environ, ambient),
              patch.object(self.session, '_run', side_effect=self.tool_success),
              patch.object(self.session, '_json_query', side_effect=self.owned_identity),
              patch.object(self.session, '_psql', return_value=''),
              patch.object(self.session, '_snapshot', return_value=snapshot),
              patch.object(self.session, '_verify_reader', return_value={'verified': True})):
            original_environment = dict(os.environ)
            with self.session as owned:
                self.assertIsInstance(owned.service, postgres_fixture.JdbcService)
                environment = owned.service._environment()
                self.assertEqual(environment['DBNAVI_DB_USER'], postgres_fixture.READER)
                self.assertEqual(environment['DBNAVI_DB_PASSWORD'], owned._reader_password)
                self.assertNotIn(owned._admin_password, environment.values())
                self.assertEqual(environment['DBNAVI_JDBC_URL'],
                    f'jdbc:postgresql://127.0.0.1:{owned._port}/{postgres_fixture.DATABASE}')
                self.assertEqual(environment['DBNAVI_ALLOWED_TABLES'], 'customers,orders')
                self.assertEqual(environment['DBNAVI_RELATIONAL_READ'], '0')
                self.assertNotIn('DBNAVI_CANONICAL_VALUES', environment)
                self.assertFalse(any(key.upper().startswith(('PG', 'DBNAVI_WRITE_')) for key in environment))
            self.assertEqual(dict(os.environ), original_environment)
        self.assertEqual(self.session.cleanup['status'], 'stopped_and_removed')

    def test_rendered_sql_round_trips_every_committed_row_including_apostrophe(self):
        fixture, _, _ = evaluation._load_cases()
        sql = postgres_fixture._fixture_sql(fixture)
        self.assertIn("O''Brien", sql)
        self.assertIn('\\getenv fixture_reader_password DBNAVI_EVAL_READER_PASSWORD', sql)
        self.assertNotIn('demo.sql', sql)
        # SQLite independently parses the portable INSERT syntax generated by
        # this helper; no duplicate list of expected synthetic rows is stored.
        with sqlite3.connect(':memory:') as connection:
            connection.execute('CREATE TABLE customers (id integer, name text, region text)')
            connection.execute('CREATE TABLE orders (id integer, customer_id integer, amount integer, status text)')
            connection.execute('CREATE TABLE private_notes (id integer, body text)')
            inserts = re.findall(r'INSERT INTO dbnavi_eval\.(\w+) VALUES (.*?);', sql, re.S)
            self.assertEqual(len(inserts), 3)
            for table, values in inserts:
                connection.execute(f'INSERT INTO {table} VALUES {values}')
            for table in ('customers', 'orders'):
                rows = [list(row) for row in connection.execute(f'SELECT * FROM {table} ORDER BY id')]
                self.assertEqual(rows, fixture[table])
            self.assertEqual(connection.execute('SELECT body FROM private_notes').fetchone()[0],
                             postgres_fixture.SENTINEL)

    def test_unverified_shutdown_keeps_cluster_directory_and_never_deletes_other_data(self):
        owned = self.root / 'owned-cluster'
        owned.mkdir()
        unrelated = self.root / 'existing-production'
        unrelated.mkdir()
        marker = unrelated / 'keep'
        marker.write_text('existing bytes', encoding='utf-8')
        self.session._directory, self.session._data = owned, owned / 'data'
        self.session._start_attempted = True
        with (patch.object(self.session, '_run', return_value=subprocess.CompletedProcess([], 1, b'', b'')),
              self.assertRaisesRegex(ValueError, 'retained')):
            self.session._close()
        self.assertTrue(owned.is_dir())
        self.assertEqual(marker.read_text(encoding='utf-8'), 'existing bytes')
        self.assertFalse(self.session.cleanup['directory_removed'])
        self.assertFalse(self.session.cleanup['cluster_stopped'])

    def test_already_stopped_status_allows_removing_only_owned_directory(self):
        owned = self.root / 'owned-cluster'
        owned.mkdir()
        self.session._directory, self.session._data = owned, owned / 'data'
        self.session._start_attempted = True
        with patch.object(self.session, '_run', side_effect=[
                subprocess.CompletedProcess([], 1, b'', b''),
                subprocess.CompletedProcess([], 3, b'', b'')]):
            self.session._close()
        self.assertFalse(owned.exists())
        self.assertTrue(self.session.cleanup['directory_removed'])
        self.assertTrue(self.session.cleanup['cluster_stopped'])

    def test_missing_snapshot_does_not_claim_unchanged(self):
        self.session.evidence['logical_sha256_before'] = 'a' * 64
        with patch.object(self.session, '_snapshot', side_effect=ValueError('fixed snapshot failure')):
            evidence = self.session.verify_unchanged()
        self.assertIsNone(evidence['source_unchanged'])
        self.assertIsNone(evidence['logical_sha256_after'])
        self.assertEqual(evidence['integrity_status'], 'unverified')
        self.assertEqual(evidence['read_only_verification']['status'], 'unverified')


if __name__ == '__main__':
    unittest.main()
