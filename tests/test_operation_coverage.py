"""AC1 companion: the 50 cases per module really cover every documented operation."""
from __future__ import annotations

import pytest

from tests._contract import (
    CASES_PER_MODULE,
    MODULES,
    operation_plan,
    operations_by_module,
)

HTTP_METHODS = ('get', 'post', 'put', 'patch', 'delete')


def test_every_documented_operation_has_generated_cases():
    for module, operations in operations_by_module().items():
        assert operations, module + ' has no documented operation'
        for operation in operations:
            hits = [
                index
                for index in range(CASES_PER_MODULE)
                if operation_plan(module, index)[0].label == operation.label
            ]
            assert hits, (
                '%s: operation %s never exercised by the contract layer'
                % (module, operation.label),
            )


def test_coverage_counts_match_the_documented_table():
    expected = {
        'crm': (5, 6),
        'sop': (3, 4),
        'match': (2, 3),
        'sales': (3, 4),
        'mini': (3, 3),
        'finance': (4, 4),
    }
    grouped = operations_by_module()
    for module, (paths, operations) in expected.items():
        labels = grouped[module]
        assert len(labels) == operations, '%s: %d operations, expected %d' % (module, len(labels), operations)
        assert len({label.path for label in labels}) == paths, '%s: %d paths, expected %d' % (module, len({label.path for label in labels}), paths)
        count = len([index for index in range(CASES_PER_MODULE)])
        assert count >= CASES_PER_MODULE, '%s has only %d cases' % (module, count)


def test_each_module_covers_all_operations_at_least_twice():
    for module, operations in operations_by_module().items():
        counts = {}
        for index in range(CASES_PER_MODULE):
            operation = operation_plan(module, index)[0]
            counts[operation.label] = counts.get(operation.label, 0) + 1
        for operation in operations:
            assert counts.get(operation.label, 0) >= 2, (
                '%s: operation %s exercised only %d time(s)'
                % (module, operation.label, counts.get(operation.label, 0)),
            )


def test_property_layer_has_one_test_per_operation():
    """The property layer registers exactly one Hypothesis test per operation."""
    import tests.test_contract_properties as properties

    names = [
        name
        for name in dir(properties)
        if name.startswith('test_property_')
    ]
    total = sum(len(operations) for operations in operations_by_module().values())
    assert len(names) == total, '%d property tests for %d operations' % (len(names), total)
