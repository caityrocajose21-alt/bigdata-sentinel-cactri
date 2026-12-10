"""Generador de operaciones simuladas de una cooperativa de ahorro y crédito (NumPy).

Cada cuenta tiene un producto, una localidad de residencia y un monto habitual.
Se inyectan anomalías etiquetadas (`injected`) para medir la cobertura de cada regla.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .config import (
    CITIES, CITY_WEIGHTS, METHOD_WEIGHTS, METHODS, PRODUCT_ACTIVITY, PRODUCT_MEDIAN,
    PRODUCT_SHARE, PRODUCTS, TX_TYPES,
)

START = pd.Timestamp("2026-09-01")
SPLIT_THRESHOLD = 5000.0   # umbral usado al inyectar fraccionamientos (igual al valor por defecto de las reglas)
HOUR_PROFILE = np.array(
    [1, 1, 1, 1, 1, 2, 3, 5, 7, 8, 8, 9, 10, 9, 8, 8, 8, 9, 9, 8, 6, 4, 3, 2], dtype=float
)
HOUR_PROFILE /= HOUR_PROFILE.sum()
INJ_LABELS = np.array(["", "monto", "ráfaga", "repetida", "geográfica", "fraccionada", "dormida", "infantil"])
KEYS = ["ts", "acc", "city", "method", "tx_type", "amount", "injected"]


def _pick(rng: np.random.Generator, weights: list, size: int) -> np.ndarray:
    p = np.asarray(weights, dtype=float)
    return rng.choice(len(p), size=size, p=p / p.sum())


def generate_transactions(
    n: int = 1_000_000,
    seed: int = 42,
    days: int = 90,
    *,
    start: pd.Timestamp = START,
    n_acc: int | None = None,
    profile_seed: int | None = None,
    tx_offset: int = 0,
    incremental: bool = False,
) -> pd.DataFrame:
    """Devuelve un DataFrame con `n` operaciones ordenadas por tiempo.

    Para simular un día nuevo se llama con `incremental=True`, el mismo `n_acc` y
    `profile_seed`: así los socios conservan su perfil (producto, localidad y monto
    habitual) y las cuentas dormidas no operan salvo el "despertar" inyectado.
    """
    rng_p = np.random.default_rng([seed if profile_seed is None else profile_seed, 0])  # perfiles
    rng = np.random.default_rng([seed, 1])                                              # operaciones
    n = int(n)
    n_acc = n_acc or max(300, n // 200)
    t0 = int(pd.Timestamp(start).timestamp())

    # ---- Perfil por cuenta -------------------------------------------------
    acc_names = np.array([f"SOC-{i:05d}" for i in range(n_acc)])
    acc_prod = _pick(rng_p, PRODUCT_SHARE, n_acc)
    acc_home = _pick(rng_p, CITY_WEIGHTS, n_acc)
    acc_mu = rng_p.normal(np.log(np.array(PRODUCT_MEDIAN))[acc_prod], 0.4)
    acc_sigma = rng_p.uniform(0.30, 0.55, n_acc)
    activity = np.array(PRODUCT_ACTIVITY)[acc_prod] * rng_p.uniform(0.6, 1.4, n_acc)
    dormant = rng_p.random(n_acc) < 0.04        # cuentas que dejan de operar tras ~15 días
    if incremental:
        activity = activity * ~dormant           # las dormidas no operan en un día nuevo
    p_acc = activity / activity.sum()

    # ---- Cantidades de anomalías ------------------------------------------
    n_hi, n_dup, n_geo = int(n * 0.0006), int(n * 0.0003), int(n * 0.0003)
    n_child = int(n * 0.0002)
    n_bursts = max(1, int(n * 0.00004))
    burst_len = rng.integers(6, 11, n_bursts)
    n_split = max(1, int(n * 0.00003))
    split_len = rng.integers(3, 6, n_split)
    dorm_pool = np.flatnonzero(dormant & (acc_prod != 2))
    n_dorm = min(int(n * 0.00015), len(dorm_pool))
    n_extra = n_dup + n_geo + int(burst_len.sum()) + int(split_len.sum()) + n_dorm
    n_base = n - n_extra

    # ---- Operaciones normales ---------------------------------------------
    acc = rng.choice(n_acc, size=n_base, p=p_acc)
    day = rng.integers(0, days, n_base)
    if not incremental:
        day = np.where(dormant[acc], rng.integers(0, 15, n_base), day)
    hour = rng.choice(24, size=n_base, p=HOUR_PROFILE)
    ts = t0 + day * 86400 + hour * 3600 + rng.integers(0, 3600, n_base)
    prod = acc_prod[acc]
    p_dep = np.where(prod == 2, 0.85, 0.55)
    tx_type = np.where(prod >= 3, 2, np.where(rng.random(n_base) < p_dep, 0, 1))
    amount = np.round(np.exp(rng.normal(acc_mu[acc], acc_sigma[acc])), 2).clip(1.0)
    base = {
        "ts": ts.astype(np.int64), "acc": acc, "city": acc_home[acc],
        "method": _pick(rng, METHOD_WEIGHTS, n_base), "tx_type": tx_type,
        "amount": amount, "injected": np.zeros(n_base, dtype=np.int8),
    }

    # 1) Retiros atípicos en ahorro infantil
    cand = np.flatnonzero(prod == 2)
    idx_child = rng.choice(cand, min(n_child, len(cand)), replace=False)
    base["tx_type"][idx_child] = 1
    base["amount"][idx_child] = np.round(rng.uniform(800, 4000, len(idx_child)), 2)
    base["injected"][idx_child] = 7

    # 2) Montos inusuales
    free = np.flatnonzero(base["injected"] == 0)
    idx_hi = rng.choice(free, n_hi, replace=False)
    base["amount"][idx_hi] = np.round(base["amount"][idx_hi] * rng.uniform(20, 300, n_hi), 2)
    base["injected"][idx_hi] = 1

    # 3) Ráfagas
    sav = np.flatnonzero(acc_prod < 3)
    b_acc = np.repeat(rng.choice(sav, n_bursts), burst_len)
    nb = len(b_acc)
    b_start = np.repeat(t0 + rng.integers(0, days, n_bursts) * 86400 + rng.integers(8 * 3600, 20 * 3600, n_bursts), burst_len)
    burst = {
        "ts": (b_start + rng.integers(0, 45, nb)).astype(np.int64), "acc": b_acc, "city": acc_home[b_acc],
        "method": np.repeat(_pick(rng, METHOD_WEIGHTS, n_bursts), burst_len),
        "tx_type": rng.integers(0, 2, nb),
        "amount": np.round(np.exp(rng.normal(acc_mu[b_acc], acc_sigma[b_acc])), 2).clip(1.0),
        "injected": np.full(nb, 2, dtype=np.int8),
    }

    # 4) Operaciones repetidas
    src = rng.choice(n_base, n_dup, replace=False)
    dup = {k: v[src].copy() for k, v in base.items()}
    dup["ts"] = dup["ts"] + rng.integers(10, 240, n_dup)
    dup["injected"] = np.full(n_dup, 3, dtype=np.int8)

    # 5) Cambio de localidad en minutos
    src = rng.choice(n_base, n_geo, replace=False)
    geo = {k: v[src].copy() for k, v in base.items()}
    geo["city"] = (geo["city"] + rng.integers(1, len(CITIES), n_geo)) % len(CITIES)
    geo["ts"] = geo["ts"] + rng.integers(120, 1200, n_geo)
    geo["injected"] = np.full(n_geo, 4, dtype=np.int8)

    # 6) Depósitos fraccionados: varios depósitos justo bajo el umbral interno
    cs = np.flatnonzero((acc_prod <= 1) & ~dormant)
    s_acc = np.repeat(rng.choice(cs, n_split), split_len)
    ns = len(s_acc)
    lo_d, hi_d = (5, days - 5) if days > 10 else (0, max(days, 1))
    s_start = np.repeat(t0 + rng.integers(lo_d, hi_d, n_split) * 86400 + 9 * 3600, split_len)
    split = {
        "ts": (s_start + rng.integers(0, 8 * 3600 if incremental else 2 * 86400, ns)).astype(np.int64), "acc": s_acc, "city": acc_home[s_acc],
        "method": np.zeros(ns, dtype=np.int64), "tx_type": np.zeros(ns, dtype=np.int64),
        "amount": np.round(rng.uniform(0.72, 0.97, ns) * SPLIT_THRESHOLD, 2),
        "injected": np.full(ns, 5, dtype=np.int8),
    }

    # 7) Cuenta dormida que despierta con un depósito alto
    d_acc = rng.choice(dorm_pool, n_dorm, replace=False) if n_dorm else np.array([], dtype=np.int64)
    dorm = {
        "ts": (t0 + (np.zeros(n_dorm, dtype=np.int64) if incremental else rng.integers(min(78, days - 1), days, n_dorm)) * 86400
               + rng.integers(9 * 3600, 17 * 3600, n_dorm)).astype(np.int64),
        "acc": d_acc, "city": acc_home[d_acc], "method": _pick(rng, METHOD_WEIGHTS, n_dorm),
        "tx_type": np.zeros(n_dorm, dtype=np.int64),
        "amount": np.round(rng.uniform(2500, 15000, n_dorm), 2),
        "injected": np.full(n_dorm, 6, dtype=np.int8),
    }

    merged = {k: np.concatenate([base[k], burst[k], dup[k], geo[k], split[k], dorm[k]]) for k in KEYS}
    if incremental:                      # un día nuevo no puede salirse de su fecha
        merged["ts"] = np.minimum(merged["ts"], t0 + 86400 - 1)
    order = np.argsort(merged["ts"], kind="stable")
    merged = {k: v[order] for k, v in merged.items()}

    df = pd.DataFrame(
        {
            "tx_id": [f"TX-{tx_offset + i:07d}" for i in range(1, len(order) + 1)],
            "timestamp": pd.to_datetime(merged["ts"], unit="s"),
            "ts": merged["ts"],
            "account_id": acc_names[merged["acc"]],
            "product": np.array(PRODUCTS)[acc_prod[merged["acc"]]],
            "city": np.array(CITIES)[merged["city"]],
            "method": np.array(METHODS)[merged["method"]],
            "tx_type": np.array(TX_TYPES)[merged["tx_type"]],
            "amount": merged["amount"],
            "injected": INJ_LABELS[merged["injected"]],
        }
    )
    df["timestamp"] = df["timestamp"].astype("datetime64[us]")
    return df
