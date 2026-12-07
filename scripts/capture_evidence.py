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


def sanitize(text: str) -> str:
    text = text.replace(str(sys.executable), 'python')
    text = text.replace(str(ROOT) + os.sep, '')
    text = re.sub(r'[A-Za-z]:\\[^\s\n]*?2827\\', '', text)
    text = text.replace(str(ROOT), '.')
    return text


def run(name, cmd):
    proc = subprocess.run(cmd, cwd=str(ROOT), env=ENV, capture_output=True, text=True, encoding='utf-8')
    shown = ' '.join(['python'] + [c for c in cmd[1:]])
    body = '$ ' + shown + '\n\n' + sanitize(proc.stdout) + ('\nSTDERR:\n' + sanitize(proc.stderr) if proc.stderr.strip() else '') + '\n\nEXIT=' + str(proc.returncode) + '\n'
    (LOGS / name).write_text(body, encoding='utf-8')
    print(name, '-> exit', proc.returncode)
    return proc.returncode


def main():
    run('demo-breaking.txt', [sys.executable, 'scripts/demo_breaking.py'])
    run('update-contracts.txt', [sys.executable, 'scripts/update_contracts.py'])
    run('per-module-junit.txt', [sys.executable, 'scripts/run_contract_tests.py'])
    run('full-pytest.txt', [sys.executable, '-m', 'pytest', '-p', 'no:cacheprovider', '-q', '--junitxml=evidence/junit/junit-all.xml'])
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
