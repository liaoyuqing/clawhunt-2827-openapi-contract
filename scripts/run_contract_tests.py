"""Generate one JUnit XML per module plus a combined report (AC1 evidence).

The per-module report covers the deterministic contract layer only: the
property layer is marked `contract_property` and is excluded here so the
per-module counts stay exactly 50. The property layer runs in the full suite.

Usage:
    python scripts/run_contract_tests.py            # writes evidence/junit/<module>.xml
"""
from __future__ import annotations

from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
MODULES = ['crm', 'sop', 'match', 'sales', 'mini', 'finance']


def main() -> int:
    out = ROOT / 'evidence' / 'junit'
    out.mkdir(parents=True, exist_ok=True)
    failures = 0
    for module in MODULES:
        target = out / (module + '.xml')
        args = [
            'tests/test_contract_schema.py',
            # one -m expression: this module's cases, excluding the property layer
            '-m', module + ' and not contract_property',
            '-p', 'no:cacheprovider',
            '-q',
            '--junitxml=' + str(target),
        ]
        print('=== ' + module + ' ===')
        code = pytest.main(args)
        if code != 0:
            failures += 1
        try:
            shown = target.relative_to(ROOT)
        except ValueError:
            shown = target.name
        print(module + ' -> ' + str(shown))
    return 1 if failures else 0


if __name__ == '__main__':
    raise SystemExit(main())
