"""Requirement: contract checks only ever talk to the test environment."""
from __future__ import annotations

import re
from pathlib import Path

from tests._contract import all_operations

ROOT = Path(__file__).resolve().parents[1]

# Any absolute http(s) host in the request path or the committed snapshots is a red flag.
HOST = re.compile(r'https?://[a-z0-9.-]+\.[a-z]{2,}', re.I)
# The only tolerated absolute URL is the CI tool download for oasdiff.
ALLOWED = re.compile(r'github\.com/oasdiff/oasdiff', re.I)


def test_all_operations_target_in_process_test_host():
    ops = all_operations()
    assert ops
    for op in ops:
        base_url = (op.base_url or '').strip()
        # In-process ASGI transport uses a relative base ('/' or empty); never an external host.
        assert not base_url.lower().startswith(('http://', 'https://')), 'unexpected external base_url: %r' % base_url
        assert base_url in ('', '/', 'testserver', 'http://testserver'), 'unexpected base_url: %r' % base_url


def test_snapshots_contain_no_external_urls():
    offenders = []
    for path in (ROOT / 'contracts').glob('**/*.json'):
        for match in HOST.findall(path.read_text(encoding='utf-8')):
            offenders.append((str(path.relative_to(ROOT)), match))
    assert not offenders, 'external URL in committed snapshot: %s' % offenders


def test_app_source_has_no_production_host():
    offenders = []
    for path in list((ROOT / 'app').glob('**/*.py')) + list((ROOT / 'scripts').glob('*.py')):
        for match in HOST.findall(path.read_text(encoding='utf-8')):
            if ALLOWED.search(path.read_text(encoding='utf-8') + ' ' + match) and 'github.com/oasdiff/oasdiff' in path.read_text(encoding='utf-8'):
                continue
            offenders.append((str(path.relative_to(ROOT)), match))
    assert not offenders, 'production-looking host found: %s' % offenders


def test_runner_defaults_to_local_test_app_only():
    source = (ROOT / 'scripts' / 'update_contracts.py').read_text(encoding='utf-8')
    assert 'app.main:app' in source
    assert 'http://' not in source and 'https://' not in source
