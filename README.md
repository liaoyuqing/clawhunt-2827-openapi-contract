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
| Contract tests | `tests/test_contract_schema.py` | >=50 generated cases per module |
| Error-envelope tests | `tests/test_uniform_errors.py` | `code` / `message` / `request_id` |
| Breaking tests | `tests/test_breaking_detection.py` | AC2 / AC3 scenarios |
| Isolation tests | `tests/test_environment_isolation.py` | Never touches production |
| Per-module JUnit | `scripts/run_contract_tests.py` | Writes `evidence/junit/<module>.xml` |
| CI | `.github/workflows/api-contract.yml` | Runs the full gate on every PR |

## Requirements

- Python 3.11+ (developed on 3.11.9)
- `pip install -r requirements-dev.txt` (pins FastAPI 0.115.6, Schemathesis 4.35.0, pytest 8.4.2)
- **oasdiff 1.42.0** binary (not a Python package). Download the Windows/amd64 (or your
  platform) archive from the oasdiff releases page, unpack it, and either put it on `PATH`
  or export `OASDIFF_BIN` / pass `--oasdiff`. The CI downloads the same pinned release.
  Verified: `oasdiff --version` -> `oasdiff version 1.42.0`.

## Install & run

```bash
python -m pip install -r requirements-dev.txt
python scripts/update_contracts.py          # (re)generate contracts/openapi/*.json
python -m pytest -q                         # full suite, all modules
python scripts/run_contract_tests.py        # per-module JUnit XML into evidence/junit/
```

Expected: `319 passed`. Exit code `0`.

## Baseline update flow (AC4)

The baseline lives in `contracts/openapi/` and is only refreshed by an explicit command:

```bash
python scripts/update_contracts.py --app app.main:app --out contracts/openapi
```

It prints one line per module (`module  created|updated|unchanged  paths=N`) and rewrites
the six snapshot files. **A baseline change must be committed in the same pull request as
the behaviour change** so reviewers see the snapshot diff; `scripts/update_contracts.py`
is the only supported entry point. CI re-runs it and fails if the committed snapshots are
stale (see `.github/workflows/api-contract.yml`, job step `verify snapshots are current`).

## Breaking-change gate (AC2 / AC3)

```bash
python scripts/check_breaking.py --base contracts/openapi --head <candidate-dir>
```

Each module is compared with oasdiff `breaking --format json --fail-on ERR`. Any rule
(removed endpoint, removed/type-changed response field, new required request field) prints
a diff list and exits `1`; a clean comparison prints `PASS` and exits `0`. `tests/test_breaking_detection.py`
exercises the scenarios directly:

- remove the `email` response field from `User` -> FAIL, lists `response-required-property-removed` + `email`;
- add an optional `note` response field to `SalesOrder` -> PASS;
- remove `/crm/orgs` -> FAIL (`api-path-removed`);
- add required `note` to `RoundingRequest` -> FAIL (`new-required-request-property`).

## Verification per acceptance criterion

**AC1 — >=50 Schemathesis cases per module, JUnit XML.** `tests/_contract.py` builds 50
cases for each of the six modules and `tests/test_contract_schema.py` asserts status is
documented and `case.validate_response` passes. `python scripts/run_contract_tests.py`
writes `evidence/junit/<module>.xml` (50 tests each) and `pytest --junitxml=...` writes the
combined report.

**AC2 — deleting a response field fails and lists it.** See `test_removed_required_response_field_fails_and_lists_field`;
captured output is in `evidence/logs/ac2-delete-field.txt`.

**AC3 — adding an optional field is not breaking.** See `test_added_optional_response_field_is_not_breaking`;
captured output in `evidence/logs/ac3-add-optional.txt`.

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
