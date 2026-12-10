"""Genera el conjunto de transacciones simuladas y lo guarda en Parquet.

Uso:  python scripts/generate_data.py --rows 1000000 --seed 42
"""
import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sentinel.generator import generate_transactions  # noqa: E402
from sentinel.pipeline import ensure_parquet  # noqa: E402


def main() -> None:
    p = argparse.ArgumentParser(description="Generador de transacciones simuladas")
    p.add_argument("--rows", type=int, default=1_000_000)
    p.add_argument("--seed", type=int, default=42)
    args = p.parse_args()

    t0 = time.perf_counter()
    df = generate_transactions(args.rows, args.seed)
    path = ensure_parquet(df, args.rows, args.seed)
    print(f"{len(df):,} transacciones generadas en {time.perf_counter() - t0:.1f} s -> {path}")
    print(df["injected"].replace("", "normal").value_counts().to_string())


if __name__ == "__main__":
    main()
