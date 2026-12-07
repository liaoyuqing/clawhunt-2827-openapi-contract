"""AC1: the deterministic contract layer - 50 schema-based cases per module.

The parameterisation only carries (module, index); the concrete request is
sampled from the operation's Hypothesis strategy inside the test body. This
keeps collection cheap and the per-module count exactly 50, and every case
asserts that the status code is documented and that the response matches the
schema.
"""
from __future__ import annotations

import pytest

from tests._contract import (
    CASES_PER_MODULE,
    MODULES,
    case_id,
    operation_plan,
    operations_by_module,
)

MODULE_MARKERS = {m: getattr(pytest.mark, m) for m in MODULES}

# Only (module, index) is parameterised -> nothing is generated at import time.
PLAN = [
    pytest.param(module, index, id=case_id(module, index), marks=MODULE_MARKERS[module])
    for module in MODULES
    for index in range(CASES_PER_MODULE)
]


@pytest.mark.contract
@pytest.mark.parametrize('module,index', PLAN)
def test_response_matches_documented_contract(module, index):
    operation, strategy, expected = operation_plan(module, index)
    case = strategy.example()          # one concrete request for this operation
    response = case.call()
    assert response.status_code in expected, (
        'undocumented status %s for %s; documented=%s'
        % (response.status_code, operation.label, sorted(expected))
    )
    try:
        case.validate_response(response)   # response must match the schema
    except Exception as exc:              # schemathesis raises FailureGroup
        pytest.fail(
            '%s case %d violated the OpenAPI contract: %s'
            % (operation.label, index, exc),
        )


def test_all_six_modules_covered():
    grouped = operations_by_module()
    assert sorted(grouped) == sorted(MODULES)
    for module, operations in grouped.items():
        assert operations, module + ' has no documented operation'


@pytest.mark.parametrize('module', MODULES)
def test_each_module_has_at_least_50_cases(module):
    plan = [item for item in PLAN if item.values[0] == module]
    assert len(plan) >= CASES_PER_MODULE, '%s has only %d cases' % (module, len(plan))
