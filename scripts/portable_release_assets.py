"""Validate and stage Windows preview bytes; never extract or execute an artifact."""
from __future__ import annotations

from copy import deepcopy
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import stat
import zipfile


ZIP_NAME = 'DBNaviStudio-windows-x64.zip'
CHECKSUM_NAME = ZIP_NAME + '.sha256'
PROVENANCE_NAME = 'DBNaviStudio-windows-x64.provenance.json'
SCOPE = 'sqlite_jdbc_external_portable'
MAX_BYTES = 512 * 1024 * 1024
MAX_FILES = 20000
JSON_LIMIT = 4 * 1024 * 1024
RUNTIME_CHECKS = (
    'tk_startup_create', 'tk_startup_open', 'tk_profile_manager', 'sqlite_read',
    'sql_file_roundtrip', 'csv_export', 'tk_keyboard_navigation', 'sqlite_source_unchanged',
    'closed_cleanly', 'tk_layout_100', 'tk_layout_125', 'tk_layout_150', 'no_external_dispatch',
)
JDBC_CHECKS = (
    'jdbc_profile_saved', 'jdbc_connection_test', 'jdbc_workspace_open', 'jdbc_metadata',
    'jdbc_parameterized_read', 'jdbc_scope_denied', 'jdbc_audit_private', 'jdbc_local_history',
    'jdbc_closed_cleanly', 'jdbc_environment_unchanged', 'no_model_dispatch',
)
BUNDLE_CHECKS = (
    'no_python_command_on_path', 'outside_checkout_unicode_space_path',
    'separate_working_directory', 'existing_runtime_report_preserved',
    'no_args_start_closed', 'existing_profile_manager_closed', 'profile_store_unchanged',
    'bundle_unchanged', 'external_java_and_jars', 'existing_jdbc_report_preserved',
    'jdbc_configuration_unchanged', 'external_dependencies_unchanged',
)
HEX256 = re.compile(r'[0-9a-f]{64}')
HEX160 = re.compile(r'[0-9a-f]{40}')


class ReleaseError(Exception):
    """A release prerequisite failed; no substitution of other bytes is allowed."""


def require(condition, message):
    if not condition:
        raise ReleaseError(message)


def _positive(value):
    require(type(value) is int and 0 < value < 2 ** 63, 'Expected a positive integer ID.')
    return value


def _input_id(value):
    if type(value) is str and re.fullmatch(r'[1-9][0-9]{0,18}', value):
        value = int(value)
    return _positive(value)


def _digest(value):
    require(type(value) is str and HEX256.fullmatch(value), 'Invalid SHA-256 value.')
    return value


def _ordinary(path):
    path = Path(path)
    info = path.lstat()
    require(stat.S_ISREG(info.st_mode) and not path.is_symlink()
            and not getattr(info, 'st_file_attributes', 0) & 0x400,
            'A release input is not an ordinary file.')
    return info


def sha256_file(path):
    _ordinary(path)
    digest = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest()


def _unique_keys(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, 'JSON contains a duplicate field.')
        result[key] = value
    return result


def _finite_number(value):
    number = float(value)
    require(math.isfinite(number), 'JSON contains a nonfinite number.')
    return number


def _invalid_constant(_value):
    raise ReleaseError('JSON contains a nonfinite number.')


def decode_json(raw):
    require(type(raw) is bytes and len(raw) <= JSON_LIMIT, 'JSON is missing or oversized.')
    try:
        return json.loads(raw.decode('utf-8'), object_pairs_hook=_unique_keys,
                          parse_constant=_invalid_constant, parse_float=_finite_number)
    except (UnicodeError, ValueError, RecursionError):
        raise ReleaseError('A release input is not valid UTF-8 JSON.') from None


def read_json(path, limit=JSON_LIMIT):
    require(type(limit) is int and 0 < limit <= JSON_LIMIT, 'Invalid JSON size limit.')
    require(_ordinary(path).st_size <= limit, 'JSON is oversized.')
    with Path(path).open('rb') as stream:
        raw = stream.read(limit + 1)
    require(len(raw) <= limit, 'JSON is oversized.')
    return decode_json(raw)


def artifact_names(run_id, attempt):
    stem = 'DBNaviStudio-windows-x64-run-' + str(_positive(run_id)) + '-attempt-' + str(_positive(attempt))
    return {'zip': stem + '.zip', 'checksum': stem + '.zip.sha256', 'provenance': stem + '.json'}


def _version(value):
    require(type(value) is str and re.fullmatch(r'[0-9A-Za-z][0-9A-Za-z.+-]{0,127}', value),
            'Invalid product version.')
    return value


def _source(value):
    require(type(value) is str and HEX160.fullmatch(value), 'Invalid source commit.')
    return value


def _runtime(report, version, *, jdbc=False):
    fields = {'schema_version', 'product_version', 'scope', 'status', 'frozen',
              'runtime', 'checks', 'failure'}
    require(type(report) is dict and set(report) == fields, 'Runtime evidence has invalid fields.')
    require(type(report['schema_version']) is int and report['schema_version'] == 1
            and report['product_version'] == version and report['status'] == 'passed'
            and report['scope'] == ('jdbc_portable_external' if jdbc else 'sqlite_portable')
            and report['frozen'] is True and report['failure'] is None
            and report['checks'] == list(JDBC_CHECKS if jdbc else RUNTIME_CHECKS),
            'Frozen runtime evidence did not pass every required check.')
    runtime = report['runtime']
    require(type(runtime) is dict and set(runtime) == {'python', 'architecture_bits', 'tk', 'tcl', 'sqlite'},
            'Invalid frozen runtime metadata.')
    require(type(runtime['architecture_bits']) is int and runtime['architecture_bits'] == 64
            and all(type(runtime[key]) is str and 0 < len(runtime[key]) <= 64
                    for key in ('python', 'tk', 'tcl', 'sqlite'))
            and runtime['python'].startswith('3.12.'), 'Invalid frozen runtime architecture or version.')


def _verification(report, version):
    fields = {'schema_version', 'status', 'scope', 'product_version', 'executable_sha256',
              'runtime_report', 'checks', 'jdbc_runtime_report', 'external_runtime'}
    require(type(report) is dict and set(report) == fields, 'Bundle evidence has invalid fields.')
    require(type(report['schema_version']) is int and report['schema_version'] == 1
            and report['status'] == 'passed' and report['scope'] == SCOPE
            and report['product_version'] == version and report['checks'] == list(BUNDLE_CHECKS),
            'Bundle evidence did not pass every required check.')
    _digest(report['executable_sha256'])
    _runtime(report['runtime_report'], version)
    _runtime(report['jdbc_runtime_report'], version, jdbc=True)
    require(report['runtime_report']['runtime'] == report['jdbc_runtime_report']['runtime'],
            'SQLite and JDBC evidence used different frozen runtimes.')
    external = report['external_runtime']
    require(type(external) is dict and set(external) == {
        'java_executable_sha256', 'wire_jar_sha256', 'driver_jar_sha256'},
        'External Java/JAR evidence is incomplete.')
    for digest in external.values():
        _digest(digest)


def _build_result(report, sha, version):
    fields = {'schema_version', 'status', 'source_revision', 'product_version', 'scope',
              'archive', 'archive_members', 'verification'}
    require(type(report) is dict and set(report) == fields, 'Build evidence has invalid fields.')
    require(type(report['schema_version']) is int and report['schema_version'] == 1
            and report['status'] == 'passed' and report['source_revision'] == sha
            and report['product_version'] == version and report['scope'] == SCOPE,
            'Build evidence does not describe the requested verified release commit.')
    archive = report['archive']
    require(type(archive) is dict and set(archive) == {'path', 'bytes', 'sha256'}
            and type(archive['path']) is str and 0 < len(archive['path']) <= 4096
            and type(archive['bytes']) is int and 0 < archive['bytes'] <= MAX_BYTES
            and type(report['archive_members']) is int and 0 < report['archive_members'] <= MAX_FILES,
            'Invalid archive evidence.')
    _digest(archive['sha256'])
    _verification(report['verification'], version)


def _path_parts(name):
    require(type(name) is str and 0 < len(name) <= 4096
            and not any(ord(character) < 32 or ord(character) == 127 for character in name)
            and not any(character in name for character in '\\:<>"|?*'), 'Unsafe ZIP path.')
    parts = name.split('/')
    require(len(parts) > 1 and parts[0] == 'DBNaviStudio'
            and all(part not in ('', '.', '..') and len(part) <= 255
                    and not part.endswith((' ', '.')) for part in parts), 'Unsafe ZIP path.')
    for part in parts:
        stem = part.split('.')[0].upper()
        require(stem not in {'CON', 'PRN', 'AUX', 'NUL', 'CONIN$', 'CONOUT$'}
                and not re.fullmatch(r'(?:COM|LPT)[1-9¹²³]', stem), 'Reserved Windows ZIP path.')
    require(not any(part.casefold() == '.git' or part.casefold() == '.env'
                    or part.casefold().startswith('.env.') for part in parts)
            and Path(parts[-1]).suffix.casefold() not in {'.sqlite', '.sqlite3', '.db', '.jar', '.gguf', '.safetensors'},
            'ZIP contains a prohibited private database, model, JAR or configuration file.')
    return parts


def _member_json(archive, name, limit=JSON_LIMIT):
    require(archive.getinfo(name).file_size <= limit, 'ZIP JSON evidence is oversized.')
    with archive.open(name) as stream:
        raw = stream.read(limit + 1)
    require(len(raw) <= limit, 'ZIP JSON evidence is oversized.')
    return decode_json(raw)


def _validate_zip(zip_path, report, sha, version):
    with zipfile.ZipFile(zip_path) as archive:
        infos = archive.infolist()
        require(0 < len(infos) <= MAX_FILES and len(infos) == report['archive_members'],
                'ZIP member count differs from the verified build.')
        require(sum(info.file_size for info in infos) <= MAX_BYTES, 'ZIP exceeds the uncompressed size limit.')
        names, paths = set(), {}
        for info in infos:
            parts = _path_parts(info.filename)
            require(info.orig_filename == info.filename and info.filename not in names
                    and not info.is_dir() and not info.flag_bits & 1
                    and stat.S_IFMT(info.external_attr >> 16) in (0, stat.S_IFREG)
                    and not info.external_attr & 0x410
                    and info.compress_type in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED),
                    'ZIP contains a duplicate, linked, encrypted or unsupported member.')
            names.add(info.filename)
            for index in range(1, len(parts) + 1):
                path = '/'.join(parts[:index])
                identity = (path, 'file' if index == len(parts) else 'directory')
                previous = paths.setdefault(path.casefold(), identity)
                require(previous == identity, 'ZIP paths collide on Windows.')
        require({'DBNaviStudio/manifest.json', 'DBNaviStudio/verification.json',
                 'DBNaviStudio/DBNaviStudio.exe'} <= names, 'ZIP is missing required evidence or executable.')
        manifest = _member_json(archive, 'DBNaviStudio/manifest.json')
        require(type(manifest) is dict and type(manifest.get('schema_version')) is int
                and manifest['schema_version'] == 1 and manifest.get('source_revision') == sha
                and manifest.get('source_tree_clean') is True and manifest.get('product_version') == version
                and manifest.get('scope') == SCOPE and manifest.get('product') == 'DBNavi Studio'
                and manifest.get('format') == 'onedir' and manifest.get('executable') == 'DBNaviStudio.exe'
                and manifest.get('signed') is False and manifest.get('byte_reproducible') is False
                and manifest.get('manifest_excludes_itself') is True,
                'ZIP manifest does not identify the exact unsigned preview commit.')
        inventory = manifest.get('files')
        require(type(inventory) is dict and 'manifest.json' not in inventory
                and names == {'DBNaviStudio/' + name for name in inventory} | {'DBNaviStudio/manifest.json'},
                'ZIP membership differs from its manifest.')
        for name, metadata in inventory.items():
            _path_parts('DBNaviStudio/' + name)
            require(type(metadata) is dict and set(metadata) == {'bytes', 'sha256'}
                    and type(metadata['bytes']) is int and 0 <= metadata['bytes'] <= MAX_BYTES,
                    'Invalid manifest inventory entry.')
            _digest(metadata['sha256'])
            info = archive.getinfo('DBNaviStudio/' + name)
            require(info.file_size == metadata['bytes'], 'ZIP file size differs from its manifest.')
            digest, count = hashlib.sha256(), 0
            with archive.open(info) as stream:
                for chunk in iter(lambda: stream.read(1024 * 1024), b''):
                    count += len(chunk)
                    require(count <= metadata['bytes'], 'ZIP member exceeded its declared size.')
                    digest.update(chunk)
            require(count == metadata['bytes'] and digest.hexdigest() == metadata['sha256'],
                    'ZIP file bytes differ from their manifest.')
        initial = _member_json(archive, 'DBNaviStudio/verification.json', 64 * 1024)
        _verification(initial, version)
        executable_hash = inventory['DBNaviStudio.exe']['sha256']
        require(initial['executable_sha256'] == report['verification']['executable_sha256'] == executable_hash,
                'Copied-bundle and final-ZIP evidence describe a different executable.')
        require(initial['runtime_report']['runtime'] == report['verification']['runtime_report']['runtime']
                and initial['external_runtime'] == report['verification']['external_runtime'],
                'Copied-bundle and final-ZIP evidence used different runtimes.')
        return manifest


def validate_payload(zip_path, checksum_path, report, sha, version):
    """Check both diagnostic reports and every member without extracting or executing."""
    _source(sha)
    _version(version)
    _build_result(report, sha, version)
    expected = report['archive']
    require(_ordinary(zip_path).st_size == expected['bytes']
            and sha256_file(zip_path) == expected['sha256'], 'ZIP differs from the verified build digest or size.')
    checksum = (expected['sha256'] + '  ' + ZIP_NAME + '\n').encode('ascii')
    require(_ordinary(checksum_path).st_size == len(checksum)
            and Path(checksum_path).read_bytes() == checksum, 'SHA-256 file does not exactly describe the release ZIP.')
    try:
        manifest = _validate_zip(zip_path, report, sha, version)
    except (zipfile.BadZipFile, NotImplementedError, RuntimeError, UnicodeError, ValueError, KeyError, TypeError):
        raise ReleaseError('ZIP contents or evidence could not be verified.') from None
    require(_ordinary(zip_path).st_size == expected['bytes']
            and sha256_file(zip_path) == expected['sha256'], 'ZIP changed during validation.')
    return manifest


def _provenance(proof, *, sealed=False):
    fields = {'schema_version', 'repository', 'repository_id', 'source_revision', 'product_version',
              'event', 'ref', 'run_id', 'run_attempt', 'build_result', 'artifacts'}
    require(type(proof) is dict and set(proof) == fields
            and type(proof['schema_version']) is int and proof['schema_version'] == 1,
            'Invalid CI provenance fields.')
    require(type(proof['repository']) is str and re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+', proof['repository'])
            and proof['event'] in ('push', 'pull_request', 'workflow_dispatch')
            and type(proof['ref']) is str and proof['ref'].startswith('refs/')
            and len(proof['ref']) <= 1024 and not any(ord(c) < 32 or ord(c) == 127 for c in proof['ref']),
            'Invalid CI repository or event provenance.')
    _positive(proof['repository_id'])
    _source(proof['source_revision'])
    _version(proof['product_version'])
    names = artifact_names(proof['run_id'], proof['run_attempt'])
    _build_result(proof['build_result'], proof['source_revision'], proof['product_version'])
    require(proof['build_result']['archive']['path'] == ZIP_NAME, 'CI provenance retains a runner-local path.')
    require(type(proof['artifacts']) is dict and set(proof['artifacts']) == {'zip', 'checksum'},
            'Invalid CI artifact inventory.')
    for key, release_name in (('zip', ZIP_NAME), ('checksum', CHECKSUM_NAME)):
        entry = proof['artifacts'][key]
        required_fields = {'name', 'release_name', 'bytes', 'sha256'} | ({'id'} if sealed else set())
        require(type(entry) is dict and set(entry) == required_fields
                and entry['name'] == names[key] and entry['release_name'] == release_name
                and type(entry['bytes']) is int and 0 < entry['bytes'] <= MAX_BYTES,
                'CI artifact provenance is invalid or already sealed.')
        _digest(entry['sha256'])
        if sealed:
            _positive(entry['id'])
    require(proof['artifacts']['zip']['bytes'] == proof['build_result']['archive']['bytes']
            and proof['artifacts']['zip']['sha256'] == proof['build_result']['archive']['sha256'],
            'CI artifact provenance differs from the build result.')
    return names


def _write_json_new(path, value):
    with Path(path).open('x', encoding='ascii', newline='\n') as stream:
        json.dump(value, stream, ensure_ascii=True, sort_keys=True, indent=2)
        stream.write('\n')


def validate_provenance(proof):
    """Validate the complete sealed schema before a release accepts its evidence."""
    return _provenance(proof, sealed=True)


def stage_ci(build_result_path, output_dir, env, version):
    """Call only after the existing PostgreSQL fixture and final ZIP checks return."""
    report_path, output = Path(build_result_path), Path(output_dir)
    report = read_json(report_path)
    sha = _source(env.get('GITHUB_SHA'))
    names = artifact_names(_input_id(env.get('GITHUB_RUN_ID')), _input_id(env.get('GITHUB_RUN_ATTEMPT')))
    original_zip, original_checksum = report_path.parent / ZIP_NAME, report_path.parent / CHECKSUM_NAME
    _build_result(report, sha, version)
    require(Path(report['archive']['path']).resolve(strict=True) == original_zip.resolve(strict=True),
            'Build result ZIP path is outside its output directory.')
    validate_payload(original_zip, original_checksum, report, sha, version)
    sanitized = deepcopy(report)
    sanitized['archive']['path'] = ZIP_NAME
    proof = {
        'schema_version': 1, 'repository': env.get('GITHUB_REPOSITORY'),
        'repository_id': _input_id(env.get('GITHUB_REPOSITORY_ID')), 'source_revision': sha,
        'product_version': _version(version), 'event': env.get('GITHUB_EVENT_NAME'),
        'ref': env.get('GITHUB_REF'), 'run_id': _input_id(env.get('GITHUB_RUN_ID')),
        'run_attempt': _input_id(env.get('GITHUB_RUN_ATTEMPT')), 'build_result': sanitized,
        'artifacts': {
            key: {'name': names[key], 'release_name': release_name,
                  'bytes': _ordinary(path).st_size, 'sha256': sha256_file(path)}
            for key, release_name, path in (('zip', ZIP_NAME, original_zip),
                                            ('checksum', CHECKSUM_NAME, original_checksum))
        },
    }
    _provenance(proof)
    require(not output.exists() and not output.is_symlink() and output.parent.is_dir(),
            'CI release staging requires a new output directory with an existing parent.')
    output.mkdir()
    for key, original in (('zip', original_zip), ('checksum', original_checksum)):
        destination = output / names[key]
        with original.open('rb') as source, destination.open('xb') as target:
            shutil.copyfileobj(source, target, length=1024 * 1024)
        require(_ordinary(destination).st_size == proof['artifacts'][key]['bytes']
                and sha256_file(destination) == proof['artifacts'][key]['sha256'],
                'Staged artifact changed while copying; staging was preserved for inspection.')
    validate_payload(output / names['zip'], output / names['checksum'], sanitized, sha, version)
    provenance_path = output / names['provenance']
    _write_json_new(provenance_path, proof)
    return {'zip_path': str(output / names['zip']), 'checksum_path': str(output / names['checksum']),
            'provenance_path': str(provenance_path)}


def _action_digest(value):
    require(type(value) is str, 'Missing Actions artifact digest.')
    return _digest(value.removeprefix('sha256:').lower())


def seal_ci(provenance_path, zip_id, zip_digest, checksum_id, checksum_digest):
    """Bind immutable Actions IDs only after upload digests match the staged bytes."""
    path = Path(provenance_path)
    before = sha256_file(path)
    proof = read_json(path)
    names = _provenance(proof)
    require(path.name == names['provenance'], 'CI provenance filename does not match its run attempt.')
    identifiers = {'zip': _input_id(zip_id), 'checksum': _input_id(checksum_id)}
    require(identifiers['zip'] != identifiers['checksum'], 'Actions artifact IDs must be distinct.')
    digests = {'zip': _action_digest(zip_digest), 'checksum': _action_digest(checksum_digest)}
    for key in ('zip', 'checksum'):
        staged = path.parent / names[key]
        entry = proof['artifacts'][key]
        require(digests[key] == entry['sha256'] == sha256_file(staged)
                and _ordinary(staged).st_size == entry['bytes'],
                'Actions upload digest differs from the verified staged artifact.')
        entry['id'] = identifiers[key]
    validate_payload(path.parent / names['zip'], path.parent / names['checksum'], proof['build_result'],
                     proof['source_revision'], proof['product_version'])
    _provenance(proof, sealed=True)
    require(sha256_file(path) == before, 'CI provenance changed while sealing.')
    temporary = path.with_name(path.name + '.sealed')
    _write_json_new(temporary, proof)
    os.replace(temporary, path)
    return proof
