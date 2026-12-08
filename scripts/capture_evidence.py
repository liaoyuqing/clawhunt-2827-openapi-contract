"""Capture reproducible evidence: snapshots, per-module JUnit, full pytest log."""
from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LOGS = ROOT / 'evidence' / 'logs'
JUNIT = ROOT / 'evidence' / 'junit'
LOGS.mkdir(parents=True, exist_ok=True)
JUNIT.mkdir(parents=True, exist_ok=True)
ENV = dict(os.environ, PYTHONUTF8='1', PYTHONIOENCODING='utf-8')
NL = chr(10)
BACKSLASH = chr(92)


def sanitize(text: str) -> str:
    """Remove machine-specific absolute paths and interpreter locations from output."""
    text = text.replace(str(sys.executable), 'python')
    text = text.replace(str(ROOT) + os.sep, '')
    text = text.replace(str(ROOT), '.')
    drive = '[A-Za-z]:' + re.escape(BACKSLASH) + r'[^\s' + BACKSLASH + r'n]*'
    return re.sub(drive, '<path>', text)


def run(name, cmd):
    proc = subprocess.run(cmd, cwd=str(ROOT), env=ENV, capture_output=True, text=True, encoding='utf-8')
    shown = ' '.join(['python'] + list(cmd[1:]))
    parts = ['$ ' + shown, '', sanitize(proc.stdout)]
    if proc.stderr.strip():
        parts += ['', 'STDERR:', sanitize(proc.stderr)]
    parts += ['', 'EXIT=' + str(proc.returncode), '']
    (LOGS / name).write_text(NL.join(parts), encoding='utf-8')
    print(name, '-> exit', proc.returncode)
    return proc.returncode


def main():
    run('case-distinctness.txt', [sys.executable, '-m', 'pytest', 'tests/test_case_distinctness.py', '-q', '-p', 'no:cacheprovider', '-s'])
    run('network-isolation.txt', [sys.executable, 'scripts/record_network_isolation.py'])
    run('api-provenance.txt', [sys.executable, 'scripts/record_api_provenance.py'])
    run('oasdiff-provenance.txt', [sys.executable, 'scripts/record_oasdiff_provenance.py'])
    run('hypothesis-properties.txt', [sys.executable, '-m', 'pytest', '-m', 'contract_property', '-p', 'no:cacheprovider', '-q'])
    run('demo-breaking.txt', [sys.executable, 'scripts/demo_breaking.py'])
    run('ci-gate.txt', [sys.executable, 'scripts/demo_gate.py'])
    run('fresh-venv.txt', [sys.executable, 'scripts/record_fresh_venv.py'])
    run('update-contracts.txt', [sys.executable, 'scripts/update_contracts.py'])
    run('per-module-junit.txt', [sys.executable, 'scripts/run_contract_tests.py'])
    run('full-pytest.txt', [sys.executable, '-m', 'pytest', '-p', 'no:cacheprovider', '-q', '--junitxml=evidence/junit/junit-all.xml'])
    return 0


if __name__ == '__main__':
    raise SystemExit(main())