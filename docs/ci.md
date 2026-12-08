# CI notes

The workflow `.github/workflows/api-contract.yml` runs on pull requests and on pushes to
`main`. It pins oasdiff `v1.42.0` (the same version verified locally) and installs it from the
official release archive. Steps: install deps -> verify snapshots are current -> per-module
JUnit -> full pytest -> breaking gate -> upload JUnit artifacts.

## The breaking gate

The gate is `scripts/ci_breaking_gate.py`, not a direct `check_breaking.py` call:

```yaml
- name: Breaking-change gate (base branch vs this PR)
  env:
    BASE_REF: ${{ github.base_ref || github.event.repository.default_branch }}
  run: |
    git fetch --no-tags --depth=1 origin "refs/heads/$BASE_REF:refs/remotes/origin/$BASE_REF"
    python scripts/ci_breaking_gate.py --base-ref "origin/$BASE_REF"
```

**Why the indirection.** The step above (`Verify committed snapshots are current`) runs
`update_contracts.py`, which rewrites `contracts/openapi/` in the working tree with the
**head** branch's specification. A gate that then ran
`check_breaking.py --base contracts/openapi --head contracts/openapi` would compare that
directory with itself and print PASS on every run. A pull request that removes a response
field and, as the baseline flow requires, regenerates the snapshots in the same commit
would therefore pass both the staleness check (the snapshots *are* current) and the
breaking gate (it is diffing a directory against itself) — exactly the regression this
job exists to prevent.

**What the gate does instead.** It materialises the two sides independently:

| Side | Source |
| --- | --- |
| base | `git show <base-ref>:contracts/openapi/<module>.json` — git objects, untouched by any working-tree write |
| head | `scripts/update_contracts.py --out <tmpdir>` — regenerated from the current checkout |

then delegates to `check_breaking.py` and returns its exit code. It fails closed (exit 2)
when the base ref or the baseline snapshots cannot be resolved, so a broken fetch can
never be mistaken for a clean comparison. A module absent from the base ref is announced
as `[NEW]` and skipped instead of silently compared.

## Reproducing it locally without GitHub

```bash
python scripts/demo_gate.py                          # full replay, prints old vs new gate
python -m pytest tests/test_ci_gate.py -q            # the same scenarios as tests
```

## The reviewer-shaped invocation

The gate also accepts two directories, which is the easiest form to check by hand:
one baseline directory materialised from a git object, one hand-edited candidate.

```bash
git show <baseline-sha>:contracts/openapi/crm.json > /tmp/base/crm.json   # ...all six
python scripts/ci_breaking_gate.py --base /tmp/base --candidate-dir /tmp/edited
```

```
PAIR 1: --base <dir from git history> --candidate-dir <retyped sales.json>   EXIT=1
  [sales] response-property-type-changed: the `amount_cents` response's property `type`
          changed from `integer` to `string` for status `201` (POST /sales/orders)
PAIR 2: --base <dir from git history> --candidate-dir <same, unchanged>      EXIT=0
  PASS: no breaking changes detected across 6 modules.
```

Both runs are produced by `python scripts/demo_gate.py` (sections PAIR 1 / PAIR 2).

`demo_gate.py` copies the project into a temporary git repository, commits the snapshots
as the baseline, then plays the pull request: `User.email` is removed from the service
and the snapshots are regenerated. It then runs both gate forms and reports
`old_gate_exit=0` (the regression) and `new_gate_exit=1` (the fix), plus two controls:
an unchanged candidate (exit 0) and a candidate with `MiniPage.title` retyped from
`string` to `integer` (exit 1).

## Reviewer-shaped checks

```bash
git fetch --no-tags --depth=1 origin main:refs/remotes/origin/main
python scripts/ci_breaking_gate.py --base-ref origin/main                 # PASS on a clean tree
python scripts/ci_breaking_gate.py --base-ref origin/main --candidate-dir <edited-dir>   # FAIL + list
```