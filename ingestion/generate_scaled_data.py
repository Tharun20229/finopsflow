"""Day 5: scale the cleaned billing data up to 10M+ rows (seeded, repeatable).

How it works
  * Each output row is a resampled copy of a real cleaned row, so services,
    regions, departments, dates and seasonality keep their real proportions.
  * Cost, usage, transactions and revenue are divided by the scale factor and
    given small random noise. Monthly totals therefore stay close to the
    original year, but are spread over many more (smaller) line items,
    like a real billing export.
  * The same --seed always produces the identical dataset.

Run from the repo root:
    python ingestion/generate_scaled_data.py
    python ingestion/generate_scaled_data.py --rows 1000000 --seed 7

Output (ignored by Git):
    data/processed/billing_10m/month=YYYY-MM/part-0.parquet
"""
import argparse
import shutil
import time
from pathlib import Path

import numpy as np
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq

SRC = Path("data/processed/billing_clean.parquet")
DEFAULT_OUT = Path("data/processed/billing_10m")
NOISE_SIGMA = 0.15  # spread of the random noise on cost and transactions


def noise(rng: np.random.Generator, n: int) -> np.ndarray:
    """Lognormal noise with mean 1, so totals are not biased up or down."""
    return rng.lognormal(mean=-(NOISE_SIGMA ** 2) / 2, sigma=NOISE_SIGMA, size=n)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--rows", type=int, default=10_000_000)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args()

    if not SRC.exists():
        raise SystemExit(f"Missing {SRC}. Run ingestion/clean_raw.py first.")

    start = time.time()
    table = pq.read_table(SRC)
    n_src = table.num_rows
    factor = args.rows / n_src
    rng = np.random.default_rng(args.seed)

    months = pc.strftime(table["billing_date"], format="%Y-%m").to_numpy(zero_copy_only=False)
    month_names = sorted(set(months))

    if args.out.exists():
        shutil.rmtree(args.out)
    args.out.mkdir(parents=True)

    print(f"Source rows: {n_src:,}  ->  target rows: {args.rows:,}  "
          f"(scale factor {factor:.1f}, seed {args.seed})")

    written = 0
    for i, month in enumerate(month_names):
        idx_month = np.flatnonzero(months == month)
        if i < len(month_names) - 1:
            n_out = round(args.rows * len(idx_month) / n_src)
        else:
            n_out = args.rows - written  # last month takes the remainder
        pick = rng.choice(idx_month, size=n_out, replace=True)
        part = table.take(pa.array(pick))

        cost_noise = noise(rng, n_out)
        tx_noise = noise(rng, n_out)
        cost = part["cost_usd"].to_numpy() / factor * cost_noise
        usage = part["usage_quantity"].to_numpy() / factor * cost_noise
        tx = np.rint(part["transactions"].to_numpy() / factor * tx_noise)
        revenue = part["revenue_usd"].to_numpy() / factor * tx_noise

        part = part.set_column(part.schema.get_field_index("cost_usd"),
                               "cost_usd", pa.array(np.round(cost, 6)))
        part = part.set_column(part.schema.get_field_index("usage_quantity"),
                               "usage_quantity", pa.array(np.round(usage, 6)))
        part = part.set_column(part.schema.get_field_index("transactions"),
                               "transactions", pa.array(tx.astype("int64")))
        part = part.set_column(part.schema.get_field_index("revenue_usd"),
                               "revenue_usd", pa.array(np.round(revenue, 6)))

        folder = args.out / f"month={month}"
        folder.mkdir()
        pq.write_table(part, folder / "part-0.parquet", compression="zstd")
        written += n_out
        print(f"  {month}: {n_out:>9,} rows")

    size_mb = sum(f.stat().st_size for f in args.out.rglob("*.parquet")) / 1e6
    print(f"\nWrote {written:,} rows ({size_mb:,.0f} MB) to {args.out} "
          f"in {time.time() - start:.0f}s")


if __name__ == "__main__":
    main()
