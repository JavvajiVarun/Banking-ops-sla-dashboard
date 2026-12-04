# WCIB Operations - SLA Performance Readout (Nov 2026)

**Headline:** Overall SLA attainment was **86.2%** in November vs a trailing-12-month
average of **88.0%**. The gap is concentrated in one product: **ACH Returns**.

## What happened
- ACH Returns SLA fell from **89.6%** (Jan-Jun 2026 avg) to **66.0%** (Jul-Nov 2026 avg).
- No other product moved more than 0.9 pts over the same period.
- Case volume is up **14% year over year**; Payments Ops now needs ~**13.0 FTE**
  of handle time per month vs ~11.5 a year ago.

## Why
- The breach increase is concentrated in two issue types (last 90 days vs same period last year):
  - **ACH Returns / Amount discrepancy**: breach rate
    10% -> 64%
  - **ACH Returns / Missing information**: breach rate
    9% -> 63%
- Month-end makes it worse: SLA is 80.0% in the last 3 days of the month vs 88.8% otherwise.

## Recommendations
1. Add ~1.5 FTE of capacity to Payments Ops (hire or cross-train), prioritising month-end weeks.
2. Fix intake for ACH Returns: require complete client data at submission and auto-route
   "Missing information" cases back to the client on day 0.
3. Add a DOMO alert when ACH Returns cases stay open past 75% of their SLA.

*Source: vw_monthly_scorecard, vw_breach_drivers, vw_team_workload. Data is synthetic.*
