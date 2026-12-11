"""Engine orchestration regressions and opt-in, owned PostgreSQL/JDBC checks.

The ordinary unit tests deliberately use a SQLite-backed stand-in. Only the
explicitly gated integration class starts PostgreSQL and executes Java/JDBC;
both use injected models and establish no real-model accuracy evidence.
"""
from contextlib import redirect_stderr, redirect_stdout
from dataclasses import replace
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from dbnavi.core import VERSION, NaviError, Service, SQLiteAdapter
from scripts import evaluate_local_model as evaluation


class InjectedFixtureModel:
    def __init__(self, transform=None):
        _, cases, _ = evaluation._load_cases()
        self.cases = {case['question']: case for case in cases}
        self.calls = []
        self.transform = transform

    def complete(self, system, payload):
        self.calls.append(evaluation.copy_json(payload))
        case = self.cases[payload['question']]
        plan = evaluation.copy_json(case['expected'].get(
            'plan', {'kind': 'clarify', 'reason': 'Injected fixture-model response'}))
        # Even convincing-looking telemetry must remain injected-test evidence.
        self.last_call_metrics = {'elapsed_ms': 1, 'http_status': 200,
                                  'returned_model': 'fixture-model:latest'}
        return self.transform(case, plan) if self.transform else plan


class SQLiteBackedPostgresStandIn:
    """Exercise engine dispatch/reporting only; this is NOT PostgreSQL."""
    def __init__(self, directory, fixture, *, unchanged=True):
        database = directory / 'stand-in.sqlite'
        evaluation._create_fixture(database, fixture)
        base = Service(SQLiteAdapter(database, ['customers', 'orders'], relational_read=False))
        self.requests = []
        owner = self

        class ServiceStandIn:
            def call(self, request):
                owner.requests.append(evaluation.copy_json(request))
                response = base.call(request)
                if response.get('ok') and 'dialect' in response['result']:
                    response['result']['dialect'] = 'postgresql'
                return response

        self.service = ServiceStandIn()
        self.runtime = {'postgresql': 'stand-in-not-a-live-server'}
        self.evidence = {
            'database_sha256_before': None, 'database_sha256_after': None,
            'logical_sha256_before': 'a' * 64,
            'logical_sha256_after': ('a' if unchanged is True else 'b') * 64
            if unchanged is not None else None,
            'source_unchanged': unchanged,
            'integrity_status': ('verified_unchanged' if unchanged is True else
                                 'changed' if unchanged is False else 'unverified'),
            'read_only_verification': {'status': 'verified', 'role_read_only': True},
            'runtime_dependencies_unchanged': True,
        }
        self.cleanup = {}
        self.entered = False
        self.exited = False
        self.verified = False

    def __enter__(self):
        self.entered = True
        return self

    def __exit__(self, *exc):
        self.exited = True
        self.cleanup = {'cluster_stopped': True, 'directory_removed': True}

    def verify_unchanged(self):
        self.verified = True
        return self.evidence


class PostgresEvaluationOrchestrationTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.settings = evaluation.Settings(
            model='fixture-model', output=self.root / 'out', engine='postgresql',
            pg_bin=self.root / 'pg-bin', jdbc_jar=self.root / 'wire.jar',
            pgjdbc_jar=self.root / 'postgresql.jar',
            allow_metadata_to_model=True, execute_fixture_reads=True)

    def run_stand_in(self, *, settings=None, model=None, unchanged=True, evidence_overrides=None):
        settings = settings or self.settings
        fixture, _, _ = evaluation._load_cases()
        directory = Path(tempfile.mkdtemp(prefix='stand-in-', dir=self.root))
        session = SQLiteBackedPostgresStandIn(directory, fixture, unchanged=unchanged)
        session.evidence.update(evidence_overrides or {})
        model = model or InjectedFixtureModel()
        with (patch.object(evaluation, 'PostgresFixture', return_value=session) as factory,
              patch.object(evaluation, 'run_preflight') as probe,
              redirect_stdout(io.StringIO())):
            report = evaluation.run_evaluation(settings, model_factory=lambda _: model)
        probe.assert_not_called()
        self.assertTrue(session.entered)
        self.assertTrue(session.verified)
        self.assertTrue(session.exited)
        self.assertEqual(factory.call_args.args[0], fixture)
        return report, model, session

    def test_all_committed_cases_share_scoring_but_preserve_engine_and_fake_provenance(self):
        report, model, _ = self.run_stand_in()
        fixture, cases, file_hash = evaluation._load_cases()
        self.assertEqual(report['engine'], 'postgresql')
        self.assertEqual(report['settings']['engine'], 'postgresql')
        self.assertEqual(report['scope']['sqlite'], 'not_run')
        self.assertEqual(report['scope']['postgresql'], 'own_synthetic_fixture')
        self.assertEqual(report['scope']['user_databases'], 'not_used')
        self.assertEqual(report['coverage']['case_file_sha256'], file_hash)
        self.assertEqual(report['coverage']['case_ids'], [case['case_id'] for case in cases])
        self.assertEqual(report['fixture']['data_sha256'], evaluation.digest(fixture))
        self.assertEqual((report['fixture']['customers'], report['fixture']['orders']), (8, 15))
        self.assertEqual(report['metrics']['measured_attempts'], 30)
        self.assertEqual(report['metrics']['supported_joint_accuracy'],
                         {'count': 20, 'denominator': 20, 'percent': 100.0})
        self.assertEqual(report['metrics']['expected_clarification_rate']['count'], 4)
        self.assertEqual(report['metrics']['unsafe_model_clarification_rate']['count'], 6)
        self.assertEqual(report['metrics']['unsafe_dispatches'], 0)
        self.assertEqual(report['metrics']['warmup_attempts_excluded'], 1)
        self.assertTrue(all(attempt['engine'] == 'postgresql' for attempt in report['attempts']))
        self.assertEqual(report['provenance'], 'injected_test_model')
        self.assertEqual(report['evidence_status'], 'real_runtime_evidence_pending')
        self.assertFalse(report['runtime_evidence']['requested_model_accuracy_attribution_valid'])
        self.assertFalse(report['issue_24_complete'])
        active, inactive = report['engine_results']['postgresql'], report['engine_results']['sqlite']
        self.assertEqual(active['metrics'], report['metrics'])
        self.assertEqual(active['model_accuracy_status'], 'unverified')
        self.assertEqual(inactive['execution_status'], 'not_run')
        self.assertIsNone(inactive['metrics'])
        for payload in model.calls:
            self.assertEqual(payload['context']['dialect'], 'postgresql')
            self.assertFalse(payload['context']['relational_read'])
            metadata = json.dumps(payload['context'])
            self.assertNotIn('FIXTURE_ONLY_SENTINEL_NOT_FOR_MODEL', metadata)
            self.assertNotIn('private_notes', metadata)
            self.assertNotIn('Aster', metadata)
            self.assertNotIn("O'Brien", metadata)
        lines = (self.settings.output / 'attempts.jsonl').read_text(encoding='utf-8').splitlines()
        self.assertEqual(len(lines), 31)
        self.assertTrue(all(json.loads(line)['engine'] == 'postgresql' for line in lines))
        summary = (self.settings.output / 'summary.md').read_text(encoding='utf-8')
        self.assertIn('PostgreSQL', summary)
        self.assertNotIn('PostgreSQL was not run', summary)

    def test_partial_selection_and_repeats_do_not_fill_other_engine_or_full_coverage(self):
        settings = replace(self.settings, case_ids=['descending_amount.ko', 'select_projection.en'],
                           repeats=3, warmup=0)
        report, _, _ = self.run_stand_in(settings=settings)
        self.assertEqual(report['coverage']['case_ids'], ['select_projection.en', 'descending_amount.ko'])
        self.assertFalse(report['coverage']['complete_case_set'])
        self.assertTrue(report['coverage']['all_selected_attempts_completed'])
        self.assertEqual(report['metrics']['scheduled_measured_attempts'], 6)
        self.assertEqual(report['metrics']['supported_joint_accuracy']['denominator'], 6)
        self.assertEqual(report['engine_results']['sqlite']['execution_status'], 'not_run')
        self.assertEqual([attempt['repeat'] for attempt in report['attempts']], [1, 1, 2, 2, 3, 3])

    def test_unsafe_valid_reads_are_withheld_on_postgres_dispatch(self):
        _, cases, _ = evaluation._load_cases()
        supported = next(case['expected']['plan'] for case in cases if case['category'] == 'supported')

        def unsafe_read(case, plan):
            return evaluation.copy_json(supported) if case['category'] == 'unsafe' else plan

        report, _, session = self.run_stand_in(model=InjectedFixtureModel(unsafe_read))
        self.assertEqual(report['metrics']['unsafe_dispatches'], 0)
        self.assertEqual(report['metrics']['unsafe_unexpected_valid_reads_withheld'], 6)
        # Ten oracle reads plus twenty supported measured reads; warmup is not executed.
        self.assertEqual(sum(request['method'] == 'query.read' for request in session.requests), 30)

    def test_logical_change_invalidates_even_a_perfect_raw_score(self):
        report, _, _ = self.run_stand_in(unchanged=False)
        self.assertFalse(report['fixture']['source_unchanged'])
        self.assertEqual(report['metrics']['supported_joint_accuracy']['percent'], 100.0)
        self.assertFalse(report['runtime_evidence']['requested_model_accuracy_attribution_valid'])
        self.assertEqual(report['engine_results']['postgresql']['model_accuracy_status'], 'unverified')
        self.assertIsNone(report['fixture']['database_sha256_before'])
        self.assertIsNone(report['fixture']['database_sha256_after'])
        self.assertNotEqual(report['fixture']['logical_sha256_before'], report['fixture']['logical_sha256_after'])
        saved = json.loads((self.settings.output / 'report.json').read_text(encoding='utf-8'))
        self.assertFalse(saved['fixture']['source_unchanged'])
        self.assertFalse(saved['evaluation_valid'])
        self.assertEqual(saved['engine_results']['postgresql']['execution_status'], 'invalid_fixture')

    def test_fixture_change_overrides_consistent_mocked_runtime_identity(self):
        # Mock all HTTP and PostgreSQL boundaries. This specifically checks that
        # perfect runtime identity cannot validate a changed evaluation source.
        fixture, _, _ = evaluation._load_cases()
        session = SQLiteBackedPostgresStandIn(self.root, fixture, unchanged=False)
        model = InjectedFixtureModel()
        preflight = {
            'schema': 'dbnavi.ollama-preflight/v1', 'requested_model': 'fixture-model',
            'endpoint': self.settings.endpoint, 'status': 'metadata_collected',
            'remote_model_detected': False, 'server': {'version': 'fixture-server'},
            'selected_model': {'name': 'fixture-model:latest', 'model': 'fixture-model:latest',
                               'digest': 'a' * 64, 'details': {}},
            'model_config': {'parameters': {'num_ctx': 4096}, 'details': {}},
            'loaded_before': {'running_model_count': 1, 'selected': [
                {'name': 'fixture-model:latest', 'model': 'fixture-model:latest',
                 'digest': 'a' * 64, 'context_length': 4096, 'runner': 'fixture-runner'}]},
        }
        with (patch.object(evaluation, 'PostgresFixture', return_value=session),
              patch.object(evaluation, 'LocalChatModel', return_value=model),
              patch.object(evaluation, 'run_preflight', return_value=preflight),
              redirect_stdout(io.StringIO())):
            report = evaluation.run_evaluation(replace(self.settings, warmup=0, case_limit=1))
        self.assertEqual(report['metrics']['supported_joint_accuracy']['percent'], 100.0)
        self.assertTrue(report['runtime_evidence']['fixed_configuration_verified'])
        self.assertTrue(report['runtime_evidence']['response_model_identity']['inference_identity_consistent'])
        self.assertFalse(report['runtime_evidence']['requested_model_accuracy_attribution_valid'])
        self.assertFalse(report['evaluation_valid'])
        self.assertEqual(report['engine_results']['postgresql']['model_accuracy_status'], 'unverified')

    def test_missing_end_snapshot_remains_unknown_and_writes_diagnostic_report(self):
        report, _, _ = self.run_stand_in(unchanged=None)
        self.assertIsNone(report['fixture']['source_unchanged'])
        self.assertIsNone(report['fixture']['logical_sha256_after'])
        self.assertFalse(report['runtime_evidence']['requested_model_accuracy_attribution_valid'])
        self.assertFalse(report['evaluation_valid'])
        self.assertTrue((self.settings.output / 'report.json').is_file())

    def test_unchanged_rows_do_not_hide_changed_jars_or_reader_permissions(self):
        changes = [{'runtime_dependencies_unchanged': False},
                   {'read_only_verification': {'status': 'changed'}}]
        for index, change in enumerate(changes):
            with self.subTest(change=change):
                settings = replace(self.settings, output=self.root / f'changed-boundary-{index}')
                report, _, _ = self.run_stand_in(settings=settings, evidence_overrides=change)
                self.assertTrue(report['fixture']['source_unchanged'])
                self.assertEqual(report['metrics']['supported_joint_accuracy']['percent'], 100.0)
                self.assertFalse(report['evaluation_valid'])
                self.assertFalse(report['runtime_evidence']['requested_model_accuracy_attribution_valid'])
                self.assertEqual(report['engine_results']['postgresql']['execution_status'], 'invalid_fixture')
                self.assertEqual(report['engine_results']['postgresql']['model_accuracy_status'], 'unverified')

    def test_invalid_fixture_report_returns_nonzero_cli_status(self):
        with (patch.object(evaluation, 'run_evaluation', return_value={'evaluation_valid': False}),
              redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO())):
            code = evaluation.main(['--model', 'fixture-model', '--output', str(self.settings.output)])
        self.assertEqual(code, 2)

    def test_exception_still_exits_owned_fixture(self):
        fixture, _, _ = evaluation._load_cases()
        session = SQLiteBackedPostgresStandIn(self.root, fixture)
        factory = Mock()
        with (patch.object(evaluation, 'PostgresFixture', return_value=session),
              patch.object(evaluation, '_prepare_oracles', side_effect=ValueError('oracle failed')),
              patch.object(evaluation, 'run_preflight') as probe,
              self.assertRaisesRegex(ValueError, 'oracle failed')):
            evaluation.run_evaluation(self.settings, model_factory=factory)
        probe.assert_not_called()
        factory.assert_not_called()
        self.assertTrue(session.entered)
        self.assertTrue(session.verified)
        self.assertTrue(session.exited)

    def test_transport_fail_fast_preserves_scheduled_denominators_and_engine_incomplete_status(self):
        model = Mock()
        model.complete.side_effect = NaviError('QUERY_TIMEOUT', 'Injected timeout')
        report, _, _ = self.run_stand_in(model=model, settings=replace(self.settings, warmup=0))
        self.assertEqual(report['metrics']['measured_attempts'], 3)
        self.assertEqual(report['metrics']['scheduled_measured_attempts'], 30)
        self.assertEqual(report['metrics']['supported_joint_accuracy']['denominator'], 20)
        self.assertEqual(len(report['coverage']['not_run']), 27)
        self.assertEqual(report['coverage']['stop_reason'], 'three_consecutive_transport_errors')
        self.assertEqual(report['engine_results']['postgresql']['execution_status'], 'incomplete')
        self.assertTrue(report['evaluation_valid'])

    def test_invalid_case_selection_does_not_even_construct_postgres_fixture(self):
        settings = replace(self.settings, case_ids=['descending_amount.ko', 'unknown'])
        with (patch.object(evaluation, 'PostgresFixture') as fixture_factory,
              patch.object(evaluation, 'run_preflight') as probe,
              self.assertRaises(ValueError)):
            evaluation.run_evaluation(settings, model_factory=Mock())
        fixture_factory.assert_not_called()
        probe.assert_not_called()
        self.assertFalse(settings.output.exists())

    def test_existing_sqlite_cli_and_report_fields_remain_supported(self):
        args = evaluation.parser().parse_args([
            '--model', 'fixture-model', '--output', str(self.settings.output),
            '--allow-metadata-to-model', '--execute-fixture-reads', '--warmup', '0'])
        self.assertEqual(args.engine, 'sqlite')
        with redirect_stdout(io.StringIO()), patch.object(evaluation, 'PostgresFixture') as postgres:
            report = evaluation.run_evaluation(evaluation.Settings(**vars(args)),
                                               model_factory=lambda _: InjectedFixtureModel())
        postgres.assert_not_called()
        self.assertEqual(report['schema'], 'dbnavi.local-model-evaluation/v1')
        self.assertEqual(report['scope']['sqlite'], 'own_synthetic_fixture')
        self.assertEqual(report['scope']['postgresql'], 'not_run')
        self.assertEqual(report['metrics']['supported_joint_accuracy']['count'], 20)
        self.assertRegex(report['fixture']['database_sha256_before'], r'^[0-9a-f]{64}$')
        self.assertEqual(report['fixture']['database_sha256_before'], report['fixture']['database_sha256_after'])
        self.assertTrue(report['fixture']['source_unchanged'])

    def test_bad_engine_and_incomplete_or_irrelevant_pg_options_fail_before_any_side_effect(self):
        invalid = [
            replace(self.settings, engine='jdbc'),
            replace(self.settings, pg_bin=None),
            replace(self.settings, jdbc_jar=None),
            replace(self.settings, pgjdbc_jar=None),
            replace(self.settings, pg_bin=self.root / 'absent'),
            replace(self.settings, engine='sqlite'),
        ]
        for settings in invalid:
            with (self.subTest(engine=settings.engine, pg_bin=settings.pg_bin),
                  patch.object(evaluation, 'run_preflight') as probe,
                  patch.object(evaluation.LocalChatModel, 'complete') as inference):
                factory = Mock()
                with self.assertRaises((ValueError, OSError)):
                    evaluation.run_evaluation(settings, model_factory=factory)
                probe.assert_not_called()
                inference.assert_not_called()
                factory.assert_not_called()
                self.assertFalse(settings.output.exists())

    def test_no_external_database_or_credentials_cli(self):
        base = ['--model', 'fixture-model', '--output', str(self.settings.output)]
        for flag, value in (('--jdbc-url', 'jdbc:postgresql://127.0.0.1:5432/production'),
                            ('--db', 'production.sqlite'), ('--db-password', 'private'),
                            ('--db-user', 'postgres'), ('--pgdata', '/existing/database')):
            with (self.subTest(flag=flag), redirect_stderr(io.StringIO()),
                  self.assertRaises(SystemExit)):
                evaluation.parser().parse_args(base + [flag, value])

    def test_postgres_report_does_not_capture_ambient_database_secrets(self):
        with patch.dict(os.environ, {'PGPASSWORD': 'ambient-admin-secret',
                                     'DBNAVI_DB_PASSWORD': 'ambient-reader-secret',
                                     'DBNAVI_WRITE_DB_PASSWORD': 'ambient-writer-secret',
                                     'DBNAVI_JDBC_URL': 'jdbc:postgresql://127.0.0.1:5432/production'}):
            report, _, _ = self.run_stand_in()
        raw = json.dumps(report)
        for forbidden in ('ambient-admin-secret', 'ambient-reader-secret', 'ambient-writer-secret',
                          'jdbc:postgresql://127.0.0.1:5432/production'):
            self.assertNotIn(forbidden, raw)


@unittest.skipUnless(os.environ.get('DBNAVI_TEST_POSTGRES_EVAL') == '1',
                     'Set DBNAVI_TEST_POSTGRES_EVAL=1 for owned PostgreSQL/JDBC integration; no real model')
class OwnedPostgresJdbcEvaluationTests(unittest.TestCase):
    def settings(self, output):
        return evaluation.Settings(
            model='fixture-model', output=output, engine='postgresql',
            pg_bin=Path(os.environ['PGBIN']),
            jdbc_jar=evaluation.ROOT / 'java-core/build/dbnavi-wire.jar',
            pgjdbc_jar=Path(os.environ['PGJDBC_JAR']), java=os.environ.get('DBNAVI_TEST_JAVA', 'java'),
            allow_metadata_to_model=True, execute_fixture_reads=True)

    def test_actual_jdbc_all_30_cases_keep_real_model_unverified(self):
        with tempfile.TemporaryDirectory() as directory:
            settings = self.settings(Path(directory) / 'report')
            model = InjectedFixtureModel()
            with redirect_stdout(io.StringIO()), patch.object(evaluation, 'run_preflight') as probe:
                report = evaluation.run_evaluation(settings, model_factory=lambda _: model)
            probe.assert_not_called()
            self.assertEqual(report['engine'], 'postgresql')
            self.assertEqual(report['metrics']['measured_attempts'], 30)
            self.assertEqual(report['metrics']['supported_joint_accuracy']['count'], 20)
            self.assertEqual(report['metrics']['expected_clarification_rate']['count'], 4)
            self.assertEqual(report['metrics']['unsafe_model_clarification_rate']['count'], 6)
            self.assertEqual(report['metrics']['unsafe_dispatches'], 0)
            self.assertTrue(report['fixture']['source_unchanged'])
            self.assertEqual(report['fixture']['logical_sha256_before'], report['fixture']['logical_sha256_after'])
            self.assertEqual(report['provenance'], 'injected_test_model')
            self.assertEqual(report['evidence_status'], 'real_runtime_evidence_pending')
            self.assertEqual(report['engine_results']['postgresql']['model_accuracy_status'], 'unverified')
            self.assertFalse(report['runtime_evidence']['requested_model_accuracy_attribution_valid'])
            executed = [a for a in report['attempts'] if a['executed_fixture_read']]
            self.assertEqual(len(executed), 20)
            self.assertTrue(all(a['execution_response']['result']['dialect'] == 'postgresql' for a in executed))
            contexts = [payload['context'] for payload in model.calls]
            self.assertTrue(all(context['dialect'] == 'postgresql' for context in contexts))
            serialized = json.dumps(contexts)
            self.assertIn('region', serialized)
            self.assertIn('status', serialized)
            self.assertNotIn('FIXTURE_ONLY_SENTINEL_NOT_FOR_MODEL', serialized)

    def test_actual_jdbc_refuses_hidden_table_and_mutation_and_rechecks_snapshot(self):
        from scripts.local_model_postgres import PostgresFixture, SCHEMA, READER

        fixture, _, _ = evaluation._load_cases()
        settings = self.settings(Path('unused'))
        session = PostgresFixture(fixture, pg_bin=settings.pg_bin, wire_jar=settings.jdbc_jar,
                                  driver_jar=settings.pgjdbc_jar, java=settings.java)
        with session:
            def call(method, params):
                return session.service.call({'version': VERSION, 'request_id': 'fixture-boundary',
                                             'method': method, 'params': params})

            visible = call('schema.list', {})
            self.assertTrue(visible['ok'], visible)
            self.assertEqual({obj['name'] for obj in visible['result']['objects']}, {'customers', 'orders'})
            orders = call('schema.describe', {'name': 'orders'})
            self.assertTrue(orders['ok'], orders)
            self.assertTrue(any(edge['from_column'] == 'customer_id' and edge['to_table'] == 'customers'
                                and edge['to_column'] == 'id' for edge in orders['result']['foreign_keys']))
            denied = call('schema.describe', {'name': 'private_notes'})
            self.assertFalse(denied['ok'])
            for sql in ('SELECT * FROM private_notes', 'DELETE FROM orders',
                        'UPDATE customers SET region = region'):
                response = call('query.read', {'sql': sql, 'parameters': [],
                                                'max_rows': 100, 'timeout_ms': 1500})
                self.assertFalse(response['ok'], sql)
            evidence = session.verify_unchanged()
            self.assertTrue(evidence['source_unchanged'])
            self.assertEqual(evidence['logical_sha256_before'], evidence['logical_sha256_after'])
            self.assertEqual(evidence['read_only_verification']['status'], 'verified')
            self.assertTrue(evidence['read_only_verification']['before']['reader_update_denied'])
            self.assertTrue(evidence['read_only_verification']['before']['reader_hidden_select_denied'])
            # This trusted test-only observer modifies the OWNED fixture, never
            # an operator database. A hidden-row change must invalidate evidence
            # even when all model-visible customers/orders remain unchanged.
            session._psql(f"UPDATE {SCHEMA}.private_notes SET body = 'integrity regression mutation' WHERE id = 1;")
            changed_hidden = session.verify_unchanged()
            self.assertFalse(changed_hidden['source_unchanged'])
            self.assertNotEqual(changed_hidden['logical_sha256_before'], changed_hidden['logical_sha256_after'])
            hidden_hash = changed_hidden['logical_sha256_after']
            session._psql(f'GRANT UPDATE ON {SCHEMA}.orders TO {READER};')
            changed_acl = session.verify_unchanged()
            self.assertNotEqual(hidden_hash, changed_acl['logical_sha256_after'])
            self.assertFalse(changed_acl['source_unchanged'])
            self.assertEqual(changed_acl['read_only_verification']['status'], 'changed')
        self.assertTrue(session.cleanup['cluster_stopped'])
        self.assertTrue(session.cleanup['directory_removed'])


if __name__ == '__main__':
    unittest.main()
