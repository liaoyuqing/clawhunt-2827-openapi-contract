# OpenAPI Contract Baseline — Fictional Six-Module Backend

A reproducible backend-API contract baseline: per-module OpenAPI snapshots, schema-based
response checks with Schemathesis, and oasdiff breaking-change detection gated on pull
requests. Everything runs against a **fictional in-process test service** — no real
customer data and no calls to any production host.

## What is inside

| Area | Path | Purpose |
| --- | --- | --- |
| Mock backend | `app/main.py` | FastAPI service exporting a 6-module `openapi.json` |
| Snapshots | `contracts/openapi/{crm,sop,match,sales,mini,finance}.json` | Committed per-module baseline |
| Baseline update | `scripts/update_contracts.py` | The **only** way to change the baseline |
| Breaking check | `scripts/check_breaking.py` | oasdiff `breaking` over all 6 modules |
| Tool bootstrap | `scripts/bootstrap_oasdiff.py` | Downloads oasdiff 1.42.0 and verifies sha256 + version |
| Contract tests | `tests/test_contract_schema.py` | 50 generated cases per module |
| Coverage tests | `tests/test_operation_coverage.py` | Proves every documented operation is exercised |
| Tool safety tests | `tests/test_bootstrap_safety.py` | Proves a tampered archive is rejected |
| Error-envelope tests | `tests/test_uniform_errors.py` | `code` / `message` / `request_id` |
| Breaking tests | `tests/test_breaking_detection.py` | AC2 / AC3 scenarios |
| Isolation tests | `tests/test_environment_isolation.py` | Never touches production |
| Per-module JUnit | `scripts/run_contract_tests.py` | Writes `evidence/junit/<module>.xml` |
| CI | `.github/workflows/api-contract.yml` | Runs the full gate on every PR |

## Requirements

- Python 3.11+ (developed on 3.11.9)
- `pip install -r requirements-dev.txt` (pins FastAPI 0.115.6, Schemathesis 4.35.0, pytest 8.4.2)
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
python -m pytest -q                        # full suite, all modules
python scripts/run_contract_tests.py       # per-module JUnit XML into evidence/junit/
```

Expected: all tests pass, exit code `0`.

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

## Verification per acceptance criterion

**AC1 — 50 Schemathesis cases per module, JUnit XML.** `tests/_contract.py` builds 50
cases for each of the six modules and `tests/test_contract_schema.py` asserts the status
is documented and `case.validate_response` passes. `tests/test_operation_coverage.py`
proves that the 50 cases really exercise every documented operation:

| Module | Paths | Operations | Cases | Cases per operation |
| --- | --- | --- | --- | --- |
| crm | 5 | 6 | 50 | 8 (+2) |
| sop | 3 | 4 | 50 | 12 (+2) |
| match | 2 | 3 | 50 | 16 (+2) |
| sales | 3 | 4 | 50 | 12 (+2) |
| mini | 3 | 3 | 50 | 16 (+2) |
| finance | 4 | 4 | 50 | 12 (+2) |
| **Total** | **20** | **24** | **300** | 8–17 |

Case generation semantics: `op.as_strategy().example()` asks Schemathesis to sample **one**
concrete request for that operation from its parameters and schemas. It is sample-based
generation, not hypothesis' shrinking fuzzer: the values differ on every run, while the
per-module case count is always 50 and the per-operation rotation is deterministic.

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
