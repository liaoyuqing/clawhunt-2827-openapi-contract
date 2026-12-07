"""Shared helpers: load the app schema once and pre-generate contract cases."""
from __future__ import annotations

import json
from pathlib import Path

import schemathesis

from app.main import app

ROOT = Path(__file__).resolve().parents[1]
MODULES = ['crm', 'sop', 'match', 'sales', 'mini', 'finance']
CASES_PER_MODULE = 50
HTTP_METHODS = ('get', 'post', 'put', 'patch', 'delete')

_schema = schemathesis.openapi.from_dict(app.openapi())
_schema.app = app


def all_operations():
    return [op.ok() for op in _schema.get_all_operations()]


def module_of(operation):
    return operation.path.strip('/').split('/')[0]


def documented_statuses():
    spec = app.openapi()
    out = {}
    for path, item in spec['paths'].items():
        for method, operation in item.items():
            if method not in HTTP_METHODS:
                continue
            key = method.upper() + ' ' + path
            out[key] = {int(code) for code in operation.get('responses', {}) if code.isdigit()}
    return out


def generate_cases():
    statuses = documented_statuses()
    grouped = {m: [] for m in MODULES}
    for operation in all_operations():
        module = module_of(operation)
        if module in grouped:
            grouped[module].append(operation)
    cases = []
    for module in MODULES:
        operations = grouped[module]
        if not operations:
            continue
        strategies = [(op, op.as_strategy()) for op in operations]
        for index in range(CASES_PER_MODULE):
            operation, strategy = strategies[index % len(strategies)]
            case = strategy.example()
            expected = statuses.get(operation.label, set())
            cases.append((module, operation.label, case, expected, index))
    return cases


def case_id(item):
    module, label, _case, _expected, index = item
    return module + '::' + label.replace(' ', '_').replace('/', '_') + '::case-' + str(index).zfill(2)
