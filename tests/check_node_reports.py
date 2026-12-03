"""Run the CLI against genuine Node test-runner reports from synthetic tests."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

root = Path(__file__).resolve().parents[1]
fixture = root / 'tests' / 'fixtures' / 'node-cases.mjs'

with tempfile.TemporaryDirectory() as tmp:
    directory = Path(tmp)
    before, after = (directory / name for name in ('before.xml', 'after.xml'))
    for path, flag in ((before, '0'), (after, '1')):
        with path.open('wb') as stream:
            subprocess.run(['node', '--test', '--test-reporter=junit', str(fixture)], cwd=root,
                           env={**os.environ, 'SYNTHETIC_JUNIT_AFTER': flag}, stdout=stream, check=True)
    result = subprocess.run([sys.executable, '-I', str(root / 'junit_coverage_diff.py'), 'diff',
                             '--before', str(before), '--after', str(after), '--json'],
                            cwd=root, capture_output=True, text=True)
    assert result.returncode == 1, result.stderr
    report = json.loads(result.stdout)
    assert report['before_cases'] == report['after_cases'] == 3
    assert report['lost_execution_records'] == 2
    cases = {entry['name']: entry for entry in report['changes']}
    assert cases['confirms an order']['after']['skipped'] == 1
    assert sum(cases['applies a coupon']['after'].values()) == 0

print('Two green Node runs had the same report size and two lost case records.')
