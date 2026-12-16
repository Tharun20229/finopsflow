"""Day 7: load the normalized FOCUS data into DuckDB and reconcile it.

Run from the repo root, after the normalizer has produced the FOCUS file:
    python focus/normalizer.py --source data/processed/billing_10m \
                               --out data/processed/focus_billing_10m.parquet
    python db/load_focus.py

It creates the focus_billing table, then checks that nothing was lost or
changed on the way from raw_billing_large to focus_billing. The script exits
with an error code if any check fails.
"""
import statistics
import sys
import time
from pathlib import Path

import duckdb

DB_PATH = Path("data/finopsflow.duckdb")
FOCUS_FILE = Path("data/processed/focus_billing_10m.parquet")
RUNS = 5

REQUIRED_COLUMNS = [
    "BillingAccountId", "SubAccountId", "BillingPeriodStart", "BillingPeriodEnd",
    "ChargePeriodStart", "ChargePeriodEnd", "BillingCurrency", "ChargeCategory",
    "BilledCost", "EffectiveCost", "ProviderName", "ServiceName", "ServiceCategory",
]

MONTHLY_SQL = """
    SELECT date_trunc('month', ChargePeriodStart) AS month, SUM(EffectiveCost) AS cost
    FROM focus_billing GROUP BY 1 ORDER BY 1
"""


def table_exists(con, name):
    return con.execute(
        "SELECT COUNT(*) FROM information_schema.tables WHERE table_name = ?", [name]
    ).fetchone()[0] == 1


def close(a, b, rel=1e-9):
    return abs(a - b) <= rel * max(abs(a), abs(b), 1.0)


def reconcile(con):
    """Return a list of (check name, passed, detail)."""
    results = []

    def add(name, passed, detail):
        results.append((name, bool(passed), detail))

    src_rows, src_cost, src_tx = con.execute(
        "SELECT COUNT(*), SUM(cost_usd), SUM(transactions) FROM raw_billing_large"
    ).fetchone()
    rows, billed, effective, tx = con.execute(
        "SELECT COUNT(*), SUM(BilledCost), SUM(EffectiveCost), SUM(x_Transactions) FROM focus_billing"
    ).fetchone()

    add("Row count matches source", rows == src_rows, f"{rows:,} vs {src_rows:,}")
    add("SUM(BilledCost) matches cost_usd", close(billed, src_cost), f"{billed:,.2f} vs {src_cost:,.2f}")
    add("SUM(EffectiveCost) matches cost_usd", close(effective, src_cost), f"{effective:,.2f} vs {src_cost:,.2f}")
    add("SUM(x_Transactions) matches transactions", tx == src_tx, f"{tx:,} vs {src_tx:,}")

    worst = con.execute(
        """
        SELECT MAX(ABS(f.cost - s.cost))
        FROM (SELECT date_trunc('month', ChargePeriodStart)::DATE AS m, SUM(EffectiveCost) AS cost
              FROM focus_billing GROUP BY 1) f
        JOIN (SELECT date_trunc('month', billing_date)::DATE AS m, SUM(cost_usd) AS cost
              FROM raw_billing_large GROUP BY 1) s USING (m)
        """
    ).fetchone()[0]
    months_f = con.execute("SELECT COUNT(DISTINCT date_trunc('month', ChargePeriodStart)) FROM focus_billing").fetchone()[0]
    months_s = con.execute("SELECT COUNT(DISTINCT date_trunc('month', billing_date)) FROM raw_billing_large").fetchone()[0]
    add("Monthly totals match source", months_f == months_s and worst is not None and worst < 0.01,
        f"{months_f} months, largest monthly difference {worst if worst is not None else float('nan'):.6f}")

    null_counts = {
        col: con.execute(f"SELECT COUNT(*) FROM focus_billing WHERE {col} IS NULL").fetchone()[0]
        for col in REQUIRED_COLUMNS
    }
    bad = {c: n for c, n in null_counts.items() if n}
    add("No nulls in required columns", not bad, "none" if not bad else str(bad))

    date_bad = con.execute(
        """
        SELECT COUNT(*) FROM focus_billing
        WHERE ChargePeriodStart >= ChargePeriodEnd
           OR ChargePeriodStart < BillingPeriodStart
           OR ChargePeriodStart >= BillingPeriodEnd
        """
    ).fetchone()[0]
    add("Charge and billing dates are consistent", date_bad == 0, f"{date_bad:,} bad rows")

    if table_exists(con, "focus_sample"):
        unknown = [r[0] for r in con.execute(
            """
            SELECT DISTINCT ServiceCategory FROM focus_billing
            WHERE ServiceCategory NOT IN (SELECT DISTINCT ServiceCategory FROM focus_sample
                                          WHERE ServiceCategory IS NOT NULL)
            """
        ).fetchall()]
        add("ServiceCategory values exist in the FOCUS sample", not unknown,
            "all known" if not unknown else f"unknown: {unknown}")
    return results


def main():
    if not FOCUS_FILE.exists():
        raise SystemExit(
            f"Missing {FOCUS_FILE}.\nRun: python focus/normalizer.py --source "
            f"data/processed/billing_10m --out {FOCUS_FILE}"
        )
    if not DB_PATH.exists():
        raise SystemExit(f"Missing {DB_PATH}. Run db/load_data.py and db/load_large.py first.")

    with duckdb.connect(str(DB_PATH)) as con:
        if not table_exists(con, "raw_billing_large"):
            raise SystemExit("Table raw_billing_large not found. Run db/load_large.py first.")

        t0 = time.time()
        con.execute(
            f"""
            CREATE OR REPLACE TABLE focus_billing AS
            SELECT * FROM read_parquet('{FOCUS_FILE.as_posix()}')
            ORDER BY ChargePeriodStart
            """
        )
        rows = con.execute("SELECT COUNT(*) FROM focus_billing").fetchone()[0]
        print(f"Loaded {rows:,} rows into focus_billing in {time.time() - t0:.1f}s\n")

        print("Reconciliation checks")
        results = reconcile(con)
        for name, passed, detail in results:
            print(f"  [{'PASS' if passed else 'FAIL'}] {name}: {detail}")

        times = []
        for _ in range(RUNS):
            t = time.time()
            con.execute(MONTHLY_SQL).fetchall()
            times.append(time.time() - t)
        print(f"\nMonthly SUM(EffectiveCost) over {rows:,} rows, {RUNS} runs:")
        print(f"  fastest {min(times):.3f}s   median {statistics.median(times):.3f}s   "
              f"slowest {max(times):.3f}s")

    failed = [n for n, ok, _ in results if not ok]
    if failed:
        print(f"\n{len(failed)} check(s) FAILED")
        sys.exit(1)
    print(f"\nAll {len(results)} checks passed. Database saved to {DB_PATH}")


if __name__ == "__main__":
    main()
