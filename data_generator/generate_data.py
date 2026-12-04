"""
Synthetic banking operations case data (WCIB = Wealth, Corporate, Commercial & Institutional Banking).

Creates ../data/ops_cases.csv: one row per operations work item (Dec 2024 - Nov 2026).

Planted patterns, so the analysis has a real story to find:
  * Weekly seasonality, month-end / quarter-end spikes and ~12%/yr volume growth
  * ACH Returns timeliness deteriorates from Jul 2026, driven by
    "Missing information" and "Amount discrepancy" cases

Run:  python data_generator/generate_data.py      (deterministic, seed=42, ~20 s)
"""
from pathlib import Path
import numpy as np
import pandas as pd

SEED = 42
rng = np.random.default_rng(SEED)
OUT = Path(__file__).resolve().parent.parent / "data"
OUT.mkdir(exist_ok=True)

START, END = pd.Timestamp("2024-12-01"), pd.Timestamp("2026-11-30")

# ---------------------------------------------------------------- ops cases
PRODUCTS = {
    # product: (share of volume, SLA hours, mean handle minutes, team)
    "Wire Transfers":      (0.22, 24, 18, "Payments Ops"),
    "ACH Returns":         (0.20, 48, 22, "Payments Ops"),
    "Trade Settlement":    (0.16, 24, 30, "Securities Ops"),
    "Custody Services":    (0.12, 72, 35, "Securities Ops"),
    "Treasury Management": (0.14, 48, 25, "Treasury Ops"),
    "Loan Servicing":      (0.16, 72, 28, "Lending Ops"),
}
ISSUES = ["Missing information", "Amount discrepancy", "Duplicate request",
          "Client inquiry", "System exception", "Compliance hold"]
ISSUE_P = [0.22, 0.18, 0.08, 0.27, 0.15, 0.10]
CHANNELS = ["Email", "Client Portal", "Phone", "Internal Referral"]
CHANNEL_P = [0.38, 0.32, 0.18, 0.12]
PRIORITIES = ["High", "Medium", "Low"]
PRIORITY_P = [0.2, 0.55, 0.25]

days = pd.date_range(START, END, freq="D")
rows = []
case_no = 0
for d in days:
    t = (d - START).days / 365.0
    base = 420 * (1.12 ** t)                                   # growth
    dow = [1.15, 1.10, 1.05, 1.05, 1.0, 0.25, 0.12][d.dayofweek]  # weekday shape
    month_end = 1.35 if d.day >= d.days_in_month - 2 else 1.0
    qtr_end = 1.15 if d.month in (3, 6, 9, 12) and d.day >= d.days_in_month - 4 else 1.0
    n = rng.poisson(base * dow * month_end * qtr_end)
    if n == 0:
        continue
    prods = rng.choice(list(PRODUCTS), size=n, p=[v[0] for v in PRODUCTS.values()])
    for p in prods:
        share, sla, handle, team = PRODUCTS[p]
        case_no += 1
        received = d + pd.Timedelta(minutes=int(rng.integers(7 * 60, 19 * 60)))
        issue = rng.choice(ISSUES, p=ISSUE_P)
        # resolution time: lognormal around ~55% of SLA
        median_h = sla * 0.55
        if p == "ACH Returns" and d >= pd.Timestamp("2026-07-01"):
            # planted deterioration, concentrated in two issue types
            median_h = sla * (1.15 if issue in ("Missing information", "Amount discrepancy") else 0.62)
        if d.day >= d.days_in_month - 2:
            median_h *= 1.2                # month-end crunch
        hours = float(rng.lognormal(np.log(median_h), 0.45))
        resolved = received + pd.Timedelta(hours=hours)
        status = "Closed"
        if resolved > END + pd.Timedelta(days=1):
            resolved, status = pd.NaT, "Open"
        rows.append({
            "case_id": f"C{case_no:07d}",
            "received_ts": received,
            "resolved_ts": resolved,
            "product": p,
            "team": team,
            "issue_type": issue,
            "channel": rng.choice(CHANNELS, p=CHANNEL_P),
            "priority": rng.choice(PRIORITIES, p=PRIORITY_P),
            "sla_hours": sla,
            "handle_minutes": round(float(rng.gamma(4, handle / 4)), 1),
            "status": status,
        })

cases = pd.DataFrame(rows)
cases.to_csv(OUT / "ops_cases.csv", index=False)


print(f"ops_cases.csv  {len(cases):,} rows -> {OUT}")
