"""Orquestación: generación, persistencia, detección y resumen del dataset."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from .config import RuleConfig
from .generator import START, generate_transactions
from .rules import DetectionResult, compute_baseline, detect

DATA_DIR = Path(__file__).resolve().parent.parent / "data"

# Tipo de anomalía inyectada -> regla que debería detectarla
INJECTED_RULE = {
    "monto": "flag_amount", "ráfaga": "flag_burst", "repetida": "flag_dup", "geográfica": "flag_geo",
    "fraccionada": "flag_split", "dormida": "flag_dormant", "infantil": "flag_child",
}


BASE_DAYS = 90


def parquet_path(n: int, seed: int, extra: int = 0) -> Path:
    return DATA_DIR / f"transactions_{n}_{seed}_{extra}.parquet"


def build_dataset(n: int, seed: int, extra_days: int = 0, base: pd.DataFrame | None = None) -> pd.DataFrame:
    """Dataset base más `extra_days` días nuevos, todo determinista (misma semilla = mismos datos)."""
    base = generate_transactions(n, seed) if base is None else base
    if extra_days <= 0:
        return base
    n_acc = max(300, n // 200)
    parts, offset = [base], len(base)
    for k in range(extra_days):
        day = generate_transactions(
            max(int(n / BASE_DAYS), 500), seed * 1000 + k + 1, 1,
            start=START + pd.Timedelta(days=BASE_DAYS + k), n_acc=n_acc,
            profile_seed=seed, tx_offset=offset, incremental=True,
        )
        offset += len(day)
        parts.append(day)
    # algunas operaciones inyectadas (p. ej. a las 23:50 + minutos) cruzan la medianoche: se reordena por tiempo
    return pd.concat(parts, ignore_index=True).sort_values("ts", kind="stable", ignore_index=True)


def ensure_parquet(df: pd.DataFrame, n: int, seed: int, extra: int = 0) -> str:
    """Guarda el dataset en Parquet (Spark lo lee desde disco)."""
    path = parquet_path(n, seed, extra)
    if not path.exists():
        DATA_DIR.mkdir(exist_ok=True)
        df.to_parquet(path, index=False)
    return str(path)


@dataclass
class Analysis:
    df: pd.DataFrame
    result: DetectionResult
    baseline: pd.DataFrame      # perfil por cuenta (mu, sd, n, product)
    totals: dict
    evaluation: pd.DataFrame


def summarize(df: pd.DataFrame) -> dict:
    return {"accounts": int(df["account_id"].nunique()), "amount_sum": float(df["amount"].sum())}


def evaluate(df: pd.DataFrame, alerts: pd.DataFrame) -> pd.DataFrame:
    """Cobertura de cada regla sobre las anomalías inyectadas (verdad de referencia)."""
    inj = df.loc[df["injected"] != "", ["tx_id", "injected"]].copy()
    flagged = alerts.set_index("tx_id")
    hit = []
    for tipo, col in INJECTED_RULE.items():
        ids = inj.loc[inj["injected"] == tipo, "tx_id"]
        ok = ids.isin(flagged.index[flagged[col]]) if col in flagged else ids.isin([])
        hit.append({"tipo": tipo, "regla": col, "inyectadas": len(ids), "detectadas": int(ok.sum())})
    out = pd.DataFrame(hit)
    out = out[out["inyectadas"] > 0].copy()
    out["cobertura"] = out["detectadas"] / out["inyectadas"]
    return out


def run_analysis(df: pd.DataFrame, n: int, seed: int, engine: str, use_ml: bool, cfg: RuleConfig,
                 extra: int = 0) -> Analysis:
    if engine == "spark":
        from .spark_engine import detect_spark

        result = detect_spark(ensure_parquet(df, n, seed, extra), cfg)
    else:
        result = detect(df, cfg, use_ml=use_ml)
    baseline = compute_baseline(df)
    baseline["product"] = df.groupby("account_id")["product"].first().reindex(baseline.index)
    return Analysis(df, result, baseline, summarize(df), evaluate(df, result.alerts))
