"""Pruebas del motor de detección. Ejecutar con:  pytest -q"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest  # noqa: E402

from sentinel.config import RuleConfig  # noqa: E402
from sentinel.generator import generate_transactions  # noqa: E402
from sentinel.pipeline import evaluate, run_analysis  # noqa: E402
from sentinel.simulator import pick_account, simulate  # noqa: E402

CFG = RuleConfig()


@pytest.fixture(scope="module")
def analysis():
    df = generate_transactions(200_000, seed=3)
    return run_analysis(df, 200_000, 3, "pandas", False, CFG)


def _sim(a, product, **kw):
    acc = pick_account(a.baseline, product)
    home = a.df[a.df["account_id"] == acc]["city"].mode().iat[0]
    kw.setdefault("city", home)
    return simulate(a.df, acc, cfg=CFG, **kw), home


def test_generator_shape_and_reproducibility():
    a = generate_transactions(5_000, seed=9)
    b = generate_transactions(5_000, seed=9)
    assert len(a) == 5_000 and a.equals(b)
    assert {"product", "tx_type", "account_id", "city", "method", "amount", "injected"} <= set(a.columns)
    assert a["ts"].is_monotonic_increasing and a["tx_id"].is_unique


def test_each_rule_detects_its_injected_anomaly(analysis):
    ev = evaluate(analysis.df, analysis.result.alerts).set_index("tipo")
    for tipo in ["monto", "repetida", "geográfica", "dormida", "infantil"]:
        assert ev.loc[tipo, "cobertura"] > 0.95, tipo
    assert ev.loc["ráfaga", "cobertura"] > 0.4
    assert ev.loc["fraccionada", "cobertura"] > 0.3


def test_alerts_are_few_and_well_formed(analysis):
    a = analysis.result.alerts
    assert 0 < len(a) < 0.02 * analysis.result.n_total
    assert a["score"].between(1, 100).all() and set(a["level"]) <= {"Alto", "Medio", "Bajo"}
    assert (a["reason"].str.len() > 0).all()


def test_scenario_withdrawal_45000_is_high(analysis):
    out, _ = _sim(analysis, "Caja de ahorro", amount=45_000, method="Ventanilla", tx_type="Retiro", gap_seconds=5400)
    assert out.flagged and out.final["level"] == "Alto" and "Monto" in out.final["rules"]


def test_scenario_child_withdrawal(analysis):
    out, _ = _sim(analysis, "Ahorro infantil", amount=3_000, method="Ventanilla", tx_type="Retiro", gap_seconds=3 * 3600)
    assert out.flagged and "infantil" in out.final["rules"].lower()


def test_scenario_dormant_account(analysis):
    out, _ = _sim(analysis, "Caja de ahorro", amount=8_000, method="Transferencia", tx_type="Depósito", gap_seconds=75 * 86400)
    assert out.flagged and "dormida" in out.final["rules"].lower()


def test_scenario_split_deposits(analysis):
    out, _ = _sim(analysis, "Caja de ahorro", amount=4_800, method="Ventanilla", tx_type="Depósito",
                  gap_seconds=86400, split_ops=3)
    assert out.flagged and "fraccionados" in out.final["rules"].lower()


def test_scenario_location_jump(analysis):
    acc = pick_account(analysis.baseline, "Caja de ahorro")
    home = analysis.df[analysis.df["account_id"] == acc]["city"].mode().iat[0]
    away = "San Borja" if home != "San Borja" else "Riberalta"
    out = simulate(analysis.df, acc, 200, "Tarjeta", away, "Retiro", 600, cfg=CFG)
    assert out.flagged and "localidad" in out.final["rules"].lower()


def test_scenario_normal_is_not_flagged(analysis):
    out, _ = _sim(analysis, "Caja de ahorro", amount=200, method="QR", tx_type="Depósito", gap_seconds=3 * 3600)
    assert not out.flagged
