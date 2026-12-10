"""Windows fixture preflight; live provisioning is exercised by portable CI."""
from __future__ import annotations

import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
WRAPPER = ROOT / 'scripts' / 'verify_studio_windows_postgres.ps1'
PWSH = shutil.which('pwsh')


@unittest.skipUnless(os.name == 'nt' and PWSH, 'Windows PowerShell fixture checks run in Windows CI')
class WindowsPostgresFixtureTests(unittest.TestCase):
    def invoke(self, output, temporary):
        environment = {key: value for key, value in os.environ.items()
                       if key.upper() not in ('PGBIN', 'JAVA_HOME', 'RUNNER_TEMP')}
        environment['RUNNER_TEMP'] = str(temporary)
        return subprocess.run([PWSH, '-NoProfile', '-NonInteractive', '-File', str(WRAPPER),
                               '-OutputDirectory', str(output)], cwd=ROOT, env=environment,
                              capture_output=True, text=True, errors='replace', timeout=30)

    def test_wrapper_parses_and_keeps_existing_output_before_prerequisite_work(self):
        environment = {**os.environ, 'DBNAVI_FIXTURE_SCRIPT': str(WRAPPER)}
        parse = subprocess.run(
            [PWSH, '-NoProfile', '-NonInteractive', '-Command',
             "$ErrorActionPreference='Stop'; $tokens=$null; $errors=$null; "
             "[Management.Automation.Language.Parser]::ParseFile($env:DBNAVI_FIXTURE_SCRIPT,[ref]$tokens,[ref]$errors) | Out-Null; "
             "if ($errors.Count -gt 0) { exit 1 }; exit 0"],
            cwd=ROOT, env=environment, capture_output=True, text=True, errors='replace', timeout=30)
        self.assertEqual(parse.returncode, 0, parse.stdout + parse.stderr)
        with tempfile.TemporaryDirectory(prefix='studio pg fixture ') as temporary:
            directory = Path(temporary)
            output = directory / 'existing output'
            output.mkdir()
            marker = output / 'operator.txt'
            marker.write_bytes(b'preserve original bytes')
            result = self.invoke(output, directory)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn('The portable output directory must be new.', result.stderr)
            self.assertEqual(marker.read_bytes(), b'preserve original bytes')
            self.assertEqual(sorted(path.relative_to(directory).as_posix() for path in directory.rglob('*')),
                             ['existing output', 'existing output/operator.txt'])

    def test_missing_prerequisites_never_allocate_fixture_or_output(self):
        with tempfile.TemporaryDirectory(prefix='studio pg fixture ') as temporary:
            directory = Path(temporary)
            result = self.invoke(directory / 'not created', directory)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn('External PostgreSQL binaries and Java 21 are required.', result.stderr)
            self.assertEqual(list(directory.iterdir()), [])


if __name__ == '__main__':
    unittest.main()
