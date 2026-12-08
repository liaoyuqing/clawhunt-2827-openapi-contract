# OpenAPI Contract Baseline — Fictional Six-Module Backend

A reproducible backend-API contract baseline: per-module OpenAPI snapshots, two layers of
schema-based response checks (a deterministic contract layer and a Hypothesis property
layer), and oasdiff breaking-change detection gated on pull requests. Everything runs
against a **fictional in-process test service** — no real customer data and no calls to
any production host.

## What is inside

| Area | Path | Purpose |
| --- | --- | --- |
| Mock backend | `app/main.py` | FastAPI service exporting a 6-module `openapi.json` |
| Snapshots | `contracts/openapi/{crm,sop,match,sales,mini,finance}.json` | Committed per-module baseline |
| Baseline update | `scripts/update_contracts.py` | The **only** way to change the baseline |
| Breaking check | `scripts/check_breaking.py` | oasdiff `breaking` over all 6 modules |
| Tool bootstrap | `scripts/bootstrap_oasdiff.py` | Downloads oasdiff 1.42.0 and verifies sha256 + version |
| Contract layer | `tests/test_contract_schema.py` | 50 cases per module, JUnit XML |
| Property layer | `tests/test_contract_properties.py` | One Hypothesis test per operation |
| Coverage tests | `tests/test_operation_coverage.py` | Proves every documented operation is exercised |
| Tool safety tests | `tests/test_bootstrap_safety.py` | Proves a tampered archive is rejected |
| Error-envelope tests | `tests/test_uniform_errors.py` | `code` / `message` / `request_id` |
| Breaking tests | `tests/test_breaking_detection.py` | AC2 / AC3 scenarios |
| CI gate | `scripts/ci_breaking_gate.py` | Base-branch baseline vs PR-branch candidate |
| Gate tests | `tests/test_ci_gate.py` | Proves the gate never compares a directory with itself |
| Isolation tests | `tests/test_environment_isolation.py` | Never touches production |
| Per-module JUnit | `scripts/run_contract_tests.py` | Writes `evidence/junit/<module>.xml` |
| CI | `.github/workflows/api-contract.yml` | Runs the full gate on every PR |

## Requirements

- Python 3.11+ (developed on 3.11.9)
- `pip install -r requirements-dev.txt` (pins FastAPI 0.115.6, Schemathesis 4.35.0,
  pytest 8.4.2, and `httpx>=0.27,<1.0` — pytest's collection imports
  `starlette.testclient`, which raises `RuntimeError: The starlette.testclient module
  requires the httpx2 package to be installed` when httpx is missing, so httpx is a
  direct development dependency and not left to the resolver)
- **oasdiff 1.42.0** binary (not a Python package). Get it with the verified bootstrap:

  ```bash
  python scripts/bootstrap_oasdiff.py            # downloads + verifies sha256 + version
  python scripts/bootstrap_oasdiff.py --audit-checksums   # cross-check the pinned digests
  ```

  The bootstrap picks the asset for the running platform (windows / darwin / linux x
  amd64 / arm64), verifies the downloaded archive against the sha256 digests published
  in the release's `checksums.txt` (pinned as constants in the script), verifies the
  extracted binary where a digest is known, and finally asserts `oasdiff --version`
  reports `oasdiff version 1.42.0`. Any mismatch exits non-zero and installs nothing.
  The binary can also be supplied manually via `OASDIFF_BIN` or `--oasdiff`.

## Install & run

```bash
python -m pip install -r requirements-dev.txt
python scripts/bootstrap_oasdiff.py       # verified oasdiff 1.42.0
python scripts/update_contracts.py         # (re)generate contracts/openapi/*.json
python -m pytest -q                        # full suite: contract layer + property layer
python scripts/record_fresh_venv.py         # from-scratch proof: fresh venv -> install -> pytest
python scripts/run_contract_tests.py       # per-module JUnit XML into evidence/junit/
python -m pytest -m contract_property -q   # property layer only (24 tests)
```

## The two test layers

**1. Deterministic contract layer** (`tests/test_contract_schema.py`) — 50 cases per module.
The parameterisation carries only `(module, index)`; the concrete request is sampled
inside the test body, so nothing is generated at import time and the collected count is
always exactly 50 per module. Case `index` targets operation `index % len(operations)`, so
the rotation over a module's operations is deterministic. Each case asserts that the
status code is documented and that `case.validate_response` accepts the response.

**2. Property layer** (`tests/test_contract_properties.py`) — one Hypothesis property test
per documented operation (24 operations). Each test is `@given(case=op.as_strategy())`
with `@settings(max_examples=50)`, so Hypothesis explores many input combinations of the
same operation and shrinks any counter-example it finds. The same two assertions apply
(documented status code, response matches the schema).

`op.as_strategy()` returns a `hypothesis.strategies.SearchStrategy` (the concrete class is
`hypothesis.strategies._internal.lazy.LazyStrategy`, a `SearchStrategy` subclass), so
`@given` accepts it directly and `.example()` is its public method. The version, the MRO
and `hasattr(strategy, 'example')` are recorded in `evidence/logs/api-provenance.txt`.

The property layer is marked `contract_property` and is excluded from the per-module JUnit
report so the AC1 counts stay at 50 per module; it does run in the full suite.

## Coverage

| Module | Paths | Operations | Contract cases | Cases per operation |
| --- | --- | --- | --- | --- |
| crm | 5 | 6 | 50 | 8 (+2) |
| sop | 3 | 4 | 50 | 12 (+2) |
| match | 2 | 3 | 50 | 16 (+2) |
| sales | 3 | 4 | 50 | 12 (+2) |
| mini | 3 | 3 | 50 | 16 (+2) |
| finance | 4 | 4 | 50 | 12 (+2) |
| **Total** | **20** | **24** | **300** | 8–17 |

`tests/test_operation_coverage.py` proves this table: every documented operation is hit by
the contract layer, the path/operation counts match, and each operation is exercised at
least twice.

## Baseline update flow (AC4)

The baseline lives in `contracts/openapi/` and is only refreshed by an explicit command:

```bash
python scripts/update_contracts.py --app app.main:app --out contracts/openapi
```

It prints one line per module (`module  created|updated|unchanged  paths=N`) and rewrites
the six snapshot files. **A baseline change must be committed in the same pull request as
the behaviour change** so reviewers see the snapshot diff; `scripts/update_contracts.py`
is the only supported entry point. CI re-runs it and fails if the committed snapshots are
stale (see `.github/workflows/api-contract.yml`, step `verify committed snapshots are current`).

## Breaking-change gate (AC2 / AC3)

```bash
python scripts/check_breaking.py --base contracts/openapi --head <candidate-dir>
```

Each module is compared with oasdiff `breaking --format json --fail-on ERR`. The command
first prints the oasdiff binary path and the version it reports, then prints one line per
breaking rule and exits `1`; a clean comparison prints `PASS` and exits `0`. The binary is
invoked with `subprocess.run([...], shell=False)` and the two spec arguments are repository-
relative paths, so no shell interpolation is involved.

`tests/test_breaking_detection.py` exercises the scenarios directly:

- remove the `email` response field from `User` -> FAIL, lists `response-required-property-removed` + `email`;
- add an optional `note` response field to `SalesOrder` -> PASS;
- remove `/crm/orgs` -> FAIL (`api-path-removed`);
- add required `note` to `RoundingRequest` -> FAIL (`new-required-request-property`).
- change a response field's type (`MiniPage.title`, string -> integer) -> FAIL, lists
  `response-property-type-changed` + `title`;

## The CI gate compares the PR branch with the base branch (AC2)

The gate is `scripts/ci_breaking_gate.py`. It never takes both sides from the same
directory:

| Side | Where it comes from |
| --- | --- |
| baseline | `git show <base-ref>:contracts/openapi/<module>.json` — the git object of the base branch, immune to any working-tree rewrite |
| candidate | `scripts/update_contracts.py --out <tmpdir>` — the specification generated from the current checkout |

In the pull-request job this is one command:

```bash
git fetch --no-tags --depth=1 origin "refs/heads/$BASE_REF:refs/remotes/origin/$BASE_REF"
python scripts/ci_breaking_gate.py --base-ref "origin/$BASE_REF"
```

This matters because the preceding step ("Verify committed snapshots are current") runs
`update_contracts.py` and therefore rewrites `contracts/openapi/` with the **head**
branch's content. A gate written as `check_breaking.py --base contracts/openapi --head
contracts/openapi` would then compare that directory with itself and always print PASS —
so a pull request that deleted a response field *and* regenerated the snapshots (which is
exactly what the baseline flow asks for) would slip through. Reading the baseline out of
the git object removes that failure mode.

Locally, without GitHub, `scripts/demo_gate.py` replays it in a throw-away repository:

```bash
python scripts/demo_gate.py
```

It commits the snapshots as the baseline, then simulates a pull request that deletes
`User.email` from the service and regenerates the snapshots, and reports:

```
GATE 1 (old): --base contracts/openapi --head contracts/openapi   -> EXIT=0 (silently passes)
GATE 2 (new): --base-ref HEAD (baseline commit) vs generated head -> EXIT=1, lists items/email
CONTROL: unchanged candidate vs the same baseline                  -> EXIT=0
CONTROL: candidate with MiniPage.title string->integer             -> EXIT=1
```

Two further demos in the same run use the reviewer-shaped invocation — an explicit
baseline directory materialised from the git object of the baseline commit, and a
hand-edited candidate directory:

```bash
python scripts/ci_breaking_gate.py --base <dir from git history> --candidate-dir <edited dir>
```

```
PAIR 1: --base <dir from git history> --candidate-dir <retyped sales.json>   EXIT=1, lists amount_cents
PAIR 2: --base <dir from git history> --candidate-dir <same, unchanged>      EXIT=0, PASS
```

The same scenarios are pinned by `tests/test_ci_gate.py` (4 tests): the gate passes on an
unchanged candidate, fails on the delete-and-regenerate pull request while the old form
still passes, fails closed (exit 2) when the baseline ref does not exist, and reports the
response type change.

## Verification per acceptance criterion

**AC1 — 50 cases per module, JUnit XML.** See `evidence/junit/{crm,sop,match,sales,mini,finance}.xml`
(each `tests="50" failures="0"`) and the combined `evidence/junit/junit-all.xml`.

**AC2 — deleting a response field fails and lists it.** See
`test_removed_required_response_field_fails_and_lists_field`; captured output is in
`evidence/logs/ac2-delete-field.txt`.

**AC3 — adding an optional field is not breaking.** See
`test_added_optional_response_field_is_not_breaking`; captured output in
`evidence/logs/ac3-add-optional.txt`.

**AC4 — documented baseline update flow.** This section plus `scripts/update_contracts.py`.

## Test-environment isolation

The service is imported in-process (`app.main:app`) and Schemathesis drives it over an
in-memory ASGI transport; requests resolve to a relative test base (`/`). No host/URL is
hard-coded and `tests/test_environment_isolation.py` fails if a production-looking host is
introduced into `app/`, `scripts/` or `contracts/`. The runner (`scripts/update_contracts.py`)
never issues an outbound HTTP request — it calls `app.openapi()` directly.

## Mock / stub points

The backend is a self-contained stub: no database or third-party service is required. If
you point the pipeline at a real staging service instead, replace the in-process export with
`schemathesis.openapi.from_url('<staging>/openapi.json')` in `tests/_contract.py` and add the
staging base URL — the checks themselves are unchanged.

## Test data

All names (`虚构联系人`, `虚构机构甲`), emails (`fictional@example.test`), phones
(`000-0000-0000`) and identifiers are fabricated. No real personal or company data appears.