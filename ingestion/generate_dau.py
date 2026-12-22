"""Day 11: generate the Daily Active Users (DAU) dataset and load it into DuckDB.

The billing data has no user counts, so this creates a secondary dataset:
one row per day and plan tier (Free, Pro, Premium) with the number of active
users. It is synthetic and seeded, so the same seed gives the same data.

How the numbers are built
  * Total users per day = that day's billing transactions / transactions per user
    (about 55, with small daily noise). DAU therefore moves with real activity.
  * The Premium share grows slowly from about 10% to 14% over the year, the
    Pro share stays near 20%, and the rest are Free users.

Run from the repo root (close other programs that use the database):
    python ingestion/generate_dau.py
    python ingestion/generate_dau.py --seed 7 --tx-per-user 60

Output:
    data/processed/daily_active_users.parquet
    table daily_active_users in data/finopsflow.duckdb
"""
import argparse
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd
import pyarrow.parquet as pq

CLEAN = Path("data/processed/billing_clean.parquet")
OUT = Path("data/processed/daily_active_users.parquet")
DB_PATH = Path("data/finopsflow.duckdb")


def build(daily: pd.DataFrame, seed: int, tx_per_user: float) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    n = len(daily)
    progress = np.linspace(0, 1, n)

    noise = rng.lognormal(mean=-(0.05 ** 2) / 2, sigma=0.05, size=n)
    total = np.rint(daily["transactions"].to_numpy() / (tx_per_user * noise)).astype(np.int64)

    premium_share = np.clip(0.10 + 0.04 * progress + rng.normal(0, 0.004, n), 0.05, 0.25)
    pro_share = np.clip(0.20 + rng.normal(0, 0.006, n), 0.10, 0.30)
    premium = np.rint(total * premium_share).astype(np.int64)
    pro = np.rint(total * pro_share).astype(np.int64)
    free = total - premium - pro

    frames = []
    for tier, users in (("Free", free), ("Pro", pro), ("Premium", premium)):
        frames.append(pd.DataFrame({
            "activity_date": daily["billing_date"].dt.date,
            "plan_tier": tier,
            "is_premium": tier == "Premium",
            "active_users": users,
        }))
    return (pd.concat(frames).sort_values(["activity_date", "plan_tier"])
            .reset_index(drop=True))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--tx-per-user", type=float, default=55.0)
    args = parser.parse_args()

    if not CLEAN.exists():
        raise SystemExit(f"Missing {CLEAN}. Run ingestion/clean_raw.py first.")
    if not DB_PATH.exists():
        raise SystemExit(f"Missing {DB_PATH}. Run db/load_data.py first.")

    daily = (pq.read_table(CLEAN, columns=["billing_date", "transactions"]).to_pandas()
             .groupby("billing_date", as_index=False)["transactions"].sum()
             .sort_values("billing_date").reset_index(drop=True))
    dau = build(daily, args.seed, args.tx_per_user)
    if (dau["active_users"] <= 0).any():
        raise SystemExit("Generated a non-positive user count; check --tx-per-user.")

    OUT.parent.mkdir(parents=True, exist_ok=True)
    dau.to_parquet(OUT, index=False)

    with duckdb.connect(str(DB_PATH)) as con:
        con.execute(
            f"""
            CREATE OR REPLACE TABLE daily_active_users AS
            SELECT CAST(activity_date AS DATE) AS activity_date,
                   plan_tier,
                   is_premium,
                   CAST(active_users AS BIGINT) AS active_users
            FROM read_parquet('{OUT.as_posix()}')
            """
        )
        rows, days = con.execute(
            "SELECT COUNT(*), COUNT(DISTINCT activity_date) FROM daily_active_users"
        ).fetchone()

    per_day = dau.groupby("activity_date")["active_users"].sum()
    share = dau[dau["is_premium"]].set_index("activity_date")["active_users"] / per_day
    print(f"Seed {args.seed}, {args.tx_per_user:g} transactions per user")
    print(f"Wrote {rows:,} rows for {days} days to {OUT} and table daily_active_users")
    print(f"Active users per day: min {per_day.min():,}  average {per_day.mean():,.0f}  max {per_day.max():,}")
    print(f"Premium share: first 30 days {share.iloc[:30].mean():.1%}, last 30 days {share.iloc[-30:].mean():.1%}")
    print("\nAverage users per tier:")
    print(dau.groupby("plan_tier")["active_users"].mean().round(0).astype(int).to_string())


if __name__ == "__main__":
    main()
