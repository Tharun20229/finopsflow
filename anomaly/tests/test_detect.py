"""Tests for anomaly/detect.py and anomaly/evaluate.py. Run from the repo root: pytest"""
import numpy as np
import pandas as pd
import pytest

from anomaly.detect import build_alerts, log_features, score_rows
from anomaly.evaluate import match_resource, match_service

FEATURES = ["ratio_to_baseline", "unit_cost_ratio"]


def table(n=2000, seed=0):
    """Normal days: ratios close to 1. Row 10 is a 6x spike, row 20 is a drop to 3 percent."""
    rng = np.random.default_rng(seed)
    df = pd.DataFrame({
        "charge_date": pd.Timestamp("2026-03-01"),
        "service_category": "Compute",
        "sub_account_id": [f"A{i % 5}" for i in range(n)],
        "cost": 50.0,
        "ratio_to_baseline": rng.lognormal(0, 0.15, n),
        "unit_cost_ratio": rng.lognormal(0, 0.15, n),
        "is_scorable": True,
    })
    df.loc[10, ["ratio_to_baseline", "unit_cost_ratio"]] = 6.0
    df.loc[20, ["ratio_to_baseline", "unit_cost_ratio"]] = 0.03
    return df


# ---- features ------------------------------------------------------------------------------
def test_log_features_are_symmetric_and_zero_for_no_change():
    df = pd.DataFrame({"a": [1.0, 4.0, 0.25]})
    out = log_features(df, ["a"])
    assert out[0, 0] == 0
    assert out[1, 0] == pytest.approx(-out[2, 0])


def test_missing_and_zero_ratios_are_handled():
    df = pd.DataFrame({"a": [np.nan, 0.0]})
    out = log_features(df, ["a"])
    assert out[0, 0] == 0          # missing counts as "no change"
    assert np.isfinite(out[1, 0])  # zero is clipped instead of giving minus infinity


# ---- scoring -------------------------------------------------------------------------------
def test_obvious_outliers_are_the_top_alerts():
    scored = score_rows(table(), FEATURES, contamination=0.005)
    flagged_rows = set(scored.index[scored["is_alert"]])
    assert {10, 20} <= flagged_rows            # the 6x spike and the drop to 3 percent
    assert scored.loc[[10, 20], "rank"].max() <= 3


def test_contamination_sets_the_number_of_alerts():
    scored = score_rows(table(), FEATURES, contamination=0.01)
    assert scored["is_alert"].sum() == 20  # 1 percent of 2,000 rows


def test_same_random_state_gives_the_same_scores():
    a = score_rows(table(), FEATURES, 0.01, random_state=3)
    b = score_rows(table(), FEATURES, 0.01, random_state=3)
    pd.testing.assert_frame_equal(a, b)


def test_only_scorable_rows_are_scored():
    df = table()
    df.loc[:499, "is_scorable"] = False
    scored = score_rows(df, FEATURES, 0.01)
    assert len(scored) == 1500


def test_invalid_contamination_is_rejected():
    with pytest.raises(ValueError):
        score_rows(table(), FEATURES, contamination=0)
    with pytest.raises(ValueError):
        score_rows(table(), FEATURES, contamination=1.5)


def test_nothing_scorable_gives_an_empty_result():
    df = table().assign(is_scorable=False)
    assert score_rows(df, FEATURES, 0.01).empty


# ---- alerts --------------------------------------------------------------------------------
def test_alerts_have_direction_and_a_readable_reason():
    resource = score_rows(table(), FEATURES, 0.005)
    service = resource.assign(sub_account_id=None)
    alerts = build_alerts(resource, service)
    assert set(alerts["direction"]) == {"up", "down"}
    resource_rows = alerts[alerts["level"] == "resource"]
    assert resource_rows["reason"].str.contains("baseline").all()
    assert resource_rows["reason"].str.contains("A").all()
    assert alerts.loc[alerts["level"] == "service", "sub_account_id"].isna().all()
    assert alerts["reason"].loc[alerts["level"] == "service"].str.contains("all accounts").all()


def test_no_alerts_gives_an_empty_table_with_columns():
    empty = score_rows(table().assign(is_scorable=False), FEATURES, 0.01)
    alerts = build_alerts(empty, empty)
    assert alerts.empty and "reason" in alerts.columns


# ---- evaluation ----------------------------------------------------------------------------
def labels():
    day = pd.Timestamp("2026-03-10")
    rows = [
        {"event_id": "spike-01", "anomaly_type": "spike", "charge_date": day, "sub_account_id": "A1", "service_category": "Compute"},
        {"event_id": "drop-01", "anomaly_type": "drop", "charge_date": day, "sub_account_id": "A2", "service_category": "Storage"},
    ]
    for i in range(3):
        rows.append({"event_id": "deployment-01", "anomaly_type": "deployment",
                     "charge_date": pd.Timestamp("2026-04-01") + pd.Timedelta(days=i),
                     "sub_account_id": "A1", "service_category": "Compute"})
    return pd.DataFrame(rows)


def test_resource_metrics():
    alerts = pd.DataFrame([
        {"charge_date": pd.Timestamp("2026-03-10"), "sub_account_id": "A1", "service_category": "Compute"},
        {"charge_date": pd.Timestamp("2026-03-11"), "sub_account_id": "A9", "service_category": "Storage"},
    ])
    m = match_resource(alerts, labels())
    assert m["alerts"] == 2 and m["true_alerts"] == 1
    assert m["precision"] == 0.5
    assert m["events"] == 2 and m["events_found"] == 1
    assert m["recall_spike"] == 1.0 and m["recall_drop"] == 0.0


def test_service_metrics_for_a_late_detection():
    alerts = pd.DataFrame([
        {"charge_date": pd.Timestamp("2026-04-02"), "service_category": "Compute"},
        {"charge_date": pd.Timestamp("2026-06-01"), "service_category": "Compute"},
        {"charge_date": pd.Timestamp("2026-04-01"), "service_category": "Storage"},  # wrong service
    ])
    m = match_service(alerts, labels())
    assert m["detected"] is True
    assert m["first_day_detected"] is False
    assert m["delay_days"] == 1
    assert m["days_flagged"] == 1 and m["window_days"] == 3
    assert m["precision"] == pytest.approx(1 / 3)


def test_service_metrics_when_the_deployment_is_missed():
    alerts = pd.DataFrame([{"charge_date": pd.Timestamp("2026-06-01"), "service_category": "Compute"}])
    m = match_service(alerts, labels())
    assert m["detected"] is False and m["days_flagged"] == 0 and m["delay_days"] is None
