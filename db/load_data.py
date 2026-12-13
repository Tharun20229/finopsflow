"""Day 4: create the DuckDB database and load both datasets.

Run from the repo root:
    python db/load_data.py

Inputs:
    data/processed/billing_clean.parquet   (made by ingestion/clean_raw.py)
    data/raw/focus_sample_10000.csv
Output:
    data/finopsflow.duckdb                 (ignored by Git)
"""
from pathlib import Path

import duckdb

DB_PATH = Path("data/finopsflow.duckdb")
SCHEMA = Path("db/schema.sql")
CLEAN = Path("data/processed/billing_clean.parquet")
FOCUS_SAMPLE = Path("data/raw/focus_sample_10000.csv")

# FOCUS sample dates look like 01-09-2024 00:00 (DD-MM-YYYY HH:MM)
DATE_FORMAT = "%d-%m-%Y %H:%M"
DATE_COLUMNS = [
    "BillingPeriodStart", "BillingPeriodEnd",
    "ChargePeriodStart", "ChargePeriodEnd",
]


def check_inputs() -> None:
    missing = [p for p in (SCHEMA, CLEAN, FOCUS_SAMPLE) if not p.exists()]
    if missing:
        names = "\n  ".join(str(p) for p in missing)
        raise SystemExit(
            f"Missing input file(s):\n  {names}\n"
            "Run ingestion/clean_raw.py first and check data/raw/ has both CSVs."
        )


def load_raw_billing(con: duckdb.DuckDBPyConnection) -> None:
    con.execute(SCHEMA.read_text())
    con.execute(
        f"""
        INSERT INTO raw_billing
        SELECT billing_date::DATE, account_id, service, region, department,
               usage_quantity, usage_unit, cost_usd, transactions,
               revenue_usd, usage_negative
        FROM read_parquet('{CLEAN.as_posix()}')
        """
    )


def load_focus_sample(con: duckdb.DuckDBPyConnection) -> None:
    con.execute(
        f"""
        CREATE OR REPLACE TABLE focus_sample AS
        SELECT * FROM read_csv('{FOCUS_SAMPLE.as_posix()}', header = true,
                               sample_size = -1)
        """
    )
    for col in DATE_COLUMNS:
        con.execute(
            f"""
            ALTER TABLE focus_sample ALTER COLUMN {col}
            SET DATA TYPE TIMESTAMP USING strptime({col}, '{DATE_FORMAT}')
            """
        )


def report(con: duckdb.DuckDBPyConnection) -> None:
    print("\nTables and row counts")
    for (table,) in con.execute("SHOW TABLES").fetchall():
        count = con.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        print(f"  {table}: {count:,}")

    print("\nraw_billing: monthly cost (sanity check)")
    rows = con.execute(
        """
        SELECT strftime(date_trunc('month', billing_date), '%Y-%m') AS month,
               ROUND(SUM(cost_usd), 2) AS cost_usd
        FROM raw_billing GROUP BY 1 ORDER BY 1
        """
    ).fetchall()
    for month, cost in rows:
        print(f"  {month}  {cost:>12,.2f}")

    print("\nfocus_sample: rows per provider")
    for provider, n in con.execute(
        "SELECT ProviderName, COUNT(*) FROM focus_sample GROUP BY 1 ORDER BY 2 DESC"
    ).fetchall():
        print(f"  {provider}: {n:,}")


def main() -> None:
    check_inputs()
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with duckdb.connect(str(DB_PATH)) as con:
        load_raw_billing(con)
        load_focus_sample(con)
        report(con)
    print(f"\nDatabase saved to {DB_PATH}")


if __name__ == "__main__":
    main()
