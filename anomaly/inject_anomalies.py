"""Day 16: inject known anomalies into a COPY of the daily cost data.

The original tables are never changed. The copy and a table of labels (which
rows were changed, how, and by how much) are written to DuckDB, so the detector
built on Days 17 and 18 can be scored against a known answer.

What is injected (all seeded, so the same seed gives the same anomalies)
  spike       one resource's cost on one day is multiplied by 3 to 8
              (a runaway instance)
  drop        one resource's cost on one day falls to 2 to 10 percent of normal
              (an outage or a missing feed)
  deployment  for 10 days every account's Compute cost rises 40 percent while
              transactions stay the same (a bad release: the unit cost of
              serving a customer jumps 40 percent)

A "resource" here is an account and service category together, because the
billing data has no individual resource IDs.

Run from the repo root (after `dbt build`; close other programs using the database):
    python anomaly/inject_anomalies.py
    python anomaly/inject_anomalies.py --seed 7 --spikes 30

Output tables in data/finopsflow.duckdb:
    anomaly_test_daily_cost   the copy of daily_cost_by_account_service, with anomalies
    anomaly_labels            one row per changed resource-day
"""
import argparse
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

DB_PATH = Path("data/finopsflow.duckdb")
SOURCE_TABLE = "daily_cost_by_account_service"
COST_COLUMNS = ["billed_cost", "effective_cost"]
RESOURCE = ["sub_account_id", "service_category"]


def inject(df, seed=42, n_spikes=20, n_drops=8, deployment_days=10, deployment_factor=1.4,
           deployment_service="Compute", warmup_days=28, min_gap_days=14):
    """Return (changed copy of df, labels). df is not modified.

    No anomaly is placed in the first `warmup_days` days, so every anomaly has
    history to be compared with. Two anomalies on the same resource are at
    least `min_gap_days` apart, so one does not distort the baseline of another.
    """
    rng = np.random.default_rng(seed)
    out = df.copy().reset_index(drop=True)
    dates = sorted(out["charge_date"].unique())
    day_of = {d: i for i, d in enumerate(dates)}
    day = out["charge_date"].map(day_of).to_numpy()
    n_days = len(dates)

    last_start = n_days - deployment_days - min_gap_days
    first_start = warmup_days + min_gap_days
    if last_start <= first_start:
        raise ValueError("Not enough days to place the anomalies.")

    labels = []

    def record(index, kind, event_id, factor, description):
        row = out.loc[index]
        labels.append({
            "event_id": event_id, "anomaly_type": kind, "charge_date": row["charge_date"],
            "sub_account_id": row["sub_account_id"], "service_category": row["service_category"],
            "factor": float(factor), "original_cost": float(row["effective_cost"]),
            "injected_cost": float(row["effective_cost"] * factor), "description": description,
        })

    # 1. The deployment: every account's Compute cost rises for several days.
    start = int(rng.integers(first_start, last_start))
    in_window = (day >= start) & (day < start + deployment_days)
    is_target = (out["service_category"] == deployment_service).to_numpy()
    deployment_rows = np.flatnonzero(in_window & is_target)
    for index in deployment_rows:
        record(index, "deployment", "deployment-01", deployment_factor,
               f"{deployment_service} cost up {round((deployment_factor - 1) * 100)}% for "
               f"{deployment_days} days, transactions unchanged")

    # 2. Spikes and drops: random resource-days, kept apart from each other.
    taken = {}  # resource -> list of day numbers already used

    def far_enough(resource, d):
        return all(abs(d - other) >= min_gap_days for other in taken.get(resource, []))

    near_deployment = (day >= start - min_gap_days) & (day < start + deployment_days + min_gap_days)
    eligible = np.flatnonzero((day >= warmup_days) & ~(near_deployment & is_target))
    chosen = []
    for index in rng.permutation(eligible):
        resource = (out.at[index, "sub_account_id"], out.at[index, "service_category"])
        if far_enough(resource, day[index]):
            taken.setdefault(resource, []).append(int(day[index]))
            chosen.append(index)
        if len(chosen) == n_spikes + n_drops:
            break
    if len(chosen) < n_spikes + n_drops:
        raise ValueError("Could not place all anomalies; use fewer or a smaller gap.")

    for number, index in enumerate(chosen[:n_spikes], start=1):
        factor = round(float(rng.uniform(3, 8)), 4)
        record(index, "spike", f"spike-{number:02d}", factor, f"one-day cost spike x{factor}")
    for number, index in enumerate(chosen[n_spikes:], start=1):
        factor = round(float(rng.uniform(0.02, 0.10)), 4)
        record(index, "drop", f"drop-{number:02d}", factor, f"one-day cost drop to x{factor}")

    # 3. Apply every labeled change to the copy.
    labels = pd.DataFrame(labels)
    keys = out[RESOURCE + ["charge_date"]].reset_index().merge(
        labels[RESOURCE + ["charge_date", "factor"]], on=RESOURCE + ["charge_date"], how="inner")
    for column in COST_COLUMNS:
        out.loc[keys["index"], column] = out.loc[keys["index"], column].to_numpy() * keys["factor"].to_numpy()
    return out, labels.sort_values(["charge_date", "sub_account_id", "service_category"]).reset_index(drop=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--spikes", type=int, default=20)
    parser.add_argument("--drops", type=int, default=8)
    args = parser.parse_args()

    if not DB_PATH.exists():
        raise SystemExit(f"Missing {DB_PATH}. Run the pipeline and `dbt build` first.")

    with duckdb.connect(str(DB_PATH), read_only=True) as con:
        tables = {r[0] for r in con.execute("SHOW TABLES").fetchall()}
        if SOURCE_TABLE not in tables:
            raise SystemExit(f"Table {SOURCE_TABLE} not found. Run `dbt build` in dbt_project first.")
        df = con.execute(f"SELECT * FROM {SOURCE_TABLE} ORDER BY charge_date, sub_account_id, service_category").fetchdf()

    changed, labels = inject(df, seed=args.seed, n_spikes=args.spikes, n_drops=args.drops)

    with duckdb.connect(str(DB_PATH)) as con:
        con.register("changed_df", changed)
        con.register("labels_df", labels)
        con.execute("CREATE OR REPLACE TABLE anomaly_test_daily_cost AS "
                    "SELECT * REPLACE (CAST(charge_date AS DATE) AS charge_date) FROM changed_df")
        con.execute("CREATE OR REPLACE TABLE anomaly_labels AS "
                    "SELECT * REPLACE (CAST(charge_date AS DATE) AS charge_date) FROM labels_df")

    deploy = labels[labels["anomaly_type"] == "deployment"]
    print(f"Seed {args.seed}. Copy written to table anomaly_test_daily_cost ({len(changed):,} rows).")
    print(f"Original {SOURCE_TABLE} is unchanged.\n")
    print("Injected events")
    for kind, group in labels.groupby("anomaly_type"):
        print(f"  {kind:<11} {group['event_id'].nunique():>3} event(s), {len(group):>4} resource-days changed")
    print(f"\nDeployment window: {deploy['charge_date'].min():%Y-%m-%d} to {deploy['charge_date'].max():%Y-%m-%d}, "
          f"{deploy['sub_account_id'].nunique()} accounts, Compute cost x{deploy['factor'].iloc[0]}")
    before, after = df["effective_cost"].sum(), changed["effective_cost"].sum()
    print(f"Total cost: {before:,.2f} before, {after:,.2f} after ({(after / before - 1) * 100:+.2f}%)")


if __name__ == "__main__":
    main()
