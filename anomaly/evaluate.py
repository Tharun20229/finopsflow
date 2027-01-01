"""Day 17: score the detector's alerts against the injected anomaly labels.

Run from the repo root (after anomaly/detect.py):
    python anomaly/evaluate.py
    python anomaly/evaluate.py > docs/detector_evaluation.txt

What is measured
  * Spikes and drops are found at the resource level. An event counts as found if its
    resource-day is an alert.
  * The deployment is found at the service level. It counts as found if any Compute
    day in its 10-day window is an alert.
  * Precision is the share of alerts that point at an injected anomaly. The source data also
    has natural swings that are not labelled, so the true precision is somewhat higher.
  * A simple z-score rule is shown for comparison, and a sensitivity table shows what other
    alert rates would give. The settings were NOT chosen on this data (see docs/anomaly_detector.md).
"""
from pathlib import Path

import duckdb
import pandas as pd

try:  # works both as `python anomaly/evaluate.py` and when imported by the tests
    from anomaly.detect import CONFIG, DB_PATH, score_rows
except ImportError:
    from detect import CONFIG, DB_PATH, score_rows

KEY = ["charge_date", "sub_account_id", "service_category"]


def _dates(frame):
    frame = frame.copy()
    frame["charge_date"] = pd.to_datetime(frame["charge_date"])
    return frame


def match_resource(alerts, labels):
    """Score resource-level alerts. Each of the labels' spike and drop events is one event."""
    alerts, labels = _dates(alerts), _dates(labels)
    hit = alerts.merge(labels[KEY + ["event_id", "anomaly_type"]], on=KEY, how="left")
    single = labels[labels["anomaly_type"].isin(["spike", "drop"])]
    found = set(hit["event_id"].dropna())

    def recall(kind):
        events = set(single.loc[single["anomaly_type"] == kind, "event_id"])
        return (len(events & found) / len(events)) if events else None

    both = set(single["event_id"])
    return {
        "alerts": len(alerts),
        "true_alerts": int(hit["event_id"].notna().sum()),
        "precision": hit["event_id"].notna().mean() if len(alerts) else None,
        "events": len(both),
        "events_found": len(both & found),
        "recall": len(both & found) / len(both) if both else None,
        "recall_spike": recall("spike"),
        "recall_drop": recall("drop"),
    }


def match_service(alerts, labels):
    """Score service-level alerts against the deployment window."""
    alerts, labels = _dates(alerts), _dates(labels)
    deploy = labels[labels["anomaly_type"] == "deployment"]
    if deploy.empty:
        return {"alerts": len(alerts), "true_alerts": 0, "precision": None, "window_days": 0,
                "days_flagged": 0, "detected": False, "first_day_detected": False, "delay_days": None}
    service = deploy["service_category"].iloc[0]
    window = sorted(deploy["charge_date"].unique())
    in_window = alerts[(alerts["service_category"] == service) & alerts["charge_date"].isin(window)]
    flagged = sorted(in_window["charge_date"].unique())
    return {
        "alerts": len(alerts),
        "true_alerts": len(in_window),
        "precision": len(in_window) / len(alerts) if len(alerts) else None,
        "window_days": len(window),
        "days_flagged": len(flagged),
        "detected": bool(flagged),
        "first_day_detected": bool(flagged) and flagged[0] == window[0],
        "delay_days": (flagged[0] - window[0]).days if flagged else None,
    }


def pct(value):
    return "n/a" if value is None else f"{value:.0%}"


def main():
    if not DB_PATH.exists():
        raise SystemExit(f"Missing {DB_PATH}.")
    con = duckdb.connect(str(DB_PATH), read_only=True)
    tables = {r[0] for r in con.execute("SHOW TABLES").fetchall()}
    for needed in ("anomaly_alerts", "anomaly_labels"):
        if needed not in tables:
            raise SystemExit(f"Table {needed} not found. Run anomaly/inject_anomalies.py and anomaly/detect.py first.")

    alerts = con.execute("SELECT * FROM anomaly_alerts").fetchdf()
    labels = con.execute("SELECT * FROM anomaly_labels").fetchdf()
    res_alerts, svc_alerts = alerts[alerts["level"] == "resource"], alerts[alerts["level"] == "service"]
    res, svc = match_resource(res_alerts, labels), match_service(svc_alerts, labels)

    n_events = res["events"] + 1
    found = res["events_found"] + int(svc["detected"])
    true_alerts = res["true_alerts"] + svc["true_alerts"]
    total_alerts = res["alerts"] + svc["alerts"]

    print("Detector evaluation (seed 42 data, settings chosen on other seeds)\n")
    print(f"Events found: {found} of {n_events} ({found / n_events:.0%})")
    print(f"Alerts: {total_alerts} in total; {true_alerts} point at an injected anomaly "
          f"(precision {true_alerts / total_alerts:.0%}), {total_alerts - true_alerts} do not\n")

    print(f"Resource level  (features: {', '.join(CONFIG['resource']['features'])}; "
          f"{CONFIG['resource']['contamination']:.1%} of rows flagged)")
    print(f"  alerts {res['alerts']}, true {res['true_alerts']}, precision {pct(res['precision'])}")
    print(f"  spikes and drops found: {res['events_found']} of {res['events']} ({pct(res['recall'])})"
          f"  [spikes {pct(res['recall_spike'])}, drops {pct(res['recall_drop'])}]")

    print(f"\nService level   (features: {', '.join(CONFIG['service']['features'])}; "
          f"{CONFIG['service']['contamination']:.1%} of rows flagged)")
    print(f"  alerts {svc['alerts']}, in the deployment window {svc['true_alerts']}, precision {pct(svc['precision'])}")
    print(f"  deployment detected: {'yes' if svc['detected'] else 'NO'}"
          f", on its first day: {'yes' if svc['first_day_detected'] else 'no'}"
          f", days flagged: {svc['days_flagged']} of {svc['window_days']}")

    # ---- comparison with simple rules ----------------------------------------------
    rf = con.execute("SELECT * FROM anomaly_features_resource_day WHERE is_scorable").fetchdf()
    sf = con.execute("SELECT * FROM anomaly_features_service_day WHERE is_scorable").fetchdf()
    rule_r = match_resource(rf[rf["z_score"].abs() > 3], labels)
    rule_s = match_service(sf[sf["unit_cost_z_score"].abs() > 3], labels)
    print("\nComparison with a simple rule")
    print(f"  resource |z-score| > 3:       alerts {rule_r['alerts']:>4}, spikes and drops found "
          f"{rule_r['events_found']} of {rule_r['events']}, precision {pct(rule_r['precision'])}")
    print(f"  service |unit cost z| > 3:    alerts {rule_s['alerts']:>4}, deployment days flagged "
          f"{rule_s['days_flagged']} of {rule_s['window_days']}, precision {pct(rule_s['precision'])}")

    # ---- sensitivity: what other alert rates would give ----------------------------------
    print("\nSensitivity to the alert rate (descriptive only; the settings were not tuned here)")
    print(f"  {'level':<9}{'rate':>7}{'alerts':>8}{'found':>10}{'precision':>11}")
    for level, rates in (("resource", [0.001, 0.002, 0.003, 0.005, 0.01]), ("service", [0.005, 0.01, 0.02, 0.03])):
        spec = CONFIG[level]
        frame = rf if level == "resource" else sf
        for rate in rates:
            scored = score_rows(frame, spec["features"], rate, CONFIG["n_estimators"],
                                CONFIG["random_state"], CONFIG["max_samples"])
            flagged = scored[scored["is_alert"]]
            if level == "resource":
                m = match_resource(flagged, labels)
                found_text = f"{m['events_found']}/{m['events']}"
            else:
                m = match_service(flagged, labels)
                found_text = f"{m['days_flagged']}/{m['window_days']} d"
            mark = "  <- chosen" if abs(rate - spec["contamination"]) < 1e-9 else ""
            print(f"  {level:<9}{rate:>6.1%}{m['alerts']:>8}{found_text:>10}{pct(m['precision']):>11}{mark}")

    # ---- stability: does the answer depend on the forest's random seed? ---------------
    recalls, days = [], []
    for state in range(10):
        r = score_rows(rf, CONFIG["resource"]["features"], CONFIG["resource"]["contamination"],
                       CONFIG["n_estimators"], state, CONFIG["max_samples"])
        s = score_rows(sf, CONFIG["service"]["features"], CONFIG["service"]["contamination"],
                       CONFIG["n_estimators"], state, CONFIG["max_samples"])
        recalls.append(match_resource(r[r["is_alert"]], labels)["events_found"])
        days.append(match_service(s[s["is_alert"]], labels)["days_flagged"])
    print(f"\nStability over 10 forest random seeds: spikes and drops found {min(recalls)} to {max(recalls)} "
          f"of {res['events']}, deployment days flagged {min(days)} to {max(days)} of {svc['window_days']}")
    con.close()


if __name__ == "__main__":
    main()
