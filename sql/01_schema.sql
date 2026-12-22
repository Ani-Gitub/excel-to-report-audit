CREATE SCHEMA IF NOT EXISTS audit_pipeline;

CREATE TABLE IF NOT EXISTS audit_pipeline.audit_runs (
    run_id            TEXT PRIMARY KEY,
    source_file       TEXT NOT NULL,
    started_at        TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    rows_read         INTEGER NOT NULL,
    exact_dupes_drop  INTEGER NOT NULL,
    rows_quarantined  INTEGER NOT NULL,
    rows_upserted     INTEGER NOT NULL,
    status            TEXT NOT NULL CHECK (status IN ('PASSED', 'WARN', 'FAILED'))
);

CREATE TABLE IF NOT EXISTS audit_pipeline.quarantine_rows (
    run_id            TEXT NOT NULL REFERENCES audit_pipeline.audit_runs(run_id),
    raw_row_number    INTEGER NOT NULL,
    order_id          TEXT,
    line_id           TEXT,
    failure_reasons   TEXT NOT NULL,
    payload_json      TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS audit_pipeline.fact_sales_lines (
    order_id          TEXT NOT NULL,
    line_id           TEXT NOT NULL,
    order_date        DATE NOT NULL,
    customer_region   TEXT NOT NULL,
    category          TEXT NOT NULL,
    quantity          NUMERIC(12,2) NOT NULL,
    unit_price        NUMERIC(12,2) NOT NULL,
    line_total        NUMERIC(14,2) GENERATED ALWAYS AS (quantity * unit_price) STORED,
    currency          TEXT NOT NULL,
    last_run_id       TEXT NOT NULL,
    updated_at        TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (order_id, line_id)
);