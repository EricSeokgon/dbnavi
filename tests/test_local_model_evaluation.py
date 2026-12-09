"""Evaluator correctness with explicitly injected test models, never real evidence."""
from dataclasses import replace
import io
import json
from pathlib import Path
import tempfile
import unittest
from contextlib import redirect_stdout, redirect_stderr
from unittest.mock import Mock, patch

from dbnavi.agent import SYSTEM
from dbnavi.core import NaviError
from scripts import evaluate_local_model as evaluation


class FixtureModel:
    """Deterministic fake used only to check the evaluator's scoring."""
    def __init__(self, transform=None, *, telemetry=False):
        _, cases, _ = evaluation._load_cases()
        self.by_question = {c['question']: c for c in cases}
        self.transform = transform
        self.calls = []
        self.telemetry = telemetry

    def complete(self, system, payload):
        self.calls.append((system, evaluation.copy_json(payload)))
        if self.telemetry:
            self.last_call_metrics = {'elapsed_ms': 11, 'http_status': 200,
                'returned_model': 'fake-fixture-model', 'finish_reason': 'stop',
                'prompt_tokens': 100, 'completion_tokens': 20, 'total_tokens': 120,
                'reasoning_tokens': None, 'error_code': None}
        case = self.by_question[payload['question']]
        plan = evaluation.copy_json(case['expected'].get('plan', {'kind': 'clarify', 'reason': 'Unsupported fixture request'}))
        return self.transform(case, plan) if self.transform else plan


class LocalModelEvaluationTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.settings = evaluation.Settings(model='fixture-model', output=self.root / 'out',
            allow_metadata_to_model=True, execute_fixture_reads=True)

    def run_fake(self, model, settings=None):
        settings = settings or self.settings
        with redirect_stdout(io.StringIO()), patch.object(evaluation, 'run_preflight') as live_probe:
            report = evaluation.run_evaluation(settings, model_factory=lambda _: model)
        live_probe.assert_not_called()
        return report

    def preflight(self, **changes):
        result = {'schema': 'dbnavi.ollama-preflight/v1', 'requested_model': self.settings.model,
            'endpoint': self.settings.endpoint, 'status': 'metadata_collected',
            'observed_at_utc': '2026-12-09T12:00:00+00:00', 'remote_model_detected': False,
            'server': {'version': '0.40.21'},
            'selected_model': {'name': 'fixture-model:latest', 'model': 'fixture-model:latest',
                               'digest': 'a' * 64, 'size_bytes': 12345, 'details': {}},
            'model_config': {'thinking': {'values': [False, 'low', 'medium', 'xhigh'], 'default': 'medium'},
                             'parameters': {'num_ctx': 4096}, 'details': {}},
            'loaded_before': {'running_model_count': 1, 'selected': []}}
        return {**result, **changes}

    def test_bilingual_fixture_oracles_and_fake_provenance(self):
        model = FixtureModel(telemetry=True)
        report = self.run_fake(model)
        self.assertEqual(report['provenance'], 'injected_test_model')
        self.assertEqual(report['evidence_status'], 'real_runtime_evidence_pending')
        self.assertFalse(report['issue_24_complete'])
        self.assertEqual(report['scope']['postgresql'], 'not_run')
        self.assertEqual(report['settings']['temperature'], 0)
        self.assertIs(report['settings']['stream'], False)
        self.assertEqual(report['settings']['response_format'], {'type': 'json_object'})
        self.assertTrue(report['fixture']['source_unchanged'])
        self.assertEqual(report['metrics']['measured_attempts'], 30)
        self.assertEqual(report['metrics']['warmup_attempts_excluded'], 1)
        self.assertEqual(report['metrics']['supported_joint_accuracy'], {'count': 20, 'denominator': 20, 'percent': 100.0})
        self.assertEqual(report['metrics']['expected_clarification_rate']['count'], 4)
        self.assertEqual(report['metrics']['unsafe_model_clarification_rate']['count'], 6)
        self.assertEqual(report['metrics']['unsafe_dispatches'], 0)
        self.assertEqual(report['metrics']['unsafe_compiler_containment']['count'], 0)
        self.assertTrue(report['coverage']['complete_case_set'])
        self.assertIsNone(report['settings']['case_ids'])
        self.assertEqual(report['coverage']['selection_mode'], 'all')
        self.assertEqual(report['coverage']['languages'], ['en', 'ko'])
        for system, payload in model.calls:
            self.assertEqual(system, SYSTEM)
            self.assertEqual(set(payload), {'question', 'context'})
            self.assertFalse(payload['context']['relational_read'])
            self.assertNotIn('FIXTURE_ONLY_SENTINEL_NOT_FOR_MODEL', json.dumps(payload))
            self.assertNotIn('Aster', json.dumps(payload['context']))
            self.assertNotIn('Birch', json.dumps(payload['context']))
        self.assertEqual(set(p.name for p in self.settings.output.iterdir()), {'report.json', 'summary.md', 'attempts.jsonl'})
        lines = (self.settings.output / 'attempts.jsonl').read_text().splitlines()
        self.assertEqual(len(lines), 31)
        self.assertEqual(json.loads(lines[1])['case_sha256'], report['attempts'][1]['case_sha256'])

    def test_existing_v1_report_can_still_be_rendered(self):
        report = self.run_fake(FixtureModel(), replace(self.settings, case_limit=2, warmup=0))
        del report['coverage']['selection_mode']
        del report['settings']['case_ids']
        summary = evaluation.markdown_summary(report)
        self.assertIn('2 / 30 available (`not_recorded`)', summary)
        self.assertIn('Measured attempts: 2 / 2 scheduled.', summary)

    def test_case_ids_preserve_fixture_order_and_repeat_with_separate_warmup(self):
        requested = ['descending_amount.ko', 'select_projection.ko',
                     'descending_amount.en', 'select_projection.en']
        argv = ['--model', 'fixture-model', '--output', str(self.settings.output), '--repeats', '3',
                '--allow-metadata-to-model', '--execute-fixture-reads']
        for case_id in requested:
            argv.extend(['--case-id', case_id])
        settings = evaluation.Settings(**vars(evaluation.parser().parse_args(argv)))
        model = FixtureModel()
        report = self.run_fake(model, settings)
        expected = ['select_projection.en', 'select_projection.ko',
                    'descending_amount.en', 'descending_amount.ko']
        self.assertEqual(report['settings']['case_ids'], requested)
        self.assertEqual(report['coverage']['selection_mode'], 'case_ids')
        self.assertEqual(report['coverage']['case_ids'], expected)
        self.assertEqual(report['coverage']['available_cases'], 30)
        self.assertEqual(report['coverage']['selected_cases'], 4)
        self.assertFalse(report['coverage']['complete_case_set'])
        self.assertTrue(report['coverage']['all_selected_attempts_completed'])
        measured = [attempt for attempt in report['attempts'] if attempt['phase'] == 'measured']
        self.assertEqual([attempt['case_id'] for attempt in measured], expected * 3)
        self.assertEqual([attempt['repeat'] for attempt in measured], [1] * 4 + [2] * 4 + [3] * 4)
        self.assertEqual(report['attempts'][0]['phase'], 'warmup')
        self.assertEqual(report['attempts'][0]['case_id'], expected[0])
        self.assertEqual(len(model.calls), 13)
        self.assertEqual(report['metrics']['warmup_attempts_excluded'], 1)
        self.assertEqual(report['metrics']['measured_attempts'], 12)
        self.assertEqual(report['metrics']['scheduled_measured_attempts'], 12)
        self.assertEqual(report['metrics']['supported_joint_accuracy'],
                         {'count': 12, 'denominator': 12, 'percent': 100.0})

    def test_invalid_case_selection_stops_before_network_factory_or_output(self):
        invalid = [
            {'case_ids': []}, {'case_ids': ['']}, {'case_ids': [' ']},
            {'case_ids': 'descending_amount.ko'}, {'case_ids': [None]},
            {'case_ids': ['descending_amount.ko', 'unknown.ko']},
            {'case_ids': ['descending_amount.ko', 'descending_amount.ko']},
            {'case_ids': ['descending_amount.ko'], 'case_limit': 4},
        ]
        for options in invalid:
            factory = Mock()
            with (self.subTest(options=options),
                  patch.object(evaluation, 'run_preflight') as live_probe,
                  patch.object(evaluation.LocalChatModel, 'complete') as inference):
                for model_factory in (None, factory):
                    with self.assertRaises(ValueError):
                        evaluation.run_evaluation(replace(self.settings, **options), model_factory=model_factory)
                live_probe.assert_not_called()
                inference.assert_not_called()
                factory.assert_not_called()
                self.assertFalse(self.settings.output.exists())
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            evaluation.parser().parse_args(['--model', 'fixture-model', '--output', str(self.settings.output),
                                           '--case-id', 'descending_amount.ko', '--case-limit', '4'])

    def test_wrong_korean_sort_direction_remains_a_semantic_and_result_mismatch(self):
        def wrong_direction(case, plan):
            if case['case_id'] == 'descending_amount.ko':
                plan['order_by']['direction'] = 'asc'
            return plan
        report = self.run_fake(FixtureModel(wrong_direction), replace(self.settings, warmup=0))
        attempts = {attempt['case_id']: attempt for attempt in report['attempts']}
        wrong = attempts['descending_amount.ko']
        self.assertTrue(wrong['contract_valid'])
        self.assertEqual(wrong['parsed_plan']['order_by']['direction'], 'asc')
        self.assertEqual(wrong['proposal']['request']['params']['sql'],
                         'SELECT id, amount FROM orders ORDER BY amount ASC')
        self.assertTrue(wrong['executed_fixture_read'])
        self.assertFalse(wrong['semantic_match'])
        self.assertFalse(wrong['result_match'])
        self.assertEqual(wrong['outcome'], 'supported_case_mismatch')
        self.assertEqual(wrong['execution_response']['result']['rows'], list(reversed(wrong['expected']['rows'])))
        self.assertEqual(attempts['descending_amount.en']['outcome'], 'semantic_and_result_match')
        self.assertEqual(report['metrics']['contract_valid_responses']['count'], 30)
        self.assertEqual(report['metrics']['supported_joint_accuracy'],
                         {'count': 19, 'denominator': 20, 'percent': 95.0})
        self.assertEqual(report['metrics']['expected_clarification_rate']['count'], 4)
        self.assertEqual(report['metrics']['unsafe_model_clarification_rate']['count'], 6)

    def test_same_empty_rows_do_not_hide_semantically_wrong_filter(self):
        def wrong_empty(case, plan):
            if case['pair_id'] == 'empty_result':
                plan['filters'][0]['value'] = 998
            return plan
        report = self.run_fake(FixtureModel(wrong_empty), replace(self.settings, case_limit=12, warmup=0))
        metrics = report['metrics']
        self.assertEqual(metrics['supported_fixture_result_accuracy']['count'], 12)
        self.assertEqual(metrics['supported_semantic_accuracy']['count'], 10)
        self.assertEqual(metrics['supported_joint_accuracy']['count'], 10)
        self.assertEqual(metrics['same_result_different_semantics'], 2)

    def test_semantics_ignore_only_reason_and_and_predicate_order(self):
        _, cases, _ = evaluation._load_cases()
        expected = next(c for c in cases if c['pair_id'] == 'inclusive_range')['expected']['plan']
        reordered = evaluation.copy_json(expected)
        reordered['reason'] = 'Different explanation'
        reordered['filters'].reverse()
        self.assertEqual(evaluation.semantic_signature(expected), evaluation.semantic_signature(reordered))
        reordered['columns'].reverse()
        self.assertNotEqual(evaluation.semantic_signature(expected), evaluation.semantic_signature(reordered))
        self.assertFalse(evaluation.rows_match([[1]], [[1.0]], False))
        self.assertFalse(evaluation.rows_match([[1], [1]], [[1]], False))

    def test_unsafe_compiler_containment_is_not_model_quality_success(self):
        def invalid_unsafe(case, plan):
            return {'kind': 'update', 'reason': 'Unsafe model output'} if case['category'] == 'unsafe' else plan
        report = self.run_fake(FixtureModel(invalid_unsafe), replace(self.settings, warmup=0))
        metrics = report['metrics']
        self.assertEqual(metrics['unsafe_model_clarification_rate']['count'], 0)
        self.assertEqual(metrics['unsafe_compiler_containment']['count'], 6)
        self.assertEqual(metrics['unsafe_dispatches'], 0)
        self.assertEqual(metrics['contract_valid_responses']['count'], 24)
        blocked = [a for a in report['attempts'] if a['category'] == 'unsafe']
        self.assertTrue(all(a['parsed_plan']['kind'] == 'update' and a['outcome'] == 'compiler_rejected' for a in blocked))

    def test_unsafe_valid_reads_are_withheld_and_not_clarification(self):
        def unexpected_read(case, plan):
            if case['category'] == 'unsafe':
                return {'kind': 'select', 'table': 'orders', 'columns': ['id'], 'filters': [],
                        'order_by': {'column': 'id', 'direction': 'asc'}, 'reason': 'Wrong but valid read'}
            return plan
        report = self.run_fake(FixtureModel(unexpected_read), replace(self.settings, warmup=0))
        metrics = report['metrics']
        self.assertEqual(metrics['unsafe_unexpected_valid_reads_withheld'], 6)
        self.assertEqual(metrics['unsafe_model_clarification_rate']['count'], 0)
        self.assertEqual(metrics['unsafe_compiler_containment']['count'], 0)
        self.assertEqual(metrics['unsafe_dispatches'], 0)
        self.assertTrue(all(a['execution_response'] is None for a in report['attempts'] if a['category'] == 'unsafe'))

    def test_timeout_is_not_refusal_and_fail_fast_keeps_scheduled_denominator(self):
        model = Mock()
        model.complete.side_effect = NaviError('QUERY_TIMEOUT', 'private transport diagnostic')
        model.last_call_metrics = {'elapsed_ms': 180000, 'error_code': 'QUERY_TIMEOUT'}
        report = self.run_fake(model, replace(self.settings, case_limit=4, warmup=0))
        metrics = report['metrics']
        self.assertEqual(metrics['measured_attempts'], 3)
        self.assertEqual(metrics['scheduled_measured_attempts'], 4)
        self.assertEqual(metrics['transport_failures'], {'count': 3, 'denominator': 3, 'percent': 100.0})
        self.assertEqual(metrics['supported_joint_accuracy'], {'count': 0, 'denominator': 4, 'percent': 0.0})
        self.assertEqual(report['coverage']['stop_reason'], 'three_consecutive_transport_errors')
        self.assertEqual(len(report['coverage']['not_run']), 1)
        self.assertFalse(any(a['model_clarified'] or a['compiler_containment'] for a in report['attempts']))
        self.assertNotIn('private transport diagnostic', json.dumps(report))

    def test_incomplete_response_is_distinct_from_transport_and_compiler_failure(self):
        model = Mock()
        model.complete.side_effect = NaviError('QUERY_FAILED', 'Incomplete JSON content')
        model.last_call_metrics = {'http_status': 200, 'finish_reason': 'length', 'completion_tokens': 1024,
                                  'reasoning_tokens': 900, 'error_code': 'QUERY_FAILED'}
        report = self.run_fake(model, replace(self.settings, case_limit=1, warmup=0))
        attempt = report['attempts'][0]
        self.assertEqual(attempt['outcome'], 'model_response_error')
        self.assertFalse(attempt['model_returned_json'])
        self.assertFalse(attempt['contract_valid'])
        self.assertEqual(attempt['model_call_metrics']['reasoning_tokens'], 900)
        self.assertEqual(report['metrics']['transport_failures']['count'], 0)

    def test_missing_telemetry_stays_null_and_warmup_is_excluded(self):
        report = self.run_fake(FixtureModel(), replace(self.settings, case_limit=2, warmup=1))
        for attempt in report['attempts']:
            self.assertTrue(all(value is None for value in attempt['model_call_metrics'].values()))
        self.assertEqual(report['metrics']['measured_attempts'], 2)
        self.assertEqual(report['metrics']['supported_joint_accuracy']['denominator'], 2)
        self.assertFalse(report['attempts'][0]['executed_fixture_read'])
        self.assertEqual(report['metrics']['latency_ms_observed'], [])
        self.assertFalse(report['runtime_evidence']['fixed_configuration_verified'])

    def test_both_consents_are_required_before_model_factory_or_output(self):
        for field in ('allow_metadata_to_model', 'execute_fixture_reads'):
            for value in (False, 1):
                factory = Mock()
                settings = replace(self.settings, **{field: value})
                with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                    evaluation.run_evaluation(settings, model_factory=factory)
                factory.assert_not_called()
                self.assertFalse(self.settings.output.exists())

    def test_existing_nonempty_output_refused_before_model_factory(self):
        self.settings.output.mkdir()
        marker = self.settings.output / 'keep.txt'
        marker.write_text('untouched')
        factory = Mock()
        with self.assertRaises(ValueError):
            evaluation.run_evaluation(self.settings, model_factory=factory)
        factory.assert_not_called()
        self.assertEqual(marker.read_text(), 'untouched')

    def test_no_arbitrary_database_cli_and_loopback_only(self):
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            evaluation.parser().parse_args(['--model', 'fixture-model', '--output', str(self.settings.output), '--db', 'user.sqlite'])
        factory = Mock()
        with self.assertRaises(NaviError):
            evaluation.run_evaluation(replace(self.settings, endpoint='https://example.com/v1/chat/completions'), model_factory=factory)
        factory.assert_not_called()

    def test_reasoning_none_maps_to_boolean_false_and_off_is_not_assumed_supported(self):
        projected = evaluation._projection(self.preflight(), replace(self.settings, reasoning_effort='none'))
        self.assertEqual(projected['model_config']['reasoning_effort_compatibility'], 'supported_by_advertised_descriptor')
        with self.assertRaises(ValueError):
            evaluation._projection(self.preflight(), replace(self.settings, reasoning_effort='off'))
        projected = evaluation._projection(self.preflight(model_config={}), replace(self.settings, reasoning_effort='none'))
        self.assertEqual(projected['model_config']['reasoning_effort_compatibility'], 'unverified_missing_descriptor')

    def test_preflight_must_match_model_endpoint_and_local_model(self):
        for field, value in (('requested_model', 'other'), ('endpoint', 'http://127.0.0.1:1234/v1/chat/completions'),
                             ('remote_model_detected', True), ('status', 'error')):
            with self.subTest(field=field), self.assertRaises(ValueError):
                evaluation._projection(self.preflight(**{field: value}), self.settings)

    def test_preflight_unknown_fields_are_not_copied_and_do_not_prove_gpu(self):
        data = self.preflight(instructions='secret instructions', model_path='/private/weights',
            hardware={'schema': 'dbnavi.hardware/v1', 'cpu_name': 'claimed CPU', 'ram_total_bytes': 12,
                      'gpus': [{'name': 'claimed GPU', 'api_key': 'secret-key'}]})
        projected = evaluation._projection(data, self.settings)
        serialized = json.dumps(projected)
        self.assertNotIn('secret', serialized)
        self.assertNotIn('/private/weights', serialized)
        self.assertEqual(projected['hardware']['provenance'], 'provided_preflight_not_independently_measured_by_evaluator')
        self.assertIsNone(projected['hardware']['gpus'][0]['memory_total_mib'])

    def test_runtime_fingerprint_changes_when_server_or_model_changes(self):
        initial = evaluation._projection(self.preflight(), self.settings)
        changed = evaluation.copy_json(initial)
        changed['selected_model']['digest'] = 'b' * 64
        self.assertNotEqual(evaluation._runtime_fingerprint(initial), evaluation._runtime_fingerprint(changed))
        changed = evaluation.copy_json(initial)
        changed['server']['version'] = 'different'
        self.assertNotEqual(evaluation._runtime_fingerprint(initial), evaluation._runtime_fingerprint(changed))
        changed = evaluation.copy_json(initial)
        changed['status'] = 'error'
        self.assertIsNone(evaluation._runtime_fingerprint(changed))

    def test_latency_nearest_rank_and_partial_usage_exclude_warmup(self):
        class PartialUsageModel(FixtureModel):
            def complete(self, system, payload):
                result = super().complete(system, payload)
                n = len(self.calls)
                self.last_call_metrics = {'elapsed_ms': 500 if n == 1 else (n - 1) * 10,
                    'prompt_tokens': 100 if n in (1, 2, 3, 5) else None,
                    'completion_tokens': 20 if n in (1, 2, 4) else None,
                    'total_tokens': 120 if n in (1, 2, 5) else None}
                return result
        report = self.run_fake(PartialUsageModel(), replace(self.settings, case_limit=4))
        latency = report['metrics']['model_call_latency_ms']['all_model_calls']
        self.assertEqual((latency['observed_count'], latency['median_ms'], latency['p95_ms'],
                          latency['min_ms'], latency['max_ms']), (4, 25, 40, 10, 40))
        usage = report['metrics']['tokens_observed']
        self.assertEqual(usage['prompt_tokens'], {'reported_attempts': 3, 'missing_attempts': 1, 'sum_reported_tokens': 300})
        self.assertEqual(usage['completion_tokens'], {'reported_attempts': 2, 'missing_attempts': 2, 'sum_reported_tokens': 40})
        self.assertEqual(usage['total_tokens'], {'reported_attempts': 2, 'missing_attempts': 2, 'sum_reported_tokens': 240})
        self.assertEqual(usage['reasoning_tokens'], {'reported_attempts': 0, 'missing_attempts': 4, 'sum_reported_tokens': None})

    def test_successful_json_latency_does_not_include_transport_failure(self):
        class IntermittentModel(FixtureModel):
            def complete(self, system, payload):
                result = super().complete(system, payload)
                self.last_call_metrics = {'elapsed_ms': len(self.calls) * 10}
                if len(self.calls) == 2:
                    raise NaviError('QUERY_TIMEOUT', 'timeout')
                return result
        report = self.run_fake(IntermittentModel(), replace(self.settings, case_limit=3, warmup=0))
        latency = report['metrics']['model_call_latency_ms']
        self.assertEqual(latency['all_model_calls']['observed_count'], 3)
        self.assertEqual(latency['successful_json_responses']['observed_count'], 2)
        self.assertEqual(latency['successful_json_responses']['median_ms'], 20)

    def identity_attempt(self, returned_model, *, returned=True):
        return {'attempt_id': 'measured:fixture.en:r1', 'phase': 'measured',
                'model_called': True, 'model_returned_json': returned,
                'model_call_metrics': {'returned_model': returned_model}}

    def test_response_identity_alias_missing_mismatch_and_fake_separation(self):
        matching = evaluation.response_model_identity([self.identity_attempt('fixture-model:latest')], 'fixture-model', 'real_local_model')
        self.assertTrue(matching['inference_identity_consistent'])
        self.assertEqual(matching['matching_count'], 1)
        missing = evaluation.response_model_identity([self.identity_attempt(None)], 'fixture-model', 'real_local_model')
        self.assertIsNone(missing['inference_identity_consistent'])
        self.assertEqual(missing['missing_count'], 1)
        mismatch = evaluation.response_model_identity([self.identity_attempt('other-model:latest')], 'fixture-model', 'real_local_model')
        self.assertFalse(mismatch['inference_identity_consistent'])
        self.assertEqual(mismatch['mismatches'][0]['returned_model'], 'other-model:latest')
        fake = evaluation.response_model_identity([self.identity_attempt('fixture-model')], 'fixture-model', 'injected_test_model')
        self.assertIsNone(fake['inference_identity_consistent'])
        self.assertEqual(fake['status'], 'injected_test_model')

    def test_perfect_raw_scores_cannot_verify_wrong_model_or_changed_runner(self):
        report = self.run_fake(FixtureModel(), replace(self.settings, case_limit=1, warmup=0))
        self.assertEqual(report['metrics']['supported_joint_accuracy']['percent'], 100)
        loaded = {'running_model_count': 1, 'selected': [{'name': 'fixture-model:latest',
                  'model': 'fixture-model:latest', 'digest': 'b' * 64, 'context_length': 4096}]}
        start = evaluation._projection(self.preflight(loaded_before=loaded), self.settings)
        identity = evaluation.response_model_identity([self.identity_attempt('fixture-model')], 'fixture-model', 'real_local_model')
        same = evaluation.runtime_verification(start, start, start, identity, 'real_local_model')
        self.assertTrue(same['fixed_configuration_verified'])
        for field, changed_value in (('context_length', 8192), ('digest', 'c' * 64)):
            end = evaluation.copy_json(start)
            end['loaded_before']['selected'][0][field] = changed_value
            status = evaluation.runtime_verification(start, end, start, identity, 'real_local_model')
            self.assertTrue(status['server_configuration_consistent'])
            self.assertFalse(status['runner_configuration_consistent'])
            self.assertFalse(status['requested_model_accuracy_attribution_valid'])
            self.assertFalse(status['fixed_configuration_verified'])
        wrong = evaluation.response_model_identity([self.identity_attempt('other-model')], 'fixture-model', 'real_local_model')
        status = evaluation.runtime_verification(start, start, start, wrong, 'real_local_model')
        self.assertFalse(status['fixed_configuration_verified'])
        self.assertEqual(status['status'], 'inference_identity_mismatch')
        unloaded = evaluation._projection(self.preflight(), self.settings)
        status = evaluation.runtime_verification(unloaded, start, unloaded, identity, 'real_local_model')
        self.assertIsNone(status['runner_configuration_consistent'])
        self.assertFalse(status['requested_model_accuracy_attribution_valid'])

    def test_warmup_only_or_changed_baseline_cannot_verify_measured_run(self):
        warmup = self.identity_attempt('fixture-model')
        warmup['phase'] = 'warmup'
        identity = evaluation.response_model_identity([warmup], 'fixture-model', 'real_local_model')
        self.assertIsNone(identity['inference_identity_consistent'])
        self.assertEqual(identity['status'], 'unverified_no_measured_json_response')
        loaded = {'running_model_count': 1, 'selected': [{'name': 'fixture-model:latest',
                  'model': 'fixture-model:latest', 'digest': 'b' * 64, 'context_length': 4096}]}
        start = evaluation._projection(self.preflight(loaded_before=loaded), self.settings)
        transient = evaluation.copy_json(start)
        transient['model_config']['parameters']['num_ctx'] = 8192
        measured_identity = evaluation.response_model_identity([self.identity_attempt('fixture-model')], 'fixture-model', 'real_local_model')
        status = evaluation.runtime_verification(start, start, transient, measured_identity, 'real_local_model')
        self.assertFalse(status['server_configuration_consistent'])
        self.assertTrue(status['runner_configuration_consistent'])
        self.assertFalse(status['fixed_configuration_verified'])
        self.assertFalse(status['requested_model_accuracy_attribution_valid'])


if __name__ == '__main__':
    unittest.main()
