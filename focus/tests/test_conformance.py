"""Schema and value conformance tests. Run from the repo root: pytest

The first group uses small in-memory tables and always runs. The second group
checks the real normalized data and is skipped if the data files are missing.
"""
from datetime import datetime
from pathlib import Path

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from focus.validate import (
    CORE_COLUMNS,
    DEFAULT_SAMPLE,
    DEFAULT_SOURCE,
    arrow_family,
    check_custom_columns,
    check_schema,
    check_values,
    run_all,
)


# ---- helpers ---------------------------------------------------------------
def good_table():
    ts = lambda d: datetime(2026, 3, d)
    return pa.table({
        "BillingAccountId": ["BA"], "SubAccountId": ["A1"],
        "BillingPeriodStart": pa.array([datetime(2026, 3, 1)], pa.timestamp("us")),
        "BillingPeriodEnd": pa.array([datetime(2026, 4, 1)], pa.timestamp("us")),
        "ChargePeriodStart": pa.array([ts(9)], pa.timestamp("us")),
        "ChargePeriodEnd": pa.array([ts(10)], pa.timestamp("us")),
        "BillingCurrency": ["USD"], "ChargeCategory": ["Usage"], "ChargeFrequency": ["Usage-Based"],
        "BilledCost": [1.5], "EffectiveCost": [1.5], "ConsumedQuantity": [2.0],
        "ConsumedUnit": ["hours"], "ProviderName": ["AWS"], "RegionId": ["us-east-1"],
        "ServiceName": ["Compute"], "ServiceCategory": ["Compute"],
        "Tags": ['{"department": "Finance"}'], "x_Transactions": [5],
    })


def sample_frame():
    return pd.DataFrame({
        "BillingAccountId": ["a"], "SubAccountId": ["b"],
        "BillingPeriodStart": ["01-09-2024 00:00"], "BillingPeriodEnd": ["01-10-2024 00:00"],
        "ChargePeriodStart": ["01-09-2024 00:00"], "ChargePeriodEnd": ["01-09-2024 01:00"],
        "BillingCurrency": ["USD"], "ChargeCategory": ["Usage"], "ChargeFrequency": ["Usage-Based"],
        "BilledCost": [0.1], "EffectiveCost": [0.1], "ConsumedQuantity": [1.0],
        "ConsumedUnit": ["Hours"], "ProviderName": ["AWS"], "RegionId": ["us-east-1"],
        "ServiceName": ["x"], "ServiceCategory": ["Compute"], "Tags": ["{}"],
    })


def failed(checks):
    return [c.name for c in checks if not c.passed]


# ---- validator logic (always runs) -------------------------------------------
def test_good_table_passes_all_checks():
    assert failed(run_all(good_table(), sample_frame())) == []


def test_missing_column_is_caught():
    table = good_table().drop_columns(["BilledCost"])
    assert "Column BilledCost" in failed(check_schema(table.schema, sample_frame()))


def test_wrong_type_is_caught():
    table = good_table().set_column(
        good_table().schema.get_field_index("BilledCost"), "BilledCost", pa.array(["1.5"]))
    assert "Column BilledCost" in failed(check_schema(table.schema, sample_frame()))


def test_custom_column_without_prefix_is_caught():
    table = good_table().append_column("Transactions", pa.array([5]))
    assert failed(check_custom_columns(table.schema, sample_frame())) == ["Custom columns start with x_"]


@pytest.mark.parametrize("column,value,expected_failure", [
    ("ChargeCategory", "Sale", "ChargeCategory is an allowed value"),
    ("ChargeFrequency", "Usage-based", "ChargeFrequency is an allowed value"),
    ("BillingCurrency", "usd", "BillingCurrency is a 3-letter code"),
    ("ServiceCategory", "Made Up", "ServiceCategory appears in the FOCUS sample"),
    ("Tags", "not json", "Tags are valid JSON objects"),
])
def test_bad_values_are_caught(column, value, expected_failure):
    table = good_table()
    table = table.set_column(table.schema.get_field_index(column), column, pa.array([value]))
    assert expected_failure in failed(check_values(table, sample_frame()))


def test_null_in_mandatory_column_is_caught():
    table = good_table()
    table = table.set_column(table.schema.get_field_index("EffectiveCost"), "EffectiveCost",
                             pa.array([None], pa.float64()))
    assert "No nulls in mandatory columns" in failed(check_values(table, sample_frame()))


def test_reversed_charge_dates_are_caught():
    table = good_table()
    table = table.set_column(table.schema.get_field_index("ChargePeriodEnd"), "ChargePeriodEnd",
                             pa.array([datetime(2026, 3, 8)], pa.timestamp("us")))
    assert "ChargePeriodStart is before ChargePeriodEnd" in failed(check_values(table, sample_frame()))


def test_arrow_family():
    assert arrow_family(pa.large_string()) == "string"
    assert arrow_family(pa.int64()) == "number"
    assert arrow_family(pa.timestamp("us")) == "timestamp"
    assert arrow_family(pa.bool_()) == "bool"


# ---- real data (skipped when the files are not present) -------------------------
needs_data = pytest.mark.skipif(
    not (Path(DEFAULT_SOURCE).exists() and Path(DEFAULT_SAMPLE).exists()),
    reason="normalized data or FOCUS sample not found; run focus/normalizer.py first",
)


@pytest.fixture(scope="module")
def real_table():
    return pq.read_table(DEFAULT_SOURCE)


@pytest.fixture(scope="module")
def real_sample():
    return pd.read_csv(DEFAULT_SAMPLE, low_memory=False)


@needs_data
def test_real_data_has_all_core_columns(real_table):
    assert [c for c in CORE_COLUMNS if c not in real_table.column_names] == []


@needs_data
def test_real_data_schema_matches_sample(real_table, real_sample):
    assert failed(check_schema(real_table.schema, real_sample)) == []


@needs_data
def test_real_data_values_are_valid(real_table, real_sample):
    assert failed(check_values(real_table, real_sample)) == []


@needs_data
def test_real_data_custom_columns_are_prefixed(real_table, real_sample):
    assert failed(check_custom_columns(real_table.schema, real_sample)) == []
