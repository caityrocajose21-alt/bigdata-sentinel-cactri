"""Resumen diario en Markdown para gerencia y cumplimiento."""
from __future__ import annotations

import pandas as pd

from .scoring import fmt_bs, fmt_int


def build_daily_report(day: pd.Timestamp, n_ops: int, alerts_day: pd.DataFrame, metrics: dict) -> str:
    lv = alerts_day["level"].value_counts()
    lines = [
        f"# Resumen diario — BigData Sentinel (CACTRI R.L., datos simulados)",
        f"**Fecha:** {day:%d/%m/%Y}",
        "",
        "## Indicadores del día",
        f"- Operaciones analizadas: **{fmt_int(n_ops)}**",
        f"- Alertas detectadas: **{fmt_int(len(alerts_day))}** "
        f"(Alto: {int(lv.get('Alto', 0))}, Medio: {int(lv.get('Medio', 0))}, Bajo: {int(lv.get('Bajo', 0))})",
        f"- Monto involucrado en alertas: **{fmt_bs(alerts_day['amount'].sum())}**",
        "",
        "## Estado de la bandeja de casos (acumulado)",
        f"- Nuevos: {metrics['Nueva']} · En revisión: {metrics['En revisión']} · Observados: {metrics['Observada']}"
        f" · Escalados: {metrics['Escalada']}",
        f"- Resueltos: {metrics['resolved']} (descartados {metrics['discard_rate']:.0%}, con hallazgos {metrics['finding_rate']:.0%})",
        "",
        "## Alertas del día por producto",
    ]
    by_prod = alerts_day["product"].value_counts()
    lines += [f"- {p}: {int(c)}" for p, c in by_prod.items()] or ["- Sin alertas."]
    lines += ["", "## Alertas de mayor riesgo"]
    for _, r in alerts_day.head(5).iterrows():
        lines.append(f"- **{r['tx_id']}** · {r['account_id']} · {r['product']} · {r['tx_type']} {fmt_bs(r['amount'])} · "
                     f"{r['level']} ({int(r['score'])}) — {r['rules']}")
    lines += ["", "---",
              "Datos 100 % simulados. Una alerta indica una anomalía; no demuestra la existencia de fraude. "
              "La decisión final corresponde a una persona."]
    return "\n".join(lines)
