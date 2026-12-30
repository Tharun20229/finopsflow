"""Tests for anomaly/inject_anomalies.py. Run from the repo root: pytest"""
from datetime import date, timedelta

import numpy as np
import pandas as pd
import pytest

from anomaly.inject_anomalies import RESOURCE, inject

DAYS = 150


@pytest.fixture(scope="module")
def data():
    rng = np.random.default_rng(0)
    start = date(2026, 1, 1)
    rows = []
    for account in ("A1", "A2", "A3", "A4"):
        for service in ("Compute", "Storage", "Databases"):
            for i in range(DAYS):
                cost = float(rng.uniform(20, 60))
                rows.append({
                    "charge_date": pd.Timestamp(start + timedelta(days=i)),
                    "sub_account_id": account, "service_category": service,
                    "line_items": 100, "billed_cost": cost, "effective_cost": cost,
                    "transactions": 1000.0, "revenue_usd": 80.0,
                })
    return pd.DataFrame(rows)


@pytest.fixture(scope="module")
def result(data):
    return inject(data, seed=42)


def test_same_seed_gives_the_same_anomalies(data):
    a_df, a_labels = inject(data, seed=42)
    b_df, b_labels = inject(data, seed=42)
    pd.testing.assert_frame_equal(a_df, b_df)
    pd.testing.assert_frame_equal(a_labels, b_labels)


def test_different_seed_gives_different_anomalies(data):
    _, a = inject(data, seed=1)
    _, b = inject(data, seed=2)
    assert not a[["charge_date", "sub_account_id", "service_category"]].equals(
        b[["charge_date", "sub_account_id", "service_category"]])


def test_input_is_not_modified(data):
    before = data.copy()
    inject(data, seed=42)
    pd.testing.assert_frame_equal(data, before)


def test_event_counts(result):
    _, labels = result
    assert (labels["anomaly_type"] == "spike").sum() == 20
    assert (labels["anomaly_type"] == "drop").sum() == 8
    assert labels.loc[labels["anomaly_type"] == "deployment", "event_id"].nunique() == 1


def test_only_labeled_rows_change(data, result):
    changed, labels = result
    differs = ~np.isclose(data["effective_cost"], changed["effective_cost"])
    key = ["charge_date", "sub_account_id", "service_category"]
    marked = data.merge(labels[key].assign(hit=True), on=key, how="left")["hit"].fillna(False).to_numpy(dtype=bool)
    assert differs.sum() == len(labels)
    assert (differs == marked).all()


def test_spike_and_drop_factors(result):
    _, labels = result
    spikes = labels[labels["anomaly_type"] == "spike"]
    drops = labels[labels["anomaly_type"] == "drop"]
    assert spikes["factor"].between(3, 8).all()
    assert drops["factor"].between(0.02, 0.10).all()
    assert np.allclose(labels["injected_cost"], labels["original_cost"] * labels["factor"])


def test_deployment_is_compute_only_and_consecutive(result):
    _, labels = result
    deploy = labels[labels["anomaly_type"] == "deployment"]
    assert (deploy["service_category"] == "Compute").all()
    assert (deploy["factor"] == 1.4).all()
    days = sorted(deploy["charge_date"].unique())
    assert len(days) == 10
    assert all((b - a).days == 1 for a, b in zip(days, days[1:]))
    assert deploy["sub_account_id"].nunique() == 4  # every account


def test_deployment_changes_cost_but_not_transactions(data, result):
    changed, labels = result
    key = ["charge_date", "sub_account_id", "service_category"]
    deploy = labels[labels["anomaly_type"] == "deployment"][key]
    both = data.merge(changed, on=key, suffixes=("_old", "_new")).merge(deploy, on=key)
    assert np.allclose(both["effective_cost_new"] / both["effective_cost_old"], 1.4)
    assert np.allclose(both["billed_cost_new"] / both["billed_cost_old"], 1.4)
    assert (both["transactions_new"] == both["transactions_old"]).all()
    assert (both["revenue_usd_new"] == both["revenue_usd_old"]).all()


def test_no_anomaly_in_the_warm_up_period(result):
    _, labels = result
    first = pd.Timestamp(date(2026, 1, 1))
    assert (labels["charge_date"] >= first + timedelta(days=28)).all()


def test_anomalies_on_one_resource_are_far_apart(result):
    _, labels = result
    single = labels[labels["anomaly_type"] != "deployment"]
    for _, group in single.groupby(RESOURCE):
        days = sorted(group["charge_date"])
        assert all((b - a).days >= 14 for a, b in zip(days, days[1:]))


def test_too_few_days_is_reported(data):
    short = data[data["charge_date"] < pd.Timestamp(date(2026, 1, 1) + timedelta(days=40))]
    with pytest.raises(ValueError):
        inject(short, seed=42)
