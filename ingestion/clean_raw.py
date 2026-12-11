"""Day 2: clean the raw billing CSV and save it as Parquet.

Cleaning rules (each one is reported, nothing is silently changed):
  1. Drop exact duplicate rows.
  2. Drop rows with a missing cost_usd (cost cannot be guessed safely).
  3. Fill a missing department with "Unassigned".
  4. Keep negative usage_quantity rows but flag them (could be credits/refunds).
  5. Parse billing_date (DD-MM-YYYY) into a real date.

Run from the repo root:
    python ingestion/clean_raw.py
"""
from pathlib import Path

import pandas as pd

SRC = Path("data/raw/finopsflow_cloud_billing_large_raw.csv")
OUT_DIR = Path("data/processed")
OUT = OUT_DIR / "billing_clean.parquet"


def clean(df: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    report = {"rows_in": len(df)}

    df = df.drop_duplicates()
    report["duplicates_dropped"] = report["rows_in"] - len(df)

    before = len(df)
    df = df.dropna(subset=["cost_usd"])
    report["null_cost_dropped"] = before - len(df)

    report["department_filled"] = int(df["department"].isna().sum())
    df = df.assign(department=df["department"].fillna("Unassigned"))

    df = df.assign(usage_negative=df["usage_quantity"] < 0)
    report["negative_usage_flagged"] = int(df["usage_negative"].sum())

    df = df.assign(
        billing_date=pd.to_datetime(df["billing_date"], format="%d-%m-%Y", errors="raise")
    )

    for col in ["account_id", "service", "region", "department", "usage_unit"]:
        df[col] = df[col].str.strip()

    df = df.sort_values(["billing_date", "account_id", "service"]).reset_index(drop=True)
    report["rows_out"] = len(df)
    return df, report


def main() -> None:
    raw = pd.read_csv(SRC)
    df, report = clean(raw)

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    df.to_parquet(OUT, index=False)

    print("Cleaning report")
    for key, value in report.items():
        print(f"  {key}: {value:,}")
    print(f"\nSaved {len(df):,} rows to {OUT}")


if __name__ == "__main__":
    main()
