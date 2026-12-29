# Banking Operations SLA & Performance Dashboard

**SQL · Snowflake · DOMO · Python**

An end-to-end analytics project for a bank's operations team (Wealth, Corporate, Commercial & Institutional Banking).
It answers one question for leadership: **where are we missing SLA, why, and what should we do about it?**

![DOMO dashboard](outputs/domo_dashboard.png)

*Charts built in DOMO from the KPI views in this repo. SLA attainment is a Beast Mode calculated field.*

## Key finding
- **ACH Returns** SLA attainment fell from **89.6% → 66.0%** after July 2026. Every other product stayed within 1 point.
- The drop is concentrated in two intake issues: **Missing information** and **Amount discrepancy** cases. Their breach rate rose from ~10% to ~64% year over year.
- Month-end makes it worse: SLA is **80.0%** in the last 3 days of the month vs **88.8%** otherwise.
- Full readout with recommendations: [`outputs/leadership_summary.md`](outputs/leadership_summary.md)

## How it works
```
ops_cases.csv (~290K cases)
   └─► Snowflake: raw table → star schema (fact_case + dim_product, dim_issue, dim_channel, dim_date)
         └─► data-quality checks (duplicates, negative durations, rows lost in joins)
               └─► 5 KPI views ─► DOMO dashboard + alert ─► leadership readout
```

| View | Purpose |
|---|---|
| `vw_daily_kpis` | Daily volume, closures, SLA rate, resolution hours by product (main DOMO dataset) |
| `vw_monthly_scorecard` | Monthly SLA, P90 resolution time, month-over-month change |
| `vw_breach_drivers` | Breach rate by product × issue, last 90 days vs same period last year |
| `vw_team_workload` | Handle hours → FTE required by team |
| `vw_exec_headline` | One-row KPI cards for the top of the dashboard |

## Run it
```bash
pip install -r requirements.txt
python data_generator/generate_data.py   # creates data/ops_cases.csv (~20 s)
python run_local.py                      # runs the SQL in DuckDB, writes outputs/
```
The SQL in `sql/` runs on both **Snowflake** and **DuckDB**, so you don't need a cloud account to reproduce the results.
To build the live dashboard, follow [`DOMO_BUILD_GUIDE.md`](DOMO_BUILD_GUIDE.md).

## Repo structure
```
├── data_generator/generate_data.py      synthetic data (seed 42)
├── sql/01_schema_and_load_snowflake.sql star schema + load + DQ checks
├── sql/02_kpi_views.sql                 KPI views
├── run_local.py                         local end-to-end run (DuckDB)
├── DOMO_BUILD_GUIDE.md                  cards, Beast Modes, alert, Story
└── outputs/                             view exports, preview chart, leadership summary
```

## Related projects
- [payments-reconciliation-data-quality](https://github.com/JavvajiVarun/payments-reconciliation-data-quality): automated ledger vs settlement reconciliation (Alteryx, SQL, Excel)
- [ops-volume-forecasting-staffing](https://github.com/JavvajiVarun/ops-volume-forecasting-staffing): volume forecast and staffing what-if model

*All data is synthetic. No real customer or bank data is used.*
