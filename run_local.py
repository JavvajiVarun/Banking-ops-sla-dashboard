"""
Run the project end-to-end locally with DuckDB (no Snowflake account needed).

  1. Builds the same star schema as sql/01_schema_and_load_snowflake.sql
  2. Executes sql/02_kpi_views.sql unchanged
  3. Exports every view to outputs/*.csv  (upload these to DOMO)
  4. Saves a dashboard preview PNG and a leadership summary with real numbers

Run:  pip install -r requirements.txt
      python data_generator/generate_data.py
      python run_local.py
"""
from pathlib import Path
import duckdb
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

HERE = Path(__file__).resolve().parent
DATA = HERE / "data" / "ops_cases.csv"
OUT = HERE / "outputs"
OUT.mkdir(exist_ok=True)

con = duckdb.connect()
con.execute(f"""
CREATE TABLE raw_ops_cases AS
SELECT * REPLACE (CAST(received_ts AS TIMESTAMP) AS received_ts,
                  TRY_CAST(resolved_ts AS TIMESTAMP) AS resolved_ts)
FROM read_csv_auto('{DATA.as_posix()}', nullstr=['', 'NaT']);

CREATE TABLE dim_product AS
SELECT ROW_NUMBER() OVER (ORDER BY product) AS product_key, product, team, MAX(sla_hours) AS sla_hours
FROM raw_ops_cases GROUP BY product, team;
CREATE TABLE dim_issue AS
SELECT ROW_NUMBER() OVER (ORDER BY issue_type) AS issue_key, issue_type
FROM (SELECT DISTINCT issue_type FROM raw_ops_cases);
CREATE TABLE dim_channel AS
SELECT ROW_NUMBER() OVER (ORDER BY channel) AS channel_key, channel
FROM (SELECT DISTINCT channel FROM raw_ops_cases);

CREATE TABLE fact_case AS
SELECT r.case_id, CAST(r.received_ts AS DATE) AS received_date, CAST(r.resolved_ts AS DATE) AS resolved_date,
       p.product_key, i.issue_key, c.channel_key, r.priority, r.status, r.sla_hours, r.handle_minutes,
       date_diff('minute', r.received_ts, r.resolved_ts) / 60.0 AS resolution_hours,
       CASE WHEN r.resolved_ts IS NULL THEN NULL
            WHEN date_diff('minute', r.received_ts, r.resolved_ts) / 60.0 <= r.sla_hours THEN 1 ELSE 0 END AS met_sla
FROM raw_ops_cases r
JOIN dim_product p ON p.product = r.product
JOIN dim_issue i ON i.issue_type = r.issue_type
JOIN dim_channel c ON c.channel = r.channel;
""")

# data-quality gate
dq = con.execute("""
SELECT 'duplicate case_id', COUNT(*) - COUNT(DISTINCT case_id) FROM fact_case
UNION ALL SELECT 'resolved before received', COUNT_IF(resolution_hours < 0) FROM fact_case
UNION ALL SELECT 'rows lost in joins', (SELECT COUNT(*) FROM raw_ops_cases) - COUNT(*) FROM fact_case
""").fetchall()
for name, fails in dq:
    print(f"DQ check  {name:<28} failures={fails}")
    assert fails == 0, name

con.execute((HERE / "sql" / "02_kpi_views.sql").read_text())

views = ["vw_daily_kpis", "vw_monthly_scorecard", "vw_breach_drivers",
         "vw_team_workload", "vw_exec_headline"]
frames = {}
for v in views:
    df = con.execute(f"SELECT * FROM {v} ORDER BY 1, 2" if v != "vw_exec_headline"
                     else f"SELECT * FROM {v}").df()
    df.to_csv(OUT / f"{v}.csv", index=False)
    frames[v] = df
    print(f"exported {v:<22} {len(df):>6,} rows")

# ------------------------------------------------------------ preview chart
ms = frames["vw_monthly_scorecard"].copy()
ms["month_start"] = pd.to_datetime(ms["month_start"])
wl = frames["vw_team_workload"].copy()
wl["month_start"] = pd.to_datetime(wl["month_start"])
bd = frames["vw_breach_drivers"].sort_values("breach_rate_change", ascending=False).head(8)
head = frames["vw_exec_headline"].iloc[0]

fig, ax = plt.subplots(2, 2, figsize=(15, 9))
fig.suptitle("WCIB Operations - SLA & Performance (preview of DOMO dashboard)",
             fontsize=15, fontweight="bold")

piv = ms.pivot(index="month_start", columns="product", values="sla_rate")
for col in piv.columns:
    lw = 3 if col == "ACH Returns" else 1.3
    ax[0, 0].plot(piv.index, piv[col] * 100, lw=lw, label=col)
ax[0, 0].axhline(90, ls="--", c="grey", lw=1)
ax[0, 0].set_title("SLA attainment % by product (target 90%)")
ax[0, 0].legend(fontsize=8, ncol=2)

vol = ms.groupby("month_start")["volume"].sum()
ax[0, 1].bar(vol.index, vol.values, width=20)
ax[0, 1].set_title("Monthly case volume")

ax[1, 0].barh(bd["product"] + " | " + bd["issue_type"], bd["breach_rate_change"] * 100)
ax[1, 0].invert_yaxis()
ax[1, 0].set_title("Biggest breach-rate increases (pts, last 90d vs same period last year)")
ax[1, 0].tick_params(axis="y", labelsize=8)

fte = wl.pivot(index="month_start", columns="team", values="fte_required")
fte.plot(ax=ax[1, 1])
ax[1, 1].set_title("FTE required by team")
ax[1, 1].legend(fontsize=8)

for a in ax.flat:
    a.spines[["top", "right"]].set_visible(False)
fig.text(0.01, 0.005,
         f"Nov-2026: {int(head.cases_this_month):,} cases | SLA {head.sla_rate_this_month:.1%} "
         f"(T12M {head.sla_rate_trailing_12m:.1%}) | avg resolution {head.avg_resolution_hours_this_month} h",
         fontsize=10)
plt.tight_layout(rect=[0, 0.02, 1, 0.96])
plt.savefig(OUT / "dashboard_preview.png", dpi=130)

# ------------------------------------------------------- leadership summary
h1 = ms[(ms.month_start >= "2026-01-01") & (ms.month_start < "2026-07-01")].groupby("product")["sla_rate"].mean()
h2 = ms[ms.month_start >= "2026-07-01"].groupby("product")["sla_rate"].mean()
delta = (h2 - h1).sort_values()
worst = delta.index[0]
before, after = h1[worst], h2[worst]
others_max_move = delta.drop(worst).abs().max()
top2 = bd.head(2)
ach_wl = wl[(wl.team == "Payments Ops")].set_index("month_start")["fte_required"]
yoy_vol = vol.iloc[-1] / vol.iloc[-13] - 1

# month-end effect, computed from the fact table
me = con.execute("""
SELECT CASE WHEN day(received_date) >= day(last_day(received_date)) - 2 THEN 'month_end' ELSE 'other' END AS bucket,
       AVG(met_sla) AS sla
FROM fact_case WHERE received_date >= DATE '2025-12-01' GROUP BY 1
""").df().set_index("bucket")["sla"]

summary = f"""# WCIB Operations - SLA Performance Readout (Nov 2026)

**Headline:** Overall SLA attainment was **{head.sla_rate_this_month:.1%}** in November vs a trailing-12-month
average of **{head.sla_rate_trailing_12m:.1%}**. The gap is concentrated in one product: **{worst}**.

## What happened
- {worst} SLA fell from **{before:.1%}** (Jan-Jun 2026 avg) to **{after:.1%}** (Jul-Nov 2026 avg).
- No other product moved more than {others_max_move*100:.1f} pts over the same period.
- Case volume is up **{yoy_vol:.0%} year over year**; Payments Ops now needs ~**{ach_wl.iloc[-1]:.1f} FTE**
  of handle time per month vs ~{ach_wl.iloc[-13]:.1f} a year ago.

## Why
- The breach increase is concentrated in two issue types (last 90 days vs same period last year):
  - **{top2.iloc[0]['product']} / {top2.iloc[0]['issue_type']}**: breach rate
    {top2.iloc[0]['breach_rate_prior']:.0%} -> {top2.iloc[0]['breach_rate_current']:.0%}
  - **{top2.iloc[1]['product']} / {top2.iloc[1]['issue_type']}**: breach rate
    {top2.iloc[1]['breach_rate_prior']:.0%} -> {top2.iloc[1]['breach_rate_current']:.0%}
- Month-end makes it worse: SLA is {me['month_end']:.1%} in the last 3 days of the month vs {me['other']:.1%} otherwise.

## Recommendations
1. Add ~{ach_wl.iloc[-1] - ach_wl.iloc[-13]:.1f} FTE of capacity to Payments Ops (hire or cross-train), prioritising month-end weeks.
2. Fix intake for {worst}: require complete client data at submission and auto-route
   "Missing information" cases back to the client on day 0.
3. Add a DOMO alert when {worst} cases stay open past 75% of their SLA.

*Source: vw_monthly_scorecard, vw_breach_drivers, vw_team_workload. Data is synthetic.*
"""
(OUT / "leadership_summary.md").write_text(summary)
print("\n" + summary)
