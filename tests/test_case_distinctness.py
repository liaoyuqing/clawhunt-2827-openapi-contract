"""AC1 companion: the 50 cases of a module are mutually distinct where possible.

Each planned case is fingerprinted (method + path + query + body, canonical
JSON) and the number of distinct fingerprints is asserted against the ceiling
the schema allows: an operation that declares no parameter and no request body
can only ever produce one concrete request, so the achievable maximum is

    sum over modules of (cases targeting operations that take an input)
        + (number of operations without any input)

The measured counts are printed so the log records cases=N distinct=M.
"""
from __future__ import annotations

import pytest

from tests._contract import (
    CASES_PER_MODULE,
    MODULES,
    fingerprint,
    operation_has_input,
    operation_plan,
    operations_by_module,
    plan_case,
)


def _expected_max(module: str) -> int:
    """The largest number of distinct requests the schema allows for a module."""
    operations = operations_by_module()[module]
    with_input = 0
    without_input = 0
    for operation in operations:
        if operation_has_input(operation):
            with_input += sum(
                1
                for index in range(CASES_PER_MODULE)
                if operation_plan(module, index)[0].label == operation.label
            )
        else:
            without_input += 1
    return with_input + without_input


@pytest.mark.parametrize('module', MODULES)
def test_cases_of_a_module_are_mutually_distinct(module):
    fingerprints = []
    for index in range(CASES_PER_MODULE):
        case, _operation, _expected = plan_case(module, index)
        fingerprints.append(fingerprint(case))
    distinct = len(set(fingerprints))
    ceiling = _expected_max(module)
    print('cases=%d distinct=%d max_possible=%d' % (len(fingerprints), distinct, ceiling))
    assert distinct == ceiling, (
        '%s: %d distinct requests but the schema allows at most %d'
        % (module, distinct, ceiling),
    )


def test_distinctness_totals():
    total_cases = 0
    total_distinct = 0
    for module in MODULES:
        fingerprints = []
        for index in range(CASES_PER_MODULE):
            case, _operation, _expected = plan_case(module, index)
            fingerprints.append(fingerprint(case))
        total_cases += len(fingerprints)
        total_distinct += len(set(fingerprints))
    ceiling = sum(_expected_max(module) for module in MODULES)
    print('TOTAL cases=%d distinct=%d max_possible=%d' % (total_cases, total_distinct, ceiling))
    assert total_distinct == ceiling
