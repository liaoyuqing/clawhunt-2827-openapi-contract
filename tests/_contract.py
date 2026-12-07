"""Shared helpers for the deterministic contract layer.

The schema is built once per session (lazily, on first use) and the per-module
case plan is a *plan*, not a list of pre-generated requests: parametrize only
receives (module, index), and the concrete request is sampled inside the test
body. That keeps the collected test count stable (50 per module) and avoids
doing any work at import time.
"""
from __future__ import annotations

import json
from pathlib import Path

import schemathesis

from app.main import app

ROOT = Path(__file__).resolve().parents[1]
MODULES = ['crm', 'sop', 'match', 'sales', 'mini', 'finance']
CASES_PER_MODULE = 50
HTTP_METHODS = ('get', 'post', 'put', 'patch', 'delete')
MAX_DISTINCT_ATTEMPTS = 40

_schema = None
_operations = None
_statuses = None


def schema():
    """Build (once per session) the Schemathesis schema bound to the in-process app."""
    global _schema
    if _schema is None:
        _schema = schemathesis.openapi.from_dict(app.openapi())
        _schema.app = app          # in-process ASGI transport, no network
    return _schema


def all_operations():
    """Every operation of the schema, as Schemathesis APIOperation objects."""
    global _operations
    if _operations is None:
        _operations = [op.ok() for op in schema().get_all_operations()]
    return _operations


def module_of(operation):
    return operation.path.strip('/').split('/')[0]


def documented_statuses():
    """Map 'METHOD /path' -> the set of status codes the document declares."""
    global _statuses
    if _statuses is None:
        spec = app.openapi()
        out = {}
        for path, item in spec['paths'].items():
            for method, operation in item.items():
                if method not in HTTP_METHODS:
                    continue
                key = method.upper() + ' ' + path
                out[key] = {int(code) for code in operation.get('responses', {}) if code.isdigit()}
        _statuses = out
    return _statuses


def operations_by_module():
    """Group the documented operations per module, in document order."""
    grouped = {module: [] for module in MODULES}
    for operation in all_operations():
        module = module_of(operation)
        if module in grouped:
            grouped[module].append(operation)
    return grouped


def operation_plan(module: str, index: int):
    """Return (operation, strategy, expected_statuses) for one planned case.

    The rotation over the module's operations is deterministic: case `index`
    always targets operation `index % len(operations)`. The concrete request is
    sampled by the caller, so nothing is generated at import time.
    """
    operations = operations_by_module()[module]
    if not operations:
        raise AssertionError('module ' + module + ' has no documented operation')
    operation = operations[index % len(operations)]
    expected = documented_statuses().get(operation.label, set())
    return operation, operation.as_strategy(), expected


def _normalise(value):
    if isinstance(value, dict):
        return {key: _normalise(value[key]) for key in sorted(value)}
    if isinstance(value, (list, tuple)):
        return [_normalise(item) for item in value]
    if isinstance(value, bytes):
        return value.decode('utf-8', 'replace')
    return str(value)


def fingerprint(case) -> str:
    """Canonical identity of a concrete request (method, path, query, body)."""
    return json.dumps(
        {
            'method': case.method,
            'path': case.formatted_path,
            'query': _normalise(case.query),
            'body': _normalise(case.body),
        },
        sort_keys=True,
        ensure_ascii=False,
    )


def sample_distinct(strategy, seen: set) -> tuple:
    """Sample a request whose fingerprint is not yet in `seen`.

    Operations without any input parameter can only ever produce one request,
    so after a bounded number of attempts the last sample is returned as-is.
    """
    case = None
    for _ in range(MAX_DISTINCT_ATTEMPTS):
        candidate = strategy.example()
        if case is None:
            case = candidate
        if fingerprint(candidate) not in seen:
            seen.add(fingerprint(candidate))
            return candidate, True
    return case, False


def operation_has_input(operation) -> bool:
    """True when the operation declares a parameter or a request body.

    An operation without any input can only ever produce one concrete request,
    so its cases are necessarily identical.
    """
    item = app.openapi()['paths'][operation.path][operation.method.lower()]
    if item.get('parameters'):
        return True
    if item.get('requestBody'):
        return True
    return False


_sampled = {}
_seen = {}


def plan_case(module: str, index: int):
    """Return (case, operation, expected_statuses) for one planned case.

    The request is sampled here, inside the test body, and is stable for a given
    (module, index): re-running the same test reuses the same request instead
    of drawing a new one. Operations that accept input are sampled until a
    request not yet seen for that operation is produced, so the 50 cases of a
    module are as mutually distinct as the schema allows.
    """
    operation, strategy, expected = operation_plan(module, index)
    key = (module, index)
    if key in _sampled:
        return _sampled[key], operation, expected
    seen = _seen.setdefault((module, operation.label), set())
    if operation_has_input(operation):
        case, distinct = sample_distinct(strategy, seen)
        if not distinct:
            seen.add(fingerprint(case))
    else:
        case = strategy.example()
        seen.add(fingerprint(case))
    _sampled[key] = case
    return case, operation, expected


def case_id(module: str, index: int):
    return module + '::case-' + str(index).zfill(2)
