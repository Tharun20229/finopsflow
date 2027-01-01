"""Day 17: Isolation Forest anomaly detector.

Reads the feature tables built by dbt and writes the alerts to DuckDB.

Two levels, because different anomalies show up at different levels:
  resource  one account and service category on one day. Finds one-day cost spikes and drops.
  service   one service category on one day, all accounts together. Finds changes that hit
            many accounts at once, such as a bad release that raises the unit cost.

How it works
  * Features are the logs of ratios to the resource's own recent baseline, so a 4x rise and a
    4x fall are equally far from normal (log 1 = 0).
  * An Isolation Forest (unsupervised, no labels) gives every row a score; the highest
    `contamination` share of rows become alerts.
  * The settings below were chosen on other random seeds (1 to 8) than the one reported
    on (42), see docs/anomaly_detector.md.

Run from the repo root (close other programs using the database):
    python anomaly/detect.py

Output table in data/finopsflow.duckdb: anomaly_alerts
"""
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest

DB_PATH = Path("data/finopsflow.duckdb")

# Chosen on validation seeds 1 to 8. `contamination` is the share of rows flagged.
CONFIG = {
    "resource": {
        "table": "anomaly_features_resource_day",
        "features": ["ratio_to_baseline", "unit_cost_ratio"],
        "contamination": 0.002,
    },
    "service": {
        "table": "anomaly_features_service_day",
        "features": ["unit_cost_ratio"],
        "contamination": 0.01,
    },
    "n_estimators": 300,
    # Rows each tree is trained on. scikit-learn's default of 256 is too few for 55,000 rows with a heavy
    # tail: results changed from run to run. With 4,096 they are stable and find more anomalies.
    "max_samples": 4096,
    "random_state": 42,
}


def log_features(df, columns):
    """Log of each ratio. A ratio of 1 (no change) becomes 0. Missing values count as no change."""
    out = np.log(df[columns].astype(float).clip(lower=1e-3))
    return out.fillna(0.0).to_numpy()


def score_rows(df, columns, contamination, n_estimators=300, random_state=42, max_samples=4096):
    """Return df (scorable rows only) with anomaly_score, rank and is_alert columns.

    anomaly_score: higher means more unusual. The top `contamination` share become alerts.
    """
    if not 0 < contamination < 1:
        raise ValueError("contamination must be between 0 and 1")
    rows = df[df["is_scorable"]].copy().reset_index(drop=True)
    if rows.empty:
        rows["anomaly_score"], rows["rank"], rows["is_alert"] = [], [], []
        return rows
    x = log_features(rows, columns)
    forest = IsolationForest(n_estimators=n_estimators, random_state=random_state,
                             max_samples=min(max_samples, len(x))).fit(x)
    rows["anomaly_score"] = -forest.score_samples(x)
    rows["rank"] = rows["anomaly_score"].rank(ascending=False, method="first").astype(int)
    n_alerts = max(1, int(round(len(rows) * contamination)))
    rows["is_alert"] = rows["rank"] <= n_alerts
    return rows


def describe(row, has_account):
    """A short plain-English reason for an alert."""
    cost = row["ratio_to_baseline"]
    unit = row["unit_cost_ratio"]
    parts = []
    if pd.notna(cost):
        parts.append(f"cost {cost:.2f}x baseline")
    if pd.notna(unit):
        parts.append(f"cost per 1K transactions {unit:.2f}x baseline")
    what = f"{row['sub_account_id']} {row['service_category']}" if has_account else f"{row['service_category']} (all accounts)"
    return f"{what}: " + ", ".join(parts)


def build_alerts(resource_scored, service_scored):
    """Combine the alert rows of both levels into one table."""
    frames = []
    for level, scored in (("resource", resource_scored), ("service", service_scored)):
        alerts = scored[scored["is_alert"]].copy()
        if alerts.empty:
            continue
        has_account = level == "resource"
        alerts["level"] = level
        if not has_account:
            alerts["sub_account_id"] = None
        alerts["direction"] = np.where(alerts["unit_cost_ratio"].fillna(alerts["ratio_to_baseline"]) >= 1, "up", "down")
        alerts["reason"] = [describe(r, has_account) for _, r in alerts.iterrows()]
        frames.append(alerts[["level", "charge_date", "service_category", "sub_account_id", "anomaly_score",
                              "direction", "cost", "ratio_to_baseline", "unit_cost_ratio", "reason"]])
    columns = ["level", "charge_date", "service_category", "sub_account_id", "anomaly_score",
               "direction", "cost", "ratio_to_baseline", "unit_cost_ratio", "reason"]
    if not frames:
        return pd.DataFrame(columns=columns)
    return pd.concat(frames).sort_values(["charge_date", "level", "anomaly_score"],
                                         ascending=[True, True, False]).reset_index(drop=True)


def run(con, config=CONFIG):
    scored = {}
    for level in ("resource", "service"):
        spec = config[level]
        df = con.execute(f"SELECT * FROM {spec['table']}").fetchdf()
        scored[level] = score_rows(df, spec["features"], spec["contamination"], config["n_estimators"],
                                   config["random_state"], config["max_samples"])
    return scored["resource"], scored["service"], build_alerts(scored["resource"], scored["service"])


def main():
    if not DB_PATH.exists():
        raise SystemExit(f"Missing {DB_PATH}. Run the pipeline and `dbt build` first.")
    with duckdb.connect(str(DB_PATH), read_only=True) as con:
        tables = {r[0] for r in con.execute("SHOW TABLES").fetchall()}
        missing = [CONFIG[k]["table"] for k in ("resource", "service") if CONFIG[k]["table"] not in tables]
        if missing:
            raise SystemExit(f"Missing tables {missing}. Run anomaly/inject_anomalies.py, then `dbt build`.")
        resource, service, alerts = run(con)

    with duckdb.connect(str(DB_PATH)) as con:
        con.register("alerts_df", alerts)
        con.execute("CREATE OR REPLACE TABLE anomaly_alerts AS "
                    "SELECT * REPLACE (CAST(charge_date AS DATE) AS charge_date) FROM alerts_df")

    print("Isolation Forest detector")
    for name, scored in (("resource", resource), ("service", service)):
        spec = CONFIG[name]
        print(f"  {name:<9} scored {len(scored):>6,} rows, flagged {int(scored['is_alert'].sum()):>4} "
              f"({spec['contamination']:.1%}), features: {', '.join(spec['features'])}")
    print(f"\nWrote {len(alerts)} alerts to table anomaly_alerts. Highest scores:")
    top = alerts.sort_values("anomaly_score", ascending=False).head(8)
    for _, r in top.iterrows():
        print(f"  {r['charge_date']:%Y-%m-%d}  [{r['level']}] {r['direction']:<4} {r['reason']}")


if __name__ == "__main__":
    main()
