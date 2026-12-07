"""Regenerate per-module OpenAPI snapshots from the test-environment service.

This is the only supported way to change the baseline stored in
contracts/openapi/. It reads the live schema of the fictional test service
(in-process ASGI export of app.main:app) and writes one snapshot file per
module. The snapshots are then committed in the pull request, which makes
every baseline change reviewable in the diff.

Usage:
    python scripts/update_contracts.py [--app app.main:app] [--out contracts/openapi]
"""
from __future__ import annotations

import argparse
import importlib
import json
import sys
from pathlib import Path
from typing import Any, Iterable

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

MODULES = ["crm", "sop", "match", "sales", "mini", "finance"]


def load_app(target: str):
    module_name, _, attr = target.partition(":")
    module = importlib.import_module(module_name)
    return getattr(module, attr)


def _iter_schema_refs(node: Any) -> Iterable[str]:
    if isinstance(node, dict):
        for key, value in node.items():
            if key == "$ref" and isinstance(value, str) and value.startswith("#/components/schemas/"):
                yield value.rsplit("/", 1)[-1]
            else:
                yield from _iter_schema_refs(value)
    elif isinstance(node, list):
        for item in node:
            yield from _iter_schema_refs(item)


def _prune_components(spec: dict[str, Any]) -> None:
    schemas = spec.get("components", {}).get("schemas", {})
    if not schemas:
        return
    needed: set[str] = set()
    frontier = list(_iter_schema_refs(spec.get("paths", {})))
    while frontier:
        name = frontier.pop()
        if name in needed or name not in schemas:
            continue
        needed.add(name)
        frontier.extend(_iter_schema_refs(schemas[name]))
    spec["components"]["schemas"] = {name: schemas[name] for name in sorted(needed)}


def split_modules(full: dict[str, Any]) -> dict[str, dict[str, Any]]:
    result: dict[str, dict[str, Any]] = {}
    for module in MODULES:
        prefix = "/" + module + "/"
        paths = {p: v for p, v in full.get("paths", {}).items() if p.startswith(prefix)}
        if not paths:
            raise SystemExit(f"no paths found for module {module!r}")
        spec = {
            "openapi": full.get("openapi", "3.1.0"),
            "info": {
                "title": f"{full.get('info', {}).get('title', 'backend')} [{module}]",
                "version": full.get("info", {}).get("version", "0.0.0"),
                "description": f"Generated snapshot for the {module} module. Do not edit by hand.",
            },
            "paths": paths,
            "components": json.loads(json.dumps(full.get("components", {}))),
        }
        _prune_components(spec)
        result[module] = spec
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description="Regenerate contracts/openapi snapshots")
    parser.add_argument("--app", default="app.main:app")
    parser.add_argument("--out", default=str(ROOT / "contracts" / "openapi"))
    args = parser.parse_args()

    app = load_app(args.app)
    full = app.openapi()
    modules = split_modules(full)
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    changed = []
    for module, spec in modules.items():
        path = out_dir / f"{module}.json"
        rendered = json.dumps(spec, indent=2, ensure_ascii=False) + "\n"
        previous = path.read_text(encoding="utf-8") if path.exists() else None
        path.write_text(rendered, encoding="utf-8")
        status = "unchanged" if previous == rendered else ("updated" if previous else "created")
        changed.append((module, status, len(spec["paths"])))
        try:
            shown = path.relative_to(ROOT)
        except ValueError:
            shown = path.name
        print(f"{module:8s} {status:9s} paths={len(spec['paths'])} -> {shown}")

    total = sum(item[2] for item in changed)
    print(f"\n{len(changed)} module snapshots, {total} path entries total")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
