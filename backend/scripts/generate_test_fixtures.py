"""Generate large (1M+ rows) and wide (220+ columns) stress-test fixtures locally without committing them."""

import argparse
from pathlib import Path

import numpy as np
import pandas as pd


def generate_wide_csv(output_path: Path, rows: int = 500, cols: int = 220) -> Path:
    rng = np.random.default_rng(42)
    data: dict[str, object] = {
        "record_id": [f"REC-{i:05d}" for i in range(rows)],
        "event_date": pd.date_range("2023-01-01", periods=rows, freq="D").strftime("%Y-%m-%d"),
        "category": rng.choice(["Alpha", "Beta", "Gamma", "Delta"], size=rows),
    }
    for c in range(1, cols - 2):
        data[f"metric_{c:03d}"] = np.round(rng.uniform(1.0, 500.0, size=rows), 2)
    df = pd.DataFrame(data)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(output_path, index=False)
    return output_path


def generate_large_parquet(output_path: Path, rows: int = 1_000_000) -> Path:
    rng = np.random.default_rng(42)
    dates = pd.date_range("2021-01-01", periods=365, freq="D")
    df = pd.DataFrame(
        {
            "order_id": np.arange(1, rows + 1, dtype=np.int64),
            "customer_id": (np.arange(rows, dtype=np.int64) % 50_000) + 1,
            "order_date": dates[np.arange(rows) % len(dates)],
            "category": np.array(["Electronics", "Home", "Books", "Apparel"])[np.arange(rows) % 4],
            "region": np.array(["North", "South", "East", "West"])[np.arange(rows) % 4],
            "sales": np.round(rng.uniform(10.0, 500.0, size=rows), 2),
            "quantity": (np.arange(rows) % 5) + 1,
        }
    )
    output_path.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(output_path, index=False, compression="snappy")
    return output_path


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate large and wide Data Lens test fixtures.")
    parser.add_argument("--out-dir", type=Path, default=Path(__file__).resolve().parents[2] / "data" / "generated")
    parser.add_argument("--large-rows", type=int, default=1_000_000)
    parser.add_argument("--wide-cols", type=int, default=220)
    args = parser.parse_args()

    wide_p = generate_wide_csv(args.out_dir / f"wide_{args.wide_cols}_cols.csv", cols=args.wide_cols)
    large_p = generate_large_parquet(args.out_dir / f"large_{args.large_rows}_rows.parquet", rows=args.large_rows)
    print(f"Generated wide CSV: {wide_p} ({wide_p.stat().st_size / 1024:.1f} KB)")
    print(f"Generated large Parquet: {large_p} ({large_p.stat().st_size / (1024 * 1024):.1f} MB)")


if __name__ == "__main__":
    main()
