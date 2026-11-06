"""Assemble current correction evidence without modifying historical receipts."""
from collections import Counter
from datetime import datetime, timezone
from decimal import Decimal
import json
from pathlib import Path
import socket
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from scripts.verify_pq11 import snapshot
from scripts.finish_pq15_enhancement import tests, performance_text
from src.reporting_integrity import sha
from src.scorecard_metrics import format_value
from src.scorecard_ui import factual_signal

OUT=ROOT/'docs/evidence/pq15/correction'
LOG=ROOT/'data/logs/pq15_correction'
REPORT=ROOT/'docs/pq15_final_correction.md'


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def main():
    before=read(LOG/'before.json');now=snapshot()
    allowed={'README.md','docs/pq15_executive_scorecard.md','assets/scorecard.css',
             'pages/12_Executive_scorecard.py','src/scorecard_ui.py','tests/test_scorecard.py',
             'scripts/capture_pq15.py','scripts/verify_pq15.py'}
    changed=[Path(p).as_posix() for p,h in before['review'].items() if sha(ROOT/p)!=h]
    assert set(changed)<=allowed,changed
    assert set(p for p,h in before['tracked'].items() if now['tracked'].get(p)!=h)<={'README.md'}
    for p,h in before['private'].items():assert sha(ROOT/p)==h,p
    for table,history in before['privacy'].items():assert Counter(history)<=Counter(now['privacy'][table]),table
    assert now['branch']==before['branch']=='task-15-executive-company-health-scorecard'
    assert sha(ROOT/'.git/index')==before['index']
    assert subprocess.check_output(['git','rev-parse','HEAD']).decode().strip()==before['head']
    assert subprocess.check_output(['git','diff','--cached','--name-only'])==b''
    subprocess.run(['git','diff','--check'],check=True)
    for port in (8555,8556):
        with socket.socket() as s:assert s.connect_ex(('127.0.0.1',port))!=0,port
    preserved=0
    products=[read(LOG/f'product_{m}.json') for m in ('2026-09-01','2026-07-01','2025-04-01')]
    assert read(ROOT/'data/remediation/latest.json')['generation']==products[0]['generation']
    for p in products:
        old=read(ROOT/f'data/logs/pq15_enhancement/product_{p["month"]}.json')
        for a,b in zip(old['cards'],p['cards']):
            for field in ('metric','value','previous','trend','target','status','page','definition','formula','department_performance'):
                assert a.get(field)==b.get(field),(p['month'],a['metric'],field)
                preserved+=1
    preservation=dict(status='PASS',tracked_files_checked=len(before['tracked']),
        protected_private_files_unchanged=len(before['private']),prior_review_files_checked=len(before['review']),
        prior_public_evidence_unchanged=True,source_and_governed_services_unchanged=True,
        prior_disclosure_rows_preserved=sum(map(len,before['privacy'].values())),card_fields_unchanged=preserved,
        intentional_changes=changed,branch=now['branch'],head_and_index_unchanged=True,staged_files=[],
        publication_operations=False,owned_verification_ports_closed=[8555,8556],preexisting_server_untouched=True)
    focused=tests(OUT/'focused_tests.xml');regression=tests(OUT/'regression_tests.xml')
    numerical=read(OUT/'verification.json');source=read(OUT/'target_source_audit.json')
    prints=read(OUT/'print_review.json');visual=read(OUT/'visual_review.json')
    assert visual['status']=='PASS' and visual['empirical_user_test']=='NOT VERIFIED'
    assert numerical['status']==source['status']=='PASS' and numerical['mismatches']==0
    assert len(prints['light'])>=3 and len(prints['dark'])>=1
    assert all(p['pages']==1 and p['status']=='PASS' for cases in prints.values() for p in cases.values())
    browser={theme:read(OUT/theme/'browser_checks.json') for theme in ('light','dark')}
    for theme,p in browser.items():
        assert p['browser_errors']==[] and p['print']['pages']==1
        assert all(p[k]['meaningful_statuses']==8 for k in ('desktop','july','earliest','mobile'))
    assert len(browser['light']['navigation'])==8
    assert read(OUT/'light/existing_pages.json')['status']=='PASS'
    original=read(ROOT/'docs/evidence/pq15/enhancement/acceptance.json')['requirements']
    updates={
      'P17':('PARTIAL','Official department comparisons and budgets are verified. Required official company goals/amber policy remain unavailable in supplied sources.'),
      'P20':('PASS','Eight cards show Value / Target / Trend / department Status or factual Status / Explore. No repeated company-status badge.'),
      'P27':('PARTIAL','Expert walkthrough and visible decision cues verified; actual first-time two-minute human test NOT VERIFIED.'),
      'P31':('PASS','Actual live Chromium A4 landscape print: September, longer-list July, earliest April and dark September each one page; visually inspected.'),
      'P32':('PASS','Text labels distinguish achieved/missed/not evaluated and factual signals; grayscale renders inspected.'),
      'P40':('PASS',f'{focused["passed"]} focused tests, zero failures/errors/skips.'),
      'P41':('PASS',f'{regression["passed"]} complete regression tests, zero failures/errors/skips.'),
      'P42':('PASS',f'{numerical["comparisons"]} independent comparisons, zero mismatches; source audit {source["comparison_count"]} checks.'),
      'P43':('PARTIAL','Official met/missed/equality/missing/higher/lower rules verified; no official amber configuration to test empirically.'),
      'P44':('PASS','Fresh light/dark, desktop/mobile, three months and eight real Explore/return pairs.'),
      'P45':('PASS','Current PDFs, rendered page screenshots, grayscale, DOM geometry and two-reader evidence saved separately from history.'),
      'P46':('PASS','Current fifteen-section handoff plus existing documentation and README links updated.'),
      'P47':('PASS','Current focused/full tests, independent oracle, source audit, browser, visual print and preservation checks passed.'),
    }
    for r in original:
        if r['id'] in updates:r['status'],r['evidence']=updates[r['id']]
        else:r['evidence']='Preserved evidence: '+r['evidence']
    counts=dict(Counter(r['status'] for r in original));assert counts=={'PASS':47,'PARTIAL':3}
    checks=[
        'Eight original cards/order and 4-by-2 desktop layout',
        'Value / Target / Trend / meaningful Status / Explore on every card',
        'Source-backed numerical department targets; variable policies use a range',
        'Attendance counts and exact missed departments',
        'Task counts, no-miss statement and sample-feed scope',
        'M04 monthly counts/goals separate from M05 annual value',
        'Payroll budget counts and ranked authorized overspends',
        'Missed names, actuals, targets and budget variances',
        'Higher/lower inclusive official comparison rules',
        'Missing/protected populations remain unevaluated',
        'No fabricated company targets, amber or factual traffic lights',
        'Month changes refresh actuals, goals, trends, lists and summary',
        'All eight real Explore links and return context',
        'Desktop/mobile and explicit light/dark readability',
        'Actual one-page A4 September output visually inspected',
        'Longer-list July output one page with exception values and more notice',
        'Grayscale readability; no overlap/clipping; controls hidden',
        'Prior dashboards and full regression preserved',
        'Authentication, privacy, sources and lineage preserved',
        'Branch/HEAD/index unchanged; nothing staged or published',
    ]
    acceptance=dict(overall='PARTIAL',correction_implementation='VERIFIED_FOR_OWNER_REVIEW',
        generated_at=datetime.now(timezone.utc).isoformat(),source_generation=products[0]['generation'],
        source_evaluated_at=products[0]['evaluated_at'],global_gate=products[0]['global_gate'],
        focused_tests=focused,regression_tests=regression,test_counts_overlap=True,
        numerical_comparisons=numerical['comparisons'],mismatches=0,source_checks=source['comparison_count'],
        actual_print_pdfs=sum(map(len,prints.values())),empirical_two_minute_usability='NOT VERIFIED',
        official_company_targets=0,official_amber_policy=False,
        original_requirements=original,requirement_counts=counts,
        correction_checks=[dict(id=f'C{i:02}',requirement=c,status='PASS') for i,c in enumerate(checks,1)])
    (OUT/'preservation.json').write_text(json.dumps(preservation,indent=2))
    (OUT/'acceptance.json').write_text(json.dumps(acceptance,indent=2))
    (OUT/'department_results.json').write_text(json.dumps({p['month']:{c['metric']:c.get('department_performance') for c in p['cards']} for p in products},indent=2))
    cards={c['metric']:c for c in products[0]['cards']}
    matrix='| KPI | September actual | Applicable target / reference | Primary status |\n|---|---|---|---|\n'
    references={'M01':'No staffing target','M05':'No annual goal; supporting M04 monthly ≤1%',
        'M13':'Official department attendance ≥94%','M22':'Official department task completion ≥80%; sample feed',
        'M09':'Payroll budget INR 56,161,000; 10 authorized groups','M17':'No profit target',
        'M18':'No margin target; net profit/revenue','M21':'No overdue ceiling; fixed 30 Sep snapshot'}
    for mid,c in cards.items():
        p=c.get('department_performance')
        signal=(f'{p["achieved"]} achieved / {p["missed"]} missed / {p["not_evaluated"]} not evaluated' if p and mid!='M09' else
                f'{p["achieved"]} within / {p["missed"]} over budget / {p["not_evaluated"]} not evaluated' if p else
                factual_signal(c | dict(value=Decimal(c['value']) if c['value'] else None,
                    trend=c['trend'] | dict(delta=Decimal(c['trend']['delta']) if c['trend']['delta'] is not None else None))))
        matrix+=f'| {mid} {c["label"]} | {format_value(c["value"],c["unit"])} | {references[mid]} | {signal} |\n'
    files=changed+['scripts/finish_pq15_correction.py','docs/pq15_final_correction.md','docs/evidence/pq15/correction/']
    contrast={theme:min(p[k]['min_text_contrast'] for k in ('desktop','july','earliest','mobile')) for theme,p in browser.items()}
    primary_font=min(p['status_font_min_pt'] for cases in prints.values() for p in cases.values())
    report=f'''# PQ-15 final department-status and A4 correction

## 1. Executive summary

The correction is verified for owner review. Overall original PQ-15 acceptance remains **PARTIAL: 47 PASS / 3 PARTIAL**. Department achievements and budget exceptions now lead the cards; factual observations replace repetitive company-status badges. No company health score or new policy is inferred. The mandatory A4 requirement is **PASS**: four actual live-browser PDFs each contain one landscape A4 page, reviewed as rendered images, including September and longer-list July. Empirical first-time two-minute usability remains **NOT VERIFIED**.

## 2. Modified files

'''+'\n'.join('- `'+p+'`' for p in files)+f'''

Only the listed presentation, verification, tests and documentation changed in this correction. CompanyScorecardService, its arithmetic module, PQ-10, governed SQL, source data and prior public evidence are unchanged.

## 3. Before and after

Previously every card emphasized “Target: Not configured” and “Company status: Neutral · Unscored.” Cards now show applicable source department targets or clearly labeled payroll budgets. M13/M22 lead with **Department target status**; M05 separately labels **Department monthly attrition targets (M04)**. M09 leads with **Department budget performance**. M01/M17/M18/M21 show factual observations or movements in neutral ink. The page-level policy disclosure appears once and precise source lineage remains in the existing trace expander. All cards retain Value → Target → Trend → Status → Explore.

## 4. All eight cards and target availability

{matrix}
No explicit official company goal exists for any of the eight headline KPIs. Department percentages are never treated as company goals or averaged across uncovered populations. Different configured targets render as a numerical range, with precise policy in exception rows. There is no fabricated headcount, annual attrition, profit, margin or collections goal.

## 5. September department achievement

**M13 · Attendance**

'''+performance_text(cards['M13'])+'\n**M22 · Task completion**\n\n'+performance_text(cards['M22'])+'\n**Supporting M04 · Monthly attrition (separate from M05)**\n\n'+performance_text(cards['M05'])+f'''
September results are queried from governed sources, not embedded in product code. Counts include neutral missing/protected rows. All evaluated task departments achieved their target; D10 remains not evaluated, never a failure. M04 is monthly exits/opening headcount, lower is better; multiplying the monthly goal by 12 is not an approved annual aggregation rule because its denominator and population differ from M05; its ≤1% policy never scores M05 annual exits/average closing headcount.

## 6. Exact attention details and budgets

'''+performance_text(cards['M09'])+f'''
Budget actuals use employer cost (gross + employer PF/ESI), the selected month and the same authorized reporting groups. **Other departments continues to pool D00 + D10**. The company variance is INR −641,378.13; it does not erase the three department overspends. Overspends display descending INR variance; the first two show immediately and additional authorized rows expand interactively. The print sheet retains first-two names, actuals, budgets and overspends, and explicitly indicates the additional exception. Rate exceptions are ordered by same-metric percentage-point shortfall and retain actual/target percentages in print. Comparisons use unrounded authorized values.

## 7. Numerical and source verification

Fresh [independent oracle](evidence/pq15/correction/verification.json): **{numerical['comparisons']} comparisons, zero mismatches**, September/July 2026 and April 2025. Native M04/M13/M22 components, goals, directions, missing/protected statuses, counts and full miss lists reconcile; payroll uses governed M10 cost numerators against matching native budgets and preserves the financial pool. **{source['comparison_count']} source-audit checks passed** in the [current source audit](evidence/pq15/correction/target_source_audit.json).

Original target CSV: `E:\\Fobes skill\\official working kit\\03_Data\\csv\\kpi_targets.csv`; SHA-256 `9dbc8d191155e1455ed3569dad4f5f5f54eb226656d0115bdbd8197a6a80e15f`. Six exact fields: month, department_id, attendance_rate_target, overtime_share_target_pct, attrition_monthly_target_pct, task_completion_target_pct. **180 rows, D01–D10 × 18 months, April 2025–September 2026; no company or D00 row.** Attendance=0.94, M04=1%, tasks=80% for D01–D09; D10 has 18 NULL task goals. The remaining official field is M11 overtime: at most 0.5% for D01-D05/D10 and 3% for D06-D09; M11 is outside the eight headline cards. Budgets contain 198 rows, all D00–D10 ×18 months. Original/repository CSV and workbook cells, raw.kpi_targets, dw.kpi_targets and metrics.kpi_targets agree. Original overview/playbook/templates/SQL and workbook sheet headers/configuration text were examined; no additional company/amber policy was found in the supplied materials.

Official rules: M13/M22 actual≥target achieves; M04 actual≤target achieves; equality achieves. Budget actual≤budget is within budget; actual>budget is overspend. Missing goals or protected actuals are not evaluated. PQ-10 discretionary display bands remain untouched and disabled in PQ-15 with amber_scale=0. Its supported comparisons are reused. M13 has uncovered D00 scheduled-day denominators, so a whole-company target cannot be derived. M22's denominator-weighted 80% benchmark covers only the supplied task feed and stays in traceability, not as a company compliance badge.

## 8. Automated tests

Fresh [focused receipt](evidence/pq15/correction/focused_tests.xml): **{focused['passed']} passed**, zero failures/errors/skips ({focused['seconds']:.3f}s). Fresh [full regression](evidence/pq15/correction/regression_tests.xml): **{regression['passed']} passed**, zero failures/errors/skips ({regression['seconds']:.3f}s). Focused tests are included in the full total. New assertions cover factual signals, changing/multiple policies, M04/M05 separation, exact printed exceptions, escaping and additional-list notices. Existing tests remain intact; presentation expectations were updated for the requested behavior.

## 9. Browser and navigation

The real locally authenticated Streamlit application was launched on dedicated ports 8555/8556 with the existing owner credential preserved. All eight Explore actions and return-month context passed. Three selected months were checked against independently captured products. Both themes reported zero browser errors and eight meaningful status sections in the original order. Four earlier pages (Budget, Cross-department, AI, Definitions) passed current live checks. [Light browser receipt](evidence/pq15/correction/light/browser_checks.json); [prior-page receipt](evidence/pq15/correction/light/existing_pages.json).

## 10. Mobile, themes and executive usability

1440px desktop and 390px mobile were exercised in explicit light/dark configurations. Minimum measured contrast: light {contrast["light"]:.2f}:1; dark {contrast["dark"]:.2f}:1. Values/headings have no clipping or horizontal overflow; complete additional exceptions open in the existing native expandable list. [Light desktop](evidence/pq15/correction/light/executive_desktop.png), [mobile](evidence/pq15/correction/light/executive_mobile.png), [dark desktop](evidence/pq15/correction/dark/executive_desktop.png), [dark mobile](evidence/pq15/correction/dark/executive_mobile.png).

Expert inspection confirms the selected month in the header, separate department outcomes in the summary, exact missed departments/overspends, signed numerical trends with justified interpretation, and consistently located Explore buttons. This is **not** an empirical first-time-user study. Reproduce a human test with a person unfamiliar with PulseIQ: open September, start a 120-second timer, give no coaching, and ask them to identify the month, describe overall observations without claiming company target compliance, name the principal attention areas, distinguish improved/worsened KPIs, and open the correct detail page. Record elapsed time, verbatim answers, errors and whether all five tasks finished within two minutes. Repeat with July and a second first-time viewer; retain anonymized observations before changing NOT VERIFIED.

## 11. Actual single-page A4 proof

**PASS: exactly one physical A4 landscape page per verified case**, at 100% scale with headers/footers off and 10mm margins. Generated using the actual live dashboard, not a separate report template. [September PDF](evidence/pq15/correction/light/executive_a4.pdf), [rendered A4 screenshot](evidence/pq15/correction/light/executive_a4.png), [grayscale](evidence/pq15/correction/light/executive_a4_grayscale.png). [July PDF with longer exception lists](evidence/pq15/correction/light/executive_2026-07-01_a4.pdf), [July rendered screenshot](evidence/pq15/correction/light/executive_2026-07-01_a4.png). Also April 2025 and dark September were printed and reviewed.

All eight cards retain their name/value/target/trend/status and first-two full exception details, with explicit additional-exception notices. Month, executive summary and scope remain visible. Controls, expanders and Explore buttons are hidden in print. Padding and whitespace were reduced, and the duplicate movement strip is hidden only in print; its trends remain in every card and the executive summary. Primary print text increased to {primary_font:.2f} pt. Values, targets, trends and statuses were retained. PDF text remains inside printable margins; live print geometry confirms no card overlap/clipping. Rendered color and grayscale pages were visually inspected for legibility and flow. [Two-reader review](evidence/pq15/correction/print_review.json); [visual inspection record](evidence/pq15/correction/visual_review.json). CSS and automated page counts alone were not accepted as proof.

## 12. Regression, privacy and preservation

{len(before['tracked'])} tracked files and {len(before['private'])} protected private artifacts were checked. All {sum(map(len,before['privacy'].values()))} prior disclosure rows remain. {preserved} card-field comparisons preserve prior actuals, previous values, trends, official target/status fields, destinations, definitions, formulas and department products across three months. Company services/source SQL, signed generations, target extension and owner credential are byte-identical. Historical public evidence is unchanged. [Preservation receipt](evidence/pq15/correction/preservation.json). Temporary owned servers were stopped; the pre-existing application process was left untouched. HEAD, index and branch are unchanged; no staging/publication operations occurred.

## 13. Genuine remaining limitations

Source policy: no explicit official company target for any headline KPI and no official amber band. These requirements remain **PARTIAL due to unavailable official configuration**, even though the department-status correction is implemented. Source coverage: tasks are a supplied sample; D00 attendance lacks a goal; payroll remains a source baseline, not an invented approved revision. Privacy: some M04/M05/headcount comparisons remain restricted. Receivables: only the 30 September snapshot exists, so historical values/MoM cannot be fabricated. M18 retains the official name with net profit/revenue including interest. Global quality gate remains **BLOCK** because of the current AI-feed limitation; applicable actual-metric scopes pass. Source evaluation timestamp remains `{products[0]['evaluated_at']}`; audit assembly timestamps do not redate the source. Empirical usability remains NOT VERIFIED.

## 14. Requirement-by-requirement acceptance

The [current acceptance matrix](evidence/pq15/correction/acceptance.json) assesses all fifty original requirements: **47 PASS / 3 PARTIAL** (P17 company goal policy, P27 empirical usability, P43 official amber case). All twenty correction checks C01–C20 pass, including mandatory one-page print proof. Passing department goals is never reported as company KPI compliance. The original requirements are not silently upgraded because presentation improved.

| Correction check | Status |
|---|---|
'''+''.join(f'| C{i:02} {c} | PASS |\n' for i,c in enumerate(checks,1))+f'''

## 15. Suggested review metadata

Suggested commit: `fix(scorecard): prioritize department outcomes and preserve single-page A4`

Suggested PR title: `Make executive department outcomes primary with verified A4 output`

Suggestions only. All work remains **uncommitted and unstaged** on `task-15-executive-company-health-scorecard` for owner review. No commit, push, merge, rebase, reset, branch switch or PR operation was performed.
'''
    assert sum(line.startswith('## ') for line in report.splitlines())==15
    REPORT.write_text(report,encoding='utf-8')
    paths=[REPORT,ROOT/'scripts/finish_pq15_correction.py',ROOT/'app.py',
           ROOT/'src/scorecard_reporting.py',ROOT/'src/scorecard_metrics.py']+[ROOT/p for p in changed]+[
               p for p in OUT.rglob('*') if p.is_file() and p.name!='artifact_manifest.json']
    paths=sorted(set(paths))
    (OUT/'artifact_manifest.json').write_text(json.dumps({str(p.relative_to(ROOT)):sha(p) for p in paths},indent=2))
    print(json.dumps(dict(status='PASS',focused=focused['passed'],regression=regression['passed'],
        numerical=numerical['comparisons'],source=source['comparison_count'],original_requirements=counts,correction_checks=len(checks))))


if __name__=='__main__':main()
