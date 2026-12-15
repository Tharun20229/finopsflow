"""Day 6: config-driven FOCUS normalizer.

Reads the rules in focus/mappings/raw_to_focus.yml and turns a raw billing
table into a FOCUS table. Nothing about the mapping is hard coded here: to
change a mapping you edit the YAML, not this file.

Rule types (see the YAML header):
    column    copy a source column
    constant  the same value on every row
    lookup    translate a source column through a value map (strict)
    derived   computed from a source column with a named expression

Run from the repo root:
    python focus/normalizer.py
    python focus/normalizer.py --source data/processed/billing_10m \
                               --out data/processed/focus_billing_10m.parquet
"""
import argparse
import re
import time
from pathlib import Path

import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.dataset as ds
import pyarrow.parquet as pq
import yaml

DEFAULT_CONFIG = Path("focus/mappings/raw_to_focus.yml")
DEFAULT_SOURCE = Path("data/processed/billing_clean.parquet")
DEFAULT_OUT = Path("data/processed/focus_billing.parquet")

RULE_TYPES = {"column", "constant", "lookup", "derived"}
US_PER_DAY = 86_400 * 1_000_000


class ConfigError(Exception):
    """The mapping file is invalid."""


class NormalizationError(Exception):
    """The data cannot be normalized with the given mapping."""


# --------------------------------------------------------------------------
# Derived expressions: each takes a column (plus optional string arguments)
# and returns a new column. Add a new function here and register it below.
# --------------------------------------------------------------------------
def _to_timestamp(col):
    return col.cast(pa.timestamp("us")) if pa.types.is_date(col.type) else col


def first_day_of_month(col):
    return pc.floor_temporal(_to_timestamp(col), unit="month")


def first_day_of_next_month(col):
    first = first_day_of_month(col)
    # a month is at most 31 days, so first + 32 days is always in the next month
    shifted = pc.add(first, pa.scalar(32 * US_PER_DAY, pa.duration("us")))
    return pc.floor_temporal(shifted, unit="month")


def plus_one_day(col):
    return pc.add(_to_timestamp(col), pa.scalar(US_PER_DAY, pa.duration("us")))


def json_tag(col, key):
    """Build the JSON text {"<key>": "<value>"} for every row."""
    text = col.cast(pa.string())
    text = pc.replace_substring(text, "\\", "\\\\")
    text = pc.replace_substring(text, '"', '\\"')
    return pc.binary_join_element_wise(
        pa.scalar('{"%s": "' % key), text, pa.scalar('"}'), pa.scalar("")
    )


EXPRESSIONS = {
    "first_day_of_month": first_day_of_month,
    "first_day_of_next_month": first_day_of_next_month,
    "plus_one_day": plus_one_day,
    "json_tag": json_tag,
}

_EXPR_RE = re.compile(r"^(\w+)(?:\((.*)\))?$")


def parse_expression(text):
    """'json_tag("department")' -> ('json_tag', ['department'])."""
    match = _EXPR_RE.match(str(text).strip())
    if not match:
        raise ConfigError(f"cannot read expression: {text!r}")
    name, raw_args = match.group(1), match.group(2)
    args = []
    if raw_args:
        args = [a.strip().strip("\"'") for a in raw_args.split(",")]
    return name, args


# --------------------------------------------------------------------------
class FocusNormalizer:
    def __init__(self, config: dict):
        self.source = config.get("source")
        self.columns = config.get("columns") or {}
        self._validate_config()

    @classmethod
    def from_yaml(cls, path=DEFAULT_CONFIG):
        path = Path(path)
        if not path.exists():
            raise ConfigError(f"mapping file not found: {path}")
        return cls(yaml.safe_load(path.read_text(encoding="utf-8")))

    # ---- validation -------------------------------------------------------
    def _validate_config(self):
        problems = []
        if not self.columns:
            problems.append("no 'columns' section")
        for name, rule in self.columns.items():
            kind = rule.get("type") if isinstance(rule, dict) else None
            if kind not in RULE_TYPES:
                problems.append(f"{name}: unknown rule type {kind!r}")
            elif kind == "constant" and "value" not in rule:
                problems.append(f"{name}: constant rule needs 'value'")
            elif kind in {"column", "lookup", "derived"} and "source" not in rule:
                problems.append(f"{name}: {kind} rule needs 'source'")
            elif kind == "lookup" and not isinstance(rule.get("map"), dict):
                problems.append(f"{name}: lookup rule needs a 'map'")
            elif kind == "derived":
                try:
                    expr, _ = parse_expression(rule.get("expression", ""))
                    if expr not in EXPRESSIONS:
                        problems.append(f"{name}: unknown expression {expr!r}")
                except ConfigError as err:
                    problems.append(f"{name}: {err}")
        if problems:
            raise ConfigError("invalid mapping:\n  " + "\n  ".join(problems))

    def required_source_columns(self):
        return sorted({r["source"] for r in self.columns.values() if "source" in r})

    def validate_source(self, table: pa.Table):
        missing = [c for c in self.required_source_columns() if c not in table.column_names]
        if missing:
            raise NormalizationError(f"source data is missing columns: {missing}")

    # ---- normalization ------------------------------------------------------
    def normalize(self, table: pa.Table) -> pa.Table:
        self.validate_source(table)
        out = {name: self._apply(name, rule, table) for name, rule in self.columns.items()}
        result = pa.table(out)
        # FOCUS dates are date-times, so turn any plain dates into timestamps
        for i, field in enumerate(result.schema):
            if pa.types.is_date(field.type):
                result = result.set_column(i, field.name, result[field.name].cast(pa.timestamp("us")))
        return result

    def _apply(self, name, rule, table):
        kind = rule["type"]
        if kind == "column":
            return table[rule["source"]]
        if kind == "constant":
            return pa.repeat(rule["value"], table.num_rows)
        if kind == "lookup":
            return self._lookup(name, rule, table[rule["source"]])
        expr, args = parse_expression(rule["expression"])
        return EXPRESSIONS[expr](table[rule["source"]], *args)

    @staticmethod
    def _lookup(name, rule, col):
        mapping = rule["map"]
        keys = pa.array([str(k) for k in mapping], pa.string())
        values = pa.array(list(mapping.values()))
        index = pc.index_in(col, value_set=keys)
        unmapped = pc.and_(pc.is_null(index), pc.is_valid(col))
        if pc.any(unmapped).as_py():
            bad = pc.unique(pc.filter(col, unmapped)).to_pylist()
            raise NormalizationError(f"{name}: values missing from the lookup map: {bad}")
        return pc.take(values, index)


def read_source(path: Path) -> pa.Table:
    """Read a Parquet file or a folder of Parquet files."""
    if not Path(path).exists():
        raise NormalizationError(f"source not found: {path}")
    return ds.dataset(str(path), format="parquet", partitioning=None).to_table()


def main():
    parser = argparse.ArgumentParser(description="Normalize raw billing data to FOCUS.")
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--source", type=Path, default=DEFAULT_SOURCE)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args()

    start = time.time()
    try:
        normalizer = FocusNormalizer.from_yaml(args.config)
        table = read_source(args.source)
        focus = normalizer.normalize(table)
    except (ConfigError, NormalizationError) as err:
        raise SystemExit(f"Error: {err}")

    args.out.parent.mkdir(parents=True, exist_ok=True)
    pq.write_table(focus, args.out, compression="zstd")
    print(f"Normalized {table.num_rows:,} rows -> {focus.num_columns} FOCUS columns "
          f"in {time.time() - start:.1f}s")
    print(f"Saved to {args.out}\n")
    for field in focus.schema:
        print(f"  {field.name:<20} {field.type}")


if __name__ == "__main__":
    main()
