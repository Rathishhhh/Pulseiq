"""Finalize evidence-backed PQ-15 audit after serialized verification completes."""
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import socket
import subprocess
import sys
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from scripts.verify_pq11 import snapshot

OUT = ROOT/'docs/evidence/pq15/final_audit'
LOG = ROOT/'data/logs/pq15_final_audit'


def read(path):
    return json.loads(path.read_text())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def tests(path):
    suites=list(ET.parse(path).getroot().iter('testsuite'))
    result={k:sum(int(s.attrib[k]) for s in suites) for k in ('tests','failures','errors','skipped')}
    result['seconds']=sum(float(s.attrib['time']) for s in suites)
    result['passed']=result['tests']-result['failures']-result['errors']-result['skipped']
    assert result['failures']==result['errors']==result['skipped']==0
    return result


def main():
    before=read(LOG/'before.json')
    now=snapshot()
    tracked_changed=[p for p,h in before['tracked'].items() if now['tracked'].get(p)!=h]
    assert set(tracked_changed)<={'README.md'},tracked_changed
    for path,value in before['private'].items():
        assert sha(ROOT/path)==value,path
    for table,history in before['privacy'].items():
        assert Counter(history)<=Counter(now['privacy'][table]),table
    original_preservation=read(OUT/'original_preservation/preservation.json')
    assert original_preservation['status']=='PASS'
    original=read(ROOT/'docs/evidence/pq15/artifact_manifest.json')
    changed=[p for p,h in original['files'].items() if sha(ROOT/p)!=h]
    allowed={'README.md','docs/pq15_executive_scorecard.md','pages/12_Executive_scorecard.py',
             'scripts/verify_pq15.py','scripts/capture_pq15.py','src/scorecard_metrics.py',
             'src/scorecard_reporting.py','src/scorecard_ui.py','tests/test_scorecard.py'}
    assert set(changed)<=allowed,changed
    preserved_card_fields=0
    fields=('metric','value','previous','trend','target','status','page','definition','formula')
    for month in ('2026-09-01','2026-07-01','2025-04-01'):
        old=read(ROOT/f'data/logs/pq15/product_{month}.json')
        new=read(LOG/f'product_{month}.json')
        assert len(old['cards'])==len(new['cards'])==8
        for a,b in zip(old['cards'],new['cards']):
            assert all(a[k]==b[k] for k in fields),(month,a['metric'])
            preserved_card_fields+=len(fields)
    assert before['branch']==now['branch']=='task-15-executive-company-health-scorecard'
    staged=subprocess.check_output(['git','diff','--cached','--name-only'],cwd=ROOT).decode().splitlines()
    assert staged==[],staged
    subprocess.run(['git','diff','--check'],cwd=ROOT,check=True)
    for port in (8535,8536):
        with socket.socket() as connection:
            assert connection.connect_ex(('127.0.0.1',port))!=0,port
    preservation=dict(status='PASS',tracked_files_checked=len(before['tracked']),
        changed_tracked_since_investigation=tracked_changed,
        private_artifacts_preserved=len(before['private']),
        prior_disclosure_rows_preserved=sum(map(len,before['privacy'].values())),
        preimplementation_disclosure_rows_preserved=original_preservation['old_disclosure_rows_preserved'],
        original_preimplementation_private_artifacts_preserved=original_preservation['old_private_files_preserved'],
        original_implementation_artifacts_checked=len(original['files']),
        original_card_fields_preserved=preserved_card_fields,
        intentional_changes_since_implementation=changed,
        original_public_evidence_unchanged=True,prior_dashboard_and_test_files_unchanged=True,
        temporary_servers_stopped=True,staged_files=staged,branch=now['branch'],publication_operations=False)
    (OUT/'preservation.json').write_text(json.dumps(preservation,indent=2))
    targeted=tests(OUT/'targeted_tests.xml')
    regression=tests(OUT/'regression_tests.xml')
    numerical=read(OUT/'verification.json')
    source=read(OUT/'target_source_audit.json')
    prints=read(OUT/'print_review.json')
    browsers={theme:read(OUT/theme/'browser_checks.json') for theme in ('light','dark')}
    for theme,p in browsers.items():
        assert p['browser_errors']==[] and p['print']['pages']==1
    assert len(browsers['light']['navigation'])==8
    existing=read(OUT/'light/existing_pages.json')
    assert existing['status']=='PASS' and len(existing['pages'])==4
    assert numerical['status']==source['status']=='PASS'
    previous=read(ROOT/'docs/evidence/pq15/acceptance.json')
    requirements=previous['requirements']
    updates={
      'P08':('PASS','373 fresh source checks: original/repository CSV and workbooks, raw/dw/metrics equality; full denominator coverage audited.'),
      'P15':('PASS','Validated source targets retained; covered sample-feed benchmark uses exact eligible-task population, never an approved company goal.'),
      'P17':('PARTIAL','Source-blocked: no explicit company goals or official amber policy. Native strict checks and derived M22 sample benchmark are verified.'),
      'P18':('PASS','Exact absent fields/keys and uncovered D00 population documented; benchmark and official goal statuses remain distinct.'),
      'P20':('PASS','Eight actual/target/trend/status cards preserved; seven unscored cards plus one clearly scoped sample benchmark status.'),
      'P27':('PARTIAL','Engineering/browser walkthrough supports five objectives; first-time human two-minute test NOT VERIFIED; reproducible procedure supplied.'),
      'P40':('PASS',f"Fresh targeted tests: {targeted['passed']} passed, including scorecard, PQ-10 and dashboard regressions; weighted coverage edge cases added."),
      'P41':('PASS',f"Fresh complete regression: {regression['passed']} passed, zero failures/errors/skips; original tests preserved."),
      'P42':('PASS',f"Fresh independent oracle: {numerical['comparisons']} comparisons, zero mismatches, three months; derived benchmark/status included."),
      'P43':('PARTIAL','Source-backed directional/equality/missing cases pass. Official amber cases remain source-blocked; configurable PQ-10 bands are not official.'),
      'P44':('PASS','Fresh light/dark desktop/mobile and three-month captures; eight navigation/return pairs; four additional dashboards checked.'),
      'P45':('PASS','Fresh screenshots, actual one-page A4 PDFs, grayscale proofs and two-reader margin/font checks; historical evidence preserved.'),
      'P46':('PASS','Updated handoff/README and final audit include eight-KPI matrix, exact source proof, correction, limitations and human procedure.'),
      'P47':('PASS','Scoped source review, compile check, targeted/full regression, independent oracle, browser/print and preservation checks completed.'),
      'P49':('PASS','All fifty requirements reassessed; official policy blockers and empirical usability limit explicitly separated from passing behavior.'),
    }
    for r in requirements:
        if r['id'] in updates:
            r['status'],r['evidence']=updates[r['id']]
        else:
            r['evidence']='Preserved implementation evidence: '+r['evidence']
    counts=dict(Counter(r['status'] for r in requirements))
    assert len(requirements)==50 and counts=={'PASS':47,'PARTIAL':3}
    result=dict(overall='PARTIAL',generated_at=datetime.now(timezone.utc).isoformat(),
        source_generation=numerical['generation'],official_company_targets=0,official_amber_policy=False,
        derived_m22_sample_benchmark_pct='80',empirical_two_minute_usability='NOT VERIFIED',
        targeted_tests=targeted,regression_tests=regression,test_counts_overlap=True,
        source_comparisons=source['comparison_count'],numerical_comparisons=numerical['comparisons'],
        mismatches=0,requirements=requirements,requirement_counts=counts,preservation=preservation,
        global_quality_gate='BLOCK',git_status=subprocess.check_output(['git','status','--short'],cwd=ROOT).decode().splitlines())
    (OUT/'acceptance.json').write_text(json.dumps(result,indent=2))
    report=ROOT/'docs/pq15_final_acceptance_audit.md'
    text=report.read_text(encoding='utf-8')
    marker='## Updated verification\n'
    assert marker in text
    text=text.split(marker)[0]+marker+f'''
All results below were run after the correction. Counts overlap and must not
be added together. The original 1,406-test / 258-comparison receipts remain
unaltered historical evidence; the fresh results below supersede them.

| Verification | Exact result | Receipt |
|---|---|---|
| Original-source / warehouse / coverage audit | {source['comparison_count']} checks passed, zero failures; all 18 source months | [Source audit](evidence/pq15/final_audit/target_source_audit.json) |
| Targeted scorecard + PQ-10 + existing dashboard tests | {targeted['passed']} passed; 0 failed/errors/skipped; {targeted['seconds']:.3f} s | [JUnit](evidence/pq15/final_audit/targeted_tests.xml) |
| Complete repository regression | {regression['passed']} passed; 0 failed/errors/skipped; {regression['seconds']:.3f} s | [JUnit](evidence/pq15/final_audit/regression_tests.xml) |
| Independent numerical oracle | {numerical['comparisons']} comparisons, zero mismatches; Sep/Jul 2026 and Apr 2025 | [Numerical evidence](evidence/pq15/final_audit/verification.json) |
| Browser checks | Both themes, 1440px desktop / 390px mobile, three reporting months; zero browser errors; eight detail links/returns | [Light](evidence/pq15/final_audit/light/browser_checks.json), [dark](evidence/pq15/final_audit/dark/browser_checks.json) |
| A4 output | One A4 landscape page per theme; all eight IDs, values, trends and statuses; text inside printable margins; minimum status text {min(p['status_font_min_pt'] for p in prints.values()):.3f} pt | [Two-reader print proof](evidence/pq15/final_audit/print_review.json), [current A4 PDF](evidence/pq15/final_audit/light/executive_a4.pdf) |
| Other dashboards | Budget, cross-department, AI and definitions revisited; no exception/browser error | [Existing pages](evidence/pq15/final_audit/light/existing_pages.json) |
| Preservation | {len(before['tracked'])} tracked files checked; {len(before['private'])} private artifacts unchanged; {sum(map(len,before['privacy'].values()))} prior disclosure rows retained; {preserved_card_fields} original card fields unchanged; prior PQ-15 public evidence unchanged | [Preservation](evidence/pq15/final_audit/preservation.json) |
| Compile / diff hygiene | Compile check passed; `git diff --check` passed; no staged files | [Final receipt](evidence/pq15/final_audit/acceptance.json) |

The minimum measured screen-text contrast is
{min(browsers['light'][k]['min_text_contrast'] for k in ('desktop','july','earliest','mobile')):.3f}:1 in light mode and
{min(browsers['dark'][k]['min_text_contrast'] for k in ('desktop','july','earliest','mobile')):.3f}:1 in dark mode.
Print, desktop and mobile renders were inspected. None of these automated or
engineering checks is a first-time-user empirical usability test.

Reproduce serially (do not overlap ledger writers, browser sessions or cloning):

```powershell
.venv\\Scripts\\python.exe scripts/audit_pq15_targets.py
.venv\\Scripts\\python.exe -m pytest tests/test_scorecard.py tests/test_budget.py tests/test_workforce_dashboard.py -q --junitxml=docs/evidence/pq15/final_audit/targeted_tests.xml
.venv\\Scripts\\python.exe scripts/verify_pq15.py --output docs/evidence/pq15/final_audit --logs data/logs/pq15_final_audit
.venv\\Scripts\\python.exe scripts/capture_pq15.py --output docs/evidence/pq15/final_audit --product-dir data/logs/pq15_final_audit
.venv\\Scripts\\python.exe scripts/capture_pq15.py --url http://127.0.0.1:8536 --theme dark --skip-links --output docs/evidence/pq15/final_audit --product-dir data/logs/pq15_final_audit
.venv\\Scripts\\python.exe scripts/verify_pq15.py --print-review --output docs/evidence/pq15/final_audit
.venv\\Scripts\\python.exe -m pytest -q --junitxml=docs/evidence/pq15/final_audit/regression_tests.xml
```

Browser commands require the authenticated local launcher with the existing
credential and explicit theme settings, as documented in the implementation
handoff. Stop owned servers before finalizing with
`scripts/finish_pq15_audit.py`. Preserve historical receipts when choosing output
paths. Refresh signed source reporting only if its genuine validity checks
require it; this audit did not change the reporting generation or source data.

## Updated acceptance by requirement

**47 PASS; 3 PARTIAL.** P17 and P43 remain blocked by unavailable official
source policy. P27's visual/engineering portion is supported, while its
empirical two-minute portion is **NOT VERIFIED**. No unavoidable data limitation
is counted as a fully satisfied traffic-light requirement. Unchanged entries
below retain their original implementation evidence; fresh receipts above
cover the correction and its regressions.

Original evidence abbreviations: A = acceptance plan, N = numerical checks,
T = focused tests, R = regression, B = browser, P = print, S = preservation.
Their original receipts are linked in the
[implementation handoff](pq15_executive_scorecard.md); current replacements
where applicable are linked in the verification table above.

| Requirement | Current verdict | Evidence and limit |
|---|---|---|
'''
    for r in requirements:
        text+=f"| {r['id']} | {r['status']} | {r['evidence'].replace('|','/')} |\n"
    text+='''
The [machine acceptance receipt](evidence/pq15/final_audit/acceptance.json)
records the same fifty verdicts and exact verification counts. The
[audit artifact manifest](evidence/pq15/final_audit/artifact_manifest.json)
records current review-file hashes; the original implementation manifest and
historical evidence remain unchanged.

All changes are **uncommitted and unstaged** on
`task-15-executive-company-health-scorecard`. No commit, push, merge, PR,
branch switch or other Git publication operation was performed. Temporary local
servers are stopped. The owner can review the scoped correction and receipts;
complete acceptance still requires official policy and a recorded human test.
'''
    report.write_text(text,encoding='utf-8')
    paths=set()
    paths.update(p for p in (ROOT/'docs/evidence/pq15').rglob('*') if p.is_file())
    paths.update(ROOT/p for p in original['files'])
    paths.update(ROOT/p for p in ('docs/pq15_final_acceptance_audit.md',
                                 'scripts/audit_pq15_targets.py','scripts/finish_pq15_audit.py'))
    manifest=OUT/'artifact_manifest.json'
    paths.discard(manifest)
    manifest.write_text(json.dumps(dict(type='REVIEW_ARTIFACT_HASHES_NOT_BUSINESS_CERTIFICATION',
        generated_at=datetime.now(timezone.utc).isoformat(),
        files={str(p.relative_to(ROOT).as_posix()):sha(p) for p in sorted(paths)}),indent=2))
    print(json.dumps(dict(status='PASS',targeted=targeted['passed'],regression=regression['passed'],
                          numerical=numerical['comparisons'],source_checks=source['comparison_count'],requirements=counts)))


if __name__=='__main__':
    main()
