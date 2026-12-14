"""Day 5: load the scaled dataset into DuckDB and time a monthly aggregation.

Run from the repo root (after ingestion/generate_scaled_data.py):
    python db/load_large.py
"""
import statistics
import time
from pathlib import Path

import duckdb

DB_PATH = Path("data/finopsflow.duckdb")
LARGE = Path("data/processed/billing_10m")
RUNS = 5

MONTHLY_SQL = """
    SELECT date_trunc('month', billing_date) AS month, SUM(cost_usd) AS cost
    FROM raw_billing_large
    GROUP BY 1 ORDER BY 1
"""


def main() -> None:
    if not LARGE.exists():
        raise SystemExit(f"Missing {LARGE}. Run ingestion/generate_scaled_data.py first.")
    if not DB_PATH.exists():
        raise SystemExit(f"Missing {DB_PATH}. Run db/load_data.py first.")

    with duckdb.connect(str(DB_PATH)) as con:
        t0 = time.time()
        con.execute(
            f"""
            CREATE OR REPLACE TABLE raw_billing_large AS
            SELECT billing_date::DATE AS billing_date, account_id, service, region,
                   department, usage_quantity, usage_unit, cost_usd, transactions,
                   revenue_usd, usage_negative
            FROM read_parquet('{LARGE.as_posix()}/*/*.parquet', hive_partitioning = false)
            """
        )
        rows = con.execute("SELECT COUNT(*) FROM raw_billing_large").fetchone()[0]
        print(f"Loaded {rows:,} rows into raw_billing_large in {time.time() - t0:.1f}s")

        big = con.execute("SELECT SUM(cost_usd), SUM(transactions) FROM raw_billing_large").fetchone()
        small = con.execute("SELECT SUM(cost_usd), SUM(transactions) FROM raw_billing").fetchone()
        print("\nScaled data vs original (should be close):")
        print(f"  total cost:         {big[0]:>14,.0f} vs {small[0]:>14,.0f}  "
              f"({(big[0] / small[0] - 1) * 100:+.2f}%)")
        print(f"  total transactions: {big[1]:>14,.0f} vs {small[1]:>14,.0f}  "
              f"({(big[1] / small[1] - 1) * 100:+.2f}%)")

        times = []
        for _ in range(RUNS):
            t = time.time()
            con.execute(MONTHLY_SQL).fetchall()
            times.append(time.time() - t)
        print(f"\nMonthly SUM(cost_usd) over {rows:,} rows, {RUNS} runs:")
        print(f"  fastest {min(times):.3f}s   median {statistics.median(times):.3f}s   "
              f"slowest {max(times):.3f}s")
        print("  Day 10 target: under 1 second")

    print(f"\nDatabase saved to {DB_PATH}")


if __name__ == "__main__":
    main()
