# PQ-15 acceptance plan (before implementation)

Scope: an authenticated company scorecard in the existing Streamlit application,
with exactly eight dictionary KPIs. Preserve PQ-01–PQ-14, source data, signed
history and all Git ownership boundaries.

Official inputs inspected: working-kit Project Overview and Task Playbook,
workbook README and metric dictionary, repository metric SQL, reporting services,
PQ-04–PQ-14 documentation, and the PQ-10 validated target warehouse.

Acceptance criteria:

1. Eight governed KPIs with definitions, units, grains, coverage and destinations.
2. Actuals reconcile independently to governed views; privacy authorization is
   inherited from existing services and whole native task cells.
3. Calendar-month selection updates actuals, target records and comparable
   previous-month trends, with no cross-period substitution.
4. Only source-supported targets/rules are official. Department targets are never
   assigned to company aggregates. No official amber band is currently supplied.
5. Missing inputs, targets, history, snapshots and restricted values are explicit.
6. Eight working detail actions, accurate destination filter context, and return.
7. Readable desktop/mobile/light/dark UI and a verified single A4 printed page.
8. Focused arithmetic, boundary, source, authentication and integration tests,
   independent numerical evidence, actual browser evidence and regression checks.
9. Eight-KPI rationale, five-KPI tradeoff, complete P01–P50 assessment and the
   required eighteen-section handoff, with evidence-backed acceptance labels.
10. Read-only Git use; source/private-history preservation and clean diff checks.

Source constraints established before implementation: targets exist only for
department-month M04/M11/M13/M22; no company target, amber threshold or budget
approval history is supplied. M05 is the dictionary's recommended headline
retention measure. M21 is a single 30 September 2026 snapshot. M22 is a sample
feed attributed by whole sprint end month. Source reporting ends September 2026.
The current AI quality BLOCK remains; this is authenticated internal review.
