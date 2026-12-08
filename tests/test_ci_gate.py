"""AC2: the CI gate compares the PR branch with the BASE branch, not with itself.

These tests build a throw-away git repository and replay the regression that the
old workflow had: a pull request deletes a response field and, as the baseline
flow requires, regenerates the committed snapshots in the same change. With the
old gate (``--base contracts/openapi --head contracts/openapi``) that passes;
with ``ci_breaking_gate.py --base-ref <baseline>`` it must fail and name the
field.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
IGNORE = {".git", ".hypothesis", "__pycache__", "_tools"}


def _oasdiff():
    explicit = os.environ.get("OASDIFF_BIN")
    if explicit and Path(explicit).exists():
        return explicit
    return shutil.which("oasdiff")


needs_oasdiff = pytest.mark.skipif(
    _oasdiff() is None,
    reason="oasdiff binary required; set OASDIFF_BIN or put oasdiff on PATH",
)


def _git(repo, *args):
    return subprocess.run(["git", *args], cwd=str(repo), capture_output=True, text=True,
                          encoding="utf-8")


@pytest.fixture()
def sandbox(tmp_path):
    """A committed copy of the project, so git objects hold the baseline."""

    def ignore(_dir, names):
        return [n for n in names if n in IGNORE]

    repo = tmp_path / "repo"
    shutil.copytree(ROOT, repo, ignore=ignore)
    _git(repo, "init", "-q", "-b", "main")
    _git(repo, "config", "user.email", "gate@example.test")
    _git(repo, "config", "user.name", "gate")
    _git(repo, "add", "-A")
    commit = _git(repo, "commit", "-q", "-m", "baseline")
    assert commit.returncode == 0, commit.stderr
    return repo


def _gate(repo, *extra):
    cmd = [sys.executable, str(repo / "scripts" / "ci_breaking_gate.py"),
           "--oasdiff", _oasdiff(), *extra]
    proc = subprocess.run(cmd, cwd=str(repo), capture_output=True, text=True, encoding="utf-8")
    return proc.returncode, proc.stdout + proc.stderr


@needs_oasdiff
def test_gate_passes_on_unchanged_candidate(sandbox):
    code, out = _gate(sandbox, "--base-ref", "HEAD")
    assert code == 0, out
    assert "PASS" in out


@needs_oasdiff
def test_gate_uses_git_baseline_not_the_rewritten_working_tree(sandbox):
    """Delete a response field and regenerate snapshots, exactly like a PR would."""
    app = sandbox / "app" / "main.py"
    text = app.read_text(encoding="utf-8")
    text = text.replace("    email: str = Field(min_length=3)\n", "")
    text = text.replace('            "email": "fictional@example.test",\n', "")
    app.write_text(text, encoding="utf-8")

    # AC4 flow: the pull request also regenerates the committed snapshots
    regen = subprocess.run([sys.executable, str(sandbox / "scripts" / "update_contracts.py")],
                           cwd=str(sandbox), capture_output=True, text=True, encoding="utf-8")
    assert regen.returncode == 0, regen.stdout + regen.stderr

    # the old, self-comparing form cannot see the change
    old = subprocess.run(
        [sys.executable, str(sandbox / "scripts" / "check_breaking.py"),
         "--base", "contracts/openapi", "--head", "contracts/openapi",
         "--oasdiff", _oasdiff()],
        cwd=str(sandbox), capture_output=True, text=True, encoding="utf-8",
    )
    assert old.returncode == 0, old.stdout
    assert "PASS" in old.stdout

    # the base-ref gate reads the baseline out of the git object and fails
    code, out = _gate(sandbox, "--base-ref", "HEAD")
    assert code == 1, out
    assert "response-required-property-removed" in out
    assert "email" in out
    assert "FAIL:" in out


@needs_oasdiff
def test_gate_fails_closed_when_baseline_is_unavailable(sandbox):
    code, out = _gate(sandbox, "--base-ref", "does-not-exist")
    assert code == 2, out
    assert "refusing to pass" in out


@needs_oasdiff
def test_gate_reports_type_change_from_git_baseline(sandbox):
    spec_path = sandbox / "contracts" / "openapi" / "mini.json"
    import json

    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    spec["components"]["schemas"]["MiniPage"]["properties"]["title"]["type"] = "integer"
    spec_path.write_text(json.dumps(spec, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    code, out = _gate(sandbox, "--base-ref", "HEAD", "--candidate-dir", "contracts/openapi")
    assert code == 1, out
    assert "response-property-type-changed" in out
    assert "title" in out
