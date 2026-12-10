"""Gráficos Plotly con un estilo coherente con el dashboard."""
from __future__ import annotations

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

from .config import LEVEL_COLORS, LEVELS, RULES

INK, MUTED, GRID = "#e9eefc", "#94a2c8", "rgba(148,162,200,0.14)"
ACCENT = "#7c8cff"


def style(fig: go.Figure, height: int = 320, legend: bool = True) -> go.Figure:
    fig.update_layout(
        height=height,
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family="IBM Plex Sans, system-ui, sans-serif", color=INK, size=13),
        margin=dict(l=8, r=8, t=28, b=8),
        showlegend=legend,
        legend=dict(orientation="h", y=1.12, x=0, title=None),
        hoverlabel=dict(bgcolor="#142046", font_color=INK, bordercolor="#25345f"),
        colorway=[ACCENT, "#3ddc97", "#ffb84d", "#ff5470", "#5eb1ff"],
    )
    fig.update_xaxes(gridcolor=GRID, zerolinecolor=GRID, linecolor=GRID, title=None)
    fig.update_yaxes(gridcolor=GRID, zerolinecolor=GRID, linecolor=GRID, title=None)
    return fig


def alerts_per_day(alerts: pd.DataFrame) -> go.Figure:
    d = (
        alerts.assign(day=alerts["timestamp"].dt.floor("D"))
        .groupby(["day", "level"]).size().reset_index(name="alertas")
    )
    fig = px.bar(d, x="day", y="alertas", color="level", color_discrete_map=LEVEL_COLORS,
                 category_orders={"level": LEVELS}, labels={"level": "Nivel"})
    fig.update_traces(marker_line_width=0)
    return style(fig, 330)


def alerts_by_rule(alerts: pd.DataFrame) -> go.Figure:
    counts = pd.Series({label: int(alerts[col].sum()) for col, label in RULES.items()}).sort_values()
    fig = go.Figure(go.Bar(x=counts.values, y=counts.index, orientation="h", marker_color=ACCENT,
                           text=[f"{v:,}".replace(",", ".") for v in counts.values], textposition="outside",
                           cliponaxis=False))
    fig.update_xaxes(visible=False)
    return style(fig, 330, legend=False)


def donut(series: pd.Series, title: str = "") -> go.Figure:
    fig = go.Figure(go.Pie(labels=series.index, values=series.values, hole=0.62, sort=False,
                           marker=dict(colors=[ACCENT, "#3ddc97", "#ffb84d", "#ff5470"], line=dict(color="#0a1124", width=2)),
                           textinfo="percent"))
    fig.update_layout(annotations=[dict(text=title, x=0.5, y=0.5, showarrow=False, font=dict(size=13, color=MUTED))])
    return style(fig, 290)


def bar_h(series: pd.Series, color: str = ACCENT, height: int = 290) -> go.Figure:
    s = series.sort_values()
    fig = go.Figure(go.Bar(x=s.values, y=s.index, orientation="h", marker_color=color))
    return style(fig, height, legend=False)


def by_hour(alerts: pd.DataFrame) -> go.Figure:
    h = alerts["timestamp"].dt.hour.value_counts().reindex(range(24), fill_value=0)
    fig = go.Figure(go.Bar(x=h.index, y=h.values, marker_color=ACCENT))
    fig.update_xaxes(dtick=3, ticksuffix=" h")
    return style(fig, 290, legend=False)


def coverage(evaluation: pd.DataFrame) -> go.Figure:
    e = evaluation.sort_values("cobertura")
    fig = go.Figure(go.Bar(x=e["cobertura"] * 100, y=e["tipo"], orientation="h", marker_color="#3ddc97",
                           text=[f"{c:.0%} ({d}/{i})" for c, d, i in zip(e["cobertura"], e["detectadas"], e["inyectadas"])],
                           textposition="outside", cliponaxis=False))
    fig.update_xaxes(range=[0, 125], visible=False)
    return style(fig, 260, legend=False)


def gauge(score: int, level: str) -> go.Figure:
    color = {"Alto": LEVEL_COLORS["Alto"], "Medio": LEVEL_COLORS["Medio"], "Bajo": LEVEL_COLORS["Bajo"]}.get(level, "#3ddc97")
    fig = go.Figure(go.Indicator(
        mode="gauge+number", value=score, number=dict(font=dict(size=44, color=INK)),
        gauge=dict(
            axis=dict(range=[0, 100], tickcolor=MUTED), bar=dict(color=color, thickness=0.3), bgcolor="rgba(0,0,0,0)",
            borderwidth=0,
            steps=[dict(range=[0, 35], color="rgba(61,220,151,.18)"), dict(range=[35, 60], color="rgba(255,184,77,.18)"),
                   dict(range=[60, 100], color="rgba(255,84,112,.18)")],
        ),
    ))
    fig.update_layout(height=230, margin=dict(l=20, r=20, t=20, b=0), paper_bgcolor="rgba(0,0,0,0)",
                      font=dict(family="IBM Plex Sans", color=INK))
    return fig


def account_history(history: pd.DataFrame, new_rows: pd.DataFrame | None = None, highlight_id: str | None = None,
                    final_id: str = "SIM-FINAL") -> go.Figure:
    """Historial de una cuenta (escala log) con banda de comportamiento habitual."""
    p05, p95 = np.percentile(history["amount"], [5, 95])
    fig = go.Figure()
    fig.add_hrect(y0=p05, y1=p95, fillcolor="rgba(61,220,151,0.10)", line_width=0,
                  annotation_text="rango habitual", annotation_position="top left", annotation_font_color=MUTED)
    fig.add_trace(go.Scatter(x=history["timestamp"], y=history["amount"], mode="markers", name="Historial",
                             marker=dict(color=ACCENT, size=6, opacity=0.65), hovertemplate="Bs %{y:,.2f}<br>%{x}<extra></extra>"))
    if highlight_id is not None:
        h = history[history["tx_id"] == highlight_id]
        fig.add_trace(go.Scatter(x=h["timestamp"], y=h["amount"], mode="markers", name="Operación marcada",
                                 marker=dict(color=LEVEL_COLORS["Alto"], size=15, symbol="diamond", line=dict(color="white", width=1.5))))
    if new_rows is not None and len(new_rows):
        fin = new_rows[new_rows["tx_id"] == final_id]
        pre = new_rows[new_rows["tx_id"] != final_id]
        if len(pre):
            fig.add_trace(go.Scatter(x=pre["timestamp"], y=pre["amount"], mode="markers", name="Operaciones previas",
                                     marker=dict(color=LEVEL_COLORS["Medio"], size=9)))
        fig.add_trace(go.Scatter(x=fin["timestamp"], y=fin["amount"], mode="markers", name="Operación simulada",
                                 marker=dict(color=LEVEL_COLORS["Alto"], size=16, symbol="diamond", line=dict(color="white", width=1.5))))
    fig.update_yaxes(type="log", title="Monto (Bs, escala logarítmica)")
    return style(fig, 340)
