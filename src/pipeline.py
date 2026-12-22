import argparse
from datetime import datetime, timezone
from pathlib import Path
import sys
import pandas as pd

from src.audit import run_audit
from src.ingest import SchemaDriftError, read_excel_with_contract
from src.load_pg import get_pg_connection, load_audit_result


def export_workbook(out_path: Path, run_id: str, result) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    summary_df = pd.DataFrame(
        [
            {
                "run_id": run_id,
                "status": result.status,
                "rows_read": result.rows_read,
                "exact_dupes_drop": result.exact_dupes_drop,
                "rows_quarantined": result.rows_quarantined,
                "rows_clean": result.rows_clean,
                "quarantine_rate_pct": result.quarantine_rate_pct,
            }
        ]
    )
    with pd.ExcelWriter(out_path, engine="openpyxl") as writer:
        summary_df.to_excel(writer, sheet_name="summary", index=False)
        result.clean_df.to_excel(writer, sheet_name="clean_rows", index=False)
        result.quarantine_df.to_excel(writer, sheet_name="quarantine_rows", index=False)


def main() -> int:
    parser = argparse.ArgumentParser(description="Run audited Excel-to-PostgreSQL pipeline.")
    parser.add_argument("--input", required=True, type=Path, help="Path to input .xlsx file")
    parser.add_argument("--rules", default=Path("config/rules.yaml"), type=Path)
    parser.add_argument("--allow-failed-load", action="store_true")
    parser.add_argument("--dry-run", action="store_true", help="Skip PostgreSQL write")
    args = parser.parse_args()

    run_id = f"run_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}_{args.input.stem}"

    try:
        df, rules = read_excel_with_contract(args.input, args.rules)
    except SchemaDriftError as exc:
        print(f"[FAILED] {exc}", file=sys.stderr)
        return 2

    result = run_audit(df, rules)
    out_xlsx = Path("outputs") / f"{run_id}_report.xlsx"
    export_workbook(out_xlsx, run_id, result)

    if not args.dry_run:
        conn = get_pg_connection()
        try:
            upserted = load_audit_result(
                conn=conn,
                run_id=run_id,
                source_file=args.input.name,
                result=result,
                allow_failed_load=args.allow_failed_load,
            )
        finally:
            conn.close()
    else:
        upserted = 0

    print(
        f"[{result.status}] run_id={run_id} read={result.rows_read} "
        f"dupes={result.exact_dupes_drop} quarantined={result.rows_quarantined} "
        f"clean={result.rows_clean} upserted={upserted} report={out_xlsx}"
    )

    if result.status == "FAILED" and not args.allow_failed_load:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

