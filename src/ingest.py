from pathlib import Path
import pandas as pd
import yaml


class SchemaDriftError(Exception):
    """Raised when incoming spreadsheet headers violate the contract."""


def load_rules(rules_path: Path = Path("config/rules.yaml")) -> dict:
    with rules_path.open("r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def normalize_column_name(col: object) -> str:
    return str(col).strip().lower().replace(" ", "_")


def read_excel_with_contract(
    file_path: Path,
    rules_path: Path = Path("config/rules.yaml"),
) -> tuple[pd.DataFrame, dict]:
    rules = load_rules(rules_path)
    required_cols = rules["dataset"]["required_columns"]

    df = pd.read_excel(file_path, dtype=str, keep_default_na=False)
    df.columns = [normalize_column_name(c) for c in df.columns]

    missing = [c for c in required_cols if c not in df.columns]
    if missing:
        raise SchemaDriftError(
            f"Missing required columns in {file_path.name}: {missing}"
        )

    # Excel header is row 1; data starts at row 2
    df.insert(0, "raw_row_number", range(2, len(df) + 2))

    # Trim whitespace on string values; convert empty strings to pd.NA
    for col in df.columns:
        if col != "raw_row_number":
            df[col] = df[col].astype(str).str.strip()
            df.loc[df[col] == "", col] = pd.NA

    return df, rules

