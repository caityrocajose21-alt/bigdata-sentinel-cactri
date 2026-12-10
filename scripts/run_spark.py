"""Ejecuta la detección con Apache Spark desde la terminal (sin dashboard).

Uso:  python scripts/run_spark.py --rows 1000000 --seed 42 --out data/alertas_spark.csv
Requiere: pip install pyspark  y  Java 11/17.
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sentinel.generator import generate_transactions  # noqa: E402
from sentinel.pipeline import ensure_parquet, parquet_path  # noqa: E402
from sentinel.spark_engine import detect_spark, spark_available  # noqa: E402


def main() -> None:
    p = argparse.ArgumentParser(description="Detección de anomalías con PySpark")
    p.add_argument("--rows", type=int, default=1_000_000)
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--out", default="data/alertas_spark.csv")
    args = p.parse_args()

    ok, msg = spark_available()
    if not ok:
        sys.exit(msg)
    path = parquet_path(args.rows, args.seed)
    if not path.exists():
        ensure_parquet(generate_transactions(args.rows, args.seed), args.rows, args.seed)

    res = detect_spark(str(path))
    res.alerts.to_csv(args.out, index=False)
    print(f"Motor: {res.engine}")
    print(f"Transacciones: {res.n_total:,} | Alertas: {len(res.alerts):,} | Tiempo: {res.seconds:.1f} s")
    print(res.alerts["level"].value_counts().to_string())
    print(f"Alertas guardadas en {args.out}")


if __name__ == "__main__":
    main()
