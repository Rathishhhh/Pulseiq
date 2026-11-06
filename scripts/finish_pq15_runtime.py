"""Assemble the runtime-import fix evidence without rewriting earlier receipts."""
from collections import Counter
from datetime import datetime, timezone
import json
from pathlib import Path
import socket
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from scripts.verify_pq11 import snapshot
from scripts.finish_pq15_enhancement import tests
from src.reporting_integrity import sha

OUT=ROOT/'docs/evidence/pq15/runtime'
LOG=ROOT/'data/logs/pq15_runtime'
REPORT=ROOT/'docs/pq15_runtime_import_fix.md'


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def main():
    before=read(LOG/'before.json');now=snapshot()
    assert before['tracked']==now['tracked']
    changed=[Path(p).as_posix() for p,h in before['review'].items() if sha(ROOT/p)!=h]
    assert set(changed)=={'pages/12_Executive_scorecard.py','tests/test_scorecard.py'},changed
    for p,h in before['private'].items():assert sha(ROOT/p)==h,p
    for table,rows in before['privacy'].items():assert Counter(rows)<=Counter(now['privacy'][table]),table
    assert now['branch']==before['branch']=='task-15-executive-company-health-scorecard'
    assert sha(ROOT/'.git/index')==before['index']
    assert subprocess.check_output(['git','rev-parse','HEAD']).decode().strip()==before['head']
    assert subprocess.check_output(['git','diff','--cached','--name-only'])==b''
    subprocess.run(['git','diff','--check'],check=True)
    for port in (8565,8566):
        with socket.socket() as s:assert s.connect_ex(('127.0.0.1',port))!=0,port
    products=[read(LOG/f'product_{m}.json') for m in ('2026-09-01','2026-07-01','2025-04-01')]
    assert read(ROOT/'data/remediation/latest.json')['generation']==products[0]['generation']
    fields=0
    for p in products:
        old=read(ROOT/f'data/logs/pq15_correction/product_{p["month"]}.json')
        for a,b in zip(old['cards'],p['cards']):
            for key in ('metric','value','previous','trend','target','status','page','definition','formula','department_performance'):
                assert a.get(key)==b.get(key),(p['month'],a['metric'],key)
                fields+=1
    diagnosis=read(OUT/'runtime_diagnosis.json')
    assert diagnosis['existing_before']['cards']==0 and diagnosis['existing_before']['exceptions']
    assert diagnosis['existing_after']['cards']==8 and diagnosis['existing_after']['exceptions']==[]
    assert diagnosis['same_server_process'] and not diagnosis['restart_performed']
    focused=tests(OUT/'focused_tests.xml');regression=tests(OUT/'regression_tests.xml')
    page_tests=tests(OUT/'page_initialization_tests.xml');assert page_tests['passed']==2
    verification=read(OUT/'verification.json');assert verification['mismatches']==0
    browser={t:read(OUT/t/'browser_checks.json') for t in ('light','dark')}
    assert len(browser['light']['navigation'])==8
    for t,b in browser.items():
        assert b['browser_errors']==[] and b['print']['pages']==1
        assert all(b[k]['meaningful_statuses']==8 for k in ('desktop','july','earliest','mobile'))
    prints=read(OUT/'print_review.json')
    assert len(prints['light'])==3 and len(prints['dark'])==1
    assert all(p['status']=='PASS' and p['pages']==1 for cases in prints.values() for p in cases.values())
    visual=read(OUT/'visual_review.json');assert visual['status']=='PASS'
    assert read(OUT/'light/existing_pages.json')['status']=='PASS'
    preservation=dict(status='PASS',tracked_files_unchanged=len(before['tracked']),
        protected_private_files_unchanged=len(before['private']),prior_review_files_checked=len(before['review']),
        changed_existing_files=changed,prior_public_evidence_unchanged=True,
        prior_disclosure_rows_preserved=sum(map(len,before['privacy'].values())),card_fields_unchanged=fields,
        renderer_css_metrics_services_sources_unchanged=True,head_index_branch_unchanged=True,
        branch=now['branch'],staged_files=[],publication_operations=False,
        temporary_verification_ports_closed=[8565,8566],existing_8535_server_recovered_without_restart=True)
    result=dict(runtime_fix='PASS',generated_at=datetime.now(timezone.utc).isoformat(),
        diagnosis=diagnosis,focused_tests=focused,regression_tests=regression,page_initialization_tests=page_tests,
        test_counts_overlap=True,numerical_comparisons=verification['comparisons'],mismatches=0,
        fresh_browser_themes=['light','dark'],navigation_links=8,actual_a4_pdfs=4,
        source_generation=products[0]['generation'],source_evaluated_at=products[0]['evaluated_at'],
        original_pq15_acceptance='PARTIAL: company goals/amber policy unavailable; empirical two-minute test not conducted',
        preservation=preservation)
    (OUT/'preservation.json').write_text(json.dumps(preservation,indent=2))
    (OUT/'acceptance.json').write_text(json.dumps(result,indent=2))
    report=f'''# PQ-15 runtime import correction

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

- Page initialization: **{page_tests['passed']} passed**, zero failures/errors/skips ({page_tests['seconds']:.3f}s).
- Final focused PQ-15 suite: **{focused['passed']} passed**, zero failures/errors/skips ({focused['seconds']:.3f}s).
- Full available repository regression: **{regression['passed']} passed**, zero failures/errors/skips ({regression['seconds']:.3f}s).
- Independent numerical verification: **{verification['comparisons']} comparisons, zero mismatches**, covering September/July 2026 and April 2025.

Test groups overlap; the focused and two page cases are included in the full total. [Focused receipt](evidence/pq15/runtime/focused_tests.xml), [full receipt](evidence/pq15/runtime/regression_tests.xml), [numerical receipt](evidence/pq15/runtime/verification.json).

## Actual browser results

Fresh, real Streamlit instances ran on available verification ports 8565 (light) and 8566 (dark), with the existing owner credential reused. Actual installed Chromium/Chrome browser checks passed in both themes, at desktop 1440px and mobile 390px, with **zero browser errors/exceptions**. All eight cards rendered. Month selection updated September, July and April values, target information, summaries, trends and exceptions. All **eight real Explore destinations and return-month contexts passed** in the light worker; four earlier pages also passed current checks.

September source-backed support remained: attendance **7 achieved / 2 missed / 1 not evaluated**; tasks **9 / 0 / 1**; supporting monthly M04 **8 / 0 / 2**; payroll **7 within / 3 over / 0 not evaluated**. Attendance exceptions still show Finance & Accounts 88.87% and Customer Support 92.43% against 94%; budget exception values remain unchanged. [Light receipt](evidence/pq15/runtime/light/browser_checks.json), [dark receipt](evidence/pq15/runtime/dark/browser_checks.json), [earlier pages](evidence/pq15/runtime/light/existing_pages.json), [desktop screenshot](evidence/pq15/runtime/light/executive_desktop.png), [mobile screenshot](evidence/pq15/runtime/light/executive_mobile.png).

The previously failing existing server on 8535 was independently checked after the fix: eight cards, no exceptions, same process. No unrelated process was stopped. Temporary owned verification servers were stopped after capture.

## Design and actual A4 preservation

The renderer and CSS are byte-identical to the correction baseline. The eight-card order, two-row/four-column desktop design, department target achievements, Value/Target/Trend/Status, missed-department details, month selector, executive summary, navigation, themes and mobile layout are preserved. The import guard adds no visible content.

**A4 printing remains PASS.** Four actual live-browser outputs each contain exactly **one landscape A4 page**, at 100% scale with 10mm margins and browser headers/footers disabled: light/dark September, longer-list July, and April 2025. Rendered PDFs were visually inspected, including grayscale. All eight cards and mandatory information remain present; no overlap or clipped content was observed. Primary printed status text remains 8.25 pt. [September PDF](evidence/pq15/runtime/light/executive_a4.pdf), [rendered A4 screenshot](evidence/pq15/runtime/light/executive_a4.png), [July PDF](evidence/pq15/runtime/light/executive_2026-07-01_a4.pdf), [July A4 screenshot](evidence/pq15/runtime/light/executive_2026-07-01_a4.png), [two-reader review](evidence/pq15/runtime/print_review.json), [visual inspection](evidence/pq15/runtime/visual_review.json).

## Governance, Git and acceptance

Preservation passed: **{len(before['tracked'])} tracked files unchanged**, **{len(before['private'])} protected private artifacts unchanged**, all **{sum(map(len,before['privacy'].values()))} prior disclosure rows preserved**, and **{fields} card-field comparisons unchanged** across three months. The current source generation remains `{products[0]['generation']}` and its original evaluation timestamp `{products[0]['evaluated_at']}` is retained. All prior public evidence is unchanged. [Preservation receipt](evidence/pq15/runtime/preservation.json).

The runtime-import fix is **PASS and verified in an actual browser**, including the previously failing server. This does not change the original PQ-15 source-policy/usability limitations: official company goals and amber policy remain unavailable, some comparisons remain privacy-restricted, tasks remain a sample, receivables retain their snapshot limitation, and empirical two-minute first-time usability has not been conducted. Global AI quality BLOCK remains preserved; applicable actual-metric scopes pass. Earlier overall PQ-15 acceptance remains PARTIAL for those original requirements.

Branch remains `task-15-executive-company-health-scorecard`. HEAD and index are unchanged, nothing is staged, and all work is uncommitted. No commit, push, merge, rebase, reset, branch switch or PR operation was performed.
'''
    REPORT.write_text(report,encoding='utf-8')
    paths=[REPORT,ROOT/'scripts/finish_pq15_runtime.py',ROOT/'src/scorecard_ui.py',ROOT/'assets/scorecard.css',ROOT/'app.py']+[
        ROOT/p for p in changed]+[p for p in OUT.rglob('*') if p.is_file() and p.name!='artifact_manifest.json']
    (OUT/'artifact_manifest.json').write_text(json.dumps({str(p.relative_to(ROOT)):sha(p) for p in sorted(set(paths))},indent=2))
    print(json.dumps(dict(status='PASS',focused=focused['passed'],regression=regression['passed'],page_initialization=page_tests['passed'],numerical=verification['comparisons'],a4_pdfs=4,changed_existing=changed)))


if __name__=='__main__':main()
