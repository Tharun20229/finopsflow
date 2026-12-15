"""Unit tests for focus/normalizer.py. Run from the repo root: pytest"""
from datetime import date, datetime

import pyarrow as pa
import pytest

from focus.normalizer import (
    ConfigError,
    FocusNormalizer,
    NormalizationError,
    parse_expression,
)


def make(columns):
    return FocusNormalizer({"columns": columns})


def small_table():
    return pa.table({
        "billing_date": pa.array([date(2026, 1, 31), date(2026, 12, 15)], pa.date32()),
        "service": ["Database", "Compute"],
        "cost_usd": [10.5, 2.0],
        "department": ["Engineering", 'Fin "Ops"'],
    })


def test_column_rule_copies_values():
    out = make({"BilledCost": {"type": "column", "source": "cost_usd"}}).normalize(small_table())
    assert out["BilledCost"].to_pylist() == [10.5, 2.0]


def test_constant_rule_repeats_value():
    out = make({"BillingCurrency": {"type": "constant", "value": "USD"}}).normalize(small_table())
    assert out["BillingCurrency"].to_pylist() == ["USD", "USD"]


def test_lookup_rule_translates_values():
    rule = {"type": "lookup", "source": "service", "map": {"Database": "Databases", "Compute": "Compute"}}
    out = make({"ServiceCategory": rule}).normalize(small_table())
    assert out["ServiceCategory"].to_pylist() == ["Databases", "Compute"]


def test_lookup_rule_rejects_unmapped_values():
    rule = {"type": "lookup", "source": "service", "map": {"Compute": "Compute"}}
    with pytest.raises(NormalizationError, match="Database"):
        make({"ServiceCategory": rule}).normalize(small_table())


def test_date_expressions():
    cols = {
        "Start": {"type": "derived", "source": "billing_date", "expression": "first_day_of_month"},
        "End": {"type": "derived", "source": "billing_date", "expression": "first_day_of_next_month"},
        "Next": {"type": "derived", "source": "billing_date", "expression": "plus_one_day"},
    }
    out = make(cols).normalize(small_table())
    assert out["Start"].to_pylist() == [datetime(2026, 1, 1), datetime(2026, 12, 1)]
    assert out["End"].to_pylist() == [datetime(2026, 2, 1), datetime(2027, 1, 1)]
    assert out["Next"].to_pylist() == [datetime(2026, 2, 1), datetime(2026, 12, 16)]


def test_plain_dates_become_timestamps():
    out = make({"ChargePeriodStart": {"type": "column", "source": "billing_date"}}).normalize(small_table())
    assert pa.types.is_timestamp(out.schema.field("ChargePeriodStart").type)


def test_json_tag_escapes_quotes():
    rule = {"type": "derived", "source": "department", "expression": 'json_tag("department")'}
    out = make({"Tags": rule}).normalize(small_table())
    assert out["Tags"].to_pylist() == [
        '{"department": "Engineering"}',
        '{"department": "Fin \\"Ops\\""}',
    ]


def test_missing_source_column_is_reported():
    with pytest.raises(NormalizationError, match="no_such_column"):
        make({"X": {"type": "column", "source": "no_such_column"}}).normalize(small_table())


@pytest.mark.parametrize("columns", [
    {},
    {"X": {"type": "magic", "source": "a"}},
    {"X": {"type": "constant"}},
    {"X": {"type": "column"}},
    {"X": {"type": "lookup", "source": "a"}},
    {"X": {"type": "derived", "source": "a", "expression": "no_such_function"}},
])
def test_invalid_config_is_rejected(columns):
    with pytest.raises(ConfigError):
        make(columns)


def test_parse_expression():
    assert parse_expression("plus_one_day") == ("plus_one_day", [])
    assert parse_expression('json_tag("department")') == ("json_tag", ["department"])


def test_real_mapping_file_produces_21_columns():
    normalizer = FocusNormalizer.from_yaml("focus/mappings/raw_to_focus.yml")
    sources = {
        "billing_date": pa.array([date(2026, 3, 9)], pa.date32()),
        "account_id": ["ACC-1"], "service": ["AI/ML"], "region": ["us-east-1"],
        "department": ["Product"], "usage_quantity": [1.5], "usage_unit": ["hours"],
        "cost_usd": [3.25], "transactions": [100], "revenue_usd": [9.0],
        "usage_negative": [False],
    }
    out = normalizer.normalize(pa.table(sources))
    assert out.num_columns == 21
    assert out["ServiceCategory"].to_pylist() == ["AI and Machine Learning"]
    assert out["EffectiveCost"].to_pylist() == [3.25]
