"""Offline promotion/recovery tests; no GitHub mutation or Windows execution."""
from __future__ import annotations

from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
import hashlib
import io
import json
from pathlib import Path
import re
import subprocess
import tempfile
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs

from scripts import portable_release_assets as assets
from scripts import release_portable as release
from test_portable_release_assets import make_environment, make_payload


SHA = 'a' * 40
VERSION = '0.5.0-alpha.8'
REPOSITORY = 'EricSeokgon/dbnavi'
REPOSITORY_ID = 1486748963
CHANGELOG = '# Changelog\n\n## [' + VERSION + ']\n\nVerified preview.\n\n## [0.5.0-alpha.7]\nOld notes.\n'
WORKFLOW_CONTRACT = {
    'ci.yml': ('Reference conformance', (
        'test (3.11)', 'test (3.12)', 'test (3.13)', 'studio-display',
        'studio-windows', 'studio-windows-portable',
    )),
    'java-ci.yml': ('Java Core and PostgreSQL integration', ('jdbc',)),
}


def _sha256(raw):
    return hashlib.sha256(raw).hexdigest()


class FakeGitHub:
    """A stateful API contract with injectable failures and an ordered audit log."""

    def __init__(self, raw_artifacts):
        self.calls = []
        self.main_sha = SHA
        self.refs = []
        self.workflows, self.runs, self.jobs = {}, {}, {}
        for workflow_id, (filename, (name, names)) in enumerate(WORKFLOW_CONTRACT.items(), 11):
            run_id = 123 if filename == 'ci.yml' else 124
            attempt = 2 if filename == 'ci.yml' else 1
            workflow = {'id': workflow_id, 'name': name,
                        'path': '.github/workflows/' + filename, 'state': 'active'}
            self.workflows[filename] = workflow
            self.runs[workflow_id] = [{
                'id': run_id, 'workflow_id': workflow_id, 'name': name,
                'path': workflow['path'], 'head_sha': SHA, 'event': 'push',
                'head_branch': 'main', 'repository': {'id': REPOSITORY_ID, 'full_name': REPOSITORY},
                'head_repository': {'id': REPOSITORY_ID, 'full_name': REPOSITORY},
                'run_attempt': attempt, 'status': 'completed', 'conclusion': 'success',
                'created_at': '2026-12-10T10:00:00Z',
            }]
            self.jobs[(run_id, attempt)] = [{
                'id': run_id * 100 + index, 'name': job_name,
                'run_id': run_id, 'run_attempt': attempt, 'head_sha': SHA,
                'status': 'completed', 'conclusion': 'success',
                'started_at': '2026-12-10T10:01:00Z', 'completed_at': '2026-12-10T10:30:00Z',
            } for index, job_name in enumerate(names)]
        self.raw_artifacts = deepcopy(raw_artifacts)
        self.artifacts = [{
            'id': artifact_id, 'name': assets.artifact_names(123, 2)[kind],
            'size_in_bytes': len(raw), 'digest': 'sha256:' + _sha256(raw),
            'expired': False, 'created_at': '2026-12-10T10:20:00Z',
            'expires_at': '2099-12-24T11:41:55Z',
            'workflow_run': {'id': 123, 'head_sha': SHA, 'head_branch': 'main',
                             'repository_id': REPOSITORY_ID, 'head_repository_id': REPOSITORY_ID},
        } for kind, (artifact_id, raw) in raw_artifacts.items()]
        self.releases, self.release_assets, self.release_bytes = {}, {}, {}
        self.upload_attempts = 0
        self.fail_upload_at = None
        self.fail_publish = False
        self.corrupt_readback = False
        self.before_request = None
        self.after_request = None
        self.after_upload = None

    @property
    def writes(self):
        return [call for call in self.calls if call[0] in ('POST', 'PATCH', 'PUT', 'DELETE', 'UPLOAD')]

    def artifact(self, kind):
        name = assets.artifact_names(123, 2)[kind]
        return next(item for item in self.artifacts if item['name'] == name)

    def set_artifact_bytes(self, kind, raw):
        artifact_id = self.artifact(kind)['id']
        self.raw_artifacts[kind] = (artifact_id, raw)
        self.artifact(kind).update(size_in_bytes=len(raw), digest='sha256:' + _sha256(raw))

    def request(self, method, path, payload=None):
        self.calls.append((method, path, deepcopy(payload)))
        if self.before_request is not None:
            self.before_request(self, method, path)
        if method == 'GET' and path.startswith('actions/workflows/'):
            value = self.workflows[path.rsplit('/', 1)[1]]
        elif method == 'GET' and path.startswith('actions/artifacts/'):
            artifact_id = int(path.rsplit('/', 1)[1])
            value = next(item for item in self.artifacts if item['id'] == artifact_id)
        elif method == 'GET' and path == 'git/ref/heads/main':
            value = {'ref': 'refs/heads/main', 'object': {'type': 'commit', 'sha': self.main_sha}}
        elif method == 'GET' and path.startswith('git/matching-refs/tags/'):
            prefix = 'refs/tags/' + path.rsplit('/', 1)[1]
            value = [ref for ref in self.refs if ref['ref'].startswith(prefix)]
        elif method == 'GET' and path.startswith('git/ref/tags/'):
            name = 'refs/tags/' + path.rsplit('/', 1)[1]
            value = next(ref for ref in self.refs if ref['ref'] == name)
        elif method == 'POST' and path == 'releases':
            release_id = max([2000, *self.releases]) + 1
            value = dict(payload, id=release_id)
            self.releases[release_id] = value
            self.release_assets[release_id] = []
        elif method == 'POST' and path == 'git/refs':
            if any(ref['ref'] == payload['ref'] for ref in self.refs):
                raise release.ReleaseError('422 Reference already exists')
            value = {'ref': payload['ref'], 'object': {'type': 'commit', 'sha': payload['sha']}}
            self.refs.append(value)
        elif method == 'GET' and re.fullmatch(r'releases/[0-9]+', path):
            value = self.releases[int(path.rsplit('/', 1)[1])]
        elif method == 'PATCH' and re.fullmatch(r'releases/[0-9]+', path):
            if self.fail_publish:
                raise release.ReleaseError('Publication response lost; inspect state')
            value = self.releases[int(path.rsplit('/', 1)[1])]
            value.update(payload)
        else:
            raise AssertionError('Unexpected API request: ' + method + ' ' + path)
        if self.after_request is not None:
            self.after_request(self, method, path)
        return deepcopy(value)

    def list(self, path, key=None):
        self.calls.append(('LIST', path, key))
        endpoint, _, query = path.partition('?')
        if endpoint.startswith('actions/workflows/') and endpoint.endswith('/runs'):
            if parse_qs(query) != {'head_sha': [SHA], 'branch': ['main'], 'event': ['push']}:
                raise AssertionError('CI run search was not restricted to the exact main push')
            value = self.runs[int(endpoint.split('/')[2])]
        elif re.fullmatch(r'actions/runs/[0-9]+/attempts/[0-9]+/jobs', endpoint):
            fields = endpoint.split('/')
            value = self.jobs[(int(fields[2]), int(fields[4]))]
        elif endpoint == 'actions/runs/123/artifacts':
            value = self.artifacts
        elif endpoint == 'releases':
            value = list(self.releases.values())
        elif re.fullmatch(r'releases/[0-9]+/assets', endpoint):
            value = self.release_assets[int(endpoint.split('/')[1])]
        else:
            raise AssertionError('Unexpected API collection: ' + path)
        return deepcopy(value)

    def download(self, path, destination):
        self.calls.append(('DOWNLOAD', path, str(destination)))
        if re.fullmatch(r'actions/artifacts/[0-9]+/zip', path):
            artifact_id = int(path.split('/')[2])
            raw = next(raw for candidate_id, raw in self.raw_artifacts.values() if candidate_id == artifact_id)
        elif re.fullmatch(r'releases/assets/[0-9]+', path):
            raw = self.release_bytes[int(path.rsplit('/', 1)[1])]
            if self.corrupt_readback:
                raw += b'corruption'
        else:
            raise AssertionError('Unexpected download path: ' + path)
        with Path(destination).open('xb') as stream:
            stream.write(raw)

    def add_asset(self, release_id, path, *, raw=None, state='uploaded'):
        path = Path(path)
        raw = path.read_bytes() if raw is None else raw
        asset_id = max([3000, *self.release_bytes]) + 1
        asset = {'id': asset_id, 'name': path.name, 'size': len(raw),
                 'digest': 'sha256:' + _sha256(raw), 'state': state}
        self.release_assets[release_id].append(asset)
        self.release_bytes[asset_id] = raw
        return asset

    def upload(self, release_id, path):
        self.calls.append(('UPLOAD', str(release_id), Path(path).name))
        self.upload_attempts += 1
        if self.fail_upload_at == self.upload_attempts:
            raise release.ReleaseError('Injected upload failure')
        if any(asset['name'] == Path(path).name for asset in self.release_assets[release_id]):
            raise AssertionError('A matching asset must be verified/reused, never clobbered')
        value = self.add_asset(release_id, path)
        if self.after_upload is not None:
            self.after_upload(self)
        return deepcopy(value)

    def add_draft(self, plan, *, release_id=2001):
        self.releases[release_id] = {
            'id': release_id, 'tag_name': 'v' + VERSION, 'target_commitish': SHA,
            'name': 'DBNavi v' + VERSION, 'body': plan['body'], 'draft': True, 'prerelease': True,
        }
        self.release_assets[release_id] = []
        return release_id


class ChangelogNotesTests(unittest.TestCase):
    def test_only_the_requested_version_section_and_its_subsections_are_included(self):
        changelog = (
            '# Changelog\n\n## Unreleased\nFuture work.\n\n'
            '## [0.5.0-alpha.9] - 2026-12-16\n\nCurrent preview.\n\n'
            '### Windows portable\nVerified ZIP.\n\n'
            '## Development history\nHistorical alpha.8 work.\n\n'
            '## [0.5.0-alpha.8] - 2026-12-01\nPrevious release.\n'
        )
        self.assertEqual(release.changelog_notes(changelog, '0.5.0-alpha.9'),
                         'Current preview.\n\n### Windows portable\nVerified ZIP.')

    def test_unversioned_level_two_headings_end_release_notes(self):
        for heading in ('## Unreleased', '## Historical implementation record', '##\tArchive', '##'):
            changelog = '## [0.5.0-alpha.9]\nCurrent notes.\n' + heading + '\nExcluded.\n'
            with self.subTest(heading=heading):
                self.assertEqual(release.changelog_notes(changelog, '0.5.0-alpha.9'), 'Current notes.')

    def test_version_at_end_of_file_needs_no_following_release_heading(self):
        self.assertEqual(release.changelog_notes('## [0.5.0-alpha.9]\n\nCurrent notes.\n',
                                                 '0.5.0-alpha.9'), 'Current notes.')

    def test_missing_empty_and_ambiguous_version_notes_block_before_api_requests(self):
        context = release.Context(REPOSITORY, REPOSITORY_ID, SHA, '0.5.0-alpha.9')
        candidates = (
            '# Changelog\n## [0.5.0-alpha.8]\nOld notes.\n',
            '# Changelog\n## [0.5.0-alpha.9]\n\n',
            '# Changelog\n## [0.5.0-alpha.9]\n \t\n## History\nOld notes.\n',
            '## [0.5.0-alpha.9]\nFirst.\n## [0.5.0-alpha.9]\nSecond.\n',
            '## [0.5.0-alpha.9]suffix\nWrong heading.\n',
        )
        for changelog in candidates:
            api = FakeGitHub({})
            with self.subTest(changelog=changelog), self.assertRaises(release.ReleaseError):
                release.prepare_release(api, context, Path('unused'), changelog)
            self.assertEqual(api.calls, [])


class PortablePromotionTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix='portable promotion tests ')
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.context = release.Context(REPOSITORY, REPOSITORY_ID, SHA, VERSION)
        source_zip, _, _ = make_payload(self.root / 'build')
        paths = assets.stage_ci(source_zip.parent / 'build-result.json', self.root / 'ci-stage',
                                make_environment(SHA, 123, 2), VERSION)
        assets.seal_ci(paths['provenance_path'], 901, assets.sha256_file(paths['zip_path']),
                       902, assets.sha256_file(paths['checksum_path']))
        self.raw_artifacts = {
            kind: (artifact_id, Path(paths[kind + '_path']).read_bytes())
            for kind, artifact_id in (('zip', 901), ('checksum', 902), ('provenance', 903))
        }
        self.plan_count = 0

    def api(self):
        return FakeGitHub(self.raw_artifacts)

    def prepare(self, api):
        self.plan_count += 1
        directory = self.root / ('plan-' + str(self.plan_count))
        directory.mkdir()
        return release.prepare_release(api, self.context, directory, CHANGELOG)

    def publish(self, api, plan, resume=None):
        with redirect_stdout(io.StringIO()):
            return release.publish_release(api, self.context, plan, resume)

    def assert_no_publish(self, api):
        self.assertFalse(any(call[0] == 'PATCH' for call in api.calls), api.writes)
        self.assertFalse(any(call[0] in ('DELETE', 'PUT') for call in api.calls), api.writes)

    def test_context_rejects_inexact_sha_stable_version_and_invalid_repository_identity(self):
        for field, value in (('sha', 'a' * 7), ('sha', 'A' * 40), ('version', '0.5.0'),
                             ('repository_id', True), ('repository', '../bad/repository')):
            values = dict(repository=REPOSITORY, repository_id=REPOSITORY_ID, sha=SHA, version=VERSION)
            values[field] = value
            with self.subTest(field=field, value=value), self.assertRaises(release.ReleaseError):
                release.Context(**values)

    def test_all_jobs_are_taken_from_the_explicit_successful_attempt(self):
        api = self.api()
        runs = release.required_runs(api, self.context)
        self.assertEqual(set(runs), {'ci.yml', 'java-ci.yml'})
        self.assertEqual(runs['ci.yml']['id'], 123)
        self.assertEqual(runs['ci.yml']['run_attempt'], 2)
        self.assertIn(('LIST', 'actions/runs/123/attempts/2/jobs', 'jobs'), api.calls)
        self.assertEqual({job['name'] for job in runs['ci.yml']['jobs']}, set(WORKFLOW_CONTRACT['ci.yml'][1]))

    def test_a_newer_unsuccessful_run_never_falls_back_to_an_older_success(self):
        for status, conclusion in (('queued', None), ('completed', 'failure'), ('completed', 'cancelled')):
            api = self.api()
            newer = deepcopy(api.runs[11][0])
            newer.update(id=125, created_at='2026-12-10T11:00:00Z', status=status, conclusion=conclusion)
            api.runs[11].append(newer)
            with self.subTest(status=status, conclusion=conclusion), self.assertRaises(release.ReleaseError):
                release.required_runs(api, self.context)
            self.assertEqual(api.writes, [])

    def test_workflow_and_run_provenance_cannot_be_spoofed_by_a_display_name(self):
        mutations = (
            lambda run: run.update(path='.github/workflows/other.yml'),
            lambda run: run.update(name='Reference conformance copy'),
            lambda run: run.update(workflow_id=99),
            lambda run: run.update(head_sha='b' * 40),
            lambda run: run.update(event='pull_request'),
            lambda run: run.update(head_branch='feature/portable'),
            lambda run: run['repository'].update(id=999),
            lambda run: run['repository'].update(full_name='attacker/dbnavi'),
            lambda run: run['head_repository'].update(id=999),
        )
        for index, mutate in enumerate(mutations):
            api = self.api()
            mutate(api.runs[11][0])
            with self.subTest(case=index), self.assertRaises(release.ReleaseError):
                release.required_runs(api, self.context)
        for field, value in (('state', 'disabled_manually'), ('path', '.github/workflows/fake.yml')):
            api = self.api()
            api.workflows['ci.yml'][field] = value
            with self.subTest(workflow_field=field), self.assertRaises(release.ReleaseError):
                release.required_runs(api, self.context)

    def test_missing_duplicate_failed_or_previous_attempt_jobs_block_promotion(self):
        for identity in ((123, 2), (124, 1)):
            for job in self.api().jobs[identity]:
                api = self.api()
                api.jobs[identity] = [item for item in api.jobs[identity] if item['name'] != job['name']]
                with self.subTest(missing_job=job['name']), self.assertRaises(release.ReleaseError):
                    release.required_runs(api, self.context)
        mutations = (
            lambda jobs: jobs.pop(),
            lambda jobs: jobs.append(deepcopy(jobs[-1])),
            lambda jobs: jobs[-1].update(conclusion='skipped'),
            lambda jobs: jobs[-1].update(conclusion='failure'),
            lambda jobs: jobs[-1].update(status='in_progress'),
            lambda jobs: jobs[-1].update(head_sha='b' * 40),
            lambda jobs: jobs[-1].update(run_attempt=1),
            lambda jobs: jobs[-1].update(run_id=122),
        )
        for index, mutate in enumerate(mutations):
            api = self.api()
            mutate(api.jobs[(123, 2)])
            with self.subTest(case=index), self.assertRaises(release.ReleaseError):
                release.required_runs(api, self.context)
            self.assertEqual(api.writes, [])

    def test_preflight_preserves_raw_verified_bytes_and_records_unsigned_evidence(self):
        api = self.api()
        plan = self.prepare(api)
        self.assertEqual(api.writes, [])
        for kind, (_, raw) in self.raw_artifacts.items():
            self.assertEqual(plan['paths'][kind].read_bytes(), raw)
        self.assertIn('Unsigned portable preview', plan['body'])
        self.assertIn('not a publisher signature', plan['body'])
        self.assertIn(SHA, plan['body'])
        self.assertIn('/actions/runs/123/attempts/2', plan['body'])
        self.assertNotIn('Old notes.', plan['body'])
        self.assertEqual([call[1] for call in api.calls if call[0] == 'DOWNLOAD'], [
            'actions/artifacts/903/zip', 'actions/artifacts/902/zip', 'actions/artifacts/901/zip'])

    def test_expired_wrong_source_or_out_of_attempt_artifact_metadata_is_rejected(self):
        mutations = (
            lambda item: item.update(expired=True),
            lambda item: item.update(expires_at='2020-01-01T00:00:00Z'),
            lambda item: item.update(digest=None),
            lambda item: item.update(digest='sha256:' + '0' * 63),
            lambda item: item.update(size_in_bytes=release.LIMITS['zip'] + 1),
            lambda item: item.update(created_at='2026-12-10T09:59:00Z'),
            lambda item: item.update(created_at='2026-12-10T10:31:00Z'),
            lambda item: item['workflow_run'].update(head_sha='b' * 40),
            lambda item: item['workflow_run'].update(id=122),
            lambda item: item['workflow_run'].update(head_branch='feature/portable'),
            lambda item: item['workflow_run'].update(repository_id=999),
            lambda item: item['workflow_run'].update(head_repository_id=999),
        )
        for index, mutate in enumerate(mutations):
            api = self.api()
            mutate(api.artifact('zip'))
            with self.subTest(case=index), self.assertRaises(release.ReleaseError):
                self.prepare(api)
            self.assertEqual(api.writes, [])

    def test_missing_ambiguous_or_reused_artifact_ids_are_rejected(self):
        for case in ('missing', 'duplicate', 'reused-id'):
            api = self.api()
            if case == 'missing':
                api.artifacts.remove(api.artifact('checksum'))
            elif case == 'duplicate':
                api.artifacts.append(deepcopy(api.artifact('zip')))
            else:
                api.artifact('checksum')['id'] = api.artifact('zip')['id']
            with self.subTest(case=case), self.assertRaises(release.ReleaseError):
                self.prepare(api)
            self.assertEqual(api.writes, [])

    def test_sealed_proof_must_match_artifact_ids_and_exact_run_source(self):
        for key, value in (('source_revision', 'b' * 40), ('run_attempt', 1), ('run_id', 122),
                           ('product_version', '0.5.0-alpha.9'), ('repository_id', 999), ('zip-id', 999)):
            api = self.api()
            proof = json.loads(api.raw_artifacts['provenance'][1])
            if key == 'zip-id':
                proof['artifacts']['zip']['id'] = value
            else:
                proof[key] = value
            api.set_artifact_bytes('provenance', (json.dumps(proof) + '\n').encode('utf-8'))
            with self.subTest(field=key), self.assertRaises(release.ReleaseError):
                self.prepare(api)
            self.assertEqual(api.writes, [])

    def test_raw_download_corruption_is_fatal_before_any_remote_mutation(self):
        for kind in self.raw_artifacts:
            api = self.api()
            artifact_id, raw = api.raw_artifacts[kind]
            api.raw_artifacts[kind] = artifact_id, raw + b'truncated or substituted bytes'
            with self.subTest(kind=kind), self.assertRaises(release.ReleaseError):
                self.prepare(api)
            self.assertEqual(api.writes, [])

    def test_main_advance_or_any_exact_existing_tag_blocks_even_a_matching_commit(self):
        for case in ('main', 'matching-tag', 'different-tag', 'annotated-tag'):
            api = self.api()
            if case == 'main':
                api.main_sha = 'b' * 40
            else:
                api.refs.append({'ref': 'refs/tags/' + self.context.tag,
                                 'object': {'type': 'tag' if case == 'annotated-tag' else 'commit',
                                            'sha': 'b' * 40 if case == 'different-tag' else SHA}})
            with self.subTest(case=case), self.assertRaises(release.ReleaseError):
                self.prepare(api)
            self.assertEqual(api.writes, [])
        api = self.api()
        api.refs.append({'ref': 'refs/tags/' + self.context.tag + '-unrelated', 'object': {'sha': SHA}})
        self.prepare(api)  # The matching-refs endpoint performs a prefix search.

    def test_publish_verifies_all_assets_before_creating_tag_and_publishing(self):
        api = self.api()
        plan = self.prepare(api)
        published = self.publish(api, plan)
        self.assertFalse(published['draft'])
        self.assertTrue(published['prerelease'])
        self.assertEqual(published['make_latest'], 'false')
        self.assertEqual([call[0:2] for call in api.writes], [
            ('POST', 'releases'), ('UPLOAD', '2001'), ('UPLOAD', '2001'), ('UPLOAD', '2001'),
            ('POST', 'git/refs'), ('PATCH', 'releases/2001')])
        tag_index = next(index for index, call in enumerate(api.calls) if call[0:2] == ('POST', 'git/refs'))
        before_tag = [call for call in api.calls[:tag_index] if call[0] == 'DOWNLOAD' and call[1].startswith('releases/assets/')]
        self.assertEqual(len(before_tag), 3)
        self.assertEqual({item['name'] for item in api.release_assets[2001]},
                         {assets.ZIP_NAME, assets.CHECKSUM_NAME, assets.PROVENANCE_NAME})
        self.assertEqual(len([call for call in api.calls if call[0] == 'DOWNLOAD' and call[1].startswith('releases/assets/')]), 6)

    def test_existing_draft_needs_explicit_id_and_exact_metadata_to_resume(self):
        for field, value in ((None, None), ('body', 'unrelated notes'), ('target_commitish', 'b' * 40),
                             ('draft', False), ('prerelease', False), ('name', 'Different release')):
            api = self.api()
            plan = self.prepare(api)
            draft_id = api.add_draft(plan)
            if field is not None:
                api.releases[draft_id][field] = value
            with self.subTest(field=field), self.assertRaises(release.ReleaseError):
                self.publish(api, plan, None if field is None else draft_id)
            self.assertEqual(api.writes, [])
        api = self.api()
        plan = self.prepare(api)
        api.add_draft(plan)
        with self.assertRaises(release.ReleaseError):
            self.publish(api, plan, 9999)
        self.assertEqual(api.writes, [])

    def test_explicit_draft_retry_verifies_and_reuses_existing_bytes(self):
        api = self.api()
        plan = self.prepare(api)
        draft_id = api.add_draft(plan)
        retained = api.add_asset(draft_id, plan['paths']['zip'])
        self.publish(api, plan, draft_id)
        self.assertEqual([call[2] for call in api.calls if call[0] == 'UPLOAD'],
                         [assets.CHECKSUM_NAME, assets.PROVENANCE_NAME])
        self.assertEqual(api.release_assets[draft_id][0], retained)
        self.assertFalse(any(call[0:2] == ('POST', 'releases') for call in api.calls))

    def test_partial_upload_failure_leaves_recoverable_draft_without_tag(self):
        api = self.api()
        plan = self.prepare(api)
        api.fail_upload_at = 2
        with self.assertRaises(release.ReleaseError):
            self.publish(api, plan)
        self.assertTrue(api.releases[2001]['draft'])
        self.assertEqual(len(api.release_assets[2001]), 1)
        self.assertEqual(api.refs, [])
        self.assert_no_publish(api)
        retained = deepcopy(api.release_assets[2001][0])
        api.fail_upload_at = None
        self.publish(api, plan, 2001)
        self.assertEqual(api.release_assets[2001][0], retained)
        self.assertFalse(api.releases[2001]['draft'])

    def test_conflicting_starter_unexpected_and_duplicate_assets_are_preserved(self):
        for case in ('different-bytes', 'starter', 'unexpected', 'duplicate'):
            api = self.api()
            plan = self.prepare(api)
            draft_id = api.add_draft(plan)
            if case == 'different-bytes':
                api.add_asset(draft_id, plan['paths']['zip'], raw=b'wrong ZIP')
            elif case == 'starter':
                api.add_asset(draft_id, plan['paths']['zip'], raw=b'', state='starter')
            else:
                item = api.add_asset(draft_id, plan['paths']['zip'])
                if case == 'unexpected':
                    item['name'] = 'unrelated.zip'
                else:
                    api.release_assets[draft_id].append(deepcopy(item))
            before = deepcopy(api.release_assets[draft_id])
            with self.subTest(case=case), self.assertRaises(release.ReleaseError):
                self.publish(api, plan, draft_id)
            self.assertEqual(api.release_assets[draft_id], before)
            self.assertEqual(api.writes, [])

    def test_release_readback_must_match_bytes_even_when_server_digest_matches(self):
        api = self.api()
        plan = self.prepare(api)
        api.corrupt_readback = True
        with self.assertRaises(release.ReleaseError):
            self.publish(api, plan)
        self.assertTrue(api.releases[2001]['draft'])
        self.assertEqual(api.refs, [])
        self.assert_no_publish(api)

    def test_tag_creation_race_never_adopts_or_overwrites_the_existing_ref(self):
        api = self.api()
        plan = self.prepare(api)
        def create_competing_tag(fake, method, path):
            if (method, path) == ('POST', 'git/refs'):
                fake.refs.append({'ref': 'refs/tags/' + self.context.tag,
                                  'object': {'type': 'commit', 'sha': SHA}})
        api.before_request = create_competing_tag
        with self.assertRaises(release.ReleaseError):
            self.publish(api, plan)
        self.assertTrue(api.releases[2001]['draft'])
        self.assert_no_publish(api)
        self.assertEqual(len(api.refs), 1)

    def test_main_or_ci_changes_during_upload_abort_before_tag_creation(self):
        for case in ('main', 'ci'):
            api = self.api()
            plan = self.prepare(api)
            def change_gate(fake):
                if case == 'main':
                    fake.main_sha = 'b' * 40
                else:
                    fake.runs[11][0]['conclusion'] = 'failure'
            api.after_upload = change_gate
            with self.subTest(case=case), self.assertRaises(release.ReleaseError):
                self.publish(api, plan)
            self.assertEqual(api.refs, [])
            self.assert_no_publish(api)

    def test_ci_change_after_atomic_tag_creation_still_blocks_publication(self):
        api = self.api()
        plan = self.prepare(api)
        def invalidate_ci(fake, method, path):
            if (method, path) == ('POST', 'git/refs'):
                fake.runs[11][0]['conclusion'] = 'failure'
        api.after_request = invalidate_ci
        with self.assertRaises(release.ReleaseError):
            self.publish(api, plan)
        self.assertEqual(len(api.refs), 1)
        self.assertTrue(api.releases[2001]['draft'])
        self.assert_no_publish(api)

    def test_failure_after_tag_creation_requires_manual_reconciliation(self):
        api = self.api()
        plan = self.prepare(api)
        api.fail_publish = True
        with self.assertRaises(release.ReleaseError):
            self.publish(api, plan)
        self.assertEqual(len(api.refs), 1)
        self.assertTrue(api.releases[2001]['draft'])
        before = deepcopy(api.writes)
        api.fail_publish = False
        with self.assertRaises(release.ReleaseError):
            self.publish(api, plan, 2001)
        self.assertEqual(api.writes, before)

    def test_plan_is_revalidated_before_the_first_mutation(self):
        for case in ('local-bytes', 'metadata', 'ci-attempt'):
            api = self.api()
            plan = self.prepare(api)
            if case == 'local-bytes':
                plan['paths']['zip'].write_bytes(b'replaced local candidate')
            elif case == 'metadata':
                api.artifact('zip')['digest'] = 'sha256:' + '0' * 64
            else:
                api.runs[11][0]['run_attempt'] = 3
                jobs = deepcopy(api.jobs[(123, 2)])
                for job in jobs:
                    job['run_attempt'] = 3
                api.jobs[(123, 3)] = jobs
            with self.subTest(case=case), self.assertRaises(release.ReleaseError):
                self.publish(api, plan)
            self.assertEqual(api.writes, [])

    def test_transport_collects_every_page_and_rejects_incomplete_counts(self):
        api = release.GitHub(REPOSITORY)
        pages = [{'total_count': 2, 'artifacts': [{'id': 1}]},
                 {'total_count': 2, 'artifacts': [{'id': 2}]}]
        with patch.object(api, '_run', return_value=pages) as call:
            self.assertEqual(api.list('actions/runs/123/artifacts', 'artifacts'), [{'id': 1}, {'id': 2}])
        self.assertIn('--paginate', call.call_args.args[0])
        self.assertIn('--slurp', call.call_args.args[0])
        pages[1]['total_count'] = 3
        with patch.object(api, '_run', return_value=pages), self.assertRaises(release.ReleaseError):
            api.list('actions/runs/123/artifacts', 'artifacts')

    def test_transport_streams_binary_without_json_decode_or_shell_interpolation(self):
        api = release.GitHub(REPOSITORY)
        raw = b'PK\x03\x04\x00\xff\x80raw ZIP bytes'
        cases = (
            ('actions/artifacts/901/zip', 'application/vnd.github+json'),
            ('releases/assets/3001', 'application/octet-stream'),
        )
        for index, (route, accept) in enumerate(cases):
            destination = self.root / ('raw-' + str(index) + '.zip')
            def successful_download(argv, **kwargs):
                self.assertIsInstance(argv, list)
                self.assertNotIn('shell', kwargs)
                self.assertEqual(argv[argv.index('-H') + 1], 'Accept: ' + accept)
                self.assertEqual(argv[-1], 'repos/' + REPOSITORY + '/' + route)
                kwargs['stdout'].write(raw)
                return subprocess.CompletedProcess(argv, 0, None, b'')
            with self.subTest(route=route), patch.object(release.subprocess, 'run', side_effect=successful_download):
                api.download(route, destination)
            self.assertEqual(destination.read_bytes(), raw)
        with patch.object(release.subprocess, 'run', return_value=subprocess.CompletedProcess([], 1, b'', b'no access')):
            with self.assertRaises(release.ReleaseError):
                api.request('GET', 'git/ref/heads/main')

    def test_unsupported_binary_download_routes_are_rejected_before_io(self):
        api = release.GitHub(REPOSITORY)
        destination = self.root / 'must-not-create.zip'
        for route in ('actions/artifacts/0/zip', 'actions/artifacts/901/tar',
                      'releases/assets/3001?token=private', 'contents/private',
                      'https://untrusted.example/release.zip'):
            with self.subTest(route=route), patch.object(release.subprocess, 'run') as call, \
                    self.assertRaisesRegex(release.ReleaseError, 'Unsupported GitHub binary download endpoint'):
                api.download(route, destination)
            call.assert_not_called()
            self.assertFalse(destination.exists())

    def test_transport_failures_identify_request_and_status_without_secrets(self):
        api = release.GitHub(REPOSITORY)
        secret = 'ghp_private_transport_test_token'
        private_file = self.root / ('private-' + secret + '.zip')
        private_file.write_bytes(b'private upload bytes')
        stderr = ('gh: private body ' + secret + ' ' + str(private_file)
                  + '\nhttps://api.github.com/private?token=' + secret
                  + '\nHTTP/2 403\ngh: Unsupported Media Type (HTTP 415)\n').encode('utf-8')
        cases = (
            ('GET git/ref/heads/main', lambda: api.request('GET', 'git/ref/heads/main')),
            ('GET actions/workflows/11/runs', lambda: api.list(
                'actions/workflows/11/runs?token=' + secret, 'workflow_runs')),
            ('GET actions/artifacts/901/zip', lambda: api.download(
                'actions/artifacts/901/zip', self.root / 'failed-download.zip')),
            ('POST releases/2001/assets', lambda: api.upload(2001, private_file)),
            ('POST releases', lambda: api.request('POST', 'releases', {'body': secret})),
        )
        for operation, action in cases:
            with self.subTest(operation=operation), patch.object(release.subprocess, 'run',
                    return_value=subprocess.CompletedProcess([], 7, b'{"secret":"' + secret.encode() + b'"}', stderr)) as call:
                with self.assertRaises(release.ReleaseError) as caught:
                    action()
            self.assertEqual(str(caught.exception),
                             'GitHub ' + operation + ' failed (exit 7; HTTP 415); inspect remote state before retrying')
            self.assertNotIn(secret, str(caught.exception))
            self.assertNotIn(str(self.root), str(caught.exception))
            self.assertNotIn('https://', str(caught.exception))
            self.assertEqual(call.call_count, 1)
        with patch.object(release.subprocess, 'run',
                          return_value=subprocess.CompletedProcess([], 2, b'', b'private auth details')):
            with self.assertRaisesRegex(release.ReleaseError, r'GET git/ref/heads/main failed \(exit 2; HTTP unknown\)'):
                api.request('GET', 'git/ref/heads/main')

    def test_transport_start_and_timeout_failures_suppress_exception_details(self):
        api = release.GitHub(REPOSITORY)
        private = str(self.root / 'private-ghp-token')
        cases = (
            (OSError(private), 'could not start', 'unknown'),
            (subprocess.TimeoutExpired(['gh', private], 180, output=private.encode(),
                                       stderr=('private ' + private + ' (HTTP 502)').encode()), 'timed out', '502'),
        )
        for error, reason, status in cases:
            with self.subTest(reason=reason), patch.object(release.subprocess, 'run', side_effect=error) as call:
                with self.assertRaises(release.ReleaseError) as caught:
                    api.request('GET', 'git/ref/heads/main')
            self.assertEqual(str(caught.exception),
                             'GitHub GET git/ref/heads/main ' + reason
                             + ' (exit unavailable; HTTP ' + status + '); inspect remote state before retrying')
            self.assertNotIn(private, str(caught.exception))
            self.assertIsNone(caught.exception.__cause__)
            self.assertTrue(caught.exception.__suppress_context__)
            self.assertEqual(call.call_count, 1)

    def test_publish_entrypoint_requires_explicit_main_dispatch_before_transport(self):
        allowed = {'GITHUB_EVENT_NAME': 'workflow_dispatch', 'GITHUB_REF': 'refs/heads/main',
                   'GITHUB_SERVER_URL': 'https://github.com', 'GITHUB_REPOSITORY': REPOSITORY,
                   'GITHUB_REPOSITORY_ID': str(REPOSITORY_ID), 'GITHUB_SHA': SHA,
                   'RUNNER_TEMP': str(self.root)}
        for field, value in (('GITHUB_EVENT_NAME', 'push'), ('GITHUB_EVENT_NAME', 'workflow_run'),
                             ('GITHUB_REF', 'refs/heads/feature/portable'),
                             ('GITHUB_REF', 'refs/tags/v' + VERSION),
                             ('GITHUB_SERVER_URL', 'https://untrusted.example')):
            environment = dict(allowed, **{field: value})
            with self.subTest(field=field, value=value), \
                    patch.dict(release.os.environ, environment, clear=True), \
                    patch.object(release, 'GitHub') as transport, \
                    patch.object(release.subprocess, 'run') as run, \
                    redirect_stderr(io.StringIO()):
                self.assertEqual(release.main(['publish']), 1)
                transport.assert_not_called()
                run.assert_not_called()

    def test_malformed_resume_id_is_rejected_before_transport_or_remote_writes(self):
        environment = {'GITHUB_EVENT_NAME': 'workflow_dispatch', 'GITHUB_REF': 'refs/heads/main',
                       'GITHUB_SERVER_URL': 'https://github.com', 'GITHUB_REPOSITORY': REPOSITORY,
                       'GITHUB_REPOSITORY_ID': str(REPOSITORY_ID), 'GITHUB_SHA': SHA,
                       'RUNNER_TEMP': str(self.root)}
        for value in ('0', '-1', '01', '1.5', '2001\n', '2001; echo unexpected', ' true '):
            with self.subTest(value=value), patch.dict(release.os.environ, environment, clear=True), \
                    patch.object(release, 'GitHub') as transport, \
                    patch.object(release.subprocess, 'run',
                                 return_value=subprocess.CompletedProcess([], 0, SHA + '\n', '')) as run, \
                    redirect_stderr(io.StringIO()):
                self.assertEqual(release.main(['publish', '--resume-draft-id', value]), 1)
                transport.assert_not_called()
                self.assertEqual([call.args[0] for call in run.call_args_list], [['git', 'rev-parse', 'HEAD']])

    def test_workflow_policy_preserves_dispatch_gates_raw_uploads_and_verification_order(self):
        root = Path(__file__).resolve().parents[1]
        workflow = (root / '.github/workflows/release.yml').read_text(encoding='utf-8')
        trigger = re.search(r'(?ms)^on:\s*\n(.*?)(?=^[^ \t#])', workflow)
        self.assertIsNotNone(trigger)
        self.assertEqual(re.findall(r'^  ([\w_]+):', trigger.group(1), re.MULTILINE), ['workflow_dispatch'])
        self.assertIn("if: github.ref == 'refs/heads/main'", workflow)
        concurrency = re.search(r'(?ms)^concurrency:\n(.*?)(?=^[^ \t#])', workflow)
        self.assertIsNotNone(concurrency)
        self.assertIn('group: dbnavi-publish-prerelease', concurrency.group(1))
        self.assertIn('cancel-in-progress: false', concurrency.group(1))
        self.assertIn('persist-credentials: false', workflow)
        self.assertLess(workflow.index('python -m unittest discover -s tests -p test_version.py'),
                        workflow.index('python -m scripts.release_portable publish'))
        self.assertIn("python -m unittest discover -s tests -p 'test_*release*.py'", workflow)
        self.assertIn('DBNAVI_RESUME_DRAFT_ID: ${{ inputs.resume_draft_id }}', workflow)
        ci = (root / '.github/workflows/ci.yml').read_text(encoding='utf-8')
        self.assertIn('on: [push, pull_request]', ci)
        portable = ci.split('  studio-windows-portable:\n', 1)[1]
        self.assertIn('contents: read', portable)
        self.assertNotIn('contents: write', portable)
        self.assertLess(portable.index("verify_studio_windows_postgres.ps1' -OutputDirectory"),
                        portable.index('python -m scripts.release_portable stage-ci'))
        self.assertLess(portable.index("$taskResult.scope -ne 'sqlite_jdbc_external_portable'"),
                        portable.index('python -m scripts.release_portable stage-ci'))
        steps = re.split(r'(?m)(?=^      - )', portable)
        uploads = [step for step in steps if 'uses: actions/upload-artifact@' in step]
        self.assertEqual(len(uploads), 3)
        for step in uploads:
            self.assertIn('uses: actions/upload-artifact@cf430e030ddbb5b0abf93d22962f4752f3646cd9', step)
            self.assertIn('archive: false', step)
            self.assertIn('retention-days: 14', step)
            self.assertIn('if-no-files-found: error', step)
            self.assertNotRegex(step, r'(?m)^\s*(?:overwrite|if):')
        self.assertLess(portable.index('python -m scripts.release_portable stage-ci'),
                        portable.index('uses: actions/upload-artifact@'))
        self.assertLess(portable.index('id: checksum'), portable.index('python -m scripts.release_portable seal-ci'))
        self.assertLess(portable.index('python -m scripts.release_portable seal-ci'), portable.index('id: provenance'))


if __name__ == '__main__':
    unittest.main()
