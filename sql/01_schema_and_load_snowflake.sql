-- =====================================================================
-- Banking Operations SLA & Performance Dashboard
-- Star schema + load (Snowflake)
-- =====================================================================
-- Prereq: upload data/ops_cases.csv to an internal stage:
--   snowsql> PUT file://data/ops_cases.csv @ops_stage AUTO_COMPRESS=TRUE;

CREATE DATABASE IF NOT EXISTS WCIB_OPS;
CREATE SCHEMA  IF NOT EXISTS WCIB_OPS.ANALYTICS;
USE SCHEMA WCIB_OPS.ANALYTICS;

CREATE OR REPLACE STAGE ops_stage
  FILE_FORMAT = (TYPE = CSV SKIP_HEADER = 1 FIELD_OPTIONALLY_ENCLOSED_BY = '"'
                 NULL_IF = ('', 'NaT'));

-- ---------- raw landing table (1:1 with the CSV) ----------
CREATE OR REPLACE TABLE raw_ops_cases (
    case_id        VARCHAR,
    received_ts    TIMESTAMP_NTZ,
    resolved_ts    TIMESTAMP_NTZ,
    product        VARCHAR,
    team           VARCHAR,
    issue_type     VARCHAR,
    channel        VARCHAR,
    priority       VARCHAR,
    sla_hours      NUMBER(5,0),
    handle_minutes NUMBER(8,1),
    status         VARCHAR
);

COPY INTO raw_ops_cases FROM @ops_stage/ops_cases.csv.gz ON_ERROR = 'ABORT_STATEMENT';

-- ---------- dimensions ----------
CREATE OR REPLACE TABLE dim_product AS
SELECT ROW_NUMBER() OVER (ORDER BY product) AS product_key,
       product, team, MAX(sla_hours) AS sla_hours
FROM raw_ops_cases GROUP BY product, team;

CREATE OR REPLACE TABLE dim_issue AS
SELECT ROW_NUMBER() OVER (ORDER BY issue_type) AS issue_key, issue_type
FROM (SELECT DISTINCT issue_type FROM raw_ops_cases);

CREATE OR REPLACE TABLE dim_channel AS
SELECT ROW_NUMBER() OVER (ORDER BY channel) AS channel_key, channel
FROM (SELECT DISTINCT channel FROM raw_ops_cases);

CREATE OR REPLACE TABLE dim_date AS
SELECT d                               AS date_key,
       YEAR(d)                         AS year,
       QUARTER(d)                      AS quarter,
       MONTH(d)                        AS month,
       DATE_TRUNC('month', d)          AS month_start,
       DAYNAME(d)                      AS day_name,
       IFF(DAYOFWEEKISO(d) >= 6, TRUE, FALSE)        AS is_weekend,
       IFF(d >= DATEADD(day, -2, LAST_DAY(d)), TRUE, FALSE) AS is_month_end
FROM (SELECT DATEADD(day, SEQ4(), '2024-12-01'::DATE) AS d
      FROM TABLE(GENERATOR(ROWCOUNT => 800)))
WHERE d <= '2026-12-31';

-- ---------- fact ----------
CREATE OR REPLACE TABLE fact_case AS
SELECT r.case_id,
       r.received_ts::DATE                                   AS received_date,
       r.resolved_ts::DATE                                   AS resolved_date,
       p.product_key, i.issue_key, c.channel_key,
       r.priority, r.status, r.sla_hours, r.handle_minutes,
       DATEDIFF('minute', r.received_ts, r.resolved_ts) / 60.0 AS resolution_hours,
       CASE WHEN r.resolved_ts IS NULL THEN NULL
            WHEN DATEDIFF('minute', r.received_ts, r.resolved_ts) / 60.0 <= r.sla_hours
            THEN 1 ELSE 0 END                                 AS met_sla
FROM raw_ops_cases r
JOIN dim_product p ON p.product = r.product
JOIN dim_issue   i ON i.issue_type = r.issue_type
JOIN dim_channel c ON c.channel = r.channel;

-- ---------- data-quality checks (should all return 0) ----------
SELECT 'duplicate case_id' AS check_name, COUNT(*) - COUNT(DISTINCT case_id) AS failures FROM fact_case
UNION ALL SELECT 'resolved before received', COUNT_IF(resolution_hours < 0) FROM fact_case
UNION ALL SELECT 'closed without resolved_ts', COUNT_IF(status = 'Closed' AND resolution_hours IS NULL) FROM fact_case
UNION ALL SELECT 'rows lost in joins', (SELECT COUNT(*) FROM raw_ops_cases) - COUNT(*) FROM fact_case;
