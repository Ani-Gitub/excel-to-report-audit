from pathlib import Path
import pandas as pd


def make_files(out_dir: Path = Path("data/sample")) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)

    oct_rows = [
        {"order_id": "ORD-1001", "line_id": "1", "order_date": "2026-10-02", "customer_region": " north ", "category": "Electronics", "quantity": "2", "unit_price": "450.00", "currency": "USD"},
        {"order_id": "ORD-1002", "line_id": "1", "order_date": "10/05/2026", "customer_region": "WEST", "category": " home ", "quantity": "1", "unit_price": "120.50", "currency": "INR"},
        {"order_id": "ORD-1002", "line_id": "1", "order_date": "10/05/2026", "customer_region": "WEST", "category": " home ", "quantity": "1", "unit_price": "120.50", "currency": "INR"},  # exact dupe
        {"order_id": "", "line_id": "2", "order_date": "2026-10-08", "customer_region": "South", "category": "Books", "quantity": "3", "unit_price": "15.00", "currency": "EUR"},  # missing order_id
        {"order_id": "ORD-1003", "line_id": "1", "order_date": "2026-10-12", "customer_region": "East", "category": "Apparel", "quantity": "-1", "unit_price": "50.00", "currency": "USD"},  # negative qty
        {"order_id": "ORD-1004", "line_id": "1", "order_date": "not-a-date", "customer_region": "North", "category": "Books", "quantity": "2", "unit_price": "0", "currency": "GBP"},  # bad date + zero price + bad currency
    ]

    nov_rows = [
        {"order_id": "ORD-1002", "line_id": "1", "order_date": "2026-10-05", "customer_region": "West", "category": "Home", "quantity": "2", "unit_price": "120.50", "currency": "INR"},  # upsert update
        {"order_id": "ORD-1101", "line_id": "1", "order_date": "2026-11-03", "customer_region": "North", "category": "Electronics", "quantity": "1", "unit_price": "999.00", "currency": "USD"},
        {"order_id": "ORD-1102", "line_id": "1", "order_date": "2026-11-14", "customer_region": "South", "category": "Groceries", "quantity": "5", "unit_price": "22.00", "currency": "EUR"},
        {"order_id": "ORD-1103", "line_id": "1", "order_date": "2035-01-01", "customer_region": "East", "category": "Books", "quantity": "1", "unit_price": "18.00", "currency": "USD"},  # out of bounds date
    ]

    pd.DataFrame(oct_rows).to_excel(out_dir / "sales_2026_10.xlsx", index=False)
    pd.DataFrame(nov_rows).to_excel(out_dir / "sales_2026_11.xlsx", index=False)

    # Drift test file (renamed column)
    drift_df = pd.DataFrame(nov_rows).rename(columns={"unit_price": "price_usd"})
    drift_df.to_excel(out_dir / "sales_drift_test.xlsx", index=False)


if __name__ == "__main__":
    make_files()
    print("Sample Excel files generated.")

