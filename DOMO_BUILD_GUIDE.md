# DOMO Build Guide

Goal: rebuild `outputs/dashboard_preview.png` as a live DOMO dashboard, then present `outputs/leadership_summary.md`.

## 0. Get DOMO
Sign up for the DOMO free trial at domo.com. A trial usually lasts about 30 days, so build everything in one or two weekends.

## 1. Load the data (choose one)
- **Simple:** Data Center → *Upload a spreadsheet* → upload each CSV from `outputs/`
  (`vw_daily_kpis`, `vw_monthly_scorecard`, `vw_breach_drivers`, `vw_team_workload`, `vw_exec_headline`).
- **Better for the resume:** load `data/ops_cases.csv` into Snowflake (`sql/01_schema_and_load_snowflake.sql`, then `02_kpi_views.sql`)
  and use DOMO's **Snowflake connector** to pull the views. Then you can say "Snowflake → DOMO pipeline".
- **Optional Magic ETL:** upload raw `ops_cases.csv` and rebuild `vw_daily_kpis` in DOMO Magic ETL
  (Formula tile for resolution hours, Group By tile). This shows you know DOMO's own ETL.

## 2. Beast Modes (DOMO calculated fields) on `vw_daily_kpis`
```sql
-- SLA Rate (weighted correctly; never average a rate)
SUM(`cases_met_sla`) / NULLIF(SUM(`cases_closed`), 0)

-- Breaches
SUM(`cases_closed`) - SUM(`cases_met_sla`)

-- SLA Status flag (for conditional colouring)
CASE WHEN SUM(`cases_met_sla`) / NULLIF(SUM(`cases_closed`),0) >= 0.90 THEN 'On target'
     WHEN SUM(`cases_met_sla`) / NULLIF(SUM(`cases_closed`),0) >= 0.85 THEN 'Watch'
     ELSE 'Breach' END
```

## 3. Cards (one page, top to bottom)
| # | Card | Type | Dataset / fields |
|---|------|------|------------------|
| 1 | Cases this month | Single value | `vw_exec_headline.cases_this_month` |
| 2 | SLA % this month vs T12M | Single value + comparison | `sla_rate_this_month`, `sla_rate_trailing_12m` |
| 3 | Avg resolution hours | Single value | `avg_resolution_hours_this_month` |
| 4 | SLA % by product over time | Multi-line, 90% goal line | `vw_daily_kpis`, x = month(received_date), Beast Mode *SLA Rate*, series = product |
| 5 | Monthly volume | Stacked bar | `vw_daily_kpis`, sum `cases_received`, series = team |
| 6 | Breach drivers | Horizontal bar | `vw_breach_drivers`, top 10 by `breach_rate_change` |
| 7 | Product × issue heatmap | Heat map table | `vw_breach_drivers`, `breach_rate_current` |
| 8 | FTE required by team | Line | `vw_team_workload.fte_required` |

**Page filters:** date range, team, product.
**Drill path on card 4:** product → issue_type (requires a dataset at case level. Use the Magic ETL output).

## 4. Alert (mentioned in the recommendations)
On card 4: *Alerts → When SLA Rate for ACH Returns drops below 85%* → notify. Take a screenshot of the alert setup for your README.

## 5. Story mode for leadership
Use a DOMO **Story** (or a separate page) with three sections that mirror `leadership_summary.md`:
**What happened → Why → What we recommend**. Put one card in each section and add a single-sentence takeaway in a text box.
Practice explaining it out loud in 3 minutes. That's the "present to senior leadership" part of the JD.

## 6. Portfolio evidence
- Screenshot the dashboard and the Story pages into `screenshots/`
- Record a 2-minute Loom walkthrough and link it in the README
