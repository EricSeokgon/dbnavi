"""Keep GitHub source, package, CLI, and protocol version labels in sync."""
import re
import subprocess
import sys
import tomllib
import unittest
from pathlib import Path
from dbnavi import __version__, display_version
from dbnavi.core import VERSION as SPEC_VERSION

ROOT = Path(__file__).resolve().parents[1]

class VersionTests(unittest.TestCase):
    def test_version_consistency(self):
        label = (ROOT / 'VERSION').read_text(encoding='utf-8').strip()
        self.assertEqual(label, display_version())
        self.assertRegex(label, r'^\d+\.\d+\.\d+(?:-(?:alpha|beta|rc)\.\d+)?$')
        project = tomllib.loads((ROOT / 'pyproject.toml').read_text(encoding='utf-8'))
        self.assertEqual(project['project']['version'], __version__)
        for filename in ['README.md', 'README.ko.md']:
            doc = (ROOT / filename).read_text(encoding='utf-8')
            self.assertIn('Source version: `v' + label + '`', doc)
            self.assertIn('Specification: `' + SPEC_VERSION + '`', doc)
        self.assertIn('## [' + label + ']', (ROOT / 'CHANGELOG.md').read_text(encoding='utf-8'))

    def test_cli_version_without_database(self):
        p = subprocess.run([sys.executable, '-m', 'dbnavi', '--version'], cwd=ROOT,
                           capture_output=True, text=True, timeout=10)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(p.stdout.strip(), f'DBNavi v{display_version()} (spec {SPEC_VERSION})')
