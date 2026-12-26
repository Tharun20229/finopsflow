"""Day 14: export the dbt summary tables from DuckDB to JSON for the dashboard.

The dashboard never reads the 10M-row table. It reads a few hundred summary
rows made by dbt, which keeps the page fast and lets it run without a database.

Run from the repo root (after `dbt build`; close other programs using the database):
    python dashboard/export_data.py

Output (committed to Git, so the dashboard runs without the pipeline):
    dashboard/react-app/public/data/meta.json
    dashboard/react-app/public/data/monthly.json
    dashboard/react-app/public/data/daily.json
    dashboard/react-app/public/data/service_monthly.json
"""
import json
from pathlib import Path

import duckdb
import pandas as pd

DB_PATH = Path("data/finopsflow.duckdb")
OUT_DIR = Path("dashboard/react-app/public/data")
ROUND = 6

REQUIRED_TABLES = [
    "monthly_unit_economics", "monthly_user_unit_cost", "daily_unit_economics",
    "daily_user_unit_cost", "monthly_cost_by_service_category", "focus_billing",
]

MONTHLY_SQL = """
    SELECT strftime(u.billing_month, '%Y-%m-%d') AS billing_month,
           u.days, u.effective_cost, u.transactions, u.revenue_usd,
           u.avg_daily_active_users, u.avg_daily_premium_users,
           u.cost_per_1k_transactions, u.cost_per_revenue_dollar,
           p.cost_per_user, p.cost_per_premium_user
    FROM monthly_unit_economics u
    JOIN monthly_user_unit_cost p USING (billing_month)
    ORDER BY u.billing_month
"""

DAILY_SQL = """
    SELECT strftime(u.charge_date, '%Y-%m-%d') AS charge_date,
           u.effective_cost, u.transactions, u.active_users, u.premium_users,
           u.cost_per_1k_transactions, p.cost_per_user, p.cost_per_premium_user
    FROM daily_unit_economics u
    JOIN daily_user_unit_cost p USING (charge_date)
    ORDER BY u.charge_date
"""

SERVICE_SQL = """
    SELECT strftime(billing_month, '%Y-%m-%d') AS billing_month,
           service_category, effective_cost
    FROM monthly_cost_by_service_category
    ORDER BY billing_month, service_category
"""


def clean(value):
    """Plain Python values, rounded, so the JSON is stable between runs."""
    if isinstance(value, float):
        return round(value, ROUND)
    if hasattr(value, "item"):
        return clean(value.item())
    return value


def write_rows(path: Path, rows: list) -> None:
    """One row per line, so Git diffs show exactly which rows changed."""
    lines = [json.dumps({k: clean(v) for k, v in row.items()}, ensure_ascii=False) for row in rows]
    path.write_text("[\n" + ",\n".join(lines) + "\n]\n", encoding="utf-8")


def main() -> None:
    if not DB_PATH.exists():
        raise SystemExit(f"Missing {DB_PATH}. Run the pipeline and `dbt build` first.")

    with duckdb.connect(str(DB_PATH), read_only=True) as con:
        tables = {r[0] for r in con.execute("SHOW TABLES").fetchall()}
        missing = [t for t in REQUIRED_TABLES if t not in tables]
        if missing:
            raise SystemExit(f"Missing tables {missing}. Run `dbt build` in dbt_project first.")

        monthly = con.execute(MONTHLY_SQL).fetchdf()
        daily = con.execute(DAILY_SQL).fetchdf()
        service = con.execute(SERVICE_SQL).fetchdf()
        source_rows, source_cost = con.execute(
            "SELECT COUNT(*), SUM(EffectiveCost) FROM focus_billing"
        ).fetchone()

    # The exported tables must add up to the source before anything is written.
    for name, frame, column in (("monthly", monthly, "effective_cost"),
                                ("daily", daily, "effective_cost"),
                                ("service_monthly", service, "effective_cost")):
        if abs(frame[column].sum() - source_cost) > 0.01:
            raise SystemExit(f"{name} total {frame[column].sum():,.2f} does not match "
                             f"focus_billing {source_cost:,.2f}")

    wide = (service.pivot(index="billing_month", columns="service_category", values="effective_cost")
            .reset_index())
    wide.columns.name = None

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    write_rows(OUT_DIR / "monthly.json", monthly.to_dict("records"))
    write_rows(OUT_DIR / "daily.json", daily.to_dict("records"))
    write_rows(OUT_DIR / "service_monthly.json", wide.to_dict("records"))
    meta = {
        "first_date": daily["charge_date"].min(),
        "last_date": daily["charge_date"].max(),
        "total_cost": clean(float(source_cost)),
        "source_rows": int(source_rows),
        "service_categories": [c for c in wide.columns if c != "billing_month"],
    }
    (OUT_DIR / "meta.json").write_text(json.dumps(meta, indent=1) + "\n", encoding="utf-8")

    print(f"Exported to {OUT_DIR}")
    print(f"  monthly.json          {len(monthly):>4} rows")
    print(f"  daily.json            {len(daily):>4} rows")
    print(f"  service_monthly.json  {len(wide):>4} rows, {len(meta['service_categories'])} service categories")
    print(f"Totals match focus_billing: ${source_cost:,.2f} over {source_rows:,} rows")


if __name__ == "__main__":
    main()
