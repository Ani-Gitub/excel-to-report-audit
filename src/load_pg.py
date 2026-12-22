import os
from pathlib import Path
from dotenv import load_dotenv
import pandas as pd
import psycopg

from src.audit import AuditResult


def get_pg_connection() -> psycopg.Connection:
    load_dotenv()
    return psycopg.connect(
        host=os.getenv("PG_HOST", "localhost"),
        port=int(os.getenv("PG_PORT", "5432")),
        dbname=os.getenv("PG_DB", "audit_pipeline"),
        user=os.getenv("PG_USER", "postgres"),
        password=os.getenv("PG_PASSWORD", ""),
    )


def load_audit_result(
    conn: psycopg.Connection,
    run_id: str,
    source_file: str,
    result: AuditResult,
    allow_failed_load: bool = False,
) -> int:
    rows_upserted = 0

    with conn.transaction():
        with conn.cursor() as cur:
            # Log run header first (FK parent for quarantine_rows)
            cur.execute(
                """
                INSERT INTO audit_pipeline.audit_runs (
                    run_id, source_file, rows_read, exact_dupes_drop,
                    rows_quarantined, rows_upserted, status
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    run_id,
                    source_file,
                    result.rows_read,
                    result.exact_dupes_drop,
                    result.rows_quarantined,
                    0,
                    result.status,
                ),
            )

            # Insert quarantined rows
            if not result.quarantine_df.empty:
                q_rows = [
                    (
                        run_id,
                        int(r["raw_row_number"]),
                        r["order_id"],
                        r["line_id"],
                        r["failure_reasons"],
                        r["payload_json"],
                    )
                    for _, r in result.quarantine_df.iterrows()
                ]
                cur.executemany(
                    """
                    INSERT INTO audit_pipeline.quarantine_rows (
                        run_id, raw_row_number, order_id, line_id,
                        failure_reasons, payload_json
                    )
                    VALUES (%s, %s, %s, %s, %s, %s)
                    """,
                    q_rows,
                )

            # Upsert clean rows unless FAILED and gate is active
            if not result.clean_df.empty and (result.status != "FAILED" or allow_failed_load):
                clean_rows = [
                    (
                        str(r["order_id"]),
                        str(r["line_id"]),
                        r["order_date"],
                        str(r["customer_region"]),
                        str(r["category"]),
                        float(r["quantity"]),
                        float(r["unit_price"]),
                        str(r["currency"]),
                        run_id,
                    )
                    for _, r in result.clean_df.iterrows()
                ]
                cur.executemany(
                    """
                    INSERT INTO audit_pipeline.fact_sales_lines (
                        order_id, line_id, order_date, customer_region,
                        category, quantity, unit_price, currency, last_run_id
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT (order_id, line_id) DO UPDATE SET
                        order_date      = EXCLUDED.order_date,
                        customer_region = EXCLUDED.customer_region,
                        category        = EXCLUDED.category,
                        quantity        = EXCLUDED.quantity,
                        unit_price      = EXCLUDED.unit_price,
                        currency        = EXCLUDED.currency,
                        last_run_id     = EXCLUDED.last_run_id,
                        updated_at      = NOW()
                    """,
                    clean_rows,
                )
                rows_upserted = len(clean_rows)

            # Update final upserted count on the run record
            cur.execute(
                """
                UPDATE audit_pipeline.audit_runs
                SET rows_upserted = %s
                WHERE run_id = %s
                """,
                (rows_upserted, run_id),
            )

    return rows_upserted

