"""Adversarial portable-release fixtures; real frozen execution remains a Windows CI gate."""
from __future__ import annotations

from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
import stat
import tempfile
import unittest
from unittest.mock import patch
import warnings
import zipfile

from scripts import portable_release_assets as assets


SHA = 'a' * 40
VERSION = '0.5.0-alpha.8'


def _json(value):
    return (json.dumps(value, sort_keys=True) + '\n').encode('utf-8')


def make_verification(version, executable):
    def runtime(jdbc=False):
        return {
            'schema_version': 1, 'product_version': version,
            'scope': 'jdbc_portable_external' if jdbc else 'sqlite_portable',
            'status': 'passed', 'frozen': True, 'failure': None,
            'runtime': {'python': '3.12.10', 'architecture_bits': 64,
                        'tcl': '8.6.15', 'tk': '8.6.15', 'sqlite': '3.49.1'},
            'checks': list(assets.JDBC_CHECKS if jdbc else assets.RUNTIME_CHECKS),
        }
    return {
        'schema_version': 1, 'status': 'passed', 'scope': assets.SCOPE, 'product_version': version,
        'executable_sha256': hashlib.sha256(executable).hexdigest(),
        'runtime_report': runtime(), 'jdbc_runtime_report': runtime(True),
        'checks': list(assets.BUNDLE_CHECKS),
        'external_runtime': {'java_executable_sha256': '1' * 64, 'wire_jar_sha256': '2' * 64,
                             'driver_jar_sha256': '3' * 64},
    }


def make_payload(directory, sha=SHA, version=VERSION):
    """Reusable complete synthetic bytes for API-mocked orchestration tests."""
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    executable = b'MZ synthetic test executable; never executed'
    verification = make_verification(version, executable)
    members = {
        'DBNaviStudio.exe': executable, '_internal/python312.dll': b'synthetic runtime bytes',
        'verification.json': _json(verification),
    }
    manifest = {
        'schema_version': 1, 'product': 'DBNavi Studio', 'product_version': version,
        'source_revision': sha, 'source_tree_clean': True, 'scope': assets.SCOPE,
        'format': 'onedir', 'executable': 'DBNaviStudio.exe', 'signed': False,
        'byte_reproducible': False, 'manifest_excludes_itself': True,
        'created_at_utc': '2026-12-10T11:41:29+00:00',
        'build': {'python': '3.12.10', 'python_architecture_bits': 64,
                  'machine': 'AMD64', 'platform': 'Windows-2025Server', 'pyinstaller': '6.22.3'},
        'files': {name: {'bytes': len(raw), 'sha256': hashlib.sha256(raw).hexdigest()}
                  for name, raw in members.items()},
    }
    members['manifest.json'] = _json(manifest)
    zip_path = directory / assets.ZIP_NAME
    with zipfile.ZipFile(zip_path, 'w', compression=zipfile.ZIP_DEFLATED) as archive:
        for name, raw in members.items():
            archive.writestr('DBNaviStudio/' + name, raw)
    digest = hashlib.sha256(zip_path.read_bytes()).hexdigest()
    checksum_path = directory / assets.CHECKSUM_NAME
    checksum_path.write_bytes((digest + '  ' + assets.ZIP_NAME + '\n').encode('ascii'))
    report = {
        'schema_version': 1, 'status': 'passed', 'source_revision': sha, 'product_version': version,
        'scope': assets.SCOPE, 'archive': {'path': str(zip_path.resolve()),
                                         'bytes': zip_path.stat().st_size, 'sha256': digest},
        'archive_members': len(members), 'verification': deepcopy(verification),
    }
    (directory / 'build-result.json').write_bytes(_json(report))
    return zip_path, checksum_path, report


def make_environment(sha=SHA, run_id=123, attempt=1):
    return {
        'GITHUB_SHA': sha, 'GITHUB_REPOSITORY': 'EricSeokgon/dbnavi',
        'GITHUB_REPOSITORY_ID': '1486748963', 'GITHUB_EVENT_NAME': 'push',
        'GITHUB_REF': 'refs/heads/main', 'GITHUB_RUN_ID': str(run_id),
        'GITHUB_RUN_ATTEMPT': str(attempt),
    }


class PortableReleaseAssetsTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix='portable release tests ')
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.zip, self.checksum, self.report = make_payload(self.root / 'build')

    def validate(self, report=None):
        return assets.validate_payload(self.zip, self.checksum, self.report if report is None else report, SHA, VERSION)

    def members(self):
        with zipfile.ZipFile(self.zip) as archive:
            return {info.filename: archive.read(info) for info in archive.infolist()}

    def rewrite(self, members, *, refresh_manifest=False, extra_info=None):
        if refresh_manifest:
            manifest = json.loads(members['DBNaviStudio/manifest.json'])
            manifest['files'] = {
                name.removeprefix('DBNaviStudio/'): {'bytes': len(raw), 'sha256': hashlib.sha256(raw).hexdigest()}
                for name, raw in members.items() if name != 'DBNaviStudio/manifest.json'
            }
            members['DBNaviStudio/manifest.json'] = _json(manifest)
        with warnings.catch_warnings(), zipfile.ZipFile(self.zip, 'w', compression=zipfile.ZIP_DEFLATED) as archive:
            warnings.simplefilter('ignore', UserWarning)
            for name, raw in members.items():
                archive.writestr(name, raw)
            if extra_info is not None:
                archive.writestr(extra_info, b'added member')
        self.rehash()

    def rehash(self):
        digest = hashlib.sha256(self.zip.read_bytes()).hexdigest()
        self.report['archive'].update(bytes=self.zip.stat().st_size, sha256=digest)
        with zipfile.ZipFile(self.zip) as archive:
            self.report['archive_members'] = len(archive.infolist())
        self.checksum.write_bytes((digest + '  ' + assets.ZIP_NAME + '\n').encode('ascii'))

    def stage(self, directory='stage', env=None):
        return assets.stage_ci(self.zip.parent / 'build-result.json', self.root / directory,
                               make_environment() if env is None else env, VERSION)

    def seal(self, paths, zip_digest=None, checksum_digest=None):
        return assets.seal_ci(paths['provenance_path'], 101,
                              assets.sha256_file(paths['zip_path']) if zip_digest is None else zip_digest,
                              102, assets.sha256_file(paths['checksum_path']) if checksum_digest is None else checksum_digest)

    def test_real_builder_contracts_and_verifier_vocabularies_remain_compatible(self):
        from dbnavi.studio_jdbc_runtime_check import JDBC_CHECKS
        from scripts.build_studio_windows import ARCHIVE_NAME
        from scripts.verify_studio_windows import RUNTIME_CHECKS, validate_runtime_report
        self.assertEqual(assets.JDBC_CHECKS, JDBC_CHECKS)
        self.assertEqual(assets.RUNTIME_CHECKS, RUNTIME_CHECKS)
        self.assertEqual(assets.ZIP_NAME, ARCHIVE_NAME)
        for key, jdbc in (('runtime_report', False), ('jdbc_runtime_report', True)):
            report = self.report['verification'][key]
            self.assertEqual(validate_runtime_report(_json(report), VERSION, jdbc=jdbc), report)

    def test_valid_payload_is_read_without_extracting_or_executing(self):
        before = self.zip.read_bytes()
        with patch.object(zipfile.ZipFile, 'extractall') as extractall, \
                patch.object(zipfile.ZipFile, 'extract') as extract, patch('subprocess.run') as run:
            manifest = self.validate()
        self.assertEqual(manifest['source_revision'], SHA)
        self.assertFalse(manifest['signed'])
        self.assertEqual(self.zip.read_bytes(), before)
        extractall.assert_not_called()
        extract.assert_not_called()
        run.assert_not_called()

    def test_exact_commit_version_scope_status_and_schema_are_required(self):
        for key, value in (('source_revision', 'b' * 40), ('product_version', '0.5.0-alpha.9'),
                           ('scope', 'sqlite_portable'), ('status', 'failed'), ('schema_version', True)):
            changed = deepcopy(self.report)
            changed[key] = value
            with self.subTest(field=key), self.assertRaises(assets.ReleaseError):
                self.validate(changed)

    def test_zip_hash_and_byte_count_are_checked_independently(self):
        for key, value in (('bytes', self.report['archive']['bytes'] + 1), ('sha256', '0' * 64)):
            changed = deepcopy(self.report)
            changed['archive'][key] = value
            with self.subTest(field=key), self.assertRaises(assets.ReleaseError):
                self.validate(changed)
        self.zip.write_bytes(self.zip.read_bytes() + b'changed after CI')
        with self.assertRaises(assets.ReleaseError):
            self.validate()

    def test_checksum_requires_one_exact_ascii_lf_line_and_stable_release_name(self):
        original = self.checksum.read_bytes()
        for raw in (original.replace(b'\n', b'\r\n'), original.rstrip(b'\n'), original + original,
                    original.replace(b'  ', b' *'), original.replace(assets.ZIP_NAME.encode(), b'other.zip'),
                    b'\xef\xbb\xbf' + original):
            self.checksum.write_bytes(raw)
            with self.subTest(raw=raw[-30:]), self.assertRaises(assets.ReleaseError):
                self.validate()
        self.checksum.write_bytes(original)

    def test_every_required_final_diagnostic_check_is_mandatory(self):
        for key, expected in (('checks', assets.BUNDLE_CHECKS), ('runtime_report', assets.RUNTIME_CHECKS),
                              ('jdbc_runtime_report', assets.JDBC_CHECKS)):
            for missing in expected:
                report = deepcopy(self.report)
                checks = report['verification']['checks'] if key == 'checks' else report['verification'][key]['checks']
                checks.remove(missing)
                with self.subTest(report=key, missing=missing), self.assertRaises(assets.ReleaseError):
                    self.validate(report)

    def test_failed_nonfrozen_and_wrong_executable_final_evidence_fail(self):
        mutations = [
            ('status', 'failed'), ('scope', 'sqlite_portable'), ('executable_sha256', '0' * 64),
            ('schema_version', True),
        ]
        for key, value in mutations:
            report = deepcopy(self.report)
            report['verification'][key] = value
            with self.subTest(field=key), self.assertRaises(assets.ReleaseError):
                self.validate(report)
        for key, value in (('frozen', False), ('failure', {'check': 'jdbc_connection_test'}),
                           ('status', 'failed'), ('schema_version', True)):
            report = deepcopy(self.report)
            report['verification']['jdbc_runtime_report'][key] = value
            with self.subTest(runtime_field=key), self.assertRaises(assets.ReleaseError):
                self.validate(report)

    def test_initial_evidence_cannot_be_replaced_by_successful_final_evidence(self):
        members = self.members()
        initial = json.loads(members['DBNaviStudio/verification.json'])
        initial['jdbc_runtime_report']['checks'].remove('no_model_dispatch')
        members['DBNaviStudio/verification.json'] = _json(initial)
        self.rewrite(members, refresh_manifest=True)
        with self.assertRaises(assets.ReleaseError):
            self.validate()

    def test_manifest_bytes_detect_tampering_even_after_outer_hash_is_refreshed(self):
        members = self.members()
        original = members['DBNaviStudio/DBNaviStudio.exe']
        members['DBNaviStudio/DBNaviStudio.exe'] = b'X' * len(original)
        self.rewrite(members)
        with self.assertRaisesRegex(assets.ReleaseError, 'manifest'):
            self.validate()

    def test_manifest_rejects_wrong_source_signed_or_reproducible_claims(self):
        original = self.members()
        for key, value in (('source_revision', 'b' * 40), ('source_tree_clean', False),
                           ('signed', True), ('byte_reproducible', True),
                           ('scope', 'sqlite_portable'), ('product_version', '0.5.0-alpha.9')):
            members = dict(original)
            manifest = json.loads(members['DBNaviStudio/manifest.json'])
            manifest[key] = value
            members['DBNaviStudio/manifest.json'] = _json(manifest)
            self.rewrite(members)
            with self.subTest(field=key), self.assertRaises(assets.ReleaseError):
                self.validate()

    def test_missing_extra_and_duplicate_members_fail_closed(self):
        original = self.members()
        members = dict(original)
        members.pop('DBNaviStudio/_internal/python312.dll')
        self.rewrite(members)
        with self.assertRaises(assets.ReleaseError):
            self.validate()
        members = dict(original)
        members['DBNaviStudio/unreviewed.dll'] = b'unreviewed'
        self.rewrite(members)
        with self.assertRaises(assets.ReleaseError):
            self.validate()
        self.rewrite(original, extra_info='DBNaviStudio/DBNaviStudio.exe')
        with self.assertRaises(assets.ReleaseError):
            self.validate()

    def test_unsafe_windows_names_traversal_and_private_files_fail_closed(self):
        original = self.members()
        invalid = ['../escape', '/DBNaviStudio/escape', 'DBNaviStudio/../escape',
                   'DBNaviStudio//empty', 'DBNaviStudio/./dot', 'DBNaviStudio/back\\slash',
                   'DBNaviStudio/name:stream', 'DBNaviStudio/name.', 'DBNaviStudio/name ',
                   'DBNaviStudio/NUL.txt', 'DBNaviStudio/LPT1.log', 'DBNaviStudio/line\nfeed',
                   'DBNaviStudio/.env', 'DBNaviStudio/.git/config', 'DBNaviStudio/private.sqlite',
                   'DBNaviStudio/driver.jar', 'DBNaviStudio/weights.safetensors']
        for name in invalid:
            members = dict(original)
            members[name] = b'unsafe member'
            self.rewrite(members, refresh_manifest=True)
            with self.subTest(name=name), self.assertRaises(assets.ReleaseError):
                self.validate()

    def test_directory_prefix_case_collisions_and_file_directory_collisions_fail(self):
        original = self.members()
        for names in (('DBNaviStudio/Case/a', 'DBNaviStudio/case/b'),
                      ('DBNaviStudio/prefix', 'DBNaviStudio/prefix/file')):
            members = dict(original)
            members.update({name: b'collision' for name in names})
            self.rewrite(members, refresh_manifest=True)
            with self.subTest(names=names), self.assertRaises(assets.ReleaseError):
                self.validate()

    def test_symlink_and_special_zip_entries_are_rejected_without_following_them(self):
        original = self.members()
        for mode in (stat.S_IFLNK, stat.S_IFIFO, stat.S_IFDIR):
            info = zipfile.ZipInfo('DBNaviStudio/linked')
            info.create_system = 3
            info.external_attr = (mode | 0o777) << 16
            self.rewrite(original, extra_info=info)
            with self.subTest(mode=mode), self.assertRaises(assets.ReleaseError):
                self.validate()

    def test_zip_count_uncompressed_bytes_and_json_are_bounded(self):
        with patch.object(assets, 'MAX_FILES', 1), self.assertRaises(assets.ReleaseError):
            self.validate()
        members = self.members()
        members['DBNaviStudio/padding.txt'] = b'a' * (100 * 1024)
        self.rewrite(members, refresh_manifest=True)
        self.assertLess(self.zip.stat().st_size, 20000)
        with patch.object(assets, 'MAX_BYTES', 20000), self.assertRaises(assets.ReleaseError):
            self.validate()
        path = self.root / 'oversized.json'
        path.write_bytes(b' ' * 100)
        with self.assertRaises(assets.ReleaseError):
            assets.read_json(path, limit=99)

    def test_duplicate_json_keys_nonfinite_values_and_invalid_encoding_are_rejected(self):
        for raw in (b'{"id":1,"id":2}', b'{"nested":{"hash":1,"hash":2}}',
                    b'{"number":NaN}', b'{"number":1e9999}', b'{"number":Infinity}', b'\xff'):
            with self.subTest(raw=raw), self.assertRaises(assets.ReleaseError):
                assets.decode_json(raw)
        members = self.members()
        members['DBNaviStudio/manifest.json'] = b'{"schema_version":1,"schema_version":1}'
        self.rewrite(members)
        with self.assertRaises(assets.ReleaseError):
            self.validate()

    def test_attempt_names_are_unique_and_integer_ids_cannot_be_injected(self):
        first = assets.artifact_names(123, 1)
        self.assertEqual(first['zip'], 'DBNaviStudio-windows-x64-run-123-attempt-1.zip')
        self.assertEqual(first['checksum'], first['zip'] + '.sha256')
        self.assertNotEqual(first, assets.artifact_names(123, 2))
        for value in (0, -1, True, '1', 1.0, '../1', 2 ** 63):
            with self.subTest(value=value), self.assertRaises(assets.ReleaseError):
                assets.artifact_names(value, 1)

    def test_ci_staging_preserves_exact_payload_and_removes_runner_paths(self):
        paths = self.stage()
        self.assertEqual(Path(paths['zip_path']).read_bytes(), self.zip.read_bytes())
        self.assertEqual(Path(paths['checksum_path']).read_bytes(), self.checksum.read_bytes())
        proof = assets.read_json(paths['provenance_path'])
        self.assertEqual(proof['source_revision'], SHA)
        self.assertEqual(proof['repository_id'], 1486748963)
        self.assertEqual(proof['build_result']['archive']['path'], assets.ZIP_NAME)
        self.assertNotIn(str(self.root), Path(paths['provenance_path']).read_text())
        self.assertEqual(proof['artifacts']['zip']['release_name'], assets.ZIP_NAME)
        self.assertEqual(proof['artifacts']['checksum']['release_name'], assets.CHECKSUM_NAME)
        self.assertNotIn('id', proof['artifacts']['zip'])
        self.assertEqual(assets.read_json(self.zip.parent / 'build-result.json'), self.report)

    def test_ci_missing_or_mismatched_provenance_prevents_staging(self):
        for key, value in (('GITHUB_SHA', 'b' * 40), ('GITHUB_RUN_ID', '0'),
                           ('GITHUB_RUN_ATTEMPT', None), ('GITHUB_REPOSITORY_ID', '1\n2'),
                           ('GITHUB_REPOSITORY', 'wrong/repo/extra'), ('GITHUB_REF', 'refs/heads/main\n')):
            env = make_environment()
            env[key] = value
            with self.subTest(field=key), self.assertRaises(assets.ReleaseError):
                self.stage(env=env)
            self.assertFalse((self.root / 'stage').exists())

    def test_existing_staging_output_is_never_overwritten(self):
        output = self.root / 'stage'
        output.mkdir()
        (output / 'operator.txt').write_bytes(b'keep')
        with self.assertRaises(assets.ReleaseError):
            self.stage()
        self.assertEqual((output / 'operator.txt').read_bytes(), b'keep')
        self.assertEqual(list(output.iterdir()), [output / 'operator.txt'])

    def test_copy_corruption_fails_before_a_provenance_file_is_created(self):
        def corrupt(_source, target, length):
            target.write(b'corrupted copy')
        with patch.object(assets.shutil, 'copyfileobj', side_effect=corrupt), self.assertRaises(assets.ReleaseError):
            self.stage()
        self.assertFalse(list((self.root / 'stage').glob('*.json')))
        self.assertEqual(assets.sha256_file(self.zip), self.report['archive']['sha256'])

    def test_sealing_binds_both_ids_to_matching_digests_and_preserves_payload_bytes(self):
        paths = self.stage()
        proof = self.seal(paths, zip_digest='sha256:' + assets.sha256_file(paths['zip_path']))
        self.assertEqual(proof['artifacts']['zip']['id'], 101)
        self.assertEqual(proof['artifacts']['checksum']['id'], 102)
        self.assertEqual(assets.read_json(paths['provenance_path']), proof)
        self.assertEqual(Path(paths['zip_path']).read_bytes(), self.zip.read_bytes())
        self.assertEqual(Path(paths['checksum_path']).read_bytes(), self.checksum.read_bytes())
        before = Path(paths['provenance_path']).read_bytes()
        with self.assertRaises(assets.ReleaseError):
            self.seal(paths)
        self.assertEqual(Path(paths['provenance_path']).read_bytes(), before)

    def test_upload_digest_mismatch_or_mutated_staged_bytes_cannot_be_sealed(self):
        paths = self.stage()
        before = Path(paths['provenance_path']).read_bytes()
        for options in ({'zip_digest': '0' * 64}, {'checksum_digest': '0' * 64}):
            with self.subTest(options=options), self.assertRaises(assets.ReleaseError):
                self.seal(paths, **options)
            self.assertEqual(Path(paths['provenance_path']).read_bytes(), before)
        Path(paths['checksum_path']).write_bytes(b'replaced')
        with self.assertRaises(assets.ReleaseError):
            self.seal(paths)
        self.assertEqual(Path(paths['provenance_path']).read_bytes(), before)

    def test_invalid_or_duplicate_artifact_ids_cannot_be_sealed(self):
        paths = self.stage()
        zip_digest = assets.sha256_file(paths['zip_path'])
        checksum_digest = assets.sha256_file(paths['checksum_path'])
        for zip_id, checksum_id in ((0, 102), (True, 102), (101, 101), ('1\n2', 102), (-1, 102)):
            with self.subTest(zip_id=zip_id, checksum_id=checksum_id), self.assertRaises(assets.ReleaseError):
                assets.seal_ci(paths['provenance_path'], zip_id, zip_digest, checksum_id, checksum_digest)

    def test_edited_provenance_cannot_rebind_payload_to_another_run_or_commit(self):
        paths = self.stage()
        original = assets.read_json(paths['provenance_path'])
        for key, value in (('run_attempt', 2), ('source_revision', 'b' * 40), ('schema_version', True)):
            proof = deepcopy(original)
            proof[key] = value
            Path(paths['provenance_path']).write_bytes(_json(proof))
            with self.subTest(field=key), self.assertRaises(assets.ReleaseError):
                self.seal(paths)
        proof = deepcopy(original)
        proof['artifacts']['zip']['name'] = '../other.zip'
        Path(paths['provenance_path']).write_bytes(_json(proof))
        with self.assertRaises(assets.ReleaseError):
            self.seal(paths)

    @unittest.skipUnless(hasattr(os, 'symlink'), 'symlink support unavailable')
    def test_local_input_symlink_is_rejected_without_reading_other_files(self):
        link = self.root / 'link.zip'
        try:
            link.symlink_to(self.zip)
        except OSError:
            self.skipTest('symlink creation unavailable')
        with self.assertRaises(assets.ReleaseError):
            assets.validate_payload(link, self.checksum, self.report, SHA, VERSION)


if __name__ == '__main__':
    unittest.main()
