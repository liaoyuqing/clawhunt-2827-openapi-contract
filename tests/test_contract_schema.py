"""AC1: schema-based contract checks for all six modules (>=50 cases each)."""
from __future__ import annotations

import pytest

from tests._contract import CASES_PER_MODULE, generate_cases, case_id

MODULE_MARKERS = {m: getattr(pytest.mark, m) for m in ['crm', 'sop', 'match', 'sales', 'mini', 'finance']}

_RAW = generate_cases()
CASES = [
    pytest.param(*item, id=case_id(item), marks=MODULE_MARKERS[item[0]])
    for item in _RAW
]


@pytest.mark.contract
@pytest.mark.parametrize('module,label,case,expected,index', CASES)
def test_response_matches_documented_contract(module, label, case, expected, index):
    response = case.call()
    assert response.status_code in expected, (
        'undocumented status %s for %s; documented=%s' % (response.status_code, label, sorted(expected))
    )
    try:
        case.validate_response(response)
    except Exception as exc:  # schemathesis raises FailureGroup on contract violation
        pytest.fail('%s case %d violated the OpenAPI contract: %s' % (label, index, exc))


def test_all_six_modules_covered():
    covered = sorted({item[0] for item in _RAW})
    assert covered == ['crm', 'finance', 'match', 'mini', 'sales', 'sop']


@pytest.mark.parametrize('module', ['crm', 'sop', 'match', 'sales', 'mini', 'finance'])
def test_each_module_has_at_least_50_cases(module):
    count = len([item for item in _RAW if item[0] == module])
    assert count >= CASES_PER_MODULE, '%s has only %d cases' % (module, count)
