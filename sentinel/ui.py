"""Estilos (CSS) y componentes HTML del dashboard."""
from __future__ import annotations

from html import escape

from .config import LEVEL_COLORS
from .scoring import fmt_bs, fmt_int

CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=IBM+Plex+Sans:wght@400;500;600&family=Sora:wght@500;600;700&display=swap');
:root{
  --bg:#0a1124; --panel:#101a35; --panel2:#142046; --line:#25345f;
  --ink:#e9eefc; --muted:#94a2c8; --alto:#ff5470; --medio:#ffb84d; --bajo:#5eb1ff; --ok:#3ddc97;
}
html, body, [class*="css"], .stApp { font-family:'IBM Plex Sans', system-ui, sans-serif; color:var(--ink); }
h1, h2, h3, h4, .sx-display { font-family:'Sora', 'IBM Plex Sans', sans-serif !important; letter-spacing:-0.01em; }
.stApp { background: var(--bg); }
.block-container { padding-top: 2rem; max-width: 1400px; }
[data-testid="stSidebar"] { background: #0c1530; border-right: 1px solid var(--line); }
[data-testid="stHeader"] { background: transparent; }

/* ---- Cabecera ---- */
.sx-hero { display:flex; align-items:flex-end; justify-content:space-between; gap:24px; flex-wrap:wrap;
           padding: 4px 0 22px 0; border-bottom:1px solid var(--line); margin-bottom:22px; }
.sx-hero h1 { font-size: 2.5rem; margin:0; line-height:1.05; font-weight:700; }
.sx-hero p { color:var(--muted); margin:8px 0 0 0; max-width:62ch; font-size:1.02rem; }
.sx-pills { display:flex; gap:8px; flex-wrap:wrap; }
.sx-pill { border:1px solid var(--line); border-radius:999px; padding:5px 12px; font-size:.82rem; color:var(--muted); background:var(--panel); }
.sx-pill b { color:var(--ink); font-weight:600; }

/* ---- Franja de indicadores ---- */
.sx-band { display:grid; grid-template-columns: repeat(5, 1fr); border:1px solid var(--line); border-radius:14px;
           background: var(--panel); overflow:hidden; margin-bottom:8px; }
.sx-cell { padding:18px 22px; border-right:1px solid var(--line); position:relative; }
.sx-cell:last-child { border-right:none; }
.sx-cell .lab { color:var(--muted); font-size:.86rem; }
.sx-cell .val { font-family:'Sora',sans-serif; font-size:1.85rem; font-weight:600; margin-top:4px; line-height:1.15; }
.sx-cell .hint { color:var(--muted); font-size:.8rem; margin-top:4px; }
.sx-cell.alto .val { color:var(--alto); }
.sx-cell.medio .val { color:var(--medio); }
@media (max-width: 1000px){ .sx-band{ grid-template-columns: repeat(2,1fr);} .sx-cell{border-bottom:1px solid var(--line);} }

.sx-note { color:var(--muted); font-size:.85rem; margin:6px 0 18px 0; }
.sx-section { font-family:'Sora',sans-serif; font-size:1.05rem; font-weight:600; margin:20px 0 6px 0; }

/* ---- Insignias de nivel ---- */
.sx-badge { display:inline-block; padding:2px 10px; border-radius:6px; font-size:.78rem; font-weight:600; }
.sx-badge.Alto { background:rgba(255,84,112,.16); color:var(--alto); }
.sx-badge.Medio { background:rgba(255,184,77,.16); color:var(--medio); }
.sx-badge.Bajo { background:rgba(94,177,255,.16); color:var(--bajo); }
.sx-badge.Normal { background:rgba(61,220,151,.16); color:var(--ok); }

/* ---- Alertas recientes ---- */
.sx-feed { display:flex; flex-direction:column; gap:10px; }
.sx-item { border:1px solid var(--line); border-left-width:4px; border-radius:10px; padding:12px 16px; background:var(--panel); }
.sx-item .top { display:flex; justify-content:space-between; gap:12px; align-items:baseline; }
.sx-item .amt { font-family:'Sora',sans-serif; font-weight:600; font-size:1.1rem; }
.sx-item .meta { color:var(--muted); font-size:.82rem; }
.sx-item .why { font-size:.9rem; margin-top:6px; }

/* ---- Ticket de resultado (simulador) ---- */
.sx-ticket { background:var(--panel); border:1px solid var(--line); border-radius:16px; padding:26px 28px 22px 28px; position:relative; }
.sx-ticket.alto { border-color:var(--alto); box-shadow:0 0 0 1px rgba(255,84,112,.25), 0 18px 50px -20px rgba(255,84,112,.45); }
.sx-ticket.medio { border-color:var(--medio); }
.sx-ticket.bajo { border-color:var(--bajo); }
.sx-ticket.normal { border-color:var(--ok); }
.sx-ticket h3 { margin:0 0 2px 0; font-size:1.25rem; }
.sx-ticket .sub { color:var(--muted); font-size:.85rem; margin-bottom:16px; }
.sx-ticket .row { display:flex; justify-content:space-between; padding:9px 0; border-top:1px dashed var(--line); }
.sx-ticket .row span:first-child { color:var(--muted); }
.sx-ticket .big { font-family:'Sora',sans-serif; font-size:2.4rem; font-weight:700; margin:4px 0 12px 0; }
.sx-ticket .why { margin-top:14px; padding:12px 14px; border-radius:10px; background:var(--panel2); font-size:.93rem; }
.sx-ticket .disc { color:var(--muted); font-size:.78rem; margin-top:14px; }

/* ---- Pasos del motor ---- */
.sx-steps { display:grid; grid-template-columns: repeat(4, 1fr); gap:0; border:1px solid var(--line); border-radius:14px; overflow:hidden; }
.sx-step { padding:18px 20px; background:var(--panel); border-right:1px solid var(--line); }
.sx-step:last-child { border-right:none; }
.sx-step .k { font-family:'Sora',sans-serif; font-weight:600; }
.sx-step .v { font-family:'Sora',sans-serif; font-size:1.4rem; margin:6px 0; color:var(--bajo); }
.sx-step .d { color:var(--muted); font-size:.85rem; }
@media (max-width: 1000px){ .sx-steps{ grid-template-columns: 1fr 1fr; } }

/* ---- Pestañas ---- */
button[data-baseweb="tab"] { font-family:'Sora',sans-serif; font-weight:500; }
@media (prefers-reduced-motion: reduce){ * { transition:none !important; animation:none !important; } }
</style>
"""


def hero(engine: str, n: int, seconds: float, through: str, role: str) -> str:
    return f"""
<div class="sx-hero">
  <div>
    <h1>BigData Sentinel</h1>
    <p>Piloto en modo sombra para la Cooperativa de Ahorro y Crédito Abierta Trinidad R.L. (CACTRI):
    {fmt_int(n)} operaciones simuladas, con bandeja de casos y bitácora de auditoría.</p>
  </div>
  <div class="sx-pills">
    <span class="sx-pill">Rol <b>{escape(role)}</b></span>
    <span class="sx-pill">Datos hasta <b>{escape(through)}</b></span>
    <span class="sx-pill">Motor <b>{escape(engine)}</b></span>
    <span class="sx-pill">Análisis en <b>{seconds:.1f} s</b></span>
  </div>
</div>"""


def kpi_band(cells: list[tuple[str, str, str, str]]) -> str:
    """cells: (etiqueta, valor, nota, tono) -> franja con celdas separadas por líneas finas."""
    html = "".join(
        f'<div class="sx-cell {tone}"><div class="lab">{escape(lab)}</div><div class="val">{escape(val)}</div>'
        f'<div class="hint">{escape(hint)}</div></div>'
        for lab, val, hint, tone in cells
    )
    return f'<div class="sx-band">{html}</div>'


def badge(level: str) -> str:
    return f'<span class="sx-badge {escape(level)}">{escape(level)}</span>'


def alert_feed(alerts, limit: int = 6) -> str:
    items = []
    for _, r in alerts.head(limit).iterrows():
        color = LEVEL_COLORS.get(r["level"], "#94a2c8")
        items.append(
            f'<div class="sx-item" style="border-left-color:{color}">'
            f'<div class="top"><span class="amt">{escape(fmt_bs(r["amount"]))}</span>{badge(r["level"])}</div>'
            f'<div class="meta">{escape(str(r["account_id"]))} · {escape(str(r["product"]))} · {escape(str(r["tx_type"]))} · {escape(str(r["city"]))} · '
            f'{r["timestamp"]:%d/%m %H:%M:%S}</div>'
            f'<div class="why">{escape(r["rules"])}</div></div>'
        )
    return f'<div class="sx-feed">{"".join(items)}</div>'


def ticket(amount: float, method: str, city: str, product: str, tx_type: str, final, flagged: bool) -> str:
    level = final["level"] if flagged else "Normal"
    title = "Transacción sospechosa" if flagged else "Transacción dentro de lo habitual"
    why = (
        f'<div class="why"><b>Motivo:</b> {escape(final["reason"])}</div>'
        if flagged
        else '<div class="why"><b>Resultado:</b> el monto, el ritmo y la localidad son coherentes con el historial de la cuenta.</div>'
    )
    return f"""
<div class="sx-ticket {level.lower()}">
  <h3>{title}</h3>
  <div class="sub">Evaluada contra el historial del socio</div>
  <div class="big">{escape(fmt_bs(amount))}</div>
  <div class="row"><span>Producto</span><span>{escape(product)}</span></div>
  <div class="row"><span>Operación</span><span>{escape(tx_type)} · {escape(method)}</span></div>
  <div class="row"><span>Localidad</span><span>{escape(city)}</span></div>
  <div class="row"><span>Nivel de riesgo</span><span>{badge(level)}</span></div>
  <div class="row"><span>Puntaje</span><span>{int(final["score"])} / 100</span></div>
  {why}
  <div class="disc">Una alerta indica una anomalía; no demuestra la existencia de fraude. La decisión final la toma una persona.</div>
</div>"""


def steps(n: int, seconds: float, alerts: int, engine: str) -> str:
    data = [
        ("Generación", fmt_int(n), "operaciones ficticias con perfil por socio y anomalías inyectadas"),
        ("Procesamiento", f"{seconds:.1f} s", f"{engine}; ventanas por cuenta ordenadas en el tiempo"),
        ("Detección", fmt_int(alerts), "operaciones marcadas por 7 reglas de cooperativa y, opcionalmente, ML"),
        ("Dashboard", "Interactivo", "alertas, estadísticas, gráficos, filtros y simulador en vivo"),
    ]
    html = "".join(
        f'<div class="sx-step"><div class="k">{k}</div><div class="v">{v}</div><div class="d">{escape(d)}</div></div>'
        for k, v, d in data
    )
    return f'<div class="sx-steps">{html}</div>'


STATUS_COLORS = {
    "Nueva": "#5eb1ff", "En revisión": "#ffb84d", "Observada": "#b69cff", "Escalada": "#ff5470",
    "Descartada": "#94a2c8", "Cerrada con hallazgos": "#ff9f6b", "Cerrada sin hallazgos": "#3ddc97",
}


def status_badge(status: str) -> str:
    c = STATUS_COLORS.get(status, "#94a2c8")
    return (f'<span class="sx-badge" style="background:{c}26;color:{c}">{escape(status)}</span>')
