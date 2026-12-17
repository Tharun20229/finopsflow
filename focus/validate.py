"""Day 8: check the normalized FOCUS data against the FOCUS sample and spec rules.

This validates the 18 core columns FinOpsFlow supports (see
docs/focus_columns.md). It is not a full FOCUS 1.0 conformance test: columns
such as ChargeDescription, ListCost or PricingUnit are not populated.

Run from the repo root:
    python focus/validate.py
    python focus/validate.py --source data/processed/focus_billing_10m.parquet
    python focus/validate.py > docs/validation_report.txt

Exit code is 1 if any check fails.
"""
import argparse
import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path

import pandas as pd
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq

DEFAULT_SOURCE = Path("data/processed/focus_billing.parquet")
DEFAULT_SAMPLE = Path("data/raw/focus_sample_10000.csv")

CORE_COLUMNS = [
    "BillingAccountId", "SubAccountId", "BillingPeriodStart", "BillingPeriodEnd",
    "ChargePeriodStart", "ChargePeriodEnd", "BillingCurrency", "ChargeCategory",
    "ChargeFrequency", "BilledCost", "EffectiveCost", "ConsumedQuantity",
    "ConsumedUnit", "ProviderName", "RegionId", "ServiceName", "ServiceCategory", "Tags",
]
DATE_COLUMNS = {"BillingPeriodStart", "BillingPeriodEnd", "ChargePeriodStart", "ChargePeriodEnd"}

# Columns FOCUS says must never be null, restricted to those we populate.
NOT_NULL_COLUMNS = [
    "BillingAccountId", "SubAccountId", "BillingPeriodStart", "BillingPeriodEnd",
    "ChargePeriodStart", "ChargePeriodEnd", "BillingCurrency", "ChargeCategory",
    "ChargeFrequency", "BilledCost", "EffectiveCost", "ProviderName",
    "ServiceName", "ServiceCategory",
]

# FOCUS 1.0 allowed values (ChargeCategory confirmed on focus.finops.org).
CHARGE_CATEGORIES = {"Usage", "Purchase", "Tax", "Credit", "Adjustment"}
CHARGE_FREQUENCIES = {"One-Time", "Recurring", "Usage-Based"}


@dataclass
class Check:
    name: str
    passed: bool
    detail: str = ""


# ---- type families ---------------------------------------------------------
def arrow_family(arrow_type) -> str:
    if pa.types.is_boolean(arrow_type):
        return "bool"
    if pa.types.is_integer(arrow_type) or pa.types.is_floating(arrow_type) or pa.types.is_decimal(arrow_type):
        return "number"
    if pa.types.is_timestamp(arrow_type) or pa.types.is_date(arrow_type):
        return "timestamp"
    return "string"


def pandas_family(column: str, series: pd.Series) -> str:
    # The sample CSV stores dates as text, so date columns are known by name.
    if column in DATE_COLUMNS:
        return "timestamp"
    if pd.api.types.is_bool_dtype(series):
        return "bool"
    if pd.api.types.is_numeric_dtype(series):
        return "number"
    return "string"


# ---- schema checks ---------------------------------------------------------
def check_schema(schema: pa.Schema, sample: pd.DataFrame) -> list:
    """Every core column must exist in both datasets with the same type family."""
    checks = []
    for col in CORE_COLUMNS:
        if col not in schema.names:
            checks.append(Check(f"Column {col}", False, "missing from normalized data"))
            continue
        if col not in sample.columns:
            checks.append(Check(f"Column {col}", False, "not a column in the FOCUS sample"))
            continue
        ours = arrow_family(schema.field(col).type)
        theirs = pandas_family(col, sample[col])
        checks.append(Check(f"Column {col}", ours == theirs, f"ours {ours}, sample {theirs}"))
    return checks


def check_custom_columns(schema: pa.Schema, sample: pd.DataFrame) -> list:
    """Columns that are not FOCUS columns must start with x_ (FOCUS custom column rule)."""
    extra = [c for c in schema.names if c not in sample.columns]
    bad = [c for c in extra if not c.startswith("x_")]
    return [Check("Custom columns start with x_", not bad,
                  f"{len(extra)} custom column(s)" if not bad else f"bad names: {bad}")]


# ---- value checks ----------------------------------------------------------
def distinct(table: pa.Table, col: str) -> set:
    return set(pc.unique(table[col]).to_pylist()) - {None}


def check_values(table: pa.Table, sample: pd.DataFrame) -> list:
    checks = []

    nulls = {c: table[c].null_count for c in NOT_NULL_COLUMNS if table[c].null_count}
    checks.append(Check("No nulls in mandatory columns", not nulls, "none" if not nulls else str(nulls)))

    bad = distinct(table, "ChargeCategory") - CHARGE_CATEGORIES
    checks.append(Check("ChargeCategory is an allowed value", not bad,
                        str(sorted(distinct(table, "ChargeCategory"))) if not bad else f"invalid: {sorted(bad)}"))

    bad = distinct(table, "ChargeFrequency") - CHARGE_FREQUENCIES
    checks.append(Check("ChargeFrequency is an allowed value", not bad,
                        str(sorted(distinct(table, "ChargeFrequency"))) if not bad else f"invalid: {sorted(bad)}"))

    known = set(sample["ServiceCategory"].dropna())
    bad = distinct(table, "ServiceCategory") - known
    checks.append(Check("ServiceCategory appears in the FOCUS sample", not bad,
                        f"{len(distinct(table, 'ServiceCategory'))} categories" if not bad else f"unknown: {sorted(bad)}"))

    bad = {v for v in distinct(table, "BillingCurrency") if not re.fullmatch(r"[A-Z]{3}", str(v))}
    checks.append(Check("BillingCurrency is a 3-letter code", not bad,
                        str(sorted(distinct(table, "BillingCurrency"))) if not bad else f"invalid: {sorted(bad)}"))

    bad = {v for v in distinct(table, "ProviderName") if not str(v).strip()}
    checks.append(Check("ProviderName is not blank", not bad, str(sorted(distinct(table, "ProviderName")))))

    ordered = pc.any(pc.greater_equal(table["ChargePeriodStart"], table["ChargePeriodEnd"])).as_py()
    checks.append(Check("ChargePeriodStart is before ChargePeriodEnd", not ordered, ""))

    outside = pc.any(pc.or_(
        pc.less(table["ChargePeriodStart"], table["BillingPeriodStart"]),
        pc.greater_equal(table["ChargePeriodStart"], table["BillingPeriodEnd"]),
    )).as_py()
    checks.append(Check("Charge period falls inside the billing period", not outside, ""))

    bad_tags = []
    for value in distinct(table, "Tags"):
        try:
            parsed = json.loads(value)
            if not isinstance(parsed, dict):
                bad_tags.append(value)
        except ValueError:
            bad_tags.append(value)
    checks.append(Check("Tags are valid JSON objects", not bad_tags,
                        f"{len(distinct(table, 'Tags'))} distinct tag values" if not bad_tags else f"invalid: {bad_tags[:3]}"))
    return checks


def run_all(table: pa.Table, sample: pd.DataFrame) -> list:
    return check_schema(table.schema, sample) + check_custom_columns(table.schema, sample) + check_values(table, sample)


def main() -> None:
    parser = argparse.ArgumentParser(description="Validate normalized FOCUS data.")
    parser.add_argument("--source", type=Path, default=DEFAULT_SOURCE)
    parser.add_argument("--sample", type=Path, default=DEFAULT_SAMPLE)
    args = parser.parse_args()

    for path in (args.source, args.sample):
        if not path.exists():
            raise SystemExit(f"Missing {path}. Run focus/normalizer.py first and check data/raw/.")

    table = pq.read_table(args.source)
    sample = pd.read_csv(args.sample, low_memory=False)
    checks = run_all(table, sample)

    print(f"FOCUS validation report\nSource: {args.source} ({table.num_rows:,} rows)")
    print(f"Reference: {args.sample.name} ({len(sample):,} rows)\n")
    for c in checks:
        print(f"[{'PASS' if c.passed else 'FAIL'}] {c.name}" + (f": {c.detail}" if c.detail else ""))

    failed = [c for c in checks if not c.passed]
    print(f"\n{len(checks) - len(failed)} of {len(checks)} checks passed")
    print("Scope: the 18 core columns only, not full FOCUS 1.0 conformance.")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
