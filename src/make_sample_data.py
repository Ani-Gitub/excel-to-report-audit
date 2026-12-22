import argparse
import random
from pathlib import Path
import numpy as np
import pandas as pd


REGIONS = ["North", "South", "East", "West"]
CATEGORIES = {
    "Electronics": (25.0, 1200.0),
    "Office Supplies": (3.0, 150.0),
    "Furniture": (80.0, 2500.0),
    "Apparel": (12.0, 300.0),
    "Software": (15.0, 600.0),
}
CURRENCIES = ["INR", "USD", "EUR"]
CURRENCY_WEIGHTS = [0.55, 0.30, 0.15]


def generate_batch(
    rows: int = 5000,
    seed: int = 42,
    month_prefix: str = "ORD202611",
    base_date: str = "2026-11-15",
    dupe_rate: float = 0.03,
    defect_rate: float = 0.07,
    include_drift: bool = False,
) -> pd.DataFrame:
    rng = random.Random(seed)
    np_rng = np.random.default_rng(seed)

    records = []
    for i in range(1, rows + 1):
        order_id = f"{month_prefix}-{(i // 3) + 1:05d}"
        line_id = f"L{(i % 3) + 1}"

        region = rng.choice(REGIONS)
        category = rng.choice(list(CATEGORIES.keys()))
        low, high = CATEGORIES[category]
        unit_price = round(float(np_rng.uniform(low, high)), 2)
        quantity = int(np_rng.integers(1, 25))
        currency = rng.choices(CURRENCIES, weights=CURRENCY_WEIGHTS, k=1)[0]

        day = int(np_rng.integers(1, 29))
        date_str = f"{base_date[:8]}{day:02d}"
        if rng.random() < 0.15:
            # Mixed valid date formatting like ERP exports
            yyyy, mm, dd = date_str.split("-")
            date_str = f"{dd}/{mm}/{yyyy}"

        # Messy casing / whitespace
        if rng.random() < 0.12:
            region = f"  {region.lower()} "
            category = f"{category.upper()}  "

        records.append(
            {
                "order_id": order_id,
                "line_id": line_id,
                "order_date": date_str,
                "customer_region": region,
                "category": category,
                "quantity": str(quantity),
                "unit_price": f"{unit_price:.2f}",
                "currency": currency,
            }
        )

    df = pd.DataFrame(records)

    # Inject controlled quarantine defects
    n_defects = int(rows * defect_rate)
    if n_defects > 0:
        defect_idx = np_rng.choice(df.index, size=n_defects, replace=False)
        for idx in defect_idx:
            mode = rng.choice(["null_id", "neg_qty", "zero_price", "bad_date", "bad_ccy"])
            if mode == "null_id":
                df.at[idx, "order_id"] = ""
            elif mode == "neg_qty":
                df.at[idx, "quantity"] = f"-{rng.randint(1, 5)}"
            elif mode == "zero_price":
                df.at[idx, "unit_price"] = "0.00"
            elif mode == "bad_date":
                df.at[idx, "order_date"] = "2035-99-99"
            elif mode == "bad_ccy":
                df.at[idx, "currency"] = "JPY"

    # Inject exact duplicates (re-sent export lines)
    n_dupes = int(rows * dupe_rate)
    if n_dupes > 0:
        dupe_rows = df.sample(n=n_dupes, random_state=seed)
        df = pd.concat([df, dupe_rows], ignore_index=True)

    # Optional schema drift check
    if include_drift:
        df = df.rename(columns={"unit_price": "amt"})

    return df


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate synthetic sales Excel batches.")
    parser.add_argument("--rows", type=int, default=5000)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--out-dir", type=Path, default=Path("data/benchmark"))
    parser.add_argument("--dupe-rate", type=float, default=0.03)
    parser.add_argument("--defect-rate", type=float, default=0.07)
    parser.add_argument("--drift", action="store_true")
    args = parser.parse_args()

    args.out_dir.mkdir(parents=True, exist_ok=True)

    batches = [
        ("sales_2026_10_5k.xlsx", "ORD202610", "2026-10-15", args.seed, False),
        ("sales_2026_11_5k.xlsx", "ORD202611", "2026-11-15", args.seed + 1, False),
    ]
    if args.drift:
        batches.append(("sales_drift_5k.xlsx", "ORD202612", "2026-12-15", args.seed + 2, True))

    for filename, prefix, base_date, seed, drift in batches:
        df = generate_batch(
            rows=args.rows,
            seed=seed,
            month_prefix=prefix,
            base_date=base_date,
            dupe_rate=args.dupe_rate,
            defect_rate=args.defect_rate,
            include_drift=drift,
        )
        out_path = args.out_dir / filename
        df.to_excel(out_path, index=False, engine="openpyxl")
        print(f"Wrote {len(df)} rows -> {out_path}")


if __name__ == "__main__":
    main()

