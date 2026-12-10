"""Build and verify a fresh Windows x64 Studio portable preview directory."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path, PurePosixPath
import platform
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import zipfile

from dbnavi import display_version
from dbnavi.studio_jdbc_runtime_check import load_jdbc_check_config
from scripts.verify_studio_windows import (
    PortableVerificationError, file_sha256, snapshot_bundle, verify_bundle,
)


ROOT = Path(__file__).resolve().parents[1]
PYINSTALLER_VERSION = '6.22.3'
BUNDLE_NAME = 'DBNaviStudio'
ARCHIVE_NAME = 'DBNaviStudio-windows-x64.zip'
MANIFEST_NAME = 'manifest.json'
MAX_BUNDLE_FILES = 20000
MAX_BUNDLE_BYTES = 512 * 1024 * 1024
CPYTHON_LICENSE_LAYOUT = 'https://github.com/python/cpython/blob/v3.12.10/PCbuild/regen.targets'
TCL_TK_LICENSE_SOURCE = (
    'https://github.com/python/cpython-bin-deps/blob/'
    'c807be2b19bafc06767b2ed8afec4d5f9a9553b2/amd64/'
)
# Complete license.terms from the official CPython tcltk-8.6.15.2 dependency.
# The comparison permits CRLF/LF and a missing final newline, never edited text.
TCL_TK_LICENSE_SHA256 = {
    'Tcl': 'c0a69a2bfd757361ec7e6143973b103c90409316b49e9c88db26ad6388e79f16',
    'Tk': '2cde822b93ca16ae535c954b7dfe658b4ad10df2a193628d1b358f1765e8b198',
}
TCL_TK_LICENSE_BLOCK = re.compile(
    rb'^This software is copyrighted by the Regents of the University of\r?\n'
    rb'.*?^terms specified in this license\.(?:\r?\n|\Z)', re.MULTILINE | re.DOTALL,
)


class WindowsBuildError(Exception):
    """A bounded, explicit packaging prerequisite or output failure."""


def validate_build_runtime():
    if sys.platform != 'win32':
        raise WindowsBuildError('Build the Windows portable preview on Windows.')
    if (sys.version_info[:2] != (3, 12) or struct.calcsize('P') != 8
            or platform.machine().casefold() not in ('amd64', 'x86_64')):
        raise WindowsBuildError('Use 64-bit Python 3.12 for this build.')
    try:
        actual = importlib.metadata.version('pyinstaller')
    except importlib.metadata.PackageNotFoundError:
        raise WindowsBuildError('Install the pinned PyInstaller build dependency first.') from None
    if actual != PYINSTALLER_VERSION:
        raise WindowsBuildError('This build requires PyInstaller ' + PYINSTALLER_VERSION + '.')


def source_revision(directory):
    try:
        completed = subprocess.run(['git', '-C', str(directory), 'rev-parse', 'HEAD'],
                                   stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                   stderr=subprocess.PIPE, timeout=20, check=False)
    except (OSError, subprocess.TimeoutExpired):
        raise WindowsBuildError('The actual Git checkout revision could not be read.') from None
    revision = completed.stdout.decode('ascii', errors='replace').strip()
    if completed.returncode != 0 or re.fullmatch(r'[0-9a-f]{40}', revision) is None:
        raise WindowsBuildError('Build from an existing Git checkout with a valid revision.')
    try:
        status = subprocess.run(['git', '-C', str(directory), 'status', '--porcelain', '--untracked-files=normal'],
                                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, timeout=20, check=False)
    except (OSError, subprocess.TimeoutExpired):
        raise WindowsBuildError('The source checkout state could not be verified.') from None
    if status.returncode != 0 or status.stdout:
        raise WindowsBuildError('Build from a clean committed checkout so the recorded revision matches the source.')
    return revision


def reserve_output(path):
    """Create one new directory; never remove or reuse an operator directory."""
    path = Path(path).absolute()
    if path.exists() or path.is_symlink():
        raise WindowsBuildError('The output directory must be new; existing files were preserved.')
    if not path.parent.is_dir():
        raise WindowsBuildError('The output directory needs an existing parent directory.')
    try:
        path.mkdir()
    except OSError:
        raise WindowsBuildError('A new output directory could not be created.') from None
    return path.resolve(strict=True)


def _write_json(path, data):
    with Path(path).open('x', encoding='utf-8', newline='\n') as stream:
        json.dump(data, stream, ensure_ascii=True, indent=2, sort_keys=True)
        stream.write('\n')


def _read_notice(source):
    source = Path(source)
    if source.is_symlink() or not source.is_file() or not 0 < source.stat().st_size <= 1024 * 1024:
        raise WindowsBuildError('A required runtime license notice could not be collected.')
    raw = source.read_bytes()
    if not 0 < len(raw) <= 1024 * 1024:
        raise WindowsBuildError('A required runtime license notice could not be collected.')
    return raw


def _copy_notice(source, destination):
    raw = _read_notice(source)
    with Path(destination).open('xb') as output_stream:
        output_stream.write(raw)


def _notice_digest(raw):
    canonical = raw.replace(b'\r\n', b'\n')
    if not canonical.endswith(b'\n'):
        canonical += b'\n'
    return hashlib.sha256(canonical).hexdigest()


def _embedded_notice(raw, component):
    """Locate a complete official notice, preserving the installed original bytes."""
    expected = TCL_TK_LICENSE_SHA256[component]
    for match in TCL_TK_LICENSE_BLOCK.finditer(raw):
        candidate = match.group()
        if _notice_digest(candidate) == expected:
            return candidate
    raise WindowsBuildError('The complete verified ' + component + ' distribution license notice is missing.')


def collect_notices(bundle, *, python_prefix=None):
    prefix = Path(python_prefix or sys.base_prefix)
    licenses = bundle / 'licenses'
    licenses.mkdir()
    python_license = next((p for p in (prefix / 'LICENSE.txt', prefix / 'LICENSE') if p.is_file()), None)
    if python_license is None:
        raise WindowsBuildError('The Python distribution license notice is missing.')
    _copy_notice(ROOT / 'LICENSE', licenses / 'DBNavi-LICENSE.txt')
    _copy_notice(python_license, licenses / 'Python-LICENSE.txt')
    provenance = {
        'schema_version': 1,
        'python_distribution_notice': {'file': 'Python-LICENSE.txt',
                                       'sha256': file_sha256(licenses / 'Python-LICENSE.txt')},
        'cpython_windows_aggregation_source': CPYTHON_LICENSE_LAYOUT,
        'comparison': 'complete_notice_sha256_with_lf_and_final_newline',
        'components': {},
    }
    for component, directory in (('Tcl', '_tcl_data'), ('Tk', '_tk_data')):
        candidates = [bundle / '_internal' / directory / 'license.terms']
        candidates.extend(sorted((prefix / 'tcl').glob(component.lower() + '*/license.terms')))
        notice = next((p for p in candidates if p.is_file()), None)
        if notice is not None:
            raw = _read_notice(notice)
            if _notice_digest(raw) != TCL_TK_LICENSE_SHA256[component]:
                raise WindowsBuildError('The ' + component + ' distribution license notice does not match its verified source.')
            source = 'standalone_runtime_notice'
        else:
            # CPython's Windows installer combines these notices in LICENSE.txt;
            # its Tcl/Tk data directories need not contain license.terms files.
            raw = _embedded_notice(_read_notice(licenses / 'Python-LICENSE.txt'), component)
            source = 'Python-LICENSE.txt'
        filename = component + '-license.terms'
        with (licenses / filename).open('xb') as stream:
            stream.write(raw)
        provenance['components'][component] = {
            'file': filename, 'source': source, 'sha256': file_sha256(licenses / filename),
            'reference_sha256': TCL_TK_LICENSE_SHA256[component],
            'reference_url': TCL_TK_LICENSE_SOURCE + component.lower() + 'license.terms',
        }
    _write_json(licenses / 'NOTICE-SOURCES.json', provenance)
    distribution = importlib.metadata.distribution('pyinstaller')
    notices = [distribution.locate_file(item) for item in distribution.files or ()
               if Path(str(item)).name == 'COPYING.txt']
    if len(notices) != 1:
        raise WindowsBuildError('The PyInstaller bootloader license notice is missing or ambiguous.')
    _copy_notice(notices[0], licenses / 'PyInstaller-COPYING.txt')
    shutil.copyfile(ROOT / 'packaging' / 'windows' / 'README.md', bundle / 'README-WINDOWS.md')


def manifest_files(bundle):
    files = snapshot_bundle(bundle)
    files.pop(MANIFEST_NAME, None)
    if not files or len(files) > MAX_BUNDLE_FILES or sum(item['bytes'] for item in files.values()) > MAX_BUNDLE_BYTES:
        raise WindowsBuildError('Bundle inventory exceeds the portable-preview bounds.')
    prohibited = {'.sqlite', '.sqlite3', '.db', '.jar', '.gguf', '.safetensors'}
    for name in files:
        parts = PurePosixPath(name).parts
        if (any(part.casefold() in ('.git', '.env') or part.casefold().startswith('.env.') for part in parts)
                or PurePosixPath(name).suffix.lower() in prohibited):
            raise WindowsBuildError('Bundle contains a source database, model, JAR or private configuration file.')
    return files


def create_manifest(bundle, revision, *, metadata=None, scope='sqlite_portable'):
    if re.fullmatch(r'[0-9a-f]{40}', revision) is None:
        raise WindowsBuildError('Manifest source revision is invalid.')
    if scope not in ('sqlite_portable', 'sqlite_jdbc_external_portable'):
        raise WindowsBuildError('Manifest verification scope is invalid.')
    files = manifest_files(bundle)
    manifest = {
        'schema_version': 1, 'product': 'DBNavi Studio', 'product_version': display_version(),
        'source_revision': revision, 'source_tree_clean': True,
        'scope': scope, 'format': 'onedir',
        'executable': 'DBNaviStudio.exe', 'signed': False, 'byte_reproducible': False,
        'created_at_utc': datetime.now(timezone.utc).isoformat(),
        'build': metadata or {
            'python': platform.python_version(), 'python_architecture_bits': struct.calcsize('P') * 8,
            'pyinstaller': PYINSTALLER_VERSION, 'platform': platform.platform(),
            'machine': platform.machine(),
        },
        'manifest_excludes_itself': True, 'files': files,
    }
    _write_json(bundle / MANIFEST_NAME, manifest)
    return manifest


def validate_manifest(bundle, manifest):
    if manifest.get('files') != manifest_files(bundle):
        raise WindowsBuildError('Bundle contents differ from the recorded manifest.')


def create_archive(bundle, destination, manifest):
    validate_manifest(bundle, manifest)
    before = snapshot_bundle(bundle)
    with zipfile.ZipFile(destination, 'x', compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for relative in before:
            archive.write(bundle / relative, arcname=BUNDLE_NAME + '/' + relative)
    if snapshot_bundle(bundle) != before:
        raise WindowsBuildError('Bundle changed while creating the archive.')
    validate_archive(destination, before)
    return before


def validate_archive(path, expected_files):
    """Read every member and compare bytes with the exact tested bundle."""
    with zipfile.ZipFile(path) as archive:
        infos = archive.infolist()
        expected = {BUNDLE_NAME + '/' + name: metadata for name, metadata in expected_files.items()}
        names = [item.filename for item in infos]
        if len(names) != len(set(names)) or set(names) != set(expected):
            raise WindowsBuildError('Archive membership differs from the tested bundle.')
        for info in infos:
            parts = PurePosixPath(info.filename).parts
            if (info.is_dir() or info.filename.startswith('/') or '\\' in info.filename or ':' in info.filename
                    or any(part in ('', '.', '..') for part in parts)
                    or (info.external_attr >> 16) & 0o170000 == 0o120000):
                raise WindowsBuildError('Archive contains an unsafe member.')
            wanted = expected[info.filename]
            if info.file_size != wanted['bytes']:
                raise WindowsBuildError('Archive file size differs from the tested bundle.')
            digest = hashlib.sha256()
            with archive.open(info) as stream:
                for chunk in iter(lambda: stream.read(1024 * 1024), b''):
                    digest.update(chunk)
            if digest.hexdigest() != wanted['sha256']:
                raise WindowsBuildError('Archive file bytes differ from the tested bundle.')


def build(output_directory, *, jdbc_check_config=None):
    validate_build_runtime()
    revision = source_revision(ROOT)
    if jdbc_check_config is not None:
        load_jdbc_check_config(jdbc_check_config)
        password = os.environ.get('DBNAVI_STUDIO_CHECK_PASSWORD', '')
        if not 1 <= len(password) <= 4096 or '\x00' in password:
            raise WindowsBuildError('The explicit JDBC diagnostic password is missing or invalid.')
    scope = 'sqlite_jdbc_external_portable' if jdbc_check_config is not None else 'sqlite_portable'
    output = reserve_output(output_directory)
    environment = dict(os.environ)
    environment['PYINSTALLER_CONFIG_DIR'] = str(output / 'pyinstaller-cache')
    command = [sys.executable, '-m', 'PyInstaller', '--onedir', '--windowed', '--noupx',
               '--name', BUNDLE_NAME, '--contents-directory', '_internal', '--paths', str(ROOT),
               '--distpath', str(output / 'dist'), '--workpath', str(output / 'work'),
               '--specpath', str(output / 'spec'), str(ROOT / 'packaging/windows/studio_entry.py')]
    try:
        completed = subprocess.run(command, cwd=ROOT, env=environment, stdin=subprocess.DEVNULL,
                                   timeout=600, check=False)
    except (OSError, subprocess.TimeoutExpired):
        raise WindowsBuildError('PyInstaller could not complete within its build budget.') from None
    if completed.returncode != 0:
        raise WindowsBuildError('PyInstaller failed; the fresh build directory is preserved for inspection.')
    bundle = output / 'dist' / BUNDLE_NAME
    collect_notices(bundle)
    initial_verification = verify_bundle(bundle, source_directory=ROOT, jdbc_check_config=jdbc_check_config)
    _write_json(bundle / 'verification.json', initial_verification)
    if source_revision(ROOT) != revision:
        raise WindowsBuildError('The source checkout changed during the build.')
    manifest = create_manifest(bundle, revision, scope=scope)
    archive_path = output / ARCHIVE_NAME
    expected = create_archive(bundle, archive_path, manifest)
    # Verify the final archived files, including their manifest and first verification report.
    with tempfile.TemporaryDirectory(prefix='DBNavi archive 최종 ') as temporary:
        destination = Path(temporary).resolve()
        if destination.is_relative_to(ROOT):
            raise WindowsBuildError('Archive verification must run outside the checkout.')
        with zipfile.ZipFile(archive_path) as archive:
            archive.extractall(destination)  # membership and paths were checked above.
        extracted = destination / BUNDLE_NAME
        if snapshot_bundle(extracted) != expected:
            raise WindowsBuildError('Extracted archive differs from the tested bundle.')
        final_verification = verify_bundle(extracted, source_directory=ROOT, jdbc_check_config=jdbc_check_config)
        if snapshot_bundle(extracted) != expected:
            raise WindowsBuildError('Frozen verification changed the archive contents.')
    if snapshot_bundle(bundle) != expected:
        raise WindowsBuildError('Original bundle changed after its final verification.')
    digest = file_sha256(archive_path)
    with (output / (ARCHIVE_NAME + '.sha256')).open('x', encoding='ascii', newline='\n') as stream:
        stream.write(digest + '  ' + ARCHIVE_NAME + '\n')
    result = {
        'schema_version': 1, 'status': 'passed', 'source_revision': revision,
        'product_version': display_version(), 'scope': scope,
        'archive': {'path': str(archive_path), 'bytes': archive_path.stat().st_size, 'sha256': digest},
        'archive_members': len(expected), 'verification': final_verification,
    }
    _write_json(output / 'build-result.json', result)
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output-directory', type=Path, required=True,
                        help='New output directory beneath an existing parent; never reused or deleted')
    parser.add_argument('--jdbc-check-config', type=Path,
                        help='Explicit disposable PostgreSQL fixture; verify external Java in the final EXE')
    args = parser.parse_args(argv)
    try:
        result = build(args.output_directory, jdbc_check_config=args.jdbc_check_config)
    except (WindowsBuildError, PortableVerificationError) as error:
        print('Windows portable build failed: ' + str(error), file=sys.stderr)
        return 1
    except (OSError, ValueError, zipfile.BadZipFile):
        print('Windows portable build failed: required files could not be processed.', file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=True, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
