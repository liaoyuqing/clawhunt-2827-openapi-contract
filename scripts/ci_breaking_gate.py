"""CI breaking-change gate: base-branch baseline vs PR-branch candidate.

The two sides are materialised independently so the gate can never compare a
directory with itself::

    base  = git show <base-ref>:contracts/openapi/<module>.json   (git object, immune
            to any working-tree rewrite such as update_contracts.py)
    head  = the specification generated from the current working tree
            (update_contracts.py --out <tmp>), or a directory / git ref given explicitly

Usage (CI, pull request job)::

    git fetch --depth=1 origin "refs/heads/$BASE:refs/remotes/origin/$BASE"
    python scripts/ci_breaking_gate.py --base-ref origin/$BASE

Usage (local, git history vs an edited snapshot directory)::

    python scripts/ci_breaking_gate.py --base-ref HEAD~1 --candidate-dir <edited-dir>

Exit codes: 0 no breaking change, 1 breaking changes detected (diff list printed),
2 the gate could not run at all (missing baseline ref / missing oasdiff) -- fail closed.
"""
from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MODULES = ["crm", "sop", "match", "sales", "mini", "finance"]
SNAPSHOT_SUBDIR = Path("contracts") / "openapi"


def git(args, cwd):
    """Run git and return (returncode, stdout-bytes, stderr-text)."""
    proc = subprocess.run(["git", *args], cwd=str(cwd), capture_output=True)
    return proc.returncode, proc.stdout, (proc.stderr or b"").decode("utf-8", "replace").strip()


def repo_root(start):
    code, out, err = git(["rev-parse", "--show-toplevel"], start)
    if code != 0:
        raise SystemExit(f"not inside a git repository: {start} ({err})")
    return Path(out.decode("utf-8", "replace").strip())


def git_blob(repo, ref, path):
    """Return the raw bytes of <ref>:<path>, or None when that path is absent in the ref."""
    code, out, _err = git(["show", ref + ":" + path.as_posix()], repo)
    if code != 0:
        return None
    return out


def materialise_ref(repo, ref, dest, label):
    """Write every module snapshot that exists at <ref> into dest; report new modules."""
    dest.mkdir(parents=True, exist_ok=True)
    found = 0
    for module in MODULES:
        blob = git_blob(repo, ref, SNAPSHOT_SUBDIR / (module + ".json"))
        if blob is None:
            print(f"[NEW] {module}: no snapshot at {label} (treating the module as new)")
            continue
        (dest / (module + ".json")).write_bytes(blob)
        found += 1
    return found


def count_snapshots(directory):
    return sum(1 for module in MODULES if (directory / (module + ".json")).exists())


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Fail when the PR-branch specification breaks the base-branch baseline"
    )
    parser.add_argument("--base-ref", default=None, help="git rev holding the baseline (e.g. origin/main)")
    parser.add_argument("--base", default=None, help="pre-materialised baseline directory")
    parser.add_argument("--candidate-ref", default=None, help="git rev holding the candidate snapshots")
    parser.add_argument("--candidate-dir", default=None, help="pre-computed candidate directory")
    parser.add_argument("--repo", default=None, help="git repository path (default: this checkout)")
    parser.add_argument("--app", default="app.main:app", help="ASGI app used to regenerate the candidate")
    parser.add_argument("--oasdiff", default=None)
    args = parser.parse_args()

    if not args.base_ref and not args.base:
        raise SystemExit("one of --base-ref or --base is required")

    repo = Path(args.repo).resolve() if args.repo else repo_root(ROOT)
    workdir = Path(tempfile.mkdtemp(prefix="ci-breaking-gate-"))
    try:
        # ---- base side -------------------------------------------------------
        if args.base_ref:
            base_dir = workdir / "base"
            print("base side      : git " + args.base_ref + ":" + SNAPSHOT_SUBDIR.as_posix())
            if materialise_ref(repo, args.base_ref, base_dir, args.base_ref) == 0:
                print("ERROR: no baseline snapshot found at " + args.base_ref + "; refusing to pass.")
                return 2
        else:
            base_dir = Path(args.base).resolve()
            print("base side      : directory with " + str(count_snapshots(base_dir)) + " module(s)")
            if count_snapshots(base_dir) == 0:
                print("ERROR: baseline directory holds no module snapshot; refusing to pass.")
                return 2

        # ---- head side -------------------------------------------------------
        if args.candidate_dir:
            head_dir = Path(args.candidate_dir).resolve()
        elif args.candidate_ref:
            head_dir = workdir / "head-ref"
            if materialise_ref(repo, args.candidate_ref, head_dir, args.candidate_ref) == 0:
                print("ERROR: no candidate snapshot found at " + args.candidate_ref + ".")
                return 2
        else:
            head_dir = workdir / "head"
            head_dir.mkdir(parents=True, exist_ok=True)
            print("head side      : regenerated from " + args.app + " (working tree)")
            proc = subprocess.run(
                [sys.executable, str(ROOT / "scripts" / "update_contracts.py"),
                 "--app", args.app, "--out", str(head_dir)],
                cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8",
            )
            if proc.returncode != 0:
                print(proc.stdout + proc.stderr)
                print("ERROR: could not regenerate the candidate specification.")
                return 2
            for line in proc.stdout.strip().splitlines():
                if line.strip():
                    print("  " + line)

        # ---- compare ---------------------------------------------------------
        cmd = [sys.executable, str(ROOT / "scripts" / "check_breaking.py"),
               "--base", str(base_dir), "--head", str(head_dir)]
        if args.oasdiff:
            cmd += ["--oasdiff", args.oasdiff]
        proc = subprocess.run(cmd, cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8")
        sys.stdout.write(proc.stdout)
        sys.stderr.write(proc.stderr)
        return proc.returncode
    finally:
        shutil.rmtree(workdir, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
