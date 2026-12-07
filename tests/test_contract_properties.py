"""Property layer: real Hypothesis property tests, one per documented operation.

Unlike the deterministic contract layer (a fixed 50 cases per module), this
layer drives each operation with `@given(case=op.as_strategy())` so that
Hypothesis explores many input combinations of the same operation and shrinks
any counter-example it finds. Every generated request must still satisfy the
documented status codes and the response schema.

`op.as_strategy()` returns a `hypothesis.strategies.SearchStrategy` (the
concrete class is `hypothesis.strategies._internal.lazy.LazyStrategy`, a
SearchStrategy subclass); `@given` therefore accepts it directly. The
version, MRO and `hasattr(strategy, 'example')` evidence is recorded in
`evidence/logs/api-provenance.txt`.

This layer is marked `contract_property` and is deliberately excluded from the
per-module JUnit report so that the AC1 counts stay at 50 per module; it does
run as part of the full `pytest` suite.
"""
from __future__ import annotations

import pytest
from hypothesis import HealthCheck, given, settings

from tests._contract import documented_statuses, operations_by_module

MAX_EXAMPLES = 50


def _make_property_test(module: str, operation):
    """Build one Hypothesis property test for a single operation."""
    expected = documented_statuses().get(operation.label, set())

    @pytest.mark.contract_property
    @settings(max_examples=MAX_EXAMPLES, deadline=None, suppress_health_check=list(HealthCheck))
    @given(case=operation.as_strategy())
    def test_property(case):
        response = case.call()
        assert response.status_code in expected, (
            'undocumented status %s for %s; documented=%s'
            % (response.status_code, operation.label, sorted(expected))
        )
        try:
            case.validate_response(response)   # response must match the schema
        except Exception as exc:              # schemathesis raises FailureGroup
            pytest.fail(
                '%s violated the OpenAPI contract: %s' % (operation.label, exc),
            )

    test_property.__name__ = 'test_property_' + operation.label.replace(' ', '_').replace('/', '_').replace('{', '').replace('}', '')
    test_property.__doc__ = 'Property test for ' + operation.label
    return test_property


def _register_properties():
    """Create and register one property test per documented operation."""
    for module, operations in operations_by_module().items():
        for operation in operations:
            test = _make_property_test(module, operation)
            globals()[test.__name__] = test


_register_properties()
