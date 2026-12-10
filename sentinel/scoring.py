"""Puntaje de riesgo y explicaciones en lenguaje natural (compartido por Pandas y Spark)."""
from __future__ import annotations

import numpy as np
import pandas as pd

from .config import RULES, RuleConfig

ALERT_COLUMNS = [
    "tx_id", "timestamp", "account_id", "product", "tx_type", "city", "method", "amount",
    "typical_amount", "z", "gap_s", "prev_city", "burst_span_s", "split_span_s",
    "flag_amount", "flag_burst", "flag_dup", "flag_geo", "flag_split", "flag_dormant", "flag_child", "flag_ml",
    "score", "level", "rules", "reason", "injected",
]


def fmt_int(n: float) -> str:
    """Formato boliviano de miles: 1.000.000"""
    return f"{int(round(n)):,}".replace(",", ".")


def fmt_bs(x: float) -> str:
    if abs(x) >= 100:
        return f"Bs {fmt_int(x)}"
    return "Bs " + f"{x:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _human(seconds: float) -> str:
    if seconds < 90:
        return f"{int(seconds)} segundos"
    if seconds < 5400:
        return f"{int(round(seconds / 60))} minutos"
    if seconds < 2 * 86400:
        return f"{seconds / 3600:.0f} horas"
    return f"{seconds / 86400:.0f} días"


def _reason(row: pd.Series, cfg: RuleConfig) -> str:
    parts: list[str] = []
    if row["flag_amount"]:
        ratio = row["amount"] / max(row["typical_amount"], 1.0)
        parts.append(
            f"Monto considerablemente superior al comportamiento habitual de la cuenta "
            f"({fmt_bs(row['amount'])} frente a ≈ {fmt_bs(row['typical_amount'])}; {ratio:,.0f} veces lo normal)."
        )
    if row["flag_child"]:
        parts.append(
            f"Retiro de {fmt_bs(row['amount'])} en una cuenta de ahorro infantil "
            f"(límite de revisión: {fmt_bs(cfg.child_limit)})."
        )
    if row["flag_dormant"]:
        parts.append(
            f"Cuenta sin movimientos durante {_human(row['gap_s'])} que de pronto mueve {fmt_bs(row['amount'])}."
        )
    if row["flag_split"]:
        parts.append(
            f"{cfg.split_count} depósitos entre {fmt_bs(cfg.split_threshold * cfg.split_band)} y "
            f"{fmt_bs(cfg.split_threshold)} en {_human(row['split_span_s'])}: posible fraccionamiento."
        )
    if row["flag_burst"]:
        parts.append(f"Al menos {cfg.burst_count} operaciones en {_human(row['burst_span_s'])}.")
    if row["flag_dup"]:
        parts.append(f"Operación repetida: misma cuenta, monto y canal en menos de {cfg.dup_window_s // 60} minutos.")
    if row["flag_geo"]:
        parts.append(f"Cambio de localidad ({row['prev_city']} → {row['city']}) en solo {_human(row['gap_s'])}.")
    if row["flag_ml"]:
        parts.append("Combinación de monto, horario y frecuencia poco habitual según el modelo Isolation Forest.")
    return " ".join(parts)


def finalize_alerts(alerts: pd.DataFrame, cfg: RuleConfig) -> pd.DataFrame:
    """Agrega puntaje, nivel, reglas activadas y motivo a las operaciones marcadas."""
    a = alerts.copy()
    for col in RULES:
        if col not in a:
            a[col] = False
        a[col] = a[col].fillna(False).astype(bool)
    for col, default in (("gap_s", np.nan), ("burst_span_s", np.nan), ("split_span_s", np.nan),
                         ("prev_city", ""), ("z", 0.0), ("injected", "")):
        if col not in a:
            a[col] = default

    z = a["z"].fillna(0.0).to_numpy(float)
    score = (
        np.where(a["flag_amount"], cfg.w_amount + np.clip((z - cfg.z_threshold) * 5.0, 0, cfg.w_amount_extra_max), 0.0)
        + np.where(a["flag_burst"], cfg.w_burst, 0.0)
        + np.where(a["flag_dup"], cfg.w_dup, 0.0)
        + np.where(a["flag_geo"], cfg.w_geo, 0.0)
        + np.where(a["flag_split"], cfg.w_split, 0.0)
        + np.where(a["flag_dormant"], cfg.w_dormant, 0.0)
        + np.where(a["flag_child"], cfg.w_child, 0.0)
        + np.where(a["flag_ml"], cfg.w_ml, 0.0)
    )
    score = np.minimum(100.0, score)
    a["score"] = np.round(score).astype(int)
    a["level"] = np.select([score >= cfg.high_cut, score >= cfg.medium_cut], ["Alto", "Medio"], default="Bajo")

    if len(a):
        flags = a[list(RULES)].to_numpy()
        labels = np.array(list(RULES.values()))
        a["rules"] = [", ".join(labels[f]) for f in flags]
        a["reason"] = a.apply(lambda r: _reason(r, cfg), axis=1)
    else:
        a["rules"] = pd.Series(dtype=str)
        a["reason"] = pd.Series(dtype=str)

    a = a.sort_values(["score", "amount"], ascending=[False, False]).reset_index(drop=True)
    return a[[c for c in ALERT_COLUMNS if c in a.columns]]
