"""Day 10: normalization audit.

Shows that an AWS EC2 charge, an Azure virtual machine charge and a FinOpsFlow
row all use the identical FOCUS schema, side by side on the 18 core columns.

Run from the repo root:
    python focus/audit_normalization.py
    python focus/audit_normalization.py > docs/normalization_audit.txt

Exit code is 1 if the audit fails.
"""
import sys
from pathlib import Path

import pandas as pd
import pyarrow.parquet as pq

from validate import CORE_COLUMNS, arrow_family, pandas_family  # same folder as this script

SAMPLE = Path("data/raw/focus_sample_10000.csv")
FOCUS_PARQUET = Path("data/processed/focus_billing.parquet")
WIDTH = 30


def pick(sample: pd.DataFrame, provider: str, service: str) -> pd.Series:
    rows = sample[
        (sample["ProviderName"] == provider)
        & (sample["ServiceName"] == service)
        & (sample["EffectiveCost"] > 0)
    ]
    if rows.empty:
        raise SystemExit(f"No {provider} / {service} row with a cost found in the sample.")
    return rows.iloc[0]


def show(value) -> str:
    if hasattr(value, "strftime"):
        value = value.strftime("%d-%m-%Y %H:%M")
    text = "" if pd.isna(value) else str(value)
    return text if len(text) <= WIDTH else text[: WIDTH - 3] + "..."


def main() -> None:
    for path in (SAMPLE, FOCUS_PARQUET):
        if not path.exists():
            raise SystemExit(f"Missing {path}. Run focus/normalizer.py first and check data/raw/.")

    typed = pd.read_csv(SAMPLE, low_memory=False)
    text = pd.read_csv(SAMPLE, low_memory=False, dtype=str)
    ec2_i = pick(typed, "AWS", "Amazon Elastic Compute Cloud").name
    vm_i = pick(typed, "Microsoft", "Virtual Machines").name
    ec2, vm = text.loc[ec2_i], text.loc[vm_i]

    ours_table = pq.read_table(FOCUS_PARQUET, filters=[("ServiceCategory", "==", "Compute")])
    ours = ours_table.slice(0, 1).to_pandas().iloc[0]

    print("FOCUS normalization audit")
    print(f"Sample file: {SAMPLE.name} ({len(typed):,} rows, {typed.shape[1]} columns)\n")
    print(f"{'Column':<20} {'AWS EC2 (sample)':<{WIDTH}} {'Azure VM (sample)':<{WIDTH}} {'FinOpsFlow (ours)':<{WIDTH}}")
    print("-" * (20 + 3 * (WIDTH + 1)))
    for col in CORE_COLUMNS:
        print(f"{col:<20} {show(ec2[col]):<{WIDTH}} {show(vm[col]):<{WIDTH}} {show(ours[col]):<{WIDTH}}")

    checks = []
    # Both providers must populate the 18 core columns somewhere in the file.
    gaps = {}
    for provider in ("AWS", "Microsoft"):
        part = typed[typed["ProviderName"] == provider]
        gaps[provider] = [c for c in CORE_COLUMNS if part[c].notna().sum() == 0]
    bad = {k: v for k, v in gaps.items() if v}
    counts = typed["ProviderName"].value_counts()
    checks.append((
        "AWS and Azure rows both populate all 18 core columns in the sample",
        not bad,
        f"AWS {counts.get('AWS', 0):,} rows, Microsoft {counts.get('Microsoft', 0):,} rows"
        if not bad else f"empty columns: {bad}",
    ))

    mismatched = [c for c in CORE_COLUMNS
                  if pandas_family(c, typed[c]) != arrow_family(ours_table.schema.field(c).type)]
    checks.append(("FinOpsFlow core columns have the same types as the sample",
                   not mismatched, "all 18 match" if not mismatched else f"differ: {mismatched}"))

    empty = [c for c in CORE_COLUMNS if pd.isna(typed.loc[ec2_i, c]) or pd.isna(typed.loc[vm_i, c])]
    checks.append(("Both sample rows fill every core column", not empty,
                   "all 18 filled" if not empty else f"empty: {empty}"))

    same_category = (ec2["ServiceCategory"] == vm["ServiceCategory"] == ours["ServiceCategory"])
    checks.append(("EC2, VM and our Compute row use the same ServiceCategory", same_category,
                   ec2["ServiceCategory"]))

    print("\nAudit checks")
    for name, ok, detail in checks:
        print(f"  [{'PASS' if ok else 'FAIL'}] {name}: {detail}")

    print("\nObservations")
    for label, row in (("AWS EC2", ec2), ("Azure VM", vm)):
        billed, effective = float(row["BilledCost"]), float(row["EffectiveCost"])
        note = "equal" if abs(billed - effective) < 1e-9 else "different (discount or prepaid commitment)"
        print(f"  {label}: BilledCost {billed} vs EffectiveCost {effective} -> {note}")
    print("  FinOpsFlow sets EffectiveCost equal to BilledCost because the raw data has no discount fields.")

    failed = [n for n, ok, _ in checks if not ok]
    print(f"\n{len(checks) - len(failed)} of {len(checks)} audit checks passed")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
