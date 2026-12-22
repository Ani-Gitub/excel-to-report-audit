import json
from dataclasses import dataclass
import pandas as pd


@dataclass
class AuditResult:
    clean_df: pd.DataFrame
    quarantine_df: pd.DataFrame
    rows_read: int
    exact_dupes_drop: int
    rows_quarantined: int
    rows_clean: int
    quarantine_rate_pct: float
    status: str


def run_audit(df: pd.DataFrame, rules: dict) -> AuditResult:
    rows_read = len(df)
    business_cols = [c for c in df.columns if c != "raw_row_number"]

    # 1. Exact duplicate drop (keep first occurrence)
    dupe_mask = df.duplicated(subset=business_cols, keep="first")
    exact_dupes_drop = int(dupe_mask.sum())
    deduped = df.loc[~dupe_mask].copy()

    q_rules = rules["quarantine_rules"]
    non_null_cols = q_rules["non_null"]
    pos_cols = q_rules["positive_numeric"]
    allowed_currencies = {str(c).upper() for c in q_rules["allowed_currencies"]}
    min_date = pd.to_datetime(q_rules["date_bounds"]["min"])
    max_date = pd.to_datetime(q_rules["date_bounds"]["max"])

    # Normalize casing on text dimensions
    deduped["customer_region"] = deduped["customer_region"].astype(str).str.strip().str.title()
    deduped["category"] = deduped["category"].astype(str).str.strip().str.title()
    deduped["currency"] = deduped["currency"].astype(str).str.strip().str.upper()

    parsed_dates = pd.to_datetime(deduped["order_date"], errors="coerce")
    num_qty = pd.to_numeric(deduped["quantity"], errors="coerce")
    num_price = pd.to_numeric(deduped["unit_price"], errors="coerce")

    reasons_per_row: list[list[str]] = [[] for _ in range(len(deduped))]

    for idx, row_pos in enumerate(deduped.index):
        for col in non_null_cols:
            val = deduped.at[row_pos, col]
            if pd.isna(val) or str(val).strip() == "" or str(val).lower() == "<na>":
                reasons_per_row[idx].append(f"null_{col}")

        dt_val = parsed_dates.iloc[idx]
        if pd.isna(dt_val):
            reasons_per_row[idx].append("invalid_order_date")
        elif dt_val < min_date or dt_val > max_date:
            reasons_per_row[idx].append("order_date_out_of_bounds")

        qty_val = num_qty.iloc[idx]
        if pd.isna(qty_val) or qty_val <= 0:
            reasons_per_row[idx].append("invalid_quantity")

        price_val = num_price.iloc[idx]
        if pd.isna(price_val) or price_val <= 0:
            reasons_per_row[idx].append("invalid_unit_price")

        curr_val = deduped.at[row_pos, "currency"]
        if curr_val not in allowed_currencies:
            reasons_per_row[idx].append("disallowed_currency")

    reasons_series = pd.Series(["; ".join(r) for r in reasons_per_row], index=deduped.index)
    q_mask = reasons_series != ""

    # Build quarantine table payload
    q_src = deduped.loc[q_mask].copy()
    quarantine_df = pd.DataFrame({
        "raw_row_number": q_src["raw_row_number"].astype(int),
        "order_id": q_src["order_id"].where(q_src["order_id"].notna(), None),
        "line_id": q_src["line_id"].where(q_src["line_id"].notna(), None),
        "failure_reasons": reasons_series.loc[q_mask].values,
        "payload_json": [
            json.dumps({k: (None if pd.isna(v) else v) for k, v in rec.items()}, default=str)
            for rec in q_src[business_cols].to_dict(orient="records")
        ],
    })

    # Build clean rows
    clean_df = deduped.loc[~q_mask].copy()
    clean_df["order_date"] = parsed_dates.loc[~q_mask].dt.date
    clean_df["quantity"] = num_qty.loc[~q_mask].round(2)
    clean_df["unit_price"] = num_price.loc[~q_mask].round(2)

    rows_quarantined = int(len(quarantine_df))
    rows_clean = int(len(clean_df))

    # Conservation check
    assert rows_read == exact_dupes_drop + rows_quarantined + rows_clean, (
        f"Conservation mismatch: {rows_read} != "
        f"{exact_dupes_drop} + {rows_quarantined} + {rows_clean}"
    )

    quarantine_rate_pct = (rows_quarantined / rows_read * 100.0) if rows_read else 0.0
    max_q_rate = float(rules["drift_thresholds"]["max_quarantine_rate_pct"])

    if quarantine_rate_pct > max_q_rate:
        status = "FAILED"
    elif rows_quarantined > 0 or exact_dupes_drop > 0:
        status = "WARN"
    else:
        status = "PASSED"

    return AuditResult(
        clean_df=clean_df,
        quarantine_df=quarantine_df,
        rows_read=rows_read,
        exact_dupes_drop=exact_dupes_drop,
        rows_quarantined=rows_quarantined,
        rows_clean=rows_clean,
        quarantine_rate_pct=round(quarantine_rate_pct, 2),
        status=status,
    )
