"""Export the dbt summary tables from DuckDB to JSON for the dashboard.

The dashboard never reads the 10M-row table. It reads two compact tables made by dbt:
  * facts.json  cost, transactions and revenue per day, account and service category
                (57,588 rows). The filters (date, account, service) work on this.
  * daily.json  one row per day with total cost and user counts. The per-user
                metrics work on this, because users are not split by account or service.

Run from the repo root (after `dbt build`; close other programs using the database):
    python dashboard/export_data.py

Output (committed to Git, so the dashboard runs without the pipeline):
    dashboard/react-app/public/data/meta.json
    dashboard/react-app/public/data/daily.json
    dashboard/react-app/public/data/facts.json
"""
import json
from pathlib import Path

import duckdb

DB_PATH = Path("data/finopsflow.duckdb")
OUT_DIR = Path("dashboard/react-app/public/data")
ROUND = 6

REQUIRED_TABLES = [
    "daily_cost_by_account_service", "daily_unit_economics",
    "daily_user_unit_cost", "focus_billing",
]

DAILY_SQL = """
    SELECT strftime(u.charge_date, '%Y-%m-%d') AS charge_date,
           u.effective_cost, u.transactions, u.active_users, u.premium_users,
           p.premium_cost
    FROM daily_unit_economics u
    JOIN daily_user_unit_cost p USING (charge_date)
    ORDER BY u.charge_date
"""

FACTS_SQL = """
    SELECT strftime(charge_date, '%Y-%m-%d') AS charge_date,
           sub_account_id, service_category,
           effective_cost, transactions, revenue_usd
    FROM daily_cost_by_account_service
    ORDER BY charge_date, sub_account_id, service_category
"""


def num(value):
    return round(float(value), ROUND)


def write_rows(path: Path, rows: list) -> None:
    """One row per line, so Git diffs show exactly which rows changed."""
    lines = [json.dumps(row, ensure_ascii=False) for row in rows]
    path.write_text("[\n" + ",\n".join(lines) + "\n]\n", encoding="utf-8")


def write_facts(path: Path, dates, accounts, services, rows) -> None:
    """Compact format: lookup lists once, then one short array per row.

    Row = [day index, account index, service index, cost, transactions, revenue].
    """
    head = (
        '{\n"dates": ' + json.dumps(dates) + ',\n'
        '"accounts": ' + json.dumps(accounts) + ',\n'
        '"services": ' + json.dumps(services, ensure_ascii=False) + ',\n'
        '"columns": ["day", "account", "service", "cost", "transactions", "revenue"],\n'
        '"rows": [\n'
    )
    body = ",\n".join(json.dumps(r, separators=(",", ":")) for r in rows)
    path.write_text(head + body + "\n]\n}\n", encoding="utf-8")


def main() -> None:
    if not DB_PATH.exists():
        raise SystemExit(f"Missing {DB_PATH}. Run the pipeline and `dbt build` first.")

    with duckdb.connect(str(DB_PATH), read_only=True) as con:
        tables = {r[0] for r in con.execute("SHOW TABLES").fetchall()}
        missing = [t for t in REQUIRED_TABLES if t not in tables]
        if missing:
            raise SystemExit(f"Missing tables {missing}. Run `dbt build` in dbt_project first.")

        daily = con.execute(DAILY_SQL).fetchall()
        facts = con.execute(FACTS_SQL).fetchall()
        source_rows, source_cost, source_tx, source_rev = con.execute(
            "SELECT COUNT(*), SUM(EffectiveCost), SUM(x_Transactions), SUM(x_RevenueUsd) FROM focus_billing"
        ).fetchone()

    dates = sorted({r[0] for r in facts})
    accounts = sorted({r[1] for r in facts})
    services = sorted({r[2] for r in facts})
    day_ix = {d: i for i, d in enumerate(dates)}
    acc_ix = {a: i for i, a in enumerate(accounts)}
    svc_ix = {s: i for i, s in enumerate(services)}

    fact_rows = [[day_ix[d], acc_ix[a], svc_ix[s], num(c), int(round(t)), num(v)]
                 for d, a, s, c, t, v in facts]
    daily_rows = [{"charge_date": d, "effective_cost": num(c), "transactions": int(round(t)),
                   "active_users": int(u), "premium_users": int(p), "premium_cost": num(pc)}
                  for d, c, t, u, p, pc in daily]

    # The exported tables must add up to the source before anything is written.
    checks = [
        ("facts cost", sum(r[3] for r in fact_rows), float(source_cost), 0.01),
        ("facts transactions", sum(r[4] for r in fact_rows), float(source_tx), 0.5),
        ("facts revenue", sum(r[5] for r in fact_rows), float(source_rev), 0.01),
        ("daily cost", sum(r["effective_cost"] for r in daily_rows), float(source_cost), 0.01),
    ]
    for name, got, want, tolerance in checks:
        if abs(got - want) > tolerance:
            raise SystemExit(f"{name} {got:,.2f} does not match focus_billing {want:,.2f}")
    if [r["charge_date"] for r in daily_rows] != dates:
        raise SystemExit("daily.json and facts.json do not cover the same days")

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    write_facts(OUT_DIR / "facts.json", dates, accounts, services, fact_rows)
    write_rows(OUT_DIR / "daily.json", daily_rows)
    meta = {
        "first_date": dates[0],
        "last_date": dates[-1],
        "total_cost": num(source_cost),
        "source_rows": int(source_rows),
    }
    (OUT_DIR / "meta.json").write_text(json.dumps(meta, indent=1) + "\n", encoding="utf-8")

    print(f"Exported to {OUT_DIR}")
    print(f"  facts.json  {len(fact_rows):>6,} rows ({len(dates)} days, {len(accounts)} accounts, {len(services)} services)")
    print(f"  daily.json  {len(daily_rows):>6,} rows")
    print(f"Totals match focus_billing: ${source_cost:,.2f} over {source_rows:,} rows")


if __name__ == "__main__":
    main()
