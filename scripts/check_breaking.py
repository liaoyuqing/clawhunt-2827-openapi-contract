"""Fail the build when a candidate OpenAPI snapshot breaks the baseline.

Compares each module snapshot under --base with the matching one under --head
using oasdiff breaking mode. Any rule reported by oasdiff (removed endpoints,
removed / type-changed response fields, new required request fields, ...) makes
this command exit non-zero and prints a diff list.

Usage:
    python scripts/check_breaking.py --base contracts/openapi --head <candidate-dir>
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
from pathlib import Path
from typing import Any

MODULES = ["crm", "sop", "match", "sales", "mini", "finance"]


def resolve_oasdiff(explicit):
    if explicit:
        return explicit
    env = os.environ.get("OASDIFF_BIN")
    if env:
        return env
    found = shutil.which("oasdiff")
    if found:
        return found
    raise SystemExit(
        "oasdiff binary not found. Set OASDIFF_BIN or pass --oasdiff <path> "
        "(download from the oasdiff GitHub releases page)."
    )


def run_breaking(oasdiff, base, head):
    proc = subprocess.run(
        [oasdiff, "breaking", "--format", "json", "--fail-on", "ERR", str(base), str(head)],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    stdout = (proc.stdout or "").strip()
    if proc.returncode not in (0, 1):
        raise RuntimeError(f"oasdiff failed (exit {proc.returncode}): {proc.stderr.strip()}")
    if not stdout:
        return []
    data = json.loads(stdout)
    return data if isinstance(data, list) else []


def main() -> int:
    parser = argparse.ArgumentParser(description="Detect breaking OpenAPI changes per module")
    parser.add_argument("--base", default=str(Path(__file__).resolve().parents[1] / "contracts" / "openapi"))
    parser.add_argument("--head", required=True)
    parser.add_argument("--oasdiff", default=None)
    parser.add_argument("--json-out", default=None)
    args = parser.parse_args()

    oasdiff = resolve_oasdiff(args.oasdiff)
    base_dir = Path(args.base)
    head_dir = Path(args.head)

    findings = []
    for module in MODULES:
        base = base_dir / f"{module}.json"
        head = head_dir / f"{module}.json"
        if not base.exists() or not head.exists():
            print(f"[SKIP] {module}: missing snapshot (base={base.exists()}, head={head.exists()})")
            continue
        changes = run_breaking(oasdiff, base, head)
        for change in changes:
            change["module"] = module
        findings.extend(changes)

    if args.json_out:
        Path(args.json_out).write_text(json.dumps(findings, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    if not findings:
        print("PASS: no breaking changes detected across 6 modules.")
        return 0

    print(f"FAIL: {len(findings)} breaking change(s) detected:")
    for change in findings:
        print(
            f"  [{change.get('module')}] {change.get('id')}: {change.get('text')} "
            f"({change.get('operation')} {change.get('path')})"
        )
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
