# Automated Excel-to-Report Pipeline

A contract-driven ETL and data-quality pipeline that ingests monthly `.xlsx` sales files, enforces schema contracts, audits rows with row-conservation guarantees, logs quarantined records with JSON payloads, exports multi-sheet Excel audit reports, and idempotently upserts clean data into **PostgreSQL 18**. 

Designed so finance and ops teams stop reconciling messy monthly spreadsheets by hand—every run enforces schema-drift gates, preserves row-conservation math, and upserts cleanly without inflating historical tables, delivering a repeatable close process they can defend in an audit.

## Key Capabilities

- **Fail-fast schema contract (`config/rules.yaml` + `src/ingest.py`)**: Reads spreadsheets as strings to prevent Excel ID/date mangling, normalizes headers, preserves `raw_row_number`, and raises `SchemaDriftError` (exit code `2`) before any database write if required columns are missing.
- **Deterministic audit engine (`src/audit.py`)**: Drops exact duplicate business rows (keeping first occurrence), normalizes text dimensions (`Title` case for region/category, `UPPER` for currency), validates non-null keys, positive numerics, allowed currencies, and date bounds, and asserts row conservation (`rows_read == exact_dupes_drop + rows_quarantined + rows_clean`).
- **Threshold-based quality gates**: Evaluates `PASSED`, `WARN`, or `FAILED` against `drift_thresholds` in `config/rules.yaml`, blocks database writes on `FAILED` runs unless `--allow-failed-load` is explicitly supplied, and stores row-level `failure_reasons` plus `payload_json`.
- **Idempotent PostgreSQL 18 loading (`src/load_pg.py`)**: Writes `audit_runs`, `quarantine_rows`, and `fact_sales_lines` (`ON CONFLICT (order_id, line_id) DO UPDATE`, generated `line_total`) inside a single `psycopg` transaction.
- **Audit workbooks & tests (`src/pipeline.py`, `tests/test_pipeline.py`)**: Exports `outputs/<run_id>_report.xlsx` (`summary`, `clean_rows`, `quarantine_rows`) and covers schema drift, conservation, quarantine payloads, and normalization with `pytest`.

## Architecture

```text
Excel (.xlsx)
  │
  ▼
src/ingest.py          ──▶ Schema drift check (SchemaDriftError) & raw_row_number
  │
  ▼
src/audit.py           ──▶ Exact dedupe, rule checks, conservation assert, status gate
  │
  ├──▶ outputs/*_report.xlsx              (summary, clean_rows, quarantine_rows)
  │
  ▼
src/load_pg.py         ──▶ Atomic PostgreSQL 18 transaction
        ├── audit_pipeline.audit_runs
        ├── audit_pipeline.quarantine_rows
        └── audit_pipeline.fact_sales_lines (UPSERT + generated line_total)
```

## Repository Structure

```text
excel-to-report-audit/
├── config/
│   └── rules.yaml              # Contract columns, quarantine rules, drift thresholds
├── data/
│   ├── raw/                    # Incoming Excel batches
│   └── sample/                 # Generated sample & schema-drift test workbooks
├── outputs/                    # Exported Excel audit reports
├── sql/
│   └── 01_schema.sql           # audit_pipeline DDL (runs, quarantine, fact table)
├── src/
│   ├── make_sample_data.py     # Reproducible messy & drifted Excel generator
│   ├── ingest.py               # Contract reader & drift detector
│   ├── audit.py                # Partitioning, normalization & conservation checks
│   ├── load_pg.py              # psycopg transactional loader & upsert
│   └── pipeline.py             # CLI runner & Excel report exporter
├── tests/
│   ├── __init__.py
│   └── test_pipeline.py        # Contract, conservation & normalization tests
├── .env.example
├── .gitignore
├── README.md
└── requirements.txt
```

## Tech Stack

- **Python**: `pandas`, `openpyxl`, `psycopg`, `python-dotenv`, `PyYAML`, `pytest`
- **Database**: PostgreSQL 18 (`audit_pipeline` schema)
- **Tooling**: VS Code, Git

## Setup & Usage

### 1. Environment & Database Setup

```powershell
# Activate virtual environment
.\.venv\Scripts\Activate.ps1

# Configure credentials (keep .env untracked)
Copy-Item .env.example .env

# Create database and apply schema (use full psql.exe path if not on PATH)
$psql = "C:\Program Files\PostgreSQL\18\bin\psql.exe"
& $psql -U postgres -c "CREATE DATABASE audit_pipeline;"
& $psql -U postgres -d audit_pipeline -f sql\01_schema.sql
& $psql -U postgres -d audit_pipeline -c "\dt audit_pipeline.*"
```

### 2. Generate Sample Data & Run Pipeline

```powershell
python -m src.make_sample_data

# Load with explicit override on a FAILED batch
python -m src.pipeline --input data/sample/sales_2026_10.xlsx --allow-failed-load

# Standard gate enforcement (skips upsert on FAILED)
python -m src.pipeline --input data/sample/sales_2026_11.xlsx

# Dry run (validates & exports report without writing to PostgreSQL)
python -m src.pipeline --input data/sample/sales_2026_11.xlsx --dry-run
```

### 3. Run Automated Tests

```powershell
$env:PYTHONPATH = "."
pytest -v
```

## Contract & Quality Gate Matrix

| Condition                                          | Outcome              |               Exit Code               |         DB Upsert         |
| :------------------------------------------------- | :------------------- | :------------------------------------: | :-----------------------: |
| Missing required column in `config/rules.yaml`   | `SchemaDriftError` |                 `2`                 |            No            |
| `quarantine_rate_pct > max_quarantine_rate_pct`  | `FAILED`           | `1` (unless `--allow-failed-load`) | Blocked unless overridden |
| Quarantined rows or dropped dupes within threshold | `WARN`             |                 `0`                 |     Yes (clean rows)     |
| Zero issues                                        | `PASSED`           |                 `0`                 |     Yes (clean rows)     |

## Verification Queries

```sql
SELECT run_id, source_file, rows_read, exact_dupes_drop, rows_quarantined, rows_upserted, status
FROM audit_pipeline.audit_runs
ORDER BY started_at;

SELECT order_id, line_id, order_date, customer_region, category, quantity, unit_price, line_total, currency, last_run_id
FROM audit_pipeline.fact_sales_lines
ORDER BY order_id, line_id;

SELECT run_id, raw_row_number, order_id, line_id, failure_reasons
FROM audit_pipeline.quarantine_rows
ORDER BY run_id, raw_row_number;
```

## Before vs. After

- **Before:** Manual copy-paste across monthly Excel sheets, silent duplicate rows, no row-level audit trail, and slow reconciliation with no schema-drift guard.
- **After:** Single-command CLI pipeline (`ingest` → `audit` → `load_pg` → report) with fail-fast drift detection, conservation checks, JSON quarantine logs, idempotent PostgreSQL 18 upserts, and **5,150-row end-to-end runs in ~4.8s**.

## Benchmarks & Reproducibility

- Small fixtures live in `data/sample/` for deterministic `pytest` runs.
- Larger synthetic batches (`data/benchmark/`, gitignored) are generated locally with `python -m src.make_sample_data --rows 5000 --seed 42 --drift`.
