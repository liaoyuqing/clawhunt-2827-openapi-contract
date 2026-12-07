"""AC1 companion: the 50 cases per module really cover every documented operation."""
from __future__ import annotations

from tests._contract import CASES_PER_MODULE, MODULES, all_operations, module_of

HTTP_METHODS = ('get', 'post', 'put', 'patch', 'delete')


def documented_operations():
    """Every operation declared in the OpenAPI document, grouped by module."""
    from app.main import app

    spec = app.openapi()
    grouped = {module: [] for module in MODULES}
    for path, item in spec['paths'].items():
        for method, _operation in item.items():
            if method not in HTTP_METHODS:
                continue
            module = path.strip('/').split('/')[0]
            if module in grouped:
                grouped[module].append(method.upper() + ' ' + path)
    return grouped


def test_every_documented_operation_has_generated_cases():
    grouped = documented_operations()
    for module, operations in grouped.items():
        assert operations, module + ' has no documented operation'
        labels = {label for _module, label, _case, _expected, _index in _cases_for(module)}
        missing = [op for op in operations if op not in labels]
        assert not missing, '%s operations never exercised: %s' % (module, missing)


def test_coverage_counts_match_the_documented_table():
    grouped = documented_operations()
    expected = {
        'crm': (5, 6),
        'sop': (3, 4),
        'match': (2, 3),
        'sales': (3, 4),
        'mini': (3, 3),
        'finance': (4, 4),
    }
    for module, (paths, operations) in expected.items():
        labels = grouped[module]
        assert len(labels) == operations, '%s: %d operations, expected %d' % (module, len(labels), operations)
        assert len({label.split(' ', 1)[1] for label in labels}) == paths
        count = len(_cases_for(module))
        assert count >= CASES_PER_MODULE, '%s has only %d cases' % (module, count)


def test_each_module_covers_all_operations_at_least_twice():
    grouped = documented_operations()
    for module, operations in grouped.items():
        counts = {}
        for _module, label, _case, _expected, _index in _cases_for(module):
            counts[label] = counts.get(label, 0) + 1
        for operation in operations:
            assert counts.get(operation, 0) >= 2, (
                '%s: operation %s exercised only %d time(s)'
                % (module, operation, counts.get(operation, 0)),
            )


def _cases_for(module):
    from tests.test_contract_schema import _RAW

    return [item for item in _RAW if item[0] == module]
