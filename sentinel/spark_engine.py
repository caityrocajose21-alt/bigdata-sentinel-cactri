"""Motor de detección con Apache Spark (PySpark): mismas reglas que `rules.py` con funciones de ventana."""
from __future__ import annotations

import shutil
import time

import pandas as pd

from .config import CHILD_PRODUCT, RuleConfig
from .rules import DetectionResult
from .scoring import finalize_alerts

_SPARK = None


def spark_available() -> tuple[bool, str]:
    """Indica si PySpark y Java están disponibles en este equipo."""
    try:
        import pyspark  # noqa: F401
    except ImportError:
        return False, "PySpark no está instalado (pip install pyspark)."
    if shutil.which("java") is None:
        return False, "No se encontró Java (se necesita JDK 11 o 17)."
    return True, "Apache Spark disponible."


def get_spark(master: str = "local[*]"):
    global _SPARK
    if _SPARK is None:
        from pyspark.sql import SparkSession

        _SPARK = (
            SparkSession.builder.master(master)
            .appName("BigData-Sentinel-CACTRI")
            .config("spark.sql.shuffle.partitions", "16")
            .config("spark.ui.showConsoleProgress", "false")
            .config("spark.driver.memory", "3g")
            .getOrCreate()
        )
        _SPARK.sparkContext.setLogLevel("ERROR")
    return _SPARK


def detect_spark(parquet_path: str, cfg: RuleConfig | None = None) -> DetectionResult:
    from pyspark.sql import Window
    from pyspark.sql import functions as F

    cfg = cfg or RuleConfig()
    t0 = time.perf_counter()
    spark = get_spark()
    sdf = spark.read.parquet(parquet_path)
    n_total = sdf.count()

    ln = F.log(F.col("amount"))
    base = sdf.groupBy("account_id").agg(F.avg(ln).alias("mu"), F.stddev_pop(ln).alias("sd"))
    sdf = sdf.join(F.broadcast(base), "account_id")

    lo = cfg.split_threshold * cfg.split_band
    is_band = (F.col("tx_type") == "Depósito") & (F.col("amount") >= lo) & (F.col("amount") < cfg.split_threshold)
    sdf = sdf.withColumn("is_band", is_band)

    w_acc = Window.partitionBy("account_id").orderBy("ts", "tx_id")
    w_dup = Window.partitionBy("account_id", "method", "amount").orderBy("ts", "tx_id")
    w_band = Window.partitionBy("account_id", "is_band").orderBy("ts", "tx_id")   # depósitos "en banda" por cuenta
    k = max(cfg.burst_count - 1, 1)
    ks = max(cfg.split_count - 1, 1)
    sd_safe = F.greatest(F.coalesce(F.col("sd"), F.lit(0.0)), F.lit(cfg.std_floor))

    sdf = (
        sdf.withColumn("z", (ln - F.col("mu")) / sd_safe)
        .withColumn("typical_amount", F.exp(F.col("mu")))
        .withColumn("gap_s", F.col("ts") - F.lag("ts", 1).over(w_acc))
        .withColumn("prev_city", F.lag("city", 1).over(w_acc))
        .withColumn("burst_span_s", F.col("ts") - F.lag("ts", k).over(w_acc))
        .withColumn("dup_gap_s", F.col("ts") - F.lag("ts", 1).over(w_dup))
        .withColumn("split_span_s", F.when(F.col("is_band"), F.col("ts") - F.lag("ts", ks).over(w_band)))
        .withColumn("flag_amount", (F.col("z") >= cfg.z_threshold) & (F.col("amount") >= cfg.min_amount))
        .withColumn("flag_burst", F.coalesce(F.col("burst_span_s") <= cfg.burst_window_s, F.lit(False)))
        .withColumn("flag_dup", F.coalesce(F.col("dup_gap_s") <= cfg.dup_window_s, F.lit(False)))
        .withColumn("flag_geo", F.coalesce((F.col("city") != F.col("prev_city")) & (F.col("gap_s") <= cfg.geo_window_s), F.lit(False)))
        .withColumn("flag_split", F.coalesce(F.col("split_span_s") <= cfg.split_window_s, F.lit(False)))
        .withColumn("flag_dormant", F.coalesce((F.col("gap_s") >= cfg.dormant_days * 86400) & (F.col("amount") >= cfg.dormant_min_amount), F.lit(False)))
        .withColumn("flag_child", (F.col("product") == CHILD_PRODUCT) & (F.col("tx_type") == "Retiro") & (F.col("amount") >= cfg.child_limit))
    )
    flagged = sdf.filter(
        "flag_amount OR flag_burst OR flag_dup OR flag_geo OR flag_split OR flag_dormant OR flag_child"
    ).select(
        "tx_id", "timestamp", "account_id", "product", "tx_type", "city", "method", "amount", "injected",
        "typical_amount", "z", "gap_s", "prev_city", "burst_span_s", "split_span_s",
        "flag_amount", "flag_burst", "flag_dup", "flag_geo", "flag_split", "flag_dormant", "flag_child",
    )
    pdf: pd.DataFrame = flagged.toPandas()
    pdf["flag_ml"] = False
    alerts = finalize_alerts(pdf, cfg)
    return DetectionResult(alerts, n_total, time.perf_counter() - t0, "Apache Spark (PySpark)",
                           ["El modelo de ML solo está disponible con el motor Pandas."])
