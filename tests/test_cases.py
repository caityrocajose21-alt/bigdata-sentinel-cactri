"""Pruebas de la bandeja de casos, la auditoría y los días simulados."""
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pandas as pd  # noqa: E402
import pytest  # noqa: E402

from sentinel.cases import CaseStore, allowed_targets  # noqa: E402
from sentinel.config import RuleConfig  # noqa: E402
from sentinel.pipeline import build_dataset, run_analysis  # noqa: E402

N, SEED = 150_000, 5


@pytest.fixture(scope="module")
def world():
    df = build_dataset(N, SEED, 0)
    return df, run_analysis(df, N, SEED, "pandas", False, RuleConfig())


@pytest.fixture()
def store(world):
    df, a = world
    s = CaseStore(Path(tempfile.mkdtemp()) / "cases.db")
    s.sync(a.result.alerts, df["timestamp"].max() - pd.Timedelta(days=7))
    return s


def test_sync_creates_cases_once(world, store):
    df, a = world
    cutoff = df["timestamp"].max() - pd.Timedelta(days=7)
    assert store.metrics()["total"] == a.result.alerts["level"].isin(["Alto", "Medio"]).sum()
    assert store.sync(a.result.alerts, cutoff) == 0           # no duplica


def test_history_is_resolved_and_recent_is_open(store):
    m = store.metrics()
    assert m["resolved"] > 0 and m["Nueva"] > 0
    assert 0 < m["discard_rate"] < 1


def test_full_workflow_and_audit(store):
    tx = store.cases(["Nueva"])["tx_id"].iat[0]
    store.transition(tx, "En revisión", "Analista")                      # tomar: sin comentario
    store.transition(tx, "Escalada", "Analista", "Monto fuera de perfil")
    store.transition(tx, "Cerrada con hallazgos", "Cumplimiento", "Confirmado con el socio")
    log = store.audit(tx)
    assert list(log["to_status"][::-1]) == ["Nueva", "En revisión", "Escalada", "Cerrada con hallazgos"]
    assert "Oficial de cumplimiento (demo)" in set(log["actor"])


def test_comment_is_required_and_roles_are_enforced(store):
    tx = store.cases(["Nueva"])["tx_id"].iat[0]
    with pytest.raises(ValueError):
        store.transition(tx, "Escalada", "Analista", "  ")              # sin justificación
    with pytest.raises(ValueError):
        store.transition(tx, "Cerrada con hallazgos", "Analista", "x")  # el analista no cierra
    with pytest.raises(ValueError):
        store.transition(tx, "Escalada", "Gerencia", "x")               # gerencia es solo lectura
    assert allowed_targets("Gerencia", "Nueva") == []


def test_new_day_is_deterministic_and_adds_cases(world, store):
    df, a = world
    d1, d1b = build_dataset(N, SEED, 1), build_dataset(N, SEED, 1)
    assert d1.equals(d1b) and len(d1) > len(df)
    assert d1["ts"].is_monotonic_increasing and d1["tx_id"].is_unique
    assert d1.iloc[: len(df)].equals(df)                                 # el historial no cambia
    assert d1["timestamp"].max().floor("D") == (df["timestamp"].max().floor("D") + pd.Timedelta(days=1))
    a1 = run_analysis(d1, N, SEED, "pandas", False, RuleConfig())
    before = store.metrics()["total"]
    store.sync(a1.result.alerts, df["timestamp"].max() - pd.Timedelta(days=7))
    assert store.metrics()["total"] >= before
    new_day_start = d1["timestamp"].max().floor("D")
    assert (a1.result.alerts["timestamp"] >= new_day_start).any()        # el día nuevo genera alertas


def test_reset_clears_everything(store):
    store.set_meta("extra_days", 3)
    store.reset()
    assert store.metrics()["total"] == 0 and store.get_meta("extra_days") == 0
