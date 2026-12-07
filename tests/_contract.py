"""Shared helpers for the deterministic contract layer.

The schema is built once per session (lazily, on first use) and the per-module
case plan is a *plan*, not a list of pre-generated requests: parametrize only
receives (module, index), and the concrete request is sampled inside the test
body. That keeps the collected test count stable (50 per module) and avoids
doing any work at import time.
"""
from __future__ import annotations

from pathlib import Path

import schemathesis

from app.main import app

ROOT = Path(__file__).resolve().parents[1]
MODULES = ['crm', 'sop', 'match', 'sales', 'mini', 'finance']
CASES_PER_MODULE = 50
HTTP_METHODS = ('get', 'post', 'put', 'patch', 'delete')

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


def case_id(module: str, index: int):
    return module + '::case-' + str(index).zfill(2)
