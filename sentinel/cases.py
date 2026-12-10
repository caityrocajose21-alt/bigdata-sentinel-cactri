"""Gestión de casos: bandeja, estados, comentarios y bitácora de auditoría (SQLite).

Simula el flujo de trabajo de una institución: alerta -> analista -> cumplimiento.
No hay autenticación real: los roles son una demostración.
"""
from __future__ import annotations

import contextlib
import sqlite3
from datetime import datetime
from pathlib import Path

import pandas as pd

STATUSES = ["Nueva", "En revisión", "Observada", "Escalada", "Descartada", "Cerrada con hallazgos", "Cerrada sin hallazgos"]
RESOLVED = ["Descartada", "Cerrada con hallazgos", "Cerrada sin hallazgos"]
ROLES = {
    "Analista": "Analista (demo)",
    "Cumplimiento": "Oficial de cumplimiento (demo)",
    "Gerencia": "Gerencia (demo)",
}
# rol -> estado actual -> estados a los que puede mover el caso
TRANSITIONS = {
    "Analista": {
        "Nueva": ["En revisión", "Descartada", "Observada", "Escalada"],
        "En revisión": ["Descartada", "Observada", "Escalada"],
        "Observada": ["En revisión", "Descartada", "Escalada"],
    },
    "Cumplimiento": {
        "Escalada": ["Cerrada con hallazgos", "Cerrada sin hallazgos", "En revisión"],
    },
}
CASE_COLUMNS = ["tx_id", "timestamp", "account_id", "product", "tx_type", "city", "method", "amount",
                "score", "level", "rules", "reason", "status", "assigned_to", "comment", "updated_at"]

SCHEMA = """
CREATE TABLE IF NOT EXISTS cases (
    tx_id TEXT PRIMARY KEY, timestamp TEXT, account_id TEXT, product TEXT, tx_type TEXT, city TEXT,
    method TEXT, amount REAL, score INTEGER, level TEXT, rules TEXT, reason TEXT,
    status TEXT, assigned_to TEXT, comment TEXT, updated_at TEXT);
CREATE TABLE IF NOT EXISTS audit (
    id INTEGER PRIMARY KEY AUTOINCREMENT, tx_id TEXT, at TEXT, actor TEXT, role TEXT,
    action TEXT, from_status TEXT, to_status TEXT, comment TEXT);
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT);
"""


def _now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def allowed_targets(role: str, status: str) -> list[str]:
    return TRANSITIONS.get(role, {}).get(status, [])


def action_label(status_from: str, target: str) -> str:
    if target == "En revisión":
        return "Tomar caso" if status_from == "Nueva" else ("Devolver al analista" if status_from == "Escalada" else "Reabrir caso")
    return {"Descartada": "Descartar", "Observada": "Dejar en observación", "Escalada": "Escalar a cumplimiento",
            "Cerrada con hallazgos": "Cerrar con hallazgos", "Cerrada sin hallazgos": "Cerrar sin hallazgos"}[target]


def _unit(tx_id: str) -> float:
    """Número pseudoaleatorio estable en [0, 1) derivado del id (resultados reproducibles)."""
    return ((int(tx_id.split("-")[1]) * 2654435761) % 2**32) / 2**32


def _initial_status(tx_id: str, injected: str, ts: pd.Timestamp, cutoff: pd.Timestamp, initial: bool) -> str:
    """Estado de partida. En la carga inicial, el historial antiguo ya fue 'resuelto' por analistas simulados."""
    if not initial:
        return "Nueva"
    u = _unit(tx_id)
    if ts < cutoff:
        if injected:
            return ("Cerrada con hallazgos" if u < 0.35 else "Observada" if u < 0.50
                    else "Cerrada sin hallazgos" if u < 0.65 else "Descartada")
        return "Descartada" if u < 0.85 else "Cerrada sin hallazgos" if u < 0.95 else "Observada"
    return "Escalada" if u < 0.04 else "En revisión" if u < 0.10 else "Nueva"


class CaseStore:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._conn() as c:
            c.executescript(SCHEMA)

    @contextlib.contextmanager
    def _conn(self):
        con = sqlite3.connect(self.path)
        try:
            yield con
            con.commit()
        finally:
            con.close()

    # ---- meta --------------------------------------------------------------
    def get_meta(self, key: str, default: int = 0) -> int:
        with self._conn() as c:
            row = c.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
        return int(row[0]) if row else default

    def set_meta(self, key: str, value: int) -> None:
        with self._conn() as c:
            c.execute("INSERT OR REPLACE INTO meta VALUES (?, ?)", (key, str(int(value))))

    def reset(self) -> None:
        with self._conn() as c:
            c.executescript("DELETE FROM cases; DELETE FROM audit; DELETE FROM meta;")

    # ---- sincronización con las alertas ----------------------------------
    def sync(self, alerts: pd.DataFrame, cutoff: pd.Timestamp) -> int:
        """Crea casos para las alertas de nivel Alto/Medio que aún no tienen uno. Devuelve cuántos creó."""
        a = alerts[alerts["level"].isin(["Alto", "Medio"])]
        with self._conn() as c:
            existing = {r[0] for r in c.execute("SELECT tx_id FROM cases")}
            initial = not existing
            new = a[~a["tx_id"].isin(existing)]
            cases, audit = [], []
            now = _now()
            for r in new.itertuples(index=False):
                status = _initial_status(r.tx_id, r.injected, r.timestamp, cutoff, initial)
                assigned = ROLES["Analista"] if status != "Nueva" else ""
                cases.append((r.tx_id, str(r.timestamp), r.account_id, r.product, r.tx_type, r.city, r.method,
                              float(r.amount), int(r.score), r.level, r.rules, r.reason, status, assigned, "", now))
                audit.append((r.tx_id, now, "Datos simulados" if initial else "Sistema", "Sistema",
                              "Estado inicial (historial simulado)" if initial else "Alerta generada", "", status, ""))
            c.executemany("INSERT OR IGNORE INTO cases VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", cases)
            c.executemany("INSERT INTO audit (tx_id, at, actor, role, action, from_status, to_status, comment) "
                          "VALUES (?,?,?,?,?,?,?,?)", audit)
        return len(cases)

    # ---- consultas -----------------------------------------------------------
    def cases(self, statuses: list[str] | None = None, levels: list[str] | None = None) -> pd.DataFrame:
        sql, params = "SELECT * FROM cases WHERE 1=1", []
        if statuses:
            sql += f" AND status IN ({','.join('?' * len(statuses))})"
            params += statuses
        if levels:
            sql += f" AND level IN ({','.join('?' * len(levels))})"
            params += levels
        sql += " ORDER BY score DESC, timestamp DESC"
        with self._conn() as c:
            df = pd.read_sql_query(sql, c, params=params)
        df["timestamp"] = pd.to_datetime(df["timestamp"])
        return df[CASE_COLUMNS]

    def audit(self, tx_id: str | None = None, limit: int = 1000) -> pd.DataFrame:
        sql, params = "SELECT at, tx_id, actor, role, action, from_status, to_status, comment FROM audit", []
        if tx_id:
            sql += " WHERE tx_id=?"
            params.append(tx_id)
        sql += " ORDER BY id DESC LIMIT ?"
        params.append(limit)
        with self._conn() as c:
            return pd.read_sql_query(sql, c, params=params)

    def metrics(self) -> dict:
        with self._conn() as c:
            counts = dict(c.execute("SELECT status, COUNT(*) FROM cases GROUP BY status").fetchall())
        n = {s: int(counts.get(s, 0)) for s in STATUSES}
        resolved = sum(n[s] for s in RESOLVED)
        return {
            **n,
            "total": sum(n.values()),
            "resolved": resolved,
            "pending": n["Nueva"] + n["En revisión"] + n["Observada"] + n["Escalada"],
            "discard_rate": n["Descartada"] / resolved if resolved else 0.0,
            "finding_rate": n["Cerrada con hallazgos"] / resolved if resolved else 0.0,
        }

    # ---- acciones ---------------------------------------------------------
    def transition(self, tx_id: str, target: str, role: str, comment: str = "") -> None:
        """Mueve un caso a un nuevo estado validando rol, estado actual y comentario obligatorio."""
        comment = comment.strip()
        actor = ROLES[role]
        with self._conn() as c:
            row = c.execute("SELECT status, assigned_to FROM cases WHERE tx_id=?", (tx_id,)).fetchone()
            if row is None:
                raise ValueError(f"El caso {tx_id} no existe.")
            current, assigned = row
            if target not in allowed_targets(role, current):
                raise ValueError(f"El rol {role} no puede mover un caso de '{current}' a '{target}'.")
            if not (current == "Nueva" and target == "En revisión") and not comment:
                raise ValueError("Este cambio de estado requiere un comentario que lo justifique.")
            if role == "Analista":
                assigned = actor
            c.execute("UPDATE cases SET status=?, assigned_to=?, comment=?, updated_at=? WHERE tx_id=? AND status=?",
                      (target, assigned, comment or "", _now(), tx_id, current))
            c.execute("INSERT INTO audit (tx_id, at, actor, role, action, from_status, to_status, comment) "
                      "VALUES (?,?,?,?,?,?,?,?)",
                      (tx_id, _now(), actor, role, action_label(current, target), current, target, comment))
