"""Day 10: performance check on the 10M-row focus_billing table.

Target from the project brief: a monthly SUM(EffectiveCost) over 10 million
rows must take under 1 second.

Run from the repo root (close other programs that use the database):
    python db/benchmarks/run_benchmarks.py
    python db/benchmarks/run_benchmarks.py > docs/performance_report.txt

Exit code is 1 if the target query is not under 1 second.
"""
import os
import platform
import statistics
import sys
import time
from pathlib import Path

import duckdb

DB_PATH = Path("data/finopsflow.duckdb")
RUNS = 5
TARGET_SECONDS = 1.0

QUERIES = [
    ("Monthly SUM(EffectiveCost)  [TARGET]",
     "SELECT date_trunc('month', ChargePeriodStart) AS m, SUM(EffectiveCost) FROM focus_billing GROUP BY 1 ORDER BY 1"),
    ("Cost by ServiceCategory",
     "SELECT ServiceCategory, SUM(EffectiveCost) FROM focus_billing GROUP BY 1 ORDER BY 2 DESC"),
    ("Daily cost (365 groups)",
     "SELECT CAST(ChargePeriodStart AS DATE) AS d, SUM(EffectiveCost) FROM focus_billing GROUP BY 1 ORDER BY 1"),
    ("Cost by account and month",
     "SELECT SubAccountId, date_trunc('month', ChargePeriodStart) AS m, SUM(EffectiveCost) FROM focus_billing GROUP BY 1, 2"),
    ("Filtered: Compute cost in one quarter",
     "SELECT SUM(EffectiveCost) FROM focus_billing WHERE ServiceCategory = 'Compute' "
     "AND ChargePeriodStart >= TIMESTAMP '2026-01-01' AND ChargePeriodStart < TIMESTAMP '2026-04-01'"),
    ("Distinct accounts and regions",
     "SELECT COUNT(DISTINCT SubAccountId), COUNT(DISTINCT RegionId) FROM focus_billing"),
    ("dbt mart: monthly by service category",
     "SELECT billing_month, service_category, effective_cost FROM monthly_cost_by_service_category"),
]


def time_query(con, sql):
    times = []
    for _ in range(RUNS + 1):  # first run is the cold run
        start = time.perf_counter()
        con.execute(sql).fetchall()
        times.append(time.perf_counter() - start)
    return times[0], times[1:]


def main():
    if not DB_PATH.exists():
        raise SystemExit(f"Missing {DB_PATH}. Run db/load_focus.py first.")

    con = duckdb.connect(str(DB_PATH), read_only=True)
    tables = {r[0] for r in con.execute("SHOW TABLES").fetchall()}
    if "focus_billing" not in tables:
        raise SystemExit("Table focus_billing not found. Run db/load_focus.py first.")
    rows = con.execute("SELECT COUNT(*) FROM focus_billing").fetchone()[0]

    print("Performance report")
    print(f"Machine: {platform.system()} {platform.release()}, {os.cpu_count()} CPU threads, "
          f"Python {platform.python_version()}, DuckDB {duckdb.__version__}")
    print(f"Table: focus_billing, {rows:,} rows. Each query: 1 cold run + {RUNS} timed runs.\n")
    print(f"{'Query':<42} {'cold':>8} {'median':>8} {'best':>8}")
    print("-" * 69)

    target_median = None
    target_cold = None
    for name, sql in QUERIES:
        if "monthly_cost_by_service_category" in sql and "monthly_cost_by_service_category" not in tables:
            print(f"{name:<42} skipped (run dbt build first)")
            continue
        cold, warm = time_query(con, sql)
        median = statistics.median(warm)
        print(f"{name:<42} {cold:>7.3f}s {median:>7.3f}s {min(warm):>7.3f}s")
        if "[TARGET]" in name:
            target_median, target_cold = median, cold

    ok = target_median is not None and target_median < TARGET_SECONDS
    print(f"\nTarget: monthly SUM(EffectiveCost) over {rows:,} rows in under {TARGET_SECONDS:.0f} second")
    print(f"Result: median {target_median:.3f}s (warm) -> {'PASS' if ok else 'FAIL'}")
    print(f"Cold run: {target_cold:.3f}s (first query after opening the database; it also reads the table from disk)")
    con.close()
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
