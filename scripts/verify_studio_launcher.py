"""Run the new launcher/runtime path with an actual disposable Tk display."""
from __future__ import annotations

import json
from pathlib import Path
import tempfile

from dbnavi.studio_runtime_check import CHECKS, check_runtime


def main():
    with tempfile.TemporaryDirectory(prefix='dbnavi-launcher-verify-') as temporary:
        report = Path(temporary) / 'runtime.json'
        code = check_runtime(report)
        result = json.loads(report.read_text(encoding='utf-8')) if report.exists() else {}
        if code != 0 or result.get('status') != 'passed' or result.get('checks') != list(CHECKS):
            raise AssertionError('Studio launcher/runtime smoke failed: ' + json.dumps(result))
        print('PASS actual Tk Studio launcher create/open, SQLite-only manager, read, SQL files, CSV, keyboard navigation and 100/125/150% scaled layout runtime check')


if __name__ == '__main__':
    main()
