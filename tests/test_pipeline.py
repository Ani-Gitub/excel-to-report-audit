from pathlib import Path
import pandas as pd
import pytest

from src.audit import run_audit
from src.ingest import SchemaDriftError, load_rules, read_excel_with_contract


def test_schema_drift_raises():
    with pytest.raises(SchemaDriftError):
        read_excel_with_contract(Path("data/sample/sales_drift_test.xlsx"))


def test_oct_audit_conservation_and_quarantine():
    df, rules = read_excel_with_contract(Path("data/sample/sales_2026_10.xlsx"))
    res = run_audit(df, rules)

    assert res.rows_read == 6
    assert res.exact_dupes_drop == 1
    assert res.rows_read == res.exact_dupes_drop + res.rows_quarantined + res.rows_clean
    assert res.status == "FAILED"
    assert not res.quarantine_df.empty
    assert "failure_reasons" in res.quarantine_df.columns


def test_normalization_and_bounds():
    rules = load_rules()
    df = pd.DataFrame(
        [
            {
                "raw_row_number": 2,
                "order_id": "ORD-9001",
                "line_id": "1",
                "order_date": "2026-11-01",
                "customer_region": " north ",
                "category": " electronics ",
                "quantity": "2",
                "unit_price": "100.00",
                "currency": "usd",
            }
        ]
    )
    res = run_audit(df, rules)
    assert res.rows_clean == 1
    assert res.rows_quarantined == 0
    assert res.clean_df.iloc[0]["customer_region"] == "North"
    assert res.clean_df.iloc[0]["category"] == "Electronics"
    assert res.clean_df.iloc[0]["currency"] == "USD"
    assert res.status == "PASSED"

