"""Record verifiable API provenance for the strategy objects (evidence)."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import hypothesis
import schemathesis

from tests._contract import operations_by_module


def main() -> int:
    lines = []
    lines.append('schemathesis version : ' + schemathesis.__version__)
    lines.append('hypothesis version   : ' + hypothesis.__version__)
    lines.append('')

    operations = [op for ops in operations_by_module().values() for op in ops]
    lines.append('documented operations: ' + str(len(operations)))
    lines.append('')

    for operation in operations[:3]:
        strategy = operation.as_strategy()
        lines.append('operation : ' + operation.label)
        lines.append('  type(strategy)          : ' + str(type(strategy)))
        lines.append('  type(strategy).__module__: ' + type(strategy).__module__)
        lines.append('  type(strategy).__mro__   : ' + str([c.__name__ for c in type(strategy).__mro__]))
        lines.append('  isinstance SearchStrategy: ' + str(isinstance(strategy, hypothesis.strategies.SearchStrategy)))
        lines.append('  hasattr(strategy, \'example\'): ' + str(hasattr(strategy, 'example')))
        lines.append('  callable(strategy.example): ' + str(callable(getattr(strategy, 'example', None))))
        lines.append('')

    # how many distinct examples Hypothesis explores for one parameterised operation
    from hypothesis import HealthCheck, given, settings

    target = next(op for op in operations if '{' in op.path)
    seen = []

    @settings(max_examples=50, deadline=None, suppress_health_check=list(HealthCheck))
    @given(case=target.as_strategy())
    def collect(case):
        seen.append(case.formatted_path)

    collect()
    lines.append('hypothesis exploration on ' + target.label + ':')
    lines.append('  examples generated : ' + str(len(seen)))
    lines.append('  distinct paths     : ' + str(len(set(seen))))
    lines.append('  sample             : ' + ', '.join(seen[:2]))
    lines.append('')
    lines.append('conclusion: op.as_strategy() returns a hypothesis.strategies.SearchStrategy;')
    lines.append('            .example() is its public method; @given accepts the strategy directly.')

    text = chr(10).join(lines) + chr(10)
    (ROOT / 'evidence' / 'logs').mkdir(parents=True, exist_ok=True)
    (ROOT / 'evidence' / 'logs' / 'api-provenance.txt').write_text(text, encoding='utf-8')
    print(text)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
