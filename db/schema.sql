-- Day 4: DuckDB schema for FinOpsFlow.
-- Run by db/load_data.py. Safe to run again (tables are replaced).
--
-- raw_billing  : cleaned raw billing data (output of ingestion/clean_raw.py)
-- focus_sample : the FOCUS reference sample, kept for validation and the
--                cross-cloud audit (AWS vs Microsoft rows)
-- focus_billing is created on Days 6-7 by the normalizer.

CREATE OR REPLACE TABLE raw_billing (
    billing_date    DATE            NOT NULL,
    account_id      VARCHAR         NOT NULL,
    service         VARCHAR         NOT NULL,
    region          VARCHAR         NOT NULL,
    department      VARCHAR         NOT NULL,
    usage_quantity  DOUBLE,
    usage_unit      VARCHAR,
    cost_usd        DOUBLE          NOT NULL,
    transactions    BIGINT,
    revenue_usd     DOUBLE,
    usage_negative  BOOLEAN         NOT NULL
);
