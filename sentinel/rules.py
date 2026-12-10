"""Motor de detección en Pandas/NumPy (vectorizado, sin bucles por fila).

Reglas
------
1. Monto inusual       : z-score del log(monto) respecto al perfil de la propia cuenta.
2. Ráfaga              : >= N operaciones de la misma cuenta en una ventana corta.
3. Repetida            : misma cuenta + monto + canal en pocos minutos.
4. Cambio de localidad : localidad distinta a la operación anterior en muy poco tiempo.
5. Depósitos fraccionados : varios depósitos justo bajo un umbral interno en pocos días.
6. Cuenta dormida      : operación de monto alto tras un largo periodo sin movimientos.
7. Ahorro infantil     : retiro por encima de un límite en cuentas de menores.
8. ML (opcional)       : Isolation Forest sobre variables de comportamiento.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from .config import CHILD_PRODUCT, RuleConfig
from .scoring import finalize_alerts


@dataclass
class DetectionResult:
    alerts: pd.DataFrame
    n_total: int
    seconds: float
    engine: str
    notes: list[str] = field(default_factory=list)


def compute_baseline(df: pd.DataFrame) -> pd.DataFrame:
    """Perfil por cuenta: media y desviación (población) de log(monto)."""
    ln = np.log(df["amount"].to_numpy(float))
    codes, uniques = pd.factorize(df["account_id"])
    cnt = np.bincount(codes)
    mu = np.bincount(codes, weights=ln) / cnt
    var = np.bincount(codes, weights=(ln - mu[codes]) ** 2) / cnt
    return pd.DataFrame({"mu": mu, "sd": np.sqrt(var), "n": cnt}, index=pd.Index(uniques, name="account_id"))


def _shift(a: np.ndarray, k: int, fill) -> np.ndarray:
    out = np.full_like(a, fill)
    if len(a) > k:
        out[k:] = a[:-k]
    return out


def detect(
    df: pd.DataFrame,
    cfg: RuleConfig | None = None,
    use_ml: bool = False,
    baseline: pd.DataFrame | None = None,
) -> DetectionResult:
    cfg = cfg or RuleConfig()
    t0 = time.perf_counter()
    n_total = len(df)
    notes: list[str] = []

    acc, uniques = pd.factorize(df["account_id"])
    ts_all = df["ts"].to_numpy(np.int64)
    order = np.lexsort((ts_all, acc))          # por cuenta y luego por tiempo (estable)
    d = df.iloc[order]
    acc = acc[order]
    ts = ts_all[order]
    amount = d["amount"].to_numpy(float)
    city = pd.factorize(d["city"])[0]
    method = pd.factorize(d["method"])[0]
    is_deposit = (d["tx_type"] == "Depósito").to_numpy()
    is_withdraw = (d["tx_type"] == "Retiro").to_numpy()
    is_child = (d["product"] == CHILD_PRODUCT).to_numpy()

    # ---- 1. Monto inusual --------------------------------------------------
    if baseline is None:
        baseline = compute_baseline(df)
    mu = baseline["mu"].reindex(uniques).to_numpy(float)[acc]
    sd = np.nan_to_num(baseline["sd"].reindex(uniques).to_numpy(float))[acc]
    ln = np.log(amount)
    z = (ln - mu) / np.maximum(sd, cfg.std_floor)
    f_amount = (z >= cfg.z_threshold) & (amount >= cfg.min_amount)

    # ---- Contexto temporal por cuenta -------------------------------------
    same_prev = acc == _shift(acc, 1, -1)
    gap = np.where(same_prev, ts - _shift(ts, 1, 0), np.nan)

    # ---- 2. Ráfaga ---------------------------------------------------------
    k = max(cfg.burst_count - 1, 1)
    same_k = acc == _shift(acc, k, -1)
    span = np.where(same_k, ts - _shift(ts, k, 0), np.nan)
    f_burst = same_k & (span <= cfg.burst_window_s)

    # ---- 3. Repetida (cuenta + canal + monto) ------------------------------
    o2 = np.lexsort((ts, amount, method, acc))
    a2, m2, v2, t2 = acc[o2], method[o2], amount[o2], ts[o2]
    same_key = (a2 == _shift(a2, 1, -1)) & (m2 == _shift(m2, 1, -1)) & (v2 == _shift(v2, 1, -1))
    dup_sorted = np.where(same_key, t2 - _shift(t2, 1, 0), np.nan)
    dup_gap = np.empty_like(dup_sorted)
    dup_gap[o2] = dup_sorted
    f_dup = dup_gap <= cfg.dup_window_s

    # ---- 4. Cambio de localidad -------------------------------------------
    prev_city_code = _shift(city, 1, -1)
    f_geo = same_prev & (city != prev_city_code) & (gap <= cfg.geo_window_s)

    # ---- 5. Depósitos fraccionados ----------------------------------------
    lo = cfg.split_threshold * cfg.split_band
    band = is_deposit & (amount >= lo) & (amount < cfg.split_threshold)
    f_split = np.zeros(n_total, dtype=bool)
    split_span = np.full(n_total, np.nan)
    ib = np.flatnonzero(band)
    ks = max(cfg.split_count - 1, 1)
    if len(ib) > ks:
        ab, tb = acc[ib], ts[ib]
        same_b = ab == _shift(ab, ks, -1)
        sp = np.where(same_b, tb - _shift(tb, ks, 0), np.nan)
        f_split[ib] = same_b & (sp <= cfg.split_window_s)
        split_span[ib] = sp

    # ---- 6. Cuenta dormida -------------------------------------------------
    f_dormant = same_prev & (gap >= cfg.dormant_days * 86400) & (amount >= cfg.dormant_min_amount)

    # ---- 7. Ahorro infantil ------------------------------------------------
    f_child = is_child & is_withdraw & (amount >= cfg.child_limit)

    # ---- 8. Machine learning (opcional) -----------------------------------
    f_ml = np.zeros(n_total, dtype=bool)
    if use_ml:
        try:
            from sklearn.ensemble import IsolationForest

            hour = (ts % 86400) / 3600.0
            gap_f = np.where(np.isnan(gap), 7 * 86400.0, gap)
            feats = np.column_stack([ln, np.nan_to_num(z), hour, np.log1p(gap_f), (city != prev_city_code) & same_prev])
            rng = np.random.default_rng(7)
            sample = rng.choice(n_total, size=min(100_000, n_total), replace=False)
            model = IsolationForest(
                n_estimators=100, contamination=cfg.ml_contamination, random_state=7, n_jobs=-1
            ).fit(feats[sample])
            f_ml = model.predict(feats) == -1
        except ImportError:
            notes.append("scikit-learn no está instalado: se omitió el modelo de ML.")

    # ---- Ensamblado de alertas --------------------------------------------
    any_flag = f_amount | f_burst | f_dup | f_geo | f_split | f_dormant | f_child | f_ml
    idx = np.flatnonzero(any_flag)
    city_names = d["city"].to_numpy(object)
    prev_city_names = np.concatenate([[""], city_names[:-1]])

    out = d.iloc[idx][["tx_id", "timestamp", "account_id", "product", "tx_type", "city", "method", "amount", "injected"]].copy()
    out["typical_amount"] = np.exp(mu[idx])
    out["z"] = z[idx]
    out["gap_s"] = gap[idx]
    out["prev_city"] = prev_city_names[idx]
    out["burst_span_s"] = span[idx]
    out["split_span_s"] = split_span[idx]
    out["flag_amount"] = f_amount[idx]
    out["flag_burst"] = f_burst[idx]
    out["flag_dup"] = f_dup[idx]
    out["flag_geo"] = f_geo[idx]
    out["flag_split"] = f_split[idx]
    out["flag_dormant"] = f_dormant[idx]
    out["flag_child"] = f_child[idx]
    out["flag_ml"] = f_ml[idx]

    alerts = finalize_alerts(out, cfg)
    engine = "Pandas + NumPy" + (" + Isolation Forest" if use_ml else "")
    return DetectionResult(alerts, n_total, time.perf_counter() - t0, engine, notes)
