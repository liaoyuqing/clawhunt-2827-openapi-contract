"""Produce AC2 / AC3 demonstration logs from the real checker (UTF-8)."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / 'contracts' / 'openapi'
LOGS = ROOT / 'evidence' / 'logs'
LOGS.mkdir(parents=True, exist_ok=True)
OASDIFF = os.environ.get('OASDIFF_BIN') or shutil.which('oasdiff')


def run_case(title, mutate_module, mutate):
    tmp = Path(tempfile.mkdtemp())
    head = tmp / 'head'
    shutil.copytree(BASE, head)
    target = head / (mutate_module + '.json')
    spec = json.loads(target.read_text(encoding='utf-8'))
    mutate(spec)
    target.write_text(json.dumps(spec, indent=2, ensure_ascii=False), encoding='utf-8')
    cmd = [sys.executable, str(ROOT / 'scripts' / 'check_breaking.py'), '--base', str(BASE), '--head', str(head)]
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', env={**os.environ, 'OASDIFF_BIN': OASDIFF})
    shown = ['python', 'scripts/check_breaking.py', '--base', 'contracts/openapi', '--head', '<candidate-dir>']
    lines = [title, '$ ' + ' '.join(shown), '(OASDIFF_BIN=<oasdiff 1.42.0>)', '', proc.stdout.strip(), '', 'STDERR: ' + proc.stderr.strip(), '', 'EXIT=' + str(proc.returncode)]
    return '\n'.join(lines), proc.returncode


def del_email(spec):
    user = spec['components']['schemas']['User']
    del user['properties']['email']
    user['required'].remove('email')


def add_optional(spec):
    spec['components']['schemas']['SalesOrder']['properties']['note'] = {'type': 'string'}


def main():
    text2, code2 = run_case('AC2: delete response field User.email from crm.json', 'crm', del_email)
    (LOGS / 'ac2-delete-field.txt').write_text(text2 + '\n', encoding='utf-8')
    text3, code3 = run_case('AC3: add optional response field SalesOrder.note to sales.json', 'sales', add_optional)
    (LOGS / 'ac3-add-optional.txt').write_text(text3 + '\n', encoding='utf-8')
    print('AC2 exit', code2)
    print('AC3 exit', code3)
    print(text2)
    print('-----')
    print(text3)


if __name__ == '__main__':
    main()
