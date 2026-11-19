# Reporting test failures: root cause and verification

## What the review found

The review found two separate causes.

The 104 `STALE_REPORTING_VERIFICATION` errors and the related cross-department failure came from the active signed reporting generation being older than the 24-hour limit in `CompanyService._check`. The latest report was evaluated at `2026-11-17T11:13:13Z`; I checked it on November 19, more than 24 hours later. Its manifest and current code hashes still verified. The freshness denial was working as designed.

The monthly-report failure came from the pinned September generation `508b105518df49aa837a0bf9d593ee1c`. Its manifest includes a hash for `src/company_reporting.py`, which changed in Task 19. The old generation therefore fails `reporting_integrity.verify` with `REPORTING_ARTIFACT_CHANGED`. The loader verifies the generation before opening the pickle, so the deliberately invalid pickle is never parsed. I kept that order because verifying after `pickle.load` would execute untrusted pickle content before integrity was established.

## Changes made

The documented reporting refresh command was, `.venv\Scripts\python.exe -m src.reporting_remediation --pq06-corrections`. It created and activated generation `3f772ca65c4f46538d17fae931f970df` and preserved earlier generations. Its reporting quality result remains 13 PASS / 0 FAIL / 0 ERROR / 1 NOT_EVALUATED, with DQ-C11 still NOT_EVALUATED and the global gate still BLOCK.

The next step ran the documented PQ-10 warehouse step, `.venv\Scripts\python.exe -m src.budget_warehouse`. The new warehouse receipt now names generation `3f772ca65c4f46538d17fae931f970df`. This step was required because the scorecard checks that its warehouse receipt matches the active reporting generation.

The expectation now `tests/test_monthly_report.py` to expect `Denied: REPORTING_ARTIFACT_CHANGED` for the stale pinned generation. The test now records the intended fail-closed order instead of expecting an unpickle error that cannot be reached. Neither verification checks nor source data changed.

## Verification

The initial run covered all named affected files and both Task 19 test files. That run reported 405 passed, 32 errors and 1 failure. The remaining errors were scorecard setup errors because the PQ-10 warehouse still referenced the previous generation; the remaining failure was the stale fixture assertion described above.

After refreshing the PQ-10 warehouse and updating that assertion, I ran:

```text
.venv\Scripts\python.exe -m pytest tests/test_scorecard.py tests/test_monthly_report.py tests/test_pq19_api.py tests/test_pq19_app.py -q --tb=short
```

That run passed: 96 passed, 1 dependency deprecation warning. The other originally affected files passed in the first focused run. The full suite was not run.

## What remains

The historical September fixture still points to a generation whose signature no longer matches current code. The loader correctly denies it. The repository has no supported command that refreshes and re-pins that saved pickle, so I did not rewrite the historical generation, alter the pickle, or guess a new fixture identifier. The test now checks the denial explicitly. A new saved fixture needs an owner-approved publication path that creates matching service outputs and a current signed generation.

DQ-C11 remains NOT_EVALUATED and the reporting gate remains BLOCK. The implementation left its feed, metric definitions, and quality check unchanged. The test failures I investigated were caused by the 24-hour freshness rule, the generation-bound PQ-10 receipt, and the stale Task 19 code hash; none was a DQ-C11 test failure.

## Preventing recurrence

After changes to code covered by `reporting_integrity.code_hashes`, I will run the owner reporting refresh before authenticated reporting tests. Then rebuild the PQ-10 warehouse so its signed receipt points to the new reporting generation. Use a saved September fixture only when its signed generation is current and verified; otherwise I will use the supported live-service report path with `--no-fixture`.

## Task 19 public package test failures

The review found three causes in the focused public dashboard tests. The navigation test still expected the About group from before Task 19 added the `Lineage and Metrics API` page. The import check allowed `src.public_data` but did not allow the new public-only `src.public_freshness` helper used by the About page. The sanitized package builder uses explicit file allowlists and had neither `public_app/pages/lineage_api.py` nor `src/public_freshness.py`, so Streamlit could not build all registered pages from the package root.

Both package input and output allowlists include those two files. The lineage page reads the approved public snapshot through `public_app.shared`; it does not read private source data or local lineage files. I kept the package allowlist exact. The navigation expectation includes only the new title and permits only `src.public_freshness` alongside `src.public_data`. I kept the no-local-address check and the other private-import restrictions unchanged. I also extended the sanitized-package test to open the new page and retained the exact package file inventory check.

Verification covered only the four requested test files:

```text
.venv\Scripts\python.exe -m pytest tests/test_public_deploy.py tests/test_public_data.py tests/test_pq19_app.py tests/test_pq19_api.py -q --tb=short
```

The result was 75 passed with 1 dependency deprecation warning. Both Task 19 test files passed. The full suite was not run.

## Task 19 API links and in-page guides

The review found that the Live API link used the service root, which has no route, and the API guide and deployment links pointed to private repository documents that were not in the public package. I also found that the page did not show either guide inside the app.

I kept the existing configurable API base setting and built the Live API and interactive documentation URLs from it. The Live API now opens `/metrics`, and the `/docs` link stays available. The two guides were copied into `public_app/content/`, rewrote them in my first-person voice and removed repository-only and local-machine references. The page reads each file relative to the public app folder, displays it in its own expander and shows a clear message if a guide is missing or unreadable.

The sanitized package allowlist includes only those two guide files. I kept its exact file inventory, added checks for the guide files, and checked the new guides for local addresses and secret markers. The page test checks that both guides render and the links end in `/metrics` and `/docs`. Neither original guide was changed, `api/`, `render.yaml`, `lineage/lineage.json`, `public_data/`, or any reporting verification.

Only the requested tests were run the requested test files:

```text
.venv\Scripts\python.exe -m pytest tests/test_public_deploy.py tests/test_public_data.py tests/test_pq19_app.py tests/test_pq19_api.py -q --tb=short
```

The result was 76 passed with 1 dependency deprecation warning. The full suite was not run.
