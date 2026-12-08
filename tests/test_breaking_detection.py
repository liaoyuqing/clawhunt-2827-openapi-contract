"""AC2 / AC3: oasdiff based breaking-change detection wired into pytest."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
BASELINE = ROOT / 'contracts' / 'openapi'


def _oasdiff():
    explicit = os.environ.get('OASDIFF_BIN')
    if explicit and Path(explicit).exists():
        return explicit
    return shutil.which('oasdiff')


needs_oasdiff = pytest.mark.skipif(
    _oasdiff() is None,
    reason='oasdiff binary required; set OASDIFF_BIN or put oasdiff on PATH',
)


def _copy_baseline(tmp_path):
    head = tmp_path / 'head'
    shutil.copytree(BASELINE, head)
    return head


def _run_check(head):
    cmd = [
        sys.executable,
        str(ROOT / 'scripts' / 'check_breaking.py'),
        '--base', str(BASELINE),
        '--head', str(head),
        '--oasdiff', _oasdiff(),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8')
    return proc


def _rewrite(path, mutate):
    spec = json.loads(path.read_text(encoding='utf-8'))
    mutate(spec)
    path.write_text(json.dumps(spec, indent=2, ensure_ascii=False), encoding='utf-8')


@needs_oasdiff
def test_identical_baseline_passes(tmp_path):
    head = _copy_baseline(tmp_path)
    proc = _run_check(head)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert 'PASS' in proc.stdout


@needs_oasdiff
def test_removed_required_response_field_fails_and_lists_field(tmp_path):
    head = _copy_baseline(tmp_path)

    def remove_email(spec):
        user = spec['components']['schemas']['User']
        assert 'email' in user['properties']
        del user['properties']['email']
        user['required'].remove('email')

    _rewrite(head / 'crm.json', remove_email)
    proc = _run_check(head)
    assert proc.returncode == 1, proc.stdout + proc.stderr
    assert 'response-required-property-removed' in proc.stdout
    assert 'email' in proc.stdout


@needs_oasdiff
def test_added_optional_response_field_is_not_breaking(tmp_path):
    head = _copy_baseline(tmp_path)

    def add_note(spec):
        spec['components']['schemas']['SalesOrder']['properties']['note'] = {'type': 'string'}

    _rewrite(head / 'sales.json', add_note)
    proc = _run_check(head)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert 'PASS' in proc.stdout


@needs_oasdiff
def test_removed_endpoint_fails(tmp_path):
    head = _copy_baseline(tmp_path)

    def drop_orgs(spec):
        del spec['paths']['/crm/orgs']

    _rewrite(head / 'crm.json', drop_orgs)
    proc = _run_check(head)
    assert proc.returncode == 1, proc.stdout + proc.stderr
    assert 'api-path-removed' in proc.stdout


@needs_oasdiff
def test_new_required_request_field_fails(tmp_path):
    head = _copy_baseline(tmp_path)

    def add_required(spec):
        schema = spec['components']['schemas']['RoundingRequest']
        schema['properties']['note'] = {'type': 'string'}
        schema['required'] = sorted(set(schema.get('required', [])) | {'note'})

    _rewrite(head / 'finance.json', add_required)
    proc = _run_check(head)
    assert proc.returncode == 1, proc.stdout + proc.stderr
    assert 'new-required-request-property' in proc.stdout

@needs_oasdiff
def test_changed_response_field_type_fails_and_lists_field(tmp_path):
    """Third scope item: a response field whose type changes (string -> integer)."""
    head = _copy_baseline(tmp_path)

    def retype_title(spec):
        page = spec['components']['schemas']['MiniPage']
        assert page['properties']['title']['type'] == 'string'
        page['properties']['title']['type'] = 'integer'

    _rewrite(head / 'mini.json', retype_title)
    proc = _run_check(head)
    assert proc.returncode == 1, proc.stdout + proc.stderr
    assert 'response-property-type-changed' in proc.stdout
    assert 'title' in proc.stdout
    assert 'from `string` to `integer`' in proc.stdout
