"""Simulador de una operación en vivo contra el perfil histórico de un socio."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from .config import RuleConfig
from .rules import DetectionResult, compute_baseline, detect

FINAL_ID = "SIM-FINAL"


@dataclass
class SimulationOutcome:
    history: pd.DataFrame
    new_rows: pd.DataFrame
    final: pd.Series
    flagged: bool
    result: DetectionResult
    profile: dict


def account_profile(history: pd.DataFrame) -> dict:
    amounts = history["amount"].to_numpy(float)
    return {
        "n": int(len(history)),
        "p05": float(np.percentile(amounts, 5)),
        "median": float(np.median(amounts)),
        "p95": float(np.percentile(amounts, 95)),
        "home_city": history["city"].mode().iat[0],
        "product": history["product"].iat[0],
        "last_ts": int(history["ts"].max()),
    }


def pick_account(accounts: pd.DataFrame, product: str) -> str:
    """Cuenta representativa del producto (monto habitual cercano a la mediana)."""
    c = accounts[(accounts["product"] == product) & (accounts["n"] >= 30)]
    if c.empty:
        c = accounts[accounts["product"] == product]
    if c.empty:
        c = accounts
    typical = np.exp(c["mu"])
    return str((typical - typical.median()).abs().idxmin())


def simulate(
    df: pd.DataFrame,
    account_id: str,
    amount: float,
    method: str,
    city: str,
    tx_type: str,
    gap_seconds: float = 3600.0,
    burst_ops: int = 1,
    split_ops: int = 0,
    cfg: RuleConfig | None = None,
) -> SimulationOutcome:
    cfg = cfg or RuleConfig()
    history = df[df["account_id"] == account_id].sort_values("ts")
    profile = account_profile(history)
    baseline = compute_baseline(history)          # el perfil NO incluye la operación nueva

    t_final = profile["last_ts"] + int(max(gap_seconds, 60))
    rng = np.random.default_rng(11)
    rows = []
    for i in range(max(int(burst_ops), 1) - 1):   # operaciones previas de una ráfaga
        rows.append(dict(tx_id=f"SIM-B{i:02d}", ts=t_final - 40 + int(i * 40 / max(burst_ops - 1, 1)),
                         amount=round(float(profile["median"] * rng.uniform(0.7, 1.3)), 2), tx_type=tx_type))
    for i in range(int(split_ops)):               # depósitos previos justo bajo el umbral
        rows.append(dict(tx_id=f"SIM-S{i:02d}", ts=t_final - (i + 1) * 6 * 3600,
                         amount=round(float(cfg.split_threshold * rng.uniform(0.8, 0.96)), 2), tx_type="Depósito"))
    rows.append(dict(tx_id=FINAL_ID, ts=t_final, amount=round(float(amount), 2), tx_type=tx_type))
    new_rows = pd.DataFrame(rows)
    new_rows["timestamp"] = pd.to_datetime(new_rows["ts"], unit="s").astype("datetime64[us]")
    new_rows["account_id"] = account_id
    new_rows["product"] = profile["product"]
    new_rows["method"] = method
    new_rows["injected"] = ""
    new_rows["city"] = profile["home_city"]
    new_rows.loc[new_rows["tx_id"] == FINAL_ID, "city"] = city
    new_rows["ts"] = new_rows["ts"].astype("int64")

    combined = pd.concat([history, new_rows[history.columns]], ignore_index=True)
    result = detect(combined, cfg, use_ml=False, baseline=baseline)

    hit = result.alerts[result.alerts["tx_id"] == FINAL_ID]
    if len(hit):
        final, flagged = hit.iloc[0], True
    else:
        z = (np.log(max(amount, 1.0)) - baseline["mu"].iat[0]) / max(baseline["sd"].iat[0], cfg.std_floor)
        final = pd.Series({"amount": amount, "score": 0, "level": "Normal", "rules": "", "reason": "", "z": z})
        flagged = False
    return SimulationOutcome(history, new_rows, final, flagged, result, profile)
