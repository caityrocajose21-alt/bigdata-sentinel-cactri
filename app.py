"""BigData Sentinel · CACTRI R.L. — piloto en modo sombra (Streamlit)."""
from __future__ import annotations

import json
from dataclasses import asdict

import pandas as pd
import streamlit as st

from sentinel import charts, ui
from sentinel.cases import ROLES, STATUSES, CaseStore, action_label, allowed_targets
from sentinel.config import CITIES, LEVELS, METHODS, PRODUCTS, RULES, TX_TYPES, RuleConfig
from sentinel.generator import generate_transactions
from sentinel.pipeline import DATA_DIR, Analysis, build_dataset, run_analysis
from sentinel.report import build_daily_report
from sentinel.scoring import fmt_bs, fmt_int
from sentinel.simulator import pick_account, simulate
from sentinel.spark_engine import spark_available

st.set_page_config(page_title="BigData Sentinel · CACTRI", page_icon="🛡️", layout="wide")
st.markdown(ui.CSS, unsafe_allow_html=True)

ENGINES = {"Pandas + NumPy": "pandas", "Apache Spark (PySpark)": "spark"}
UNITS = {"minutos": 60, "horas": 3600, "días": 86400}
TABS = {
    "Analista": ["Bandeja de casos", "Alertas", "Simulador en vivo", "Panel general"],
    "Cumplimiento": ["Bandeja de casos", "Auditoría", "Alertas", "Panel general"],
    "Gerencia": ["Resumen del día", "Panel general", "Motor Big Data", "Propuesta CACTRI"],
}


# ---------------------------------------------------------------- caché
@st.cache_resource(show_spinner=False, max_entries=1)
def load_base(n: int, seed: int) -> pd.DataFrame:
    return generate_transactions(n, seed)


@st.cache_resource(show_spinner=False, max_entries=2)
def analyze(n: int, seed: int, engine: str, use_ml: bool, cfg_json: str, extra: int) -> Analysis:
    cfg = RuleConfig(**json.loads(cfg_json))
    df = build_dataset(n, seed, extra, base=load_base(n, seed))
    return run_analysis(df, n, seed, engine, use_ml, cfg, extra)


# ---------------------------------------------------------------- barra lateral
spark_ok, spark_msg = spark_available()
with st.sidebar:
    st.markdown("### 🛡️ Sentinel · CACTRI")
    role = st.radio("Rol (demo)", list(TABS), index=0,
                    help="Simula las vistas de cada rol. No hay autenticación real.")
    st.caption("Piloto en modo sombra: el sistema alerta, una persona decide.")
    new_day = st.button("➕ Simular un día nuevo", use_container_width=True,
                        help="Agrega las operaciones de un día más, vuelve a analizar y crea casos nuevos.")
    st.divider()
    st.caption("Parámetros del análisis")
    n = st.selectbox("Operaciones", [100_000, 250_000, 500_000, 1_000_000], index=0, format_func=fmt_int)
    seed = st.number_input("Semilla aleatoria", min_value=0, value=42, step=1)
    engine_label = st.radio("Motor de procesamiento", list(ENGINES), index=0)
    if ENGINES[engine_label] == "spark" and not spark_ok:
        st.warning(f"{spark_msg} Se usará Pandas.")
    use_ml = st.checkbox("Agregar Isolation Forest (scikit-learn)", value=False,
                         disabled=ENGINES[engine_label] == "spark",
                         help="Disponible con el motor Pandas. Suma una señal estadística adicional.")
    with st.expander("Umbrales de las reglas"):
        st.caption("Valores referenciales: deben definirse con el área de riesgos y cumplimiento.")
        z_thr = st.slider("Monto inusual (desviaciones)", 2.5, 8.0, 4.0, 0.5)
        min_amt = st.number_input("Monto mínimo a revisar (Bs)", 0, 100_000, 800, 100)
        b_cnt = st.slider("Ráfaga: operaciones", 3, 10, 5)
        b_win = st.slider("Ráfaga: ventana (segundos)", 10, 300, 60, 10)
        d_win = st.slider("Repetida: ventana (minutos)", 1, 30, 5)
        g_win = st.slider("Cambio de localidad: ventana (minutos)", 5, 120, 30, 5)
        s_thr = st.number_input("Fraccionamiento: umbral interno (Bs)", 1_000, 100_000, 5_000, 500)
        s_cnt = st.slider("Fraccionamiento: depósitos", 2, 8, 3)
        s_win = st.slider("Fraccionamiento: ventana (días)", 1, 15, 3)
        dm_days = st.slider("Cuenta dormida: días sin movimiento", 30, 85, 60, 5)
        dm_amt = st.number_input("Cuenta dormida: monto mínimo (Bs)", 0, 100_000, 2_000, 500)
        ch_lim = st.number_input("Ahorro infantil: límite de retiro (Bs)", 50, 20_000, 500, 50)
    run = st.button("Ejecutar análisis", type="primary", use_container_width=True)
    reset = st.button("Reiniciar demo", use_container_width=True,
                      help="Borra los casos, la bitácora y los días simulados para ensayar de nuevo.")

cfg = RuleConfig(
    z_threshold=z_thr, min_amount=float(min_amt), burst_count=b_cnt, burst_window_s=b_win,
    dup_window_s=d_win * 60, geo_window_s=g_win * 60, split_threshold=float(s_thr), split_count=s_cnt,
    split_window_s=s_win * 86400, dormant_days=dm_days, dormant_min_amount=float(dm_amt), child_limit=float(ch_lim),
)
engine = ENGINES[engine_label] if (ENGINES[engine_label] == "pandas" or spark_ok) else "pandas"
current = dict(n=int(n), seed=int(seed), engine=engine, use_ml=bool(use_ml and engine == "pandas"),
               cfg_json=json.dumps(asdict(cfg)))
if "params" not in st.session_state or run:
    st.session_state["params"] = current
P = st.session_state["params"]

# ---------------------------------------------------------------- casos y días simulados
store = CaseStore(DATA_DIR / f"cases_{P['n']}_{P['seed']}.db")
if reset:
    store.reset()
    st.session_state.pop("sim", None)
extra = store.get_meta("extra_days")
if new_day:
    extra += 1
    store.set_meta("extra_days", extra)

with st.spinner(f"Generando y analizando {fmt_int(P['n'])} operaciones…"):
    try:
        A = analyze(**P, extra=extra)
    except Exception as exc:  # p. ej. Java ausente: se vuelve a Pandas sin romper la demo
        st.error(f"El motor {P['engine']} falló ({exc}). Se usó Pandas.")
        P = {**P, "engine": "pandas", "use_ml": False}
        A = analyze(**P, extra=extra)

alerts, df, res = A.result.alerts, A.df, A.result
active_cfg = RuleConfig(**json.loads(P["cfg_json"]))
last_day = pd.Timestamp(int(df["ts"].max()), unit="s").floor("D")
n_new_cases = store.sync(alerts, df["timestamp"].max() - pd.Timedelta(days=7))
if new_day:
    st.toast(f"Día simulado ({last_day:%d/%m/%Y}): {n_new_cases} casos nuevos en la bandeja.")

st.markdown(ui.hero(res.engine, res.n_total, res.seconds, f"{last_day:%d/%m/%Y}", ROLES[role]), unsafe_allow_html=True)
n_high = int((alerts["level"] == "Alto").sum())
st.markdown(
    ui.kpi_band([
        ("Operaciones analizadas", fmt_int(res.n_total), f"{fmt_int(A.totals['accounts'])} cuentas de socios", ""),
        ("Alertas detectadas", fmt_int(len(alerts)), f"{len(alerts) / res.n_total:.3%} del total", ""),
        ("Riesgo alto", fmt_int(n_high), "requieren revisión prioritaria", "alto"),
        ("Monto en alertas", fmt_bs(alerts["amount"].sum()), f"de Bs {fmt_int(A.totals['amount_sum'])} procesados", "medio"),
        ("Velocidad", f"{res.n_total / max(res.seconds, 1e-6):,.0f}".replace(",", "."), "operaciones por segundo", ""),
    ]),
    unsafe_allow_html=True,
)
st.markdown('<div class="sx-note">Proyecto académico con datos 100 % simulados; no es un sistema oficial de CACTRI ni de la ASFI. '
            'Una alerta indica una anomalía; no demuestra la existencia de fraude.</div>', unsafe_allow_html=True)


def render_dashboard():
    if alerts.empty:
        st.info("No se detectaron alertas con estos umbrales. Baja los umbrales en la barra lateral.")
    else:
        c1, c2 = st.columns([3, 2])
        with c1:
            st.markdown('<div class="sx-section">Alertas por día y nivel de riesgo</div>', unsafe_allow_html=True)
            st.plotly_chart(charts.alerts_per_day(alerts), use_container_width=True, key="dashboard_alerts_per_day")
        with c2:
            st.markdown('<div class="sx-section">Alertas por regla</div>', unsafe_allow_html=True)
            st.plotly_chart(charts.alerts_by_rule(alerts), use_container_width=True, key="dashboard_alerts_by_rule")

        c3, c4, c5 = st.columns(3)
        with c3:
            st.markdown('<div class="sx-section">Por producto</div>', unsafe_allow_html=True)
            st.plotly_chart(charts.bar_h(alerts["product"].value_counts()), use_container_width=True, key="dashboard_alerts_by_product")
        with c4:
            st.markdown('<div class="sx-section">Por localidad del Beni</div>', unsafe_allow_html=True)
            st.plotly_chart(charts.bar_h(alerts["city"].value_counts()), use_container_width=True, key="dashboard_alerts_by_city")
        with c5:
            st.markdown('<div class="sx-section">Por canal</div>', unsafe_allow_html=True)
            st.plotly_chart(charts.donut(alerts["method"].value_counts(), f"{fmt_int(len(alerts))} alertas"),
                            use_container_width=True, key="dashboard_alerts_by_method")

        c6, c7 = st.columns([3, 2])
        with c6:
            st.markdown('<div class="sx-section">Por hora del día</div>', unsafe_allow_html=True)
            st.plotly_chart(charts.by_hour(alerts), use_container_width=True, key="dashboard_alerts_by_hour")
        with c7:
            st.markdown('<div class="sx-section">Por tipo de operación</div>', unsafe_allow_html=True)
            st.plotly_chart(charts.bar_h(alerts["tx_type"].value_counts()), use_container_width=True, key="dashboard_alerts_by_tx_type")

        st.markdown('<div class="sx-section">Las alertas más críticas</div>', unsafe_allow_html=True)
        st.markdown(ui.alert_feed(alerts, 6), unsafe_allow_html=True)


def render_alerts():
    if alerts.empty:
        st.info("No hay alertas para explorar.")
    else:
        f1, f2, f3 = st.columns(3)
        lv = f1.multiselect("Nivel de riesgo", LEVELS, default=LEVELS)
        pr = f2.multiselect("Producto (vacío = todos)", sorted(alerts["product"].unique()))
        ru = f3.multiselect("Regla activada (vacío = todas)", list(RULES.values()))
        f4, f5, f6 = st.columns(3)
        me = f4.multiselect("Canal (vacío = todos)", sorted(alerts["method"].unique()))
        ci = f5.multiselect("Localidad (vacío = todas)", sorted(alerts["city"].unique()))
        q = f6.text_input("Buscar socio o transacción", placeholder="SOC-00516 o TX-0000123")
        amax = float(alerts["amount"].max())
        lo, hi = st.slider("Monto (Bs)", 0.0, amax, (0.0, amax))

        m = alerts["level"].isin(lv) & alerts["amount"].between(lo, hi)
        if pr:
            m &= alerts["product"].isin(pr)
        if me:
            m &= alerts["method"].isin(me)
        if ci:
            m &= alerts["city"].isin(ci)
        if ru:
            inv = {v: k for k, v in RULES.items()}
            m &= alerts[[inv[r] for r in ru]].any(axis=1)
        if q.strip():
            m &= alerts["account_id"].str.contains(q.strip(), case=False) | alerts["tx_id"].str.contains(q.strip(), case=False)
        view = alerts[m]

        st.markdown(f'<div class="sx-note"><b>{fmt_int(len(view))}</b> alertas con los filtros actuales.</div>',
                    unsafe_allow_html=True)
        show = view[["tx_id", "timestamp", "account_id", "product", "tx_type", "city", "method", "amount",
                     "score", "level", "rules", "reason"]]
        st.dataframe(
            show, use_container_width=True, hide_index=True, height=420,
            column_config={
                "tx_id": "Transacción", "account_id": "Socio", "product": "Producto", "tx_type": "Operación",
                "city": "Localidad", "method": "Canal",
                "timestamp": st.column_config.DatetimeColumn("Fecha y hora", format="DD/MM/YYYY HH:mm:ss"),
                "amount": st.column_config.NumberColumn("Monto", format="Bs %.2f"),
                "score": st.column_config.ProgressColumn("Puntaje", min_value=0, max_value=100, format="%d"),
                "level": "Nivel", "rules": "Reglas", "reason": st.column_config.TextColumn("Motivo", width="large"),
            },
        )
        st.download_button("Descargar alertas filtradas (CSV)", show.to_csv(index=False).encode("utf-8-sig"),
                           "alertas_cactri_sentinel.csv", "text/csv")

        if len(view):
            st.markdown('<div class="sx-section">Detalle de una alerta</div>', unsafe_allow_html=True)
            top = view.head(300)
            pick = st.selectbox(
                "Elige una alerta", top["tx_id"],
                format_func=lambda t: f"{t} · {fmt_bs(float(top.loc[top.tx_id == t, 'amount'].iat[0]))} · "
                                      f"{top.loc[top.tx_id == t, 'level'].iat[0]}",
            )
            row = top[top["tx_id"] == pick].iloc[0]
            d1, d2 = st.columns([2, 3])
            with d1:
                st.markdown(
                    f'{ui.badge(row["level"])} &nbsp; Puntaje <b>{int(row["score"])}</b> / 100<br><br>'
                    f'<b>Socio</b> {row["account_id"]} · {row["product"]}<br>'
                    f'<b>Operación</b> {row["tx_type"]} de {fmt_bs(row["amount"])} · {row["method"]} · {row["city"]}<br><br>'
                    f'{row["reason"]}',
                    unsafe_allow_html=True,
                )
            with d2:
                hist = df[df["account_id"] == row["account_id"]]
                st.plotly_chart(charts.account_history(hist, highlight_id=pick), use_container_width=True, key="alert_account_history")


SCENARIOS = {
    "Retiro inusual de Bs 45.000": dict(product="Caja de ahorro", tx="Retiro", amount=45000.0, canal="Ventanilla",
                                        gap=(90, "minutos"), burst=1, split=0, away=False),
    "Retiro alto en ahorro infantil": dict(product="Ahorro infantil", tx="Retiro", amount=3000.0, canal="Ventanilla",
                                           gap=(3, "horas"), burst=1, split=0, away=False),
    "Cuenta dormida que despierta": dict(product="Caja de ahorro", tx="Depósito", amount=8000.0, canal="Transferencia",
                                         gap=(75, "días"), burst=1, split=0, away=False),
    "Depósitos fraccionados": dict(product="Caja de ahorro", tx="Depósito", amount=4800.0, canal="Ventanilla",
                                   gap=(1, "días"), burst=1, split=3, away=False),
    "Ráfaga de operaciones": dict(product="Caja de ahorro", tx="Retiro", amount=None, canal="QR",
                                  gap=(5, "minutos"), burst=8, split=0, away=False),
    "Cambio de localidad en minutos": dict(product="Caja de ahorro", tx="Retiro", amount=None, canal="Tarjeta",
                                           gap=(10, "minutos"), burst=1, split=0, away=True),
    "Operación normal": dict(product="Caja de ahorro", tx="Depósito", amount=None, canal="QR",
                             gap=(3, "horas"), burst=1, split=0, away=False),
}



def render_sim():
    st.markdown("#### Simula una operación y mira cómo reacciona el sistema")
    s1, s2 = st.columns([2, 3], gap="large")
    with s1:
        scn = st.selectbox("Escenario", list(SCENARIOS))
        sc = SCENARIOS[scn]
        pool = A.baseline[A.baseline["product"] == sc["product"]]
        accounts = list(pool.index[:300])
        acc0 = pick_account(A.baseline, sc["product"])
        if acc0 not in accounts:
            accounts.insert(0, acc0)
        account = st.selectbox(f"Socio ({sc['product']})", accounts, index=accounts.index(acc0), key=f"acc|{scn}")
        hist = df[df["account_id"] == account]
        p05, med, p95 = hist["amount"].quantile([0.05, 0.5, 0.95])
        home = hist["city"].mode().iat[0]
        st.caption(f"Este socio opera normalmente entre **{fmt_bs(p05)}** y **{fmt_bs(p95)}** "
                   f"(mediana {fmt_bs(med)}) en {home}.")

        away = "San Borja" if home != "San Borja" else "Riberalta"
        k = f"{scn}|{account}"
        amount = st.number_input("Monto (Bs)", 1.0, 5_000_000.0, float(sc["amount"] or round(med)), 50.0, key=f"amt|{k}")
        tx_type = st.radio("Tipo de operación", TX_TYPES, index=TX_TYPES.index(sc["tx"]), horizontal=True, key=f"tx|{k}")
        method = st.radio("Canal", METHODS, index=METHODS.index(sc["canal"]), horizontal=True, key=f"met|{k}")
        city = st.selectbox("Localidad de la operación", CITIES,
                            index=CITIES.index(away if sc["away"] else home), key=f"city|{k}")
        g1, g2 = st.columns([1, 1])
        gap_v = g1.number_input("Desde la última operación", 1, 10_000, int(sc["gap"][0]), 1, key=f"gv|{k}")
        gap_u = g2.selectbox("Unidad", list(UNITS), index=list(UNITS).index(sc["gap"][1]), key=f"gu|{k}")
        burst = st.slider("Operaciones en el último minuto", 1, 12, sc["burst"], key=f"bur|{k}")
        split = st.slider("Depósitos previos justo bajo el umbral", 0, 6, sc["split"], key=f"spl|{k}")
        if st.button("Enviar operación al sistema", type="primary", use_container_width=True):
            st.session_state["sim"] = dict(
                out=simulate(df, account, amount, method, city, tx_type, gap_v * UNITS[gap_u], burst, split, active_cfg),
                amount=amount, method=method, city=city, product=sc["product"], tx_type=tx_type)

    with s2:
        sim = st.session_state.get("sim")
        if not sim:
            st.info("Elige un escenario y envía la operación. El sistema la comparará con el historial del socio.")
        else:
            out = sim["out"]
            t1, t2 = st.columns([3, 2])
            with t1:
                st.markdown(ui.ticket(sim["amount"], sim["method"], sim["city"], sim["product"], sim["tx_type"],
                                      out.final, out.flagged), unsafe_allow_html=True)
            with t2:
                st.plotly_chart(charts.gauge(int(out.final["score"]), str(out.final["level"])), use_container_width=True, key="simulation_risk_gauge")
                flags = {lab: bool(out.final.get(col, False)) for col, lab in RULES.items() if col != "flag_ml"}
                st.markdown("".join(f"{'🔴' if v else '🟢'} {name}<br>" for name, v in flags.items()), unsafe_allow_html=True)
            st.plotly_chart(charts.account_history(out.history, out.new_rows), use_container_width=True, key="simulation_account_history")


def render_engine():
    st.markdown(ui.steps(res.n_total, res.seconds, len(alerts), res.engine), unsafe_allow_html=True)
    for note in res.notes:
        st.caption(note)

    e1, e2 = st.columns([3, 2], gap="large")
    with e1:
        st.markdown('<div class="sx-section">Reglas de detección activas</div>', unsafe_allow_html=True)
        c = active_cfg
        st.markdown(f"""
| Regla | Qué detecta | Umbral actual | Puntos |
|---|---|---|---|
| Monto inusual | Importe muy superior al perfil del propio socio (z-score en escala log) | z ≥ {c.z_threshold} y ≥ Bs {fmt_int(c.min_amount)} | {int(c.w_amount)}–{int(c.w_amount + c.w_amount_extra_max)} |
| Ráfaga | Muchas operaciones en pocos segundos | {c.burst_count} en {c.burst_window_s} s | {int(c.w_burst)} |
| Operación repetida | Misma cuenta, monto y canal en poco tiempo | {c.dup_window_s // 60} min | {int(c.w_dup)} |
| Cambio de localidad | Localidades distintas en un lapso imposible | {c.geo_window_s // 60} min | {int(c.w_geo)} |
| Depósitos fraccionados | Varios depósitos justo bajo un umbral interno | {c.split_count} en [Bs {fmt_int(c.split_threshold * c.split_band)}, Bs {fmt_int(c.split_threshold)}) en {c.split_window_s // 86400} días | {int(c.w_split)} |
| Cuenta dormida | Monto alto tras un largo periodo sin movimientos | ≥ {c.dormant_days} días y ≥ Bs {fmt_int(c.dormant_min_amount)} | {int(c.w_dormant)} |
| Ahorro infantil | Retiro por encima de un límite en cuentas de menores | ≥ Bs {fmt_int(c.child_limit)} | {int(c.w_child)} |
| Isolation Forest | Combinación rara de monto, hora y frecuencia (opcional) | {c.ml_contamination:.1%} más atípico | {int(c.w_ml)} |

Nivel **Alto** ≥ {c.high_cut} puntos · **Medio** ≥ {c.medium_cut} · **Bajo** el resto.
""")
    with e2:
        st.markdown('<div class="sx-section">Cobertura sobre anomalías inyectadas</div>', unsafe_allow_html=True)
        st.plotly_chart(charts.coverage(A.evaluation), use_container_width=True, key="engine_detection_coverage")
        st.caption("Cada barra mide si la regla correspondiente marcó la anomalía que le tocaba. En ráfagas y "
                   "fraccionamientos solo se marca desde la N-ésima operación, por eso la cobertura es parcial.")

    st.markdown('<div class="sx-section">Cómo trabaja Spark</div>', unsafe_allow_html=True)
    st.code(
        '''w = Window.partitionBy("account_id").orderBy("ts", "tx_id")
df = (df.withColumn("gap_s", F.col("ts") - F.lag("ts", 1).over(w))
        .withColumn("burst_span_s", F.col("ts") - F.lag("ts", 4).over(w))
        .withColumn("flag_dormant", (F.col("gap_s") >= 60 * 86400) & (F.col("amount") >= 2000)))''',
        language="python",
    )
    st.caption("Cada socio es una partición independiente: Spark reparte las cuentas entre núcleos o nodos y calcula las reglas en paralelo.")


def render_proposal():
    st.markdown("#### Propuesta de aplicación para CACTRI R.L.")
    st.markdown("""
**Institución:** Cooperativa de Ahorro y Crédito Abierta Trinidad R.L., supervisada por la ASFI, en el Beni.
Fundada el 20 de julio de 1963 con el apoyo de la Iglesia Católica por 134 socios fundadores, con enfoque en el ahorro
familiar, la inclusión financiera y el crédito prudente con atención cercana.

**Productos modelados:** caja de ahorro, microcaja, ahorro infantil, microcrédito, banca comunal, crédito de vivienda y
crédito de consumo.

**Por qué sirve:** una cooperativa con equipos pequeños no puede revisar todas las operaciones a mano. El sistema
**prioriza** lo atípico y **explica** por qué, para que el oficial de cumplimiento decida.
""")
    p1, p2 = st.columns(2, gap="large")
    with p1:
        st.markdown('<div class="sx-section">Fases de implementación</div>', unsafe_allow_html=True)
        st.markdown("""
1. **Alcance y permisos** con gerencia, riesgos y cumplimiento.
2. **Datos anonimizados:** código de socio en lugar de nombre o cédula.
3. **Adaptar el modelo** a las tablas del sistema central.
4. **Calibrar umbrales** con la experiencia de la cooperativa y la normativa aplicable.
5. **Modo sombra** de varios meses: el sistema alerta, pero no actúa. Se miden las falsas alarmas.
6. **Flujo de revisión:** alerta → analista → descartar, observar o escalar.
7. **Despliegue en servidor propio:** los datos no salen de la institución.
""")
    with p2:
        st.markdown('<div class="sx-section">Fase 2: reglas que necesitan más datos</div>', unsafe_allow_html=True)
        st.markdown("""
- **Prepago atípico:** crédito cancelado poco después del desembolso.
- **Desembolso retirado al instante:** requiere enlazar crédito y cuenta de ahorro.
- **Ingreso incoherente:** requiere el ingreso respaldado por el socio.
- **Pagos de terceros en banca comunal:** requiere saber quién paga cada cuota.
- **Estacionalidad agropecuaria:** ajustar umbrales a cosechas y ventas de ganado del Beni.
""")
    st.warning("Los datos y umbrales son simulados y referenciales. Cualquier uso real exige autorización de la "
               "institución, datos anonimizados y validación de cumplimiento. Las alertas no prueban fraude.")


def render_cases():
    m = store.metrics()
    st.markdown(
        ui.kpi_band([
            ("Casos nuevos", fmt_int(m["Nueva"]), "sin tomar", ""),
            ("En revisión", fmt_int(m["En revisión"] + m["Observada"]), f"{fmt_int(m['Observada'])} en observación", "medio"),
            ("Escalados", fmt_int(m["Escalada"]), "esperan a cumplimiento", "alto"),
            ("Resueltos", fmt_int(m["resolved"]), f"{m['discard_rate']:.0%} descartados", ""),
            ("Con hallazgos", f"{m['finding_rate']:.0%}", "de los casos resueltos", ""),
        ]),
        unsafe_allow_html=True,
    )
    st.markdown('<div class="sx-note">La bandeja incluye las alertas de nivel Alto y Medio. '
                'Las de nivel Bajo se monitorean en la pestaña Alertas.</div>', unsafe_allow_html=True)
    default_status = ["Escalada"] if role == "Cumplimiento" else ["Nueva", "En revisión", "Observada"]
    f1, f2, f3, f4 = st.columns(4)
    sts = f1.multiselect("Estado", STATUSES, default=default_status, key=f"fst|{role}")
    lvs = f2.multiselect("Nivel", ["Alto", "Medio"], default=["Alto", "Medio"], key=f"flv|{role}")
    prs = f3.multiselect("Producto (vacío = todos)", PRODUCTS, key=f"fpr|{role}")
    q = f4.text_input("Buscar socio o transacción", key=f"fq|{role}", placeholder="SOC-00516 o TX-0000123")
    cs = store.cases(sts or None, lvs or None)
    if prs:
        cs = cs[cs["product"].isin(prs)]
    if q.strip():
        cs = cs[cs["account_id"].str.contains(q.strip(), case=False) | cs["tx_id"].str.contains(q.strip(), case=False)]

    st.markdown(f'<div class="sx-note"><b>{fmt_int(len(cs))}</b> casos con los filtros actuales.</div>', unsafe_allow_html=True)
    if cs.empty:
        st.info("No hay casos con estos filtros." + (" Cuando un analista escale un caso aparecerá aquí." if role == "Cumplimiento" else ""))
        return
    st.dataframe(
        cs[["tx_id", "timestamp", "account_id", "product", "tx_type", "city", "amount", "score", "level", "status", "assigned_to"]],
        use_container_width=True, hide_index=True, height=300,
        column_config={
            "tx_id": "Transacción", "account_id": "Socio", "product": "Producto", "tx_type": "Operación", "city": "Localidad",
            "timestamp": st.column_config.DatetimeColumn("Fecha y hora", format="DD/MM/YYYY HH:mm"),
            "amount": st.column_config.NumberColumn("Monto", format="Bs %.2f"),
            "score": st.column_config.ProgressColumn("Puntaje", min_value=0, max_value=100, format="%d"),
            "level": "Nivel", "status": "Estado", "assigned_to": "Asignado a",
        },
    )

    st.markdown('<div class="sx-section">Revisión del caso</div>', unsafe_allow_html=True)
    top = cs.head(200).reset_index(drop=True)
    labels = {r.tx_id: f"{r.tx_id} · {fmt_bs(r.amount)} · {r.level} · {r.status}" for r in top.itertuples()}
    pick = st.selectbox("Elige un caso", list(labels), format_func=labels.get, key=f"pick|{role}")
    row = top[top["tx_id"] == pick].iloc[0]
    d1, d2 = st.columns([2, 3], gap="large")
    with d1:
        st.markdown(
            f'{ui.badge(row["level"])} {ui.status_badge(row["status"])} &nbsp; Puntaje <b>{int(row["score"])}</b> / 100<br><br>'
            f'<b>Socio</b> {row["account_id"]} · {row["product"]}<br>'
            f'<b>Operación</b> {row["tx_type"]} de {fmt_bs(row["amount"])} · {row["method"]} · {row["city"]}<br>'
            f'<b>Fecha</b> {row["timestamp"]:%d/%m/%Y %H:%M}<br>'
            f'<b>Asignado a</b> {row["assigned_to"] or "sin asignar"}<br><br>'
            f'<b>Motivo de la alerta:</b> {row["reason"]}',
            unsafe_allow_html=True,
        )
    with d2:
        hist = df[df["account_id"] == row["account_id"]]
        st.plotly_chart(charts.account_history(hist, highlight_id=pick), use_container_width=True, key="case_account_history")

    targets = allowed_targets(role, row["status"])
    if targets:
        comment = st.text_area("Comentario o justificación", key=f"cm|{pick}|{row['status']}",
                               placeholder="Obligatorio, salvo al tomar el caso. Queda registrado en la bitácora.")
        cols = st.columns(len(targets))
        for col, target in zip(cols, targets):
            if col.button(action_label(row["status"], target), key=f"act|{pick}|{target}", use_container_width=True):
                try:
                    store.transition(pick, target, role, comment)
                except ValueError as exc:
                    st.error(str(exc))
                else:
                    st.rerun()
    else:
        st.caption("Tu rol no tiene acciones disponibles para un caso en este estado.")
    st.markdown('<div class="sx-section">Historial del caso</div>', unsafe_allow_html=True)
    st.dataframe(store.audit(pick)[["at", "actor", "action", "from_status", "to_status", "comment"]],
                 use_container_width=True, hide_index=True, height=190,
                 column_config={"at": "Fecha", "actor": "Quién", "action": "Acción", "from_status": "De",
                                "to_status": "A", "comment": "Comentario"})


def render_audit():
    st.markdown("#### Bitácora de auditoría")
    st.caption("Registro de cada cambio de estado: quién, cuándo, qué y por qué. Los reguladores esperan este rastro.")
    log = store.audit(limit=2000)
    a1, a2 = st.columns(2)
    who = a1.multiselect("Actor (vacío = todos)", sorted(log["actor"].unique()))
    q = a2.text_input("Buscar transacción o comentario", key="audit_q")
    if who:
        log = log[log["actor"].isin(who)]
    if q.strip():
        log = log[log["tx_id"].str.contains(q.strip(), case=False) | log["comment"].str.contains(q.strip(), case=False)]
    st.markdown(f'<div class="sx-note"><b>{fmt_int(len(log))}</b> registros.</div>', unsafe_allow_html=True)
    st.dataframe(log, use_container_width=True, hide_index=True, height=480,
                 column_config={"at": "Fecha", "tx_id": "Transacción", "actor": "Quién", "role": "Rol", "action": "Acción",
                                "from_status": "De", "to_status": "A", "comment": "Comentario"})
    st.download_button("Descargar bitácora (CSV)", log.to_csv(index=False).encode("utf-8-sig"),
                       "bitacora_cactri_sentinel.csv", "text/csv")


def render_summary():
    st.markdown("#### Resumen del día")
    days = list(pd.date_range(end=last_day, periods=14))[::-1]
    day = st.selectbox("Fecha", days, format_func=lambda d: f"{d:%d/%m/%Y}")
    lo = int(day.timestamp())
    n_ops = int(((df["ts"] >= lo) & (df["ts"] < lo + 86400)).sum())
    a_day = alerts[alerts["timestamp"].dt.floor("D") == day]
    m = store.metrics()
    st.markdown(
        ui.kpi_band([
            ("Operaciones del día", fmt_int(n_ops), f"{day:%d/%m/%Y}", ""),
            ("Alertas del día", fmt_int(len(a_day)), f"{int((a_day['level'] == 'Alto').sum())} de riesgo alto", "alto"),
            ("Casos pendientes", fmt_int(m["pending"]), f"{fmt_int(m['Nueva'])} sin tomar", "medio"),
            ("Escalados abiertos", fmt_int(m["Escalada"]), "esperan a cumplimiento", ""),
            ("Casos con hallazgos", f"{m['finding_rate']:.0%}", f"{m['discard_rate']:.0%} descartados", ""),
        ]),
        unsafe_allow_html=True,
    )
    recent = alerts[alerts["timestamp"] >= days[-1]]
    if len(recent):
        st.markdown('<div class="sx-section">Alertas de los últimos 14 días</div>', unsafe_allow_html=True)
        st.plotly_chart(charts.alerts_per_day(recent), use_container_width=True, key="daily_summary_alerts_per_day")
    if len(a_day):
        st.markdown('<div class="sx-section">Alertas más críticas del día</div>', unsafe_allow_html=True)
        st.markdown(ui.alert_feed(a_day, 5), unsafe_allow_html=True)
    else:
        st.info("No hubo alertas ese día.")
    st.download_button("Descargar resumen del día (Markdown)", build_daily_report(day, n_ops, a_day, m).encode("utf-8"),
                       f"resumen_{day:%Y%m%d}.md", "text/markdown")


RENDER = {
    "Bandeja de casos": render_cases, "Auditoría": render_audit, "Resumen del día": render_summary,
    "Alertas": render_alerts, "Simulador en vivo": render_sim, "Panel general": render_dashboard,
    "Motor Big Data": render_engine, "Propuesta CACTRI": render_proposal,
}
names = TABS[role]
for tab, name in zip(st.tabs(names), names):
    with tab:
        RENDER[name]()
