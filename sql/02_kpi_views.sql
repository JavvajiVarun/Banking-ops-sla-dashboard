-- =====================================================================
-- KPI views that feed the DOMO dashboard
-- Portable SQL: runs on Snowflake and on DuckDB (run_local.py)
-- =====================================================================

-- 1) Daily KPIs by product (main DOMO dataset)
CREATE OR REPLACE VIEW vw_daily_kpis AS
SELECT f.received_date,
       p.product,
       p.team,
       COUNT(*)                                   AS cases_received,
       SUM(CASE WHEN f.status = 'Closed' THEN 1 ELSE 0 END) AS cases_closed,
       SUM(f.met_sla)                             AS cases_met_sla,
       ROUND(AVG(f.met_sla), 4)                   AS sla_rate,
       ROUND(AVG(f.resolution_hours), 2)          AS avg_resolution_hours,
       ROUND(SUM(f.handle_minutes) / 60.0, 1)     AS handle_hours
FROM fact_case f
JOIN dim_product p ON p.product_key = f.product_key
GROUP BY 1, 2, 3;

-- 2) Monthly product scorecard with month-over-month change
CREATE OR REPLACE VIEW vw_monthly_scorecard AS
WITH m AS (
    SELECT DATE_TRUNC('month', f.received_date)  AS month_start,
           p.product,
           COUNT(*)                              AS volume,
           AVG(f.met_sla)                        AS sla_rate,
           PERCENTILE_CONT(0.9) WITHIN GROUP (ORDER BY f.resolution_hours) AS p90_resolution_hours
    FROM fact_case f
    JOIN dim_product p ON p.product_key = f.product_key
    GROUP BY 1, 2
)
SELECT month_start, product, volume,
       ROUND(sla_rate, 4)                                       AS sla_rate,
       ROUND(p90_resolution_hours, 1)                           AS p90_resolution_hours,
       ROUND(sla_rate - LAG(sla_rate) OVER (PARTITION BY product ORDER BY month_start), 4)
                                                                AS sla_rate_mom_change,
       ROUND(volume * 1.0 / LAG(volume) OVER (PARTITION BY product ORDER BY month_start) - 1, 4)
                                                                AS volume_mom_growth
FROM m;

-- 3) SLA breach drivers: last 90 days vs same 90 days a year earlier (removes seasonality)
CREATE OR REPLACE VIEW vw_breach_drivers AS
WITH bounds AS (SELECT MAX(received_date) AS max_d FROM fact_case),
tagged AS (
    SELECT p.product, i.issue_type, f.met_sla,
           CASE WHEN f.received_date >  b.max_d - INTERVAL '90 days' THEN 'current'
                WHEN f.received_date >  b.max_d - INTERVAL '455 days'
                 AND f.received_date <= b.max_d - INTERVAL '365 days' THEN 'prior' END AS period
    FROM fact_case f
    JOIN dim_product p ON p.product_key = f.product_key
    JOIN dim_issue   i ON i.issue_key   = f.issue_key
    CROSS JOIN bounds b
    WHERE f.met_sla IS NOT NULL
)
SELECT product, issue_type,
       SUM(CASE WHEN period = 'current' THEN 1 ELSE 0 END)                AS cases_current,
       ROUND(1 - AVG(CASE WHEN period = 'current' THEN met_sla END), 4)  AS breach_rate_current,
       ROUND(1 - AVG(CASE WHEN period = 'prior'   THEN met_sla END), 4)  AS breach_rate_prior,
       ROUND(AVG(CASE WHEN period = 'prior' THEN met_sla END)
           - AVG(CASE WHEN period = 'current' THEN met_sla END), 4)      AS breach_rate_change,
       SUM(CASE WHEN period = 'current' AND met_sla = 0 THEN 1 ELSE 0 END) AS breaches_current
FROM tagged
WHERE period IS NOT NULL
GROUP BY 1, 2;

-- 4) Team workload -> FTE needed (assumes 6.5 productive hours/day, 21 days/month)
CREATE OR REPLACE VIEW vw_team_workload AS
SELECT DATE_TRUNC('month', f.received_date)           AS month_start,
       p.team,
       COUNT(*)                                       AS cases,
       ROUND(SUM(f.handle_minutes) / 60.0, 0)         AS handle_hours,
       ROUND(SUM(f.handle_minutes) / 60.0 / (6.5 * 21), 1) AS fte_required
FROM fact_case f
JOIN dim_product p ON p.product_key = f.product_key
GROUP BY 1, 2;

-- 5) Executive headline (single row; for DOMO KPI cards)
CREATE OR REPLACE VIEW vw_exec_headline AS
WITH cur AS (
    SELECT DATE_TRUNC('month', MAX(received_date)) AS cur_m FROM fact_case
)
SELECT
    SUM(CASE WHEN DATE_TRUNC('month', received_date) = cur_m THEN 1 ELSE 0 END)  AS cases_this_month,
    ROUND(AVG(CASE WHEN DATE_TRUNC('month', received_date) = cur_m THEN met_sla END), 4) AS sla_rate_this_month,
    ROUND(AVG(CASE WHEN received_date >= cur_m - INTERVAL '12 months'
                    AND received_date <  cur_m THEN met_sla END), 4)            AS sla_rate_trailing_12m,
    ROUND(AVG(CASE WHEN DATE_TRUNC('month', received_date) = cur_m THEN resolution_hours END), 1)
                                                                                AS avg_resolution_hours_this_month
FROM fact_case CROSS JOIN cur
GROUP BY cur_m;
