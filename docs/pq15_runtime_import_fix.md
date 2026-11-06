# PQ-15 runtime import correction

## Exact root cause

**The running worker cached an older `src.scorecard_ui` module without `summary_html`.** The function was not deleted, renamed or moved. The on-disk implementation remains in `src/scorecard_ui.py`, and the page correctly calls `summary_html(product)`. Fresh Python imported the same path successfully, while the existing server on 8535 produced the user's exact ImportError and rendered zero cards. The server process began before the UI module was updated. No circular import or conflicting installed copy was found; the other interfaces are compatible: `card_html(card)`, `detail_context(card)`, `detail_state(card, sprints)`.

The new regression reproduced the exact missing-name ImportError before the correction. Afterward both its normal and stale-module cases passed. The same existing server process on 8535 then rendered eight cards with no exceptions, **without restarting or killing it**. [Runtime diagnosis](evidence/pq15/runtime/runtime_diagnosis.json); [before screenshot](evidence/pq15/runtime/existing_server_before.png); [after screenshot](evidence/pq15/runtime/existing_server_after.png).

## Files and smallest correction

Only two existing files changed in this fix:

- `pages/12_Executive_scorecard.py`: import the UI module, reload that stateless module only when its required `summary_html` interface is absent, then use the existing named imports and callers.
- `tests/test_scorecard.py`: add two real Streamlit page-initialization cases.

New audit files: `scripts/finish_pq15_runtime.py`, this report, and `docs/evidence/pq15/runtime/`. The existing summary implementation is unchanged. No duplicate function, placeholder, exception suppression, metric recalculation, new dashboard or design change was introduced. The reload is limited to presentation code; governed services, authorization, source SQL and signed data remain intact. A genuinely absent implementation on disk still fails; the import is not hidden behind a fabricated fallback.

## Why the earlier tests missed it

The prior 1,426-test run started a fresh Python process and imported the current UI implementation. Its summary unit test therefore passed. It had no AppTest that navigated to and initialized the Executive page. Previous actual-browser checks used fresh verification workers and did not reproduce an already-loaded module surviving an edit. They demonstrated the current source worked in fresh workers, but missed this older worker's import state. The new test explicitly exercises that lifecycle boundary.

## New regression test

`test_real_executive_page_imports_and_initializes`, parameterized for normal and stale cached interfaces, runs the real `app.py` with Streamlit AppTest and navigates to the actual Executive page. The stale case removes only the cached module's `summary_html` attribute; its source implementation remains available for reload, matching the observed failure. Before the fix this case failed at the exact import. It does not mock the summary, renderer or scorecard service.

Only the trusted host factory is pointed at an isolated, signed company-data clone. The test checks no cards before authentication, authenticates with the clone's real owner credential, verifies eight rendered cards and eight Explore buttons, checks the real department summary/M04/budget content, and changes September to July to verify updated content. Both cases assert no Streamlit exceptions. Missing exports, incompatible calls, empty placeholder summaries and page-startup failures will fail these assertions. [Page-initialization receipt](evidence/pq15/runtime/page_initialization_tests.xml).

An initial draft assertion matched `data-metric` inside CSS rather than actual card markup; it was corrected to inspect `<article class="pq15-card">`. The expected before-fix failure and rejected draft logs remain in ignored local logs; only the final passing receipts below are accepted.

## Exact automated results

- Page initialization: **2 passed**, zero failures/errors/skips (137.228s).
- Final focused PQ-15 suite: **66 passed**, zero failures/errors/skips (160.076s).
- Full available repository regression: **1428 passed**, zero failures/errors/skips (3413.243s).
- Independent numerical verification: **589 comparisons, zero mismatches**, covering September/July 2026 and April 2025.

Test groups overlap; the focused and two page cases are included in the full total. [Focused receipt](evidence/pq15/runtime/focused_tests.xml), [full receipt](evidence/pq15/runtime/regression_tests.xml), [numerical receipt](evidence/pq15/runtime/verification.json).

## Actual browser results

Fresh, real Streamlit instances ran on available verification ports 8565 (light) and 8566 (dark), with the existing owner credential reused. Actual installed Chromium/Chrome browser checks passed in both themes, at desktop 1440px and mobile 390px, with **zero browser errors/exceptions**. All eight cards rendered. Month selection updated September, July and April values, target information, summaries, trends and exceptions. All **eight real Explore destinations and return-month contexts passed** in the light worker; four earlier pages also passed current checks.

September source-backed support remained: attendance **7 achieved / 2 missed / 1 not evaluated**; tasks **9 / 0 / 1**; supporting monthly M04 **8 / 0 / 2**; payroll **7 within / 3 over / 0 not evaluated**. Attendance exceptions still show Finance & Accounts 88.87% and Customer Support 92.43% against 94%; budget exception values remain unchanged. [Light receipt](evidence/pq15/runtime/light/browser_checks.json), [dark receipt](evidence/pq15/runtime/dark/browser_checks.json), [earlier pages](evidence/pq15/runtime/light/existing_pages.json), [desktop screenshot](evidence/pq15/runtime/light/executive_desktop.png), [mobile screenshot](evidence/pq15/runtime/light/executive_mobile.png).

The previously failing existing server on 8535 was independently checked after the fix: eight cards, no exceptions, same process. No unrelated process was stopped. Temporary owned verification servers were stopped after capture.

## Design and actual A4 preservation

The renderer and CSS are byte-identical to the correction baseline. The eight-card order, two-row/four-column desktop design, department target achievements, Value/Target/Trend/Status, missed-department details, month selector, executive summary, navigation, themes and mobile layout are preserved. The import guard adds no visible content.

**A4 printing remains PASS.** Four actual live-browser outputs each contain exactly **one landscape A4 page**, at 100% scale with 10mm margins and browser headers/footers disabled: light/dark September, longer-list July, and April 2025. Rendered PDFs were visually inspected, including grayscale. All eight cards and mandatory information remain present; no overlap or clipped content was observed. Primary printed status text remains 8.25 pt. [September PDF](evidence/pq15/runtime/light/executive_a4.pdf), [rendered A4 screenshot](evidence/pq15/runtime/light/executive_a4.png), [July PDF](evidence/pq15/runtime/light/executive_2026-07-01_a4.pdf), [July A4 screenshot](evidence/pq15/runtime/light/executive_2026-07-01_a4.png), [two-reader review](evidence/pq15/runtime/print_review.json), [visual inspection](evidence/pq15/runtime/visual_review.json).

## Governance, Git and acceptance

Preservation passed: **426 tracked files unchanged**, **102 protected private artifacts unchanged**, all **5407 prior disclosure rows preserved**, and **240 card-field comparisons unchanged** across three months. The current source generation remains `9c394431c90a4d0ca430a892b7269cbd` and its original evaluation timestamp `2026-11-06T03:36:17.970436+00:00` is retained. All prior public evidence is unchanged. [Preservation receipt](evidence/pq15/runtime/preservation.json).

The runtime-import fix is **PASS and verified in an actual browser**, including the previously failing server. This does not change the original PQ-15 source-policy/usability limitations: official company goals and amber policy remain unavailable, some comparisons remain privacy-restricted, tasks remain a sample, receivables retain their snapshot limitation, and empirical two-minute first-time usability has not been conducted. Global AI quality BLOCK remains preserved; applicable actual-metric scopes pass. Earlier overall PQ-15 acceptance remains PARTIAL for those original requirements.

Branch remains `task-15-executive-company-health-scorecard`. HEAD and index are unchanged, nothing is staged, and all work is uncommitted. No commit, push, merge, rebase, reset, branch switch or PR operation was performed.
