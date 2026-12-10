"""Pure packaging contracts; the actual frozen Windows execution is a CI gate."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import zipfile

from dbnavi import display_version
from scripts import build_studio_windows as build
from scripts import verify_studio_windows as verify


class WindowsPackagingTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix='studio package test ')
        self.root = Path(self.temporary.name)
        self.bundle = self.root / 'DBNaviStudio'
        self.bundle.mkdir()
        (self.bundle / 'DBNaviStudio.exe').write_bytes(b'MZ synthetic test bytes')
        (self.bundle / '_internal').mkdir()
        (self.bundle / '_internal' / 'python312.dll').write_bytes(b'synthetic python runtime')

    def tearDown(self):
        self.temporary.cleanup()

    def report(self):
        return {
            'schema_version': 1, 'product_version': display_version(), 'scope': 'sqlite_portable',
            'status': 'passed', 'frozen': True,
            'runtime': {'python': '3.12.10', 'architecture_bits': 64, 'tk': '8.6',
                        'tcl': '8.6', 'sqlite': '3.45.3'},
            'checks': list(verify.RUNTIME_CHECKS), 'failure': None,
        }

    def encode_report(self, report=None):
        return json.dumps(self.report() if report is None else report).encode('utf-8')

    def license_fixture(self, component):
        # Official tcltk-8.6.15.2 notices, pinned in build.TCL_TK_LICENSE_SOURCE.
        path = Path(__file__).parent / 'fixtures' / 'windows_notices' / (component + '-license.terms')
        return path.read_bytes().replace(b'\r\n', b'\n')

    def test_official_combined_python_license_retains_exact_notice_bytes_and_provenance(self):
        prefix = self.root / 'python'
        prefix.mkdir()
        notices = {name: self.license_fixture(name).replace(b'\n', b'\r\n') for name in ('Tcl', 'Tk')}
        combined = b'Synthetic Python notice\r\n' + notices['Tcl'] + b'\r\n' + notices['Tk']
        (prefix / 'LICENSE.txt').write_bytes(combined)
        copying = self.root / 'COPYING.txt'
        copying.write_bytes(b'Synthetic PyInstaller notice\n')
        distribution = SimpleNamespace(files=[Path('COPYING.txt')], locate_file=lambda item: self.root / item)
        with patch.object(build.importlib.metadata, 'distribution', return_value=distribution):
            build.collect_notices(self.bundle, python_prefix=prefix)
        licenses = self.bundle / 'licenses'
        self.assertEqual((licenses / 'Python-LICENSE.txt').read_bytes(), combined)
        provenance = json.loads((licenses / 'NOTICE-SOURCES.json').read_text(encoding='utf-8'))
        self.assertEqual(provenance['python_distribution_notice']['sha256'], hashlib.sha256(combined).hexdigest())
        self.assertIn('v3.12.10/PCbuild/regen.targets', provenance['cpython_windows_aggregation_source'])
        for component, raw in notices.items():
            with self.subTest(component=component):
                self.assertEqual((licenses / (component + '-license.terms')).read_bytes(), raw)
                entry = provenance['components'][component]
                self.assertEqual(entry['source'], 'Python-LICENSE.txt')
                self.assertEqual(entry['sha256'], hashlib.sha256(raw).hexdigest())
                self.assertEqual(entry['reference_sha256'], hashlib.sha256(self.license_fixture(component)).hexdigest())
                self.assertIn('c807be2b19bafc06767b2ed8afec4d5f9a9553b2/amd64/', entry['reference_url'])

    def test_combined_license_requires_complete_unmodified_component_notices(self):
        tcl = self.license_fixture('Tcl')
        tk = self.license_fixture('Tk')
        invalid = [b'', tk, tcl[:100], tcl[:-80],
                   tcl.replace(b'No written agreement,', b'A written agreement,'),
                   tcl.replace(b'\n', b'\n\n')]
        for raw in invalid:
            with self.subTest(raw=raw[:40]), self.assertRaises(build.WindowsBuildError):
                build._embedded_notice(raw, 'Tcl')
        self.assertEqual(build._embedded_notice(tcl + tk, 'Tk'), tk)

    def test_standalone_runtime_notices_remain_supported_and_verified(self):
        prefix = self.root / 'python'
        prefix.mkdir()
        (prefix / 'LICENSE.txt').write_bytes(b'Synthetic Python notice\n')
        for component, directory in (('Tcl', '_tcl_data'), ('Tk', '_tk_data')):
            notice_directory = self.bundle / '_internal' / directory
            notice_directory.mkdir()
            (notice_directory / 'license.terms').write_bytes(self.license_fixture(component))
        (self.root / 'COPYING.txt').write_bytes(b'Synthetic PyInstaller notice\n')
        distribution = SimpleNamespace(files=[Path('COPYING.txt')], locate_file=lambda item: self.root / item)
        with patch.object(build.importlib.metadata, 'distribution', return_value=distribution):
            build.collect_notices(self.bundle, python_prefix=prefix)
        provenance = json.loads((self.bundle / 'licenses' / 'NOTICE-SOURCES.json').read_text(encoding='utf-8'))
        self.assertTrue(all(entry['source'] == 'standalone_runtime_notice' for entry in provenance['components'].values()))

    def test_untrusted_combined_license_stops_notice_collection(self):
        prefix = self.root / 'python'
        prefix.mkdir()
        (prefix / 'LICENSE.txt').write_bytes(b'Tcl Tk license.terms placeholder\n')
        with patch.object(build.importlib.metadata, 'distribution') as distribution, \
                self.assertRaises(build.WindowsBuildError):
            build.collect_notices(self.bundle, python_prefix=prefix)
        distribution.assert_not_called()
        self.assertFalse((self.bundle / 'licenses' / 'NOTICE-SOURCES.json').exists())

    def test_inventory_records_exact_bytes_and_relative_order(self):
        (self.bundle / '한글 notice.txt').write_bytes('한글\n'.encode('utf-8'))
        inventory = verify.snapshot_bundle(self.bundle)
        self.assertEqual(list(inventory), sorted(inventory))
        self.assertEqual(inventory['한글 notice.txt'], {
            'bytes': len('한글\n'.encode('utf-8')),
            'sha256': hashlib.sha256('한글\n'.encode('utf-8')).hexdigest(),
        })
        self.assertIn('_internal/python312.dll', inventory)
        self.assertTrue(all(not Path(name).is_absolute() for name in inventory))

    def test_manifest_excludes_itself_and_detects_same_size_changes(self):
        manifest = build.create_manifest(self.bundle, 'a' * 40, metadata={'test': True})
        self.assertNotIn('manifest.json', manifest['files'])
        self.assertEqual(manifest['source_revision'], 'a' * 40)
        self.assertFalse(manifest['signed'])
        self.assertFalse(manifest['byte_reproducible'])
        build.validate_manifest(self.bundle, manifest)
        executable = self.bundle / 'DBNaviStudio.exe'
        executable.write_bytes(b'X' * executable.stat().st_size)
        with self.assertRaises(build.WindowsBuildError):
            build.validate_manifest(self.bundle, manifest)

    def test_existing_manifest_and_output_directory_are_preserved(self):
        manifest = build.create_manifest(self.bundle, 'b' * 40)
        before = verify.snapshot_bundle(self.bundle)
        with self.assertRaises(FileExistsError):
            build.create_manifest(self.bundle, 'c' * 40)
        with self.assertRaises(build.WindowsBuildError):
            build.reserve_output(self.bundle)
        self.assertEqual(verify.snapshot_bundle(self.bundle), before)
        self.assertEqual(json.loads((self.bundle / 'manifest.json').read_text()), manifest)

    def test_output_needs_existing_parent_and_is_exclusive(self):
        absent = self.root / 'not created' / 'output'
        with self.assertRaises(build.WindowsBuildError):
            build.reserve_output(absent)
        self.assertFalse(absent.parent.exists())
        created = build.reserve_output(self.root / 'new output')
        self.assertTrue(created.is_dir())
        (created / 'operator.txt').write_text('keep me')
        with self.assertRaises(build.WindowsBuildError):
            build.reserve_output(created)
        self.assertEqual((created / 'operator.txt').read_text(), 'keep me')

    def test_source_revision_shape_rejected_before_manifest_write(self):
        for value in ('', 'main', 'A' * 40, 'a' * 39, '../revision'):
            with self.subTest(value=value), self.assertRaises(build.WindowsBuildError):
                build.create_manifest(self.bundle, value)
        self.assertFalse((self.bundle / 'manifest.json').exists())

    def test_dirty_checkout_is_not_assigned_clean_commit_provenance(self):
        head = subprocess.CompletedProcess([], 0, b'a' * 40 + b'\n', b'')
        dirty = subprocess.CompletedProcess([], 0, b'?? uncommitted.py\n', b'')
        with patch.object(build.subprocess, 'run', side_effect=[head, dirty]), \
                self.assertRaises(build.WindowsBuildError):
            build.source_revision(self.root)
        clean = subprocess.CompletedProcess([], 0, b'', b'')
        with patch.object(build.subprocess, 'run', side_effect=[head, clean]):
            self.assertEqual(build.source_revision(self.root), 'a' * 40)

    def test_private_databases_models_and_environment_are_not_packaged(self):
        for name in ('source.sqlite', 'audit.SQLITE3', 'settings.DB', 'driver.jar',
                     'model.gguf', 'weights.safetensors', '.env', '.ENV.dev'):
            with self.subTest(name=name):
                path = self.bundle / name
                path.write_text('private placeholder')
                with self.assertRaises(build.WindowsBuildError):
                    build.manifest_files(self.bundle)
                path.unlink()

    def test_inventory_bounds_include_all_runtime_files(self):
        with patch.object(build, 'MAX_BUNDLE_FILES', 1), self.assertRaises(build.WindowsBuildError):
            build.manifest_files(self.bundle)
        with patch.object(build, 'MAX_BUNDLE_BYTES', 1), self.assertRaises(build.WindowsBuildError):
            build.manifest_files(self.bundle)

    @unittest.skipUnless(hasattr(os, 'symlink'), 'symlink support unavailable')
    def test_symlinked_file_is_rejected_without_following_it(self):
        external = self.root / 'outside.txt'
        external.write_text('preserve outside')
        link = self.bundle / 'linked.txt'
        try:
            link.symlink_to(external)
        except OSError:
            self.skipTest('creating a symlink requires unavailable platform privileges')
        with self.assertRaises(verify.PortableVerificationError):
            verify.snapshot_bundle(self.bundle)
        self.assertEqual(external.read_text(), 'preserve outside')

    @unittest.skipIf(os.name == 'nt', 'Windows normally rejects case-colliding file creation')
    def test_case_colliding_directory_names_are_rejected(self):
        (self.bundle / 'Case').mkdir()
        (self.bundle / 'case').mkdir()
        (self.bundle / 'Case' / 'one.txt').write_text('one')
        (self.bundle / 'case' / 'two.txt').write_text('two')
        with self.assertRaises(verify.PortableVerificationError):
            verify.snapshot_bundle(self.bundle)

    def test_final_zip_members_and_bytes_match_manifest_and_bundle(self):
        manifest = build.create_manifest(self.bundle, 'd' * 40)
        archive = self.root / build.ARCHIVE_NAME
        expected = build.create_archive(self.bundle, archive, manifest)
        self.assertIn('manifest.json', expected)
        with zipfile.ZipFile(archive) as zipped:
            self.assertEqual(zipped.namelist(), ['DBNaviStudio/' + name for name in expected])
            for name in expected:
                self.assertEqual(zipped.read('DBNaviStudio/' + name), (self.bundle / name).read_bytes())
        build.validate_archive(archive, expected)
        before = archive.read_bytes()
        with self.assertRaises(FileExistsError):
            build.create_archive(self.bundle, archive, manifest)
        self.assertEqual(archive.read_bytes(), before)

    def test_archive_extra_missing_duplicate_and_changed_files_fail(self):
        expected = verify.snapshot_bundle(self.bundle)
        members = {'DBNaviStudio/' + name: (self.bundle / name).read_bytes() for name in expected}
        for case in ('extra', 'missing', 'duplicate', 'changed'):
            with self.subTest(case=case):
                archive = self.root / (case + '.zip')
                changed = dict(members)
                first = next(iter(changed))
                if case == 'extra':
                    changed['DBNaviStudio/operator.sqlite'] = b'private'
                elif case == 'missing':
                    changed.pop(first)
                elif case == 'changed':
                    changed[first] = b'X' * len(changed[first])
                with zipfile.ZipFile(archive, 'w') as zipped:
                    for name, data in changed.items():
                        zipped.writestr(name, data)
                    if case == 'duplicate':
                        with self.assertWarns(UserWarning):
                            zipped.writestr(first, changed[first])
                with self.assertRaises(build.WindowsBuildError):
                    build.validate_archive(archive, expected)

    def test_environment_removes_python_tcl_and_keeps_unrelated_state(self):
        original = {'Path': 'C:\\Python;C:\\Windows', 'PythonPath': 'private', 'PYTHONHOME': 'private',
                    'TCL_LIBRARY': 'private', 'TK_LIBRARY': 'private', 'TCLLIBPATH': 'private',
                    '_PYI_ARCHIVE_FILE': 'private', 'PYINSTALLER_RESET_ENVIRONMENT': '1',
                    'CONDA_PREFIX': 'private', 'VIRTUAL_ENV': 'private', 'TEMP': 'old',
                    'TMP': 'old', 'SystemRoot': 'C:\\Windows', 'USERPROFILE': 'keep'}
        cleaned = verify.isolated_environment(original, Path('system'), Path('new temp'))
        self.assertEqual(cleaned, {'SystemRoot': 'C:\\Windows', 'USERPROFILE': 'keep',
                                  'PATH': str(Path('system') / 'System32'),
                                  'TEMP': 'new temp', 'TMP': 'new temp'})
        self.assertEqual(original['TEMP'], 'old')

    def test_frozen_report_requires_exact_success_shape(self):
        self.assertEqual(verify.validate_runtime_report(self.encode_report(), display_version()), self.report())
        changes = {'schema_version': True, 'product_version': 'wrong', 'scope': 'all_databases',
                   'status': 'failed', 'frozen': False, 'checks': list(reversed(verify.RUNTIME_CHECKS)),
                   'failure': {'code': 'CHECK_FAILED', 'check': 'csv_export'}}
        for key, value in changes.items():
            with self.subTest(field=key):
                report = self.report()
                report[key] = value
                with self.assertRaises(verify.PortableVerificationError):
                    verify.validate_runtime_report(self.encode_report(report), display_version())
        report = self.report()
        report['untrusted_extra'] = 'no'
        with self.assertRaises(verify.PortableVerificationError):
            verify.validate_runtime_report(self.encode_report(report), display_version())

    def test_frozen_report_requires_keyboard_evidence_from_the_same_diagnostic(self):
        from dbnavi.studio_runtime_check import CHECKS
        self.assertEqual(tuple(verify.RUNTIME_CHECKS), tuple(CHECKS))
        report = self.report()
        report['checks'].remove('tk_keyboard_navigation')
        with self.assertRaises(verify.PortableVerificationError):
            verify.validate_runtime_report(self.encode_report(report), display_version())

    def test_frozen_report_requires_each_scale_and_bounds_layout_failures(self):
        for check in ('tk_layout_100', 'tk_layout_125', 'tk_layout_150'):
            with self.subTest(check=check):
                report = self.report()
                report['checks'].remove(check)
                with self.assertRaises(verify.PortableVerificationError):
                    verify.validate_runtime_report(self.encode_report(report), display_version())
                failure = {'code': 'CHECK_FAILED', 'check': check + '_rows'}
                self.assertEqual(verify.runtime_failure_summary(json.dumps({'failure': failure}).encode()),
                                 'CHECK_FAILED/' + check + '_rows')
                failure['check'] = check + '_private_widget_text'
                self.assertEqual(verify.runtime_failure_summary(json.dumps({'failure': failure}).encode()),
                                 'no valid failure report')

    def test_frozen_report_rejects_wrong_architecture_or_missing_tk(self):
        for field, value in (('architecture_bits', 32), ('architecture_bits', True),
                             ('python', '3.13.1'), ('tk', None), ('tcl', ''), ('sqlite', 3)):
            with self.subTest(field=field, value=value):
                report = self.report()
                report['runtime'][field] = value
                with self.assertRaises(verify.PortableVerificationError):
                    verify.validate_runtime_report(self.encode_report(report), display_version())

    def test_report_duplicates_invalid_json_and_size_fail(self):
        invalid = [b'{}', b'[]', b'not json', b'\xff', b' ' * (verify.REPORT_LIMIT + 1),
                   b'{"schema_version":1,"schema_version":1}']
        for raw in invalid:
            with self.subTest(raw=raw[:40]), self.assertRaises(verify.PortableVerificationError):
                verify.validate_runtime_report(raw, display_version())

    def test_failure_summary_exposes_only_fixed_code_and_stage(self):
        self.assertEqual(verify.runtime_failure_summary(b'{"failure":{"code":"CHECK_FAILED","check":"csv_export"}}'),
                         'CHECK_FAILED/csv_export')
        for failure in ({'code': 'secret-password', 'check': 'csv_export'},
                        {'code': 'CHECK_FAILED', 'check': 'C:\\private'},
                        {'code': 'CHECK_FAILED', 'check': 'csv_export', 'raw': 'secret'},
                        {'code': [], 'check': 'csv_export'}):
            with self.subTest(failure=failure):
                self.assertEqual(verify.runtime_failure_summary(json.dumps({'failure': failure}).encode()),
                                 'no valid failure report')
        self.assertEqual(verify.runtime_failure_summary(b'x' * (verify.REPORT_LIMIT + 1)), 'no valid failure report')

    def test_build_prerequisite_failures_do_not_create_output(self):
        output = self.root / 'uncreated output'
        with patch.object(build.sys, 'platform', 'linux'), self.assertRaises(build.WindowsBuildError):
            build.build(output)
        self.assertFalse(output.exists())
        with patch.object(build.sys, 'platform', 'win32'), \
                patch.object(build.sys, 'version_info', (3, 11)), self.assertRaises(build.WindowsBuildError):
            build.validate_build_runtime()
        with patch.object(build.sys, 'platform', 'win32'), \
                patch.object(build.sys, 'version_info', (3, 12)), \
                patch.object(build.struct, 'calcsize', return_value=8), \
                patch.object(build.platform, 'machine', return_value='ARM64'), \
                self.assertRaises(build.WindowsBuildError):
            build.validate_build_runtime()
        with patch.object(build.sys, 'platform', 'win32'), \
                patch.object(build.sys, 'version_info', (3, 12)), \
                patch.object(build.struct, 'calcsize', return_value=8), \
                patch.object(build.platform, 'machine', return_value='AMD64'), \
                patch.object(build.importlib.metadata, 'version', return_value='wrong'), \
                self.assertRaises(build.WindowsBuildError):
            build.validate_build_runtime()


if __name__ == '__main__':
    unittest.main()
