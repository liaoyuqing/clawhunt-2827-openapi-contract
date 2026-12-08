"""Local, GitHub-free reproduction of the CI breaking-change gate.

It builds a throw-away git repository from this checkout, commits the committed
snapshots as the *baseline*, then plays the exact scenario from the review:
a pull request that deletes a response field **and** regenerates the snapshots
in the same commit.

For that scenario both gates are executed side by side::

    OLD  check_breaking.py --base contracts/openapi --head contracts/openapi
         -> passes, because "Verify committed snapshots" has just rewritten that
            directory; the gate is comparing a directory with itself.
    NEW  ci_breaking_gate.py --base-ref <baseline-commit>
         -> fails and lists the removed field, because the baseline is read out
            of the git object of the base commit.

Run:  python scripts/demo_gate.py
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MODULES = ["crm", "sop", "match", "sales", "mini", "finance"]
IGNORE = {".git", ".hypothesis", "__pycache__", "_tools", "evidence-tmp"}


def run(cmd, cwd, env=None):
    merged = dict(os.environ)
    merged.update({"PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"})
    if env:
        merged.update(env)
    proc = subprocess.run([str(c) for c in cmd], cwd=str(cwd), capture_output=True,
                          text=True, encoding="utf-8", env=merged)
    return proc.returncode, (proc.stdout or "") + (proc.stderr or "")


def copy_tree(src, dst):
    def ignore(_dir, names):
        return [n for n in names if n in IGNORE]
    shutil.copytree(src, dst, ignore=ignore)


def show(title, code, output, tail=14):
    print("=" * 72)
    print(title)
    print("=" * 72)
    lines = [ln for ln in output.strip().splitlines() if ln.strip()]
    for line in lines[-tail:]:
        print("  " + line)
    print("  EXIT=" + str(code))
    return code


def main() -> int:
    workdir = Path(tempfile.mkdtemp(prefix="demo-gate-"))
    oasdiff = os.environ.get("OASDIFF_BIN") or shutil.which("oasdiff")
    if not oasdiff:
        print("oasdiff not found; run scripts/bootstrap_oasdiff.py or set OASDIFF_BIN")
        return 2
    try:
        repo = workdir / "repo"
        copy_tree(ROOT, repo)
        run(["git", "init", "-q", "-b", "main"], repo)
        run(["git", "config", "user.email", "demo@example.test"], repo)
        run(["git", "config", "user.name", "demo"], repo)
        run(["git", "add", "-A"], repo)
        run(["git", "commit", "-q", "-m", "baseline"], repo)
        code, out = run(["git", "rev-parse", "--short", "HEAD"], repo)
        print("baseline commit: " + out.strip())

        # ---- the pull request: drop User.email from the service, regenerate ----
        app = repo / "app" / "main.py"
        text = app.read_text(encoding="utf-8")
        text = text.replace("    email: str = Field(min_length=3)\n", "")
        text = text.replace("            \"email\": \"fictional@example.test\",\n", "")
        app.write_text(text, encoding="utf-8")
        print("candidate change: removed the email field from the User model")

        # the pull request also regenerates the committed snapshots (as AC4 asks)
        code, out = run([sys.executable, "scripts/update_contracts.py"], repo)
        if code != 0:
            print(out)
            return 2

        # ---- gate 1: the old, self-comparing form ----------------------------
        code, out = run([sys.executable, "scripts/check_breaking.py",
                         "--base", "contracts/openapi",
                         "--head", "contracts/openapi", "--oasdiff", oasdiff], repo)
        old_exit = show("GATE 1 (old): --base contracts/openapi --head contracts/openapi", code, out)

        # ---- gate 2: base read from the baseline commit -----------------------
        code, out = run([sys.executable, "scripts/ci_breaking_gate.py",
                         "--base-ref", "HEAD", "--oasdiff", oasdiff], repo)
        new_exit = show("GATE 2 (new): --base-ref HEAD (baseline commit) vs generated head", code, out)

        # ---- control: same gate on an unchanged candidate ---------------------
        clean = workdir / "repo-clean"
        copy_tree(ROOT, clean)
        run(["git", "init", "-q", "-b", "main"], clean)
        run(["git", "config", "user.email", "demo@example.test"], clean)
        run(["git", "config", "user.name", "demo"], clean)
        run(["git", "add", "-A"], clean)
        run(["git", "commit", "-q", "-m", "baseline"], clean)
        code, out = run([sys.executable, "scripts/ci_breaking_gate.py",
                         "--base-ref", "HEAD", "--oasdiff", oasdiff], clean)
        clean_exit = show("CONTROL: unchanged candidate vs the same baseline", code, out)

        # ---- control: a mutated candidate directory ---------------------------
        mutated = workdir / "mutated"
        shutil.copytree(clean / "contracts" / "openapi", mutated)
        spec = json.loads((mutated / "mini.json").read_text(encoding="utf-8"))
        spec["components"]["schemas"]["MiniPage"]["properties"]["title"]["type"] = "integer"
        (mutated / "mini.json").write_text(
            json.dumps(spec, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        code, out = run([sys.executable, "scripts/ci_breaking_gate.py",
                         "--base-ref", "HEAD", "--candidate-dir", str(mutated),
                         "--oasdiff", oasdiff], clean)
        type_exit = show("CONTROL: candidate with MiniPage.title string->integer", code, out)

        # ---- pair demo: an explicit baseline directory vs candidate directory ----
        # This is the reviewer-shaped invocation: the base side is materialised from
        # the git object of the baseline commit, the candidate side is an edited copy.
        base_dir = workdir / "base-from-git"
        base_dir.mkdir()
        for module in MODULES:
            code, blob = run(["git", "show", "HEAD:contracts/openapi/" + module + ".json"], clean)
            if code != 0:
                print("could not read " + module + " from the baseline commit")
                return 2
            (base_dir / (module + ".json")).write_text(blob, encoding="utf-8")
        print()
        print("baseline directory materialised from the git object: "
              + " ".join(sorted(p.name for p in base_dir.iterdir())))

        mutated2 = workdir / "candidate-retyped"
        shutil.copytree(base_dir, mutated2)
        spec = json.loads((mutated2 / "sales.json").read_text(encoding="utf-8"))
        spec["components"]["schemas"]["SalesOrder"]["properties"]["amount_cents"]["type"] = "string"
        (mutated2 / "sales.json").write_text(
            json.dumps(spec, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        code, out = run([sys.executable, "scripts/ci_breaking_gate.py",
                         "--base", str(base_dir), "--candidate-dir", str(mutated2),
                         "--oasdiff", oasdiff], clean)
        pair_break_exit = show(
            "PAIR 1: --base <dir from git history> --candidate-dir <retyped sales.json>",
            code, out)

        code, out = run([sys.executable, "scripts/ci_breaking_gate.py",
                         "--base", str(base_dir), "--candidate-dir", str(base_dir),
                         "--oasdiff", oasdiff], clean)
        pair_same_exit = show(
            "PAIR 2: --base <dir from git history> --candidate-dir <same, unchanged>",
            code, out)

        print()
        print("SUMMARY old_gate_exit=" + str(old_exit) + " (silently passes the breaking change)")
        print("SUMMARY new_gate_exit=" + str(new_exit) + " (fails, lists the removed field)")
        print("SUMMARY clean_exit=" + str(clean_exit) + " type_change_exit=" + str(type_exit))
        print("SUMMARY pair_break_exit=" + str(pair_break_exit) + " pair_same_exit=" + str(pair_same_exit))
        ok = (old_exit == 0 and new_exit == 1 and clean_exit == 0 and type_exit == 1
              and pair_break_exit == 1 and pair_same_exit == 0)
        print("RESULT " + ("OK" if ok else "UNEXPECTED"))
        return 0 if ok else 1
    finally:
        shutil.rmtree(workdir, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())