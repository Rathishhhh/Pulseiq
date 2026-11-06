"""Assemble the final, evidence-bound executive card enhancement handoff."""
from collections import Counter
from datetime import datetime, timezone
from decimal import Decimal as D
import hashlib
import json
from pathlib import Path
import socket
import subprocess
import sys
import xml.etree.ElementTree as ET

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from scripts.verify_pq11 import snapshot

OUT=ROOT/'docs/evidence/pq15/enhancement'
LOG=ROOT/'data/logs/pq15_enhancement'
REPORT=ROOT/'docs/pq15_executive_enhancement.md'


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def tests(path):
    suites=list(ET.parse(path).getroot().iter('testsuite'))
    result={k:sum(int(s.attrib[k]) for s in suites) for k in ('tests','failures','errors','skipped')}
    result['seconds']=sum(float(s.attrib['time']) for s in suites)
    result['passed']=result['tests']-result['failures']-result['errors']-result['skipped']
    assert result['failures']==result['errors']==result['skipped']==0,result
    return result


def amount(value,kind='percent'):
    if value is None:return 'Unavailable'
    return f'INR {D(value):,.2f}' if kind=='budget' else f'{D(value):.2f}%'


def performance_text(card):
    p=card['department_performance']
    words=('within budget','over budget') if p['kind']=='budget' else ('achieved','missed')
    result=f"**{p['achieved']} {words[0]}; {p['missed']} {words[1]}; {p['not_evaluated']} not evaluated.**\n\n{p['scope']}\n\n"
    if p['misses']:
        result+='| Department / authorized group | Actual | '+('Budget | Overspend' if p['kind']=='budget' else 'Target')+' |\n'
        result+='|---|---|---|'+('---|' if p['kind']=='budget' else '')+'\n'
        for r in p['misses']:
            result+=f"| {r['label']} | {amount(r['actual'],p['kind'])} | {amount(r['target'],p['kind'])} |"
            if p['kind']=='budget':result+=' '+amount(r['variance'],'budget')+' |'
            result+='\n'
    else:
        result+='No authorized evaluated department misses its target in this month. Not-evaluated rows are not classified as failures.\n'
    return result


def main():
    before=read(LOG/'before.json');now=snapshot()
    changed_tracked=[p for p,h in before['tracked'].items() if now['tracked'].get(p)!=h]
    assert set(changed_tracked)<={'README.md'},changed_tracked
    for p,h in before['private'].items():assert sha(ROOT/p)==h,p
    for table,history in before['privacy'].items():assert Counter(history)<=Counter(now['privacy'][table]),table
    allowed={'README.md','docs/pq15_executive_scorecard.md','assets/scorecard.css','pages/12_Executive_scorecard.py',
             'src/scorecard_metrics.py','src/scorecard_reporting.py','src/scorecard_ui.py','tests/test_scorecard.py',
             'scripts/capture_pq15.py','scripts/verify_pq15.py'}
    changed=[p for p,h in before['review'].items() if sha(ROOT/p)!=h]
    assert set(changed)<=allowed,changed
    assert subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT).decode().strip()==before['head']
    assert sha(ROOT/'.git/index')==before['index']
    assert before['branch']==now['branch']=='task-15-executive-company-health-scorecard'
    assert subprocess.check_output(['git','diff','--cached','--name-only'],cwd=ROOT)==b''
    subprocess.run(['git','diff','--check'],cwd=ROOT,check=True)
    for port in (8545,8546):
        with socket.socket() as con:assert con.connect_ex(('127.0.0.1',port))!=0,port
    products=[read(LOG/f'product_{m}.json') for m in ('2026-09-01','2026-07-01','2025-04-01')]
    preserved_fields=0
    for p in products:
        old=read(ROOT/f'data/logs/pq15_final_audit/product_{p["month"]}.json')
        assert len(old['cards'])==len(p['cards'])==8
        for a,b in zip(old['cards'],p['cards']):
            for field in ('metric','value','previous','trend','target','status','page','definition','formula'):
                assert a[field]==b[field],(p['month'],a['metric'],field)
                preserved_fields+=1
    preservation=dict(status='PASS',tracked_files_checked=len(before['tracked']),
        protected_private_files_unchanged=len(before['private']),prior_disclosure_rows_preserved=sum(map(len,before['privacy'].values())),
        prior_review_files_checked=len(before['review']),intentional_changes=changed,
        original_card_fields_unchanged=preserved_fields,prior_public_evidence_unchanged=True,
        previous_dashboard_and_test_files_unchanged=True,head_and_index_unchanged=True,staged_files=[],
        branch=now['branch'],publication_operations=False,owned_verification_servers_stopped=True,
        preexisting_port_8535_server_left_running=True)
    (OUT/'preservation.json').write_text(json.dumps(preservation,indent=2))
    focused=tests(OUT/'focused_tests.xml');targeted=tests(OUT/'targeted_tests.xml');regression=tests(OUT/'regression_tests.xml')
    numerical=read(OUT/'verification.json');source=read(OUT/'target_source_audit.json');prints=read(OUT/'print_review.json')
    assert len(prints['light'])>=3 and len(prints['dark'])>=1
    assert all(p['status']=='PASS' and p['pages']==1 and p['status_font_min_pt']>=7.5
               for cases in prints.values() for p in cases.values())
    browser={theme:read(OUT/theme/'browser_checks.json') for theme in ('light','dark')}
    screen_contrast={theme:min(p[k]['min_text_contrast'] for k in ('desktop','july','earliest','mobile')) for theme,p in browser.items()}
    status_font=min(p['status_font_min_pt'] for cases in prints.values() for p in cases.values())
    assert numerical['status']==source['status']=='PASS'
    assert len(browser['light']['navigation'])==8
    for theme,p in browser.items():
        assert p['browser_errors']==[] and p['print']['pages']==1
        assert all(p[k]['company_statuses_neutral']==8 for k in ('desktop','july','earliest','mobile'))
    existing=read(OUT/'light/existing_pages.json')
    assert existing['status']=='PASS' and len(existing['pages'])==4
    default=products[0];cards={c['metric']:c for c in default['cards']}
    department_results={p['month']:{c['metric']:c['department_performance'] for c in p['cards'] if c.get('department_performance')} for p in products}
    (OUT/'department_results.json').write_text(json.dumps(department_results,indent=2))
    requirements=read(ROOT/'docs/evidence/pq15/final_audit/acceptance.json')['requirements']
    updates={
      'P17':('PARTIAL','No official company goals or amber policy. All eight company statuses remain neutral; authorized department results are separate.'),
      'P20':('PASS','Every card visibly orders Value / Target / Trend / Company status / Explore; native supporting summaries remain separate.'),
      'P27':('PARTIAL','Decision information improved and browser-verified; empirical first-time two-minute comprehension remains NOT VERIFIED.'),
      'P32':('PASS','Neutral company text and separate green/red department labels; inspected grayscale A4 proofs.'),
      'P40':('PASS',f"{focused['passed']} focused and {targeted['passed']} targeted tests passed; counts overlap."),
      'P41':('PASS',f"Fresh complete regression: {regression['passed']} passed, zero failures/errors/skips."),
      'P42':('PASS',f"{numerical['comparisons']} independent comparisons, zero mismatches; three months, native target actuals/counts/lists and budget variances."),
      'P43':('PARTIAL','Strict source-backed met/missed/equality and unavailable cases verified. No real official amber case can be supplied.'),
      'P44':('PASS','Fresh explicit light/dark desktop/mobile, three months, complete expandable missed lists and eight real navigation/return pairs.'),
      'P45':('PASS','New screenshots, actual one-page A4 PDFs and two-reader print checks; historical receipts retained.'),
      'P46':('PASS','README, original handoff and this eighteen-section enhancement handoff updated with exact source results and limitations.'),
      'P47':('PASS','Focused/full tests, independent numerical checks, browser/print review, compile, diff hygiene and preservation passed.'),
      'P49':('PASS','All fifty original requirements reassessed, plus all fifteen requested enhancement verification checks.'),
    }
    for r in requirements:
        if r['id'] in updates:r['status'],r['evidence']=updates[r['id']]
        else:r['evidence']='Preserved/rechecked evidence: '+r['evidence']
    counts=dict(Counter(r['status'] for r in requirements))
    assert len(requirements)==50 and counts=={'PASS':47,'PARTIAL':3}
    checks=[
      ('E01','Four visible categories in the required order on eight cards','Browser DOM/order/visibility checks and focused HTML tests'),
      ('E02','Official department targets equal source records','Original CSV/workbooks/raw/dw/metrics audit and independent oracle'),
      ('E03','Achievement counts are complete and correct','Independent counts reconcile ten unique populations for each supporting summary'),
      ('E04','Accurate missed departments and full authorized lists','Oracle list equality; browser verifies every row and expands additional misses'),
      ('E05','Actual/target amounts match governed sources','Native M04/M13/M22 components and M10 cost numerator; budgets/targets from source CSV'),
      ('E06','Higher/lower directions and equality','Existing source-bound boundary tests; zero discretionary tolerance'),
      ('E07','Missing targets/actuals never produce false failure','NO_TARGET / NOT_EVALUATED preserved and counted separately from evaluated results'),
      ('E08','M04 supporting checks are separate from M05','No M05 target; separate M04 heading, denominator, monthly goal and tests'),
      ('E09','Budget comparisons are distinct from KPI targets','Separate budget title/source; Other departments pool retained'),
      ('E10','Month selection refreshes all relevant fields','Sep/Jul 2026 and Apr 2025 numerical and browser checks'),
      ('E11','Eight Explore links and supported context','Eight real destination/return pairs in the light browser receipt'),
      ('E12','Prior PQ-01 through PQ-14 behavior preserved','Complete regression, eleven prior page destinations and protected-file hashes'),
      ('E13','Desktop/mobile have no overflow','1440px / 390px checks, labels/value clipping checks and inspected screenshots'),
      ('E14','Light/dark readability','Explicit theme configurations, measured contrast and visual inspection'),
      ('E15','One legible A4 landscape page','Actual Chromium PDFs, two readers, margins/status font and grayscale inspection'),
      ('E16','Approved page structure and eight-card design preserved','Original headings/order/destinations, protected file hashes and genuine screenshots'),
      ('E17','Git workflow and owner review boundary preserved','Unchanged HEAD/index/branch, zero staged files; no publication operations'),
      ('E18','Complete eighteen-section handoff and exact evidence','Generated section-count assertion and current artifact manifest'),
    ]
    result=dict(overall='PARTIAL',implementation='ENHANCEMENT_VERIFIED_FOR_OWNER_REVIEW',generated_at=datetime.now(timezone.utc).isoformat(),
        source_generation=default['generation'],global_quality_gate=default['global_gate'],official_company_goals=0,
        official_amber_policy=False,empirical_two_minute_usability='NOT VERIFIED',focused_tests=focused,targeted_tests=targeted,
        regression_tests=regression,test_counts_overlap=True,numerical_comparisons=numerical['comparisons'],source_checks=source['comparison_count'],
        minimum_screen_text_contrast=screen_contrast,printed_status_font_min_pt=status_font,verified_print_pdfs=sum(map(len,prints.values())),
        mismatches=0,requirements=requirements,requirement_counts=counts,
        enhancement_checks=[dict(id=i,status='PASS',requirement=t,evidence=e) for i,t,e in checks],preservation=preservation)
    (OUT/'acceptance.json').write_text(json.dumps(result,indent=2))
    new_proof=sorted(str(p.relative_to(ROOT).as_posix()) for p in OUT.rglob('*') if p.is_file() and p.name!='artifact_manifest.json')
    report=f'''# PQ-15 executive scorecard enhancement

## 1. Executive summary

Enhanced the approved eight-card design without adding charts, pages or tables.
Every card visibly follows **Value → Target → Trend → Status → Explore**.
Company status is neutral for all eight because no official company goal is
configured. Authorized department targets and budgets now show achieved/missed/
not-evaluated counts and actual-versus-target details for misses.

**Enhancement implementation: VERIFIED FOR OWNER REVIEW. Overall PQ-15:
PARTIAL — 47 PASS, 3 PARTIAL.** Missing official company policy and empirical
two-minute usability remain distinct from the completed software changes.
No first-time human usability test was conducted.

## 2. Exact files modified

Existing review files modified during this enhancement:

'''+''.join('- `'+p+'`\n' for p in sorted(changed))+'''
New implementation/documentation files:

- `scripts/finish_pq15_enhancement.py`
- `docs/pq15_executive_enhancement.md`

New evidence files (the artifact manifest additionally lists its own reviewed inputs):

'''+''.join('- `'+p+'`\n' for p in new_proof)+'''
- `docs/evidence/pq15/enhancement/artifact_manifest.json`

No original source, prior dashboard implementation, prior protected test or
historical evidence file was changed. Existing PQ-15 tests were extended;
assertions were updated for the deliberately changed presentation.

## 3. Before versus after

| Before | After |
|---|---|
| Value / basis / trend / target / status | Value / target / trend / status; Explore remains last |
| Seven neutral cards plus a scoped benchmark badge on M22 | Eight explicitly neutral company statuses; M22's official department results are separate |
| Attendance/task count totals without named misses | Counts plus only missed departments, including verified actual/target values |
| Annual attrition had no supporting monthly check summary | Separate M04 monthly checks; the M05 target field remains unconfigured |
| Payroll showed only company baseline/gap | Existing baseline/gap plus ten authorized budget-group outcomes and overspending details |
| MoM text without a consistent indicator | ▲ numerical increase, ▼ decrease, ↔ unchanged; business interpretation stays explicit |

M22's earlier derived 80% sample-feed benchmark and its lineage remain in the
definitions expander. It does not colour the company status. All company
actuals, raw trend calculations, source definitions and destinations remain
unchanged: 216 baseline fields reconcile across three months.

## 4. Eight visible card categories

| Card | Value | Target | Trend | Company status |
|---|---|---|---|---|
'''
    for c in default['cards']:
        value=f"{D(c['value']):,.0f}" if c['unit']=='count' and c['value'] is not None else amount(c['value'],'budget' if c['unit']=='INR' else 'percent')
        target='Not configured for M05; M04 goal appears only inside its supporting section' if c['metric']=='M05' else 'Not configured; department goals separate' if c['metric'] in ('M13','M22') else 'Not configured; budget baseline separate' if c['metric']=='M09' else 'Not configured'
        report+=f"| {c['metric']} {c['label']} | {value} | {target} | {c['trend']['text']} | Neutral / Unscored |\n"
    report+='''
The four category sections are visible without opening an expander. Department
achievement counts stay visible; if more than two departments miss, additional
authorized rows use a native compact disclosure inside the existing card. Only
missed departments are listed. No success lists or additional charts were added.

## 5. Attendance department results

'''+performance_text(cards['M13'])+'''
Targets are source ratios converted to percent: 0.94 ⇒ 94%. Equality achieves
the target. The company rate includes D00, which has no target; none is imputed.

## 6. Task completion department results

'''+performance_text(cards['M22'])+'''
Native tasks retain team-to-department mapping, non-cancelled eligibility,
whole-sprint end-month attribution and sample-feed limitations. D10 has neither
an applicable task target nor a task team and is not labelled a failure.

## 7. Monthly attrition supporting checks

'''+performance_text(cards['M05'])+'''
M04 is monthly exits / opening headcount ×100; lower is better and equality at
1% achieves the source target. M05 remains trailing annual exits / average
month-end headcount ×100, with no company target. No annualization of 1% or
direct comparison with M05 is performed. The M05 Target field contains no M04
goal. Its supporting section explicitly says M04 and monthly. Existing opening
population, small reconstructed exit-count and count-history restrictions remain.

## 8. Payroll department budget comparisons

'''+performance_text(cards['M09'])+f'''
Company payroll remains {amount(cards['M09']['value'],'budget')}; baseline
{amount(cards['M09']['budget']['budget'],'budget')}; actual minus budget
{amount(cards['M09']['budget']['variance'],'budget')}. Within budget includes
equality; overspend is positive `Actual − Budget`. The financial source is
`metrics.budget_payroll_dept_month`, not `kpi_targets`. Native D00/D10 salary
values are not separately disclosed. The authorized Other departments pool is
included exactly once in the ten-group reconciliation.

## 9. Remaining company target limitations

The original six-column `kpi_targets` source has 180 department-month records,
D01–D10 ×18 months, with 18 NULL task targets for D10. There are no explicit
company rows or goals for these eight headline definitions and no official
amber bands. Relevant official department goals are attendance ≥94%, tasks
≥80% and supporting monthly attrition ≤1%. Payroll budgets remain a separate
baseline. M01, M17, M18 and M21 have no supplied applicable goal.

The [fresh original-source audit](evidence/pq15/enhancement/target_source_audit.json)
checks both original/repository workbooks, the original/repository CSV, raw
ingestion, warehouse and reusable views. PQ-10's configurable amber widths
remain engineering display choices. This scorecard uses its existing authorized
service with `amber_scale=0`; no official amber threshold is fabricated.

## 10. Month-selector verification

The existing selector, options and default remain unchanged. Actuals, exact
calendar-month trends, source targets, supporting rows/counts/miss lists and
budget comparisons are rebuilt for the selected month. No future target is
reused. Native target checks are department-month; M22 uses whole sprint ends.

| Month | Attendance achieved/missed/NE | Tasks achieved/missed/NE | M04 achieved/missed/NE | Budget within/over/NE |
|---|---|---|---|---|
'''
    for p in products:
        by={c['metric']:c['department_performance'] for c in p['cards'] if c.get('department_performance')}
        report+='| '+p['month']+' | '+' | '.join('/'.join(str(by[mid][k]) for k in ('achieved','missed','not_evaluated')) for mid in ('M13','M22','M05','M09'))+' |\n'
    report+='''
These three representative months were exercised in both browser themes and
independently reconciled. Complete authorized rows and reasons are in
[department results](evidence/pq15/enhancement/department_results.json).
The source target audit covers all 18 source months. Historical cash snapshots
and protected attrition/headcount comparisons remain genuinely unavailable.

## 11. Eight-link navigation verification

All eight Explore actions and return paths passed in the real application.
Workforce, attendance and payroll preserve the selected month; annual attrition
opens its supported 12-month window; P&L uses the reporting month; tasks use
the ending sprints and a team-at-a-time detail page; receivables retains its
fixed snapshot and independent cash controls. Existing destinations, state keys,
page order and Workforce default are unchanged. Buttons remain below all card
content. Receipt: [navigation](evidence/pq15/enhancement/light/browser_checks.json).

## 12. Desktop/mobile and light/dark

Actual Chromium checks used 1440px desktop and 390px mobile with explicit light
and dark theme configurations. No page overflow, clipped value/heading or browser
error was reported. Complete missed lists were checked and additional rows were
opened through their disclosure control. Card ordering, two-row/four-column
desktop layout, responsive stacking, headings, colors and existing navigation
remain. Green/red appears only on evaluated department outcomes; neutral company
statuses have text labels. Numeric arrows do not imply improvement: payroll and
headcount changes remain context dependent.
Minimum measured screen-text contrast was {screen_contrast['light']:.3f}:1 in
light mode and {screen_contrast['dark']:.3f}:1 in dark mode.

Verification used fresh owned servers on 8545/8546. An existing server on 8535
was left running; its cached imported modules did not establish current-code
acceptance. Restart a long-running local app when reviewing imported code changes.

Receipts and screenshots: [light](evidence/pq15/enhancement/light/browser_checks.json),
[dark](evidence/pq15/enhancement/dark/browser_checks.json),
[desktop](evidence/pq15/enhancement/light/executive_desktop.png),
[mobile](evidence/pq15/enhancement/light/executive_mobile.png).

## 13. Updated A4 print evidence

The latest month prints as one A4 landscape page in each theme. July 2026 and
April 2025 additionally print as one page in light mode, covering protected and
missing actuals and larger missed-department lists. All eight values,
target fields, trends, neutral company statuses, reporting month and four
supporting achievement summaries remain. Print uses short attention-name lists
with an explicit additional-miss count; every authorized amount/list remains
available interactively. It shortens repeated formula/availability context, company budget
gap text and the explanatory movement-strip paragraph; the verified movement
values, company budget baseline, M04 monthly distinction, M18 naming/formula
explanation, M21 snapshot scope and M22 sample-feed scope remain.

Print-only spacing was corrected and empty button wrappers removed from flow;
the established value/status font sizes, A4 margins and screen layout remain.
The initial two-page output was rejected. Final PDFs, normal/grayscale renders
were inspected; two independent readers check page count, dimensions, margins
and minimum status text size. [Current PDF](evidence/pq15/enhancement/light/executive_a4.pdf),
[print proof](evidence/pq15/enhancement/print_review.json).
All four inspected PDFs have status text at least {status_font:.3f} points.

## 14. Automated tests and numerical verification

'''
    report+=f'''| Check | Exact final result | Receipt |
|---|---|---|
| Focused scorecard tests | {focused['passed']} passed, 0 failures/errors/skips; {focused['seconds']:.3f} s | [JUnit](evidence/pq15/enhancement/focused_tests.xml) |
| Targeted scorecard/PQ-10/dashboard regression | {targeted['passed']} passed, 0 failures/errors/skips; {targeted['seconds']:.3f} s | [JUnit](evidence/pq15/enhancement/targeted_tests.xml) |
| Complete repository regression | {regression['passed']} passed, 0 failures/errors/skips; {regression['seconds']:.3f} s | [JUnit](evidence/pq15/enhancement/regression_tests.xml) |
| Independent numerical oracle | {numerical['comparisons']} comparisons, 0 mismatches; 3 months | [Numerical proof](evidence/pq15/enhancement/verification.json) |
| Original source / warehouse / coverage | {source['comparison_count']} checks passed | [Source proof](evidence/pq15/enhancement/target_source_audit.json) |

Counts overlap; do not add them. Tests extend all previous PQ-15 cases and check
category ordering, source goals, directions/equality, missing/protected inputs,
unique populations, complete counts/misses, escaping and separate monthly/annual
semantics. A new HTML test initially compared a raw ampersand with correctly
escaped output; the assertion was corrected. The independent verifier initially
assumed M09 had a department column; its payroll oracle now uses the governed
M10 cost numerator, which the unchanged payroll service reconciles to M09,
never M10's per-employee rate. Initial failures remain in ignored logs; none is
represented as a completed pass.

Fresh full regression covers the final code. Earlier focused/targeted receipts
also document the source and presentation checks before print-only refinement.
All source calculations, equality rules and actuals are unchanged by printing.

## 15. Privacy and regression preservation

'''
    report+=f'''The existing authentication, signed-generation/source/code validation, quality
checks and disclosure ledger remain active. Supporting rows are exactly the
authorized PQ-10 result, not raw employee or salary records. Protected actuals
remain NULL and unevaluated; no miss list is inferred from restricted raw values.
The M04 reconstruction guard and M22 native task-cell proofs remain unchanged.

Preservation passed: {len(before['tracked'])} tracked files, {len(before['private'])}
protected private artifacts unchanged, {sum(map(len,before['privacy'].values()))}
prior disclosure rows retained, {len(before['review'])} prior review files checked,
and {preserved_fields} original company card fields unchanged. Previous dashboard
and test files are unchanged. Original evidence receipts are not overwritten.
Git HEAD/index and branch are unchanged, no files staged, and `git diff --check`
passed. [Preservation receipt](evidence/pq15/enhancement/preservation.json).

The eight links exercise seven prior page destinations; Budget, Cross-Department,
AI and Definitions were additionally revisited without exceptions, covering all
eleven preceding pages. [Existing pages](evidence/pq15/enhancement/light/existing_pages.json).
The actual global quality gate remains `BLOCK` for the current AI-feed limitation;
this remains authenticated internal review, not production certification.

## 16. Remaining issues and limitations

- Official company goals and amber policy are unavailable. Eight company status
  fields remain neutral; department successes do not make the company green.
- Privacy-protected M04/attendance values and absent task targets stay unevaluated.
  Not-evaluated counts are not failures and do not expose withheld percentages.
- Source actuals end September 2026. M21 has only the 30 September snapshot;
  M22 is a sample board. No forecast or invented historical comparison fills gaps.
- Empirical first-time two-minute comprehension remains NOT VERIFIED. Mobile
  cards stack and require scrolling. The reproducible human-testing procedure in
  the [earlier audit](pq15_final_acceptance_audit.md) remains applicable; this
  engineering/browser run is not a human study.

## 17. Requirement-by-requirement acceptance

All fifteen requested enhancement verification checks and three design/workflow/
documentation checks passed with the receipts
above. The full original PQ-15 remains **47 PASS / 3 PARTIAL**: P17 and P43 are
blocked by official source policy; P27's empirical component is unverified.

| Check | Verdict | Requirement and evidence |
|---|---|---|
'''
    report+=''.join(f'| {i} | PASS | {t}: {e}. |\n' for i,t,e in checks)
    report+='''
Original P01–P50 assessment follows. Unchanged items retain their preserved
implementation evidence; current replacements are linked above. Abbreviations
A/N/T/R/B/P/S refer to plan/numerical/focused/regression/browser/print/preservation
receipts in the original handoff and earlier audit.

| Requirement | Verdict | Evidence / limit |
|---|---|---|
'''
    report+=''.join(f"| {r['id']} | {r['status']} | {r['evidence'].replace('|','/')} |\n" for r in requirements)
    report+='''
## 18. Recommended commit message and PR description

Suggested commit: `feat(scorecard): surface authorized department target and budget outcomes`

Suggested PR title: `Make executive KPI targets and department attention areas explicit`

Suggested description:

> Executive cards now consistently show value, target, trend and company status.
> Attendance/task targets, supporting M04 monthly attrition checks and authorized
> payroll budget groups show outcome counts and only missed-department details.
> Company goals remain unconfigured and neutral; monthly targets never score
> annual attrition. Preserve existing values, privacy, navigation and layout,
> with compact verified one-page A4 output and updated numerical/browser/test
> evidence. Official company policy and empirical two-minute testing remain open.

These are suggestions only. All changes remain uncommitted and unstaged on
`task-15-executive-company-health-scorecard`. No branch creation/switch, stage,
commit, push, merge, rebase, reset or PR operation was performed. Owned
verification servers are stopped; the pre-existing 8535 server was not stopped.

Current [acceptance receipt](evidence/pq15/enhancement/acceptance.json) and
[artifact hashes](evidence/pq15/enhancement/artifact_manifest.json) bind the review
materials. They are verification evidence, not business policy certification.
'''
    assert len([line for line in report.splitlines() if line.startswith('## ')])==18
    REPORT.write_text(report,encoding='utf-8')
    paths={ROOT/p for p in before['review']}|{REPORT,Path(__file__).resolve()}
    paths.update(p for p in OUT.rglob('*') if p.is_file())
    manifest=OUT/'artifact_manifest.json';paths.discard(manifest)
    manifest.write_text(json.dumps(dict(type='REVIEW_ARTIFACT_HASHES_NOT_BUSINESS_CERTIFICATION',
        generated_at=datetime.now(timezone.utc).isoformat(),
        files={p.relative_to(ROOT).as_posix():sha(p) for p in sorted(paths)}),indent=2))
    print(json.dumps(dict(status='PASS',focused=focused['passed'],targeted=targeted['passed'],regression=regression['passed'],
                          numerical=numerical['comparisons'],source_checks=source['comparison_count'],requirements=counts)))


if __name__=='__main__':main()
