"""Day 1: profile both datasets and print a summary for docs/data_notes.md.

Run from the repo root:
    python ingestion/profile_data.py
"""
from pathlib import Path

import pandas as pd

RAW = Path("data/raw/finopsflow_cloud_billing_large_raw.csv")
FOCUS = Path("data/raw/focus_sample_10000.csv")


def profile_raw(path: Path) -> None:
    df = pd.read_csv(path)
    dates = pd.to_datetime(df["billing_date"], format="%d-%m-%Y", errors="coerce")

    print(f"\n=== RAW: {path.name} ===")
    print(f"Rows: {len(df):,}   Columns: {df.shape[1]}")
    print(f"Date range: {dates.min().date()} to {dates.max().date()} "
          f"({dates.nunique()} days, {dates.isna().sum()} unparseable)")
    print(f"Exact duplicate rows: {df.duplicated().sum()}")
    print(f"Negative usage_quantity rows: {(df['usage_quantity'] < 0).sum()}")
    print("\nMissing values:")
    print(df.isna().sum()[df.isna().sum() > 0].to_string())
    print(f"\nTotal cost_usd: ${df['cost_usd'].sum():,.2f}")
    print(f"Total revenue_usd: ${df['revenue_usd'].sum():,.2f}")

    df["month"] = dates.dt.to_period("M")
    monthly = df.groupby("month").agg(
        cost=("cost_usd", "sum"),
        transactions=("transactions", "sum"),
    )
    monthly["cost_per_1k_tx"] = monthly["cost"] / monthly["transactions"] * 1000
    print("\nMonthly cost and unit cost:")
    print(monthly.round(2).to_string())

    for col in ["service", "region", "department", "usage_unit"]:
        print(f"\n{col}: {df[col].nunique()} values")
        print(df[col].value_counts().head(8).to_string())


def profile_focus(path: Path) -> None:
    df = pd.read_csv(path, low_memory=False)
    start = pd.to_datetime(df["ChargePeriodStart"], format="%d-%m-%Y %H:%M", errors="coerce")

    print(f"\n=== FOCUS: {path.name} ===")
    print(f"Rows: {len(df):,}   Columns: {df.shape[1]}")
    print(f"Charge period: {start.min()} to {start.max()}")
    print(f"Providers: {df['ProviderName'].value_counts().to_dict()}")
    null_share = df.isna().mean()
    print(f"Fully empty columns: {null_share[null_share == 1].index.tolist()}")
    for col in ["BilledCost", "EffectiveCost", "ListCost"]:
        print(f"{col}: sum={df[col].sum():.2f}, non-zero rows={(df[col] != 0).sum()}")
    print("\nColumns:")
    print(", ".join(df.columns))


if __name__ == "__main__":
    profile_raw(RAW)
    profile_focus(FOCUS)
