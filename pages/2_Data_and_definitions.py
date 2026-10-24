import streamlit as st

st.title('Data & definitions')
st.markdown('''
**Production certification is blocked.** The preserved original PQ-03 snapshot
is BLOCK (1 PASS / 13 FAIL). A separate remediated layer supports authenticated
local owner review of verified company workforce aggregates, with explicit
unavailable results and persistent privacy controls. This is not production
certification. Synthetic verification data remains a separate option.

**Headcount (M01):** distinct employees active at month end, with the department
and demographic attributes effective on that date. Exit dates are exclusive
for active headcount. **Hires (M02)** and **exits (M03)** use the department
effective at each event. Historical employee versions are not extra people.

The date selection uses month-end headcount and mix at its ending month. Hires
and exits sum the selected months. Change compares closing headcount with the
month end before the selected period. A zero opening balance has no percentage
change. Department movement can make change differ from hires less exits.

**Mix extension:** location tier, work mode and employee level are not dimensions
of the official 28 definitions. PQ-05 adds two privileged projection views and
reconciles their contributors to unchanged M01–M03. Only authorized aggregate
outputs reach the dashboard. These extra dimensions have no production approval.

**Synthetic privacy:** minimum five distinct people after filtering. Before any values or
filter options are released, the entire synthetic history must be composed of
groups of at least five people with identical published trajectories. A smaller
group withholds the entire product, including complementary totals. Repeated
supported selections cannot split those groups. Arbitrary employee, demographic,
daily and cross-product requests are unavailable. This proof does not claim
protection from external information or authorize real workforce reporting.

**Actual-company privacy:** the dictionary minimum for M01–M03 and workforce mix
is five distinct people. A persistent ledger retains all previous counts across
metrics, months, filters, categories, sessions and rebuilds. Large marginal totals
are allowed when exactly verified integer populations leave small intersections
uncertain: each small observed profile can be empty or contain at least five
people while preserving every released total. Complementary/filter differences
revealing a small count are withheld. Solver errors or timeouts fail closed.
Unsafe categories are combined without their component names; unavailable time
points stay gaps. This protects count disclosure, not arbitrary external knowledge.

**Access:** the dedicated local launcher binds only 127.0.0.1, rotates its private
credential and provides automatic local access. Non-loopback Host/Origin and
forwarded/proxy headers cannot receive automatic access. Never publish or proxy
this local-owner launcher. Externally accessible deployments require explicit
authentication; production SSO remains outstanding.

**Current reporting quality:** 12 PASS / 1 FAIL / 1 NOT_EVALUATED. C01 retains the
June ledger discrepancy. C14 passes suppression enforcement at the authenticated
workforce interface; small candidates remain in the restricted audit, separate
from actual disclosure violations. C11 cannot evaluate empty current AI feeds. C04 runs against
accepted facts despite the empty AI table and finds no employee orphans. These
results do not rewrite the historical original-data BLOCK or certify production.

**Synthetic authorization and quality:** the trusted local host supplies an opaque viewer
session, database and signing key. Every release rechecks the existing signed
full 14-check quality evidence, freshness, source lineage and all 28 metric
definitions, plus the extension integrity. The local synthetic viewer is shared
by demo users; production SSO, roles and scoped approvals remain future work.

**Preserved limits:** original M20 is unavailable on the uncorrected snapshot.
The reporting-layer invoice repair uses payment evidence; all formulas remain
unchanged. Payroll-ledger discrepancies still withhold affected financial
results. Expired AI scores are not refreshed artificially; M27 lacks accepted
predictions and M28 lacks matching actuals. No values are invented.
The five PQ-04 owner checks were completed on 2026-10-23 using synthetic data.
''')
