# 🛡️ BigData Sentinel · CACTRI R.L.

Propuesta académica de un sistema que analiza hasta **1.000.000 de operaciones simuladas** de una cooperativa de ahorro y crédito y marca las que tienen comportamiento sospechoso. Está pensado para la **Cooperativa de Ahorro y Crédito Abierta Trinidad R.L. (CACTRI)**, Trinidad, Beni.

> Todos los datos son **ficticios**. Este proyecto no es un sistema oficial de CACTRI ni de la ASFI. Una alerta indica una anomalía; no demuestra la existencia de fraude.

## Inicio rápido

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
streamlit run app.py
```

Se abre en <http://localhost:8501>. La primera carga genera y analiza 1.000.000 de operaciones (unos 10 s con Pandas).

**Apache Spark (opcional):** instala Java 11 o 17 y `pip install pyspark`, y elige *Apache Spark (PySpark)* en la barra lateral. Si faltan, la app avisa y usa Pandas.

## Adaptación a CACTRI

| Elemento | Cómo se modela |
|---|---|
| Productos | Caja de ahorro, microcaja, ahorro infantil, microcrédito, banca comunal, crédito de vivienda y de consumo |
| Operaciones | Depósito, retiro y pago de cuota |
| Canales | Ventanilla, QR, transferencia y tarjeta |
| Localidades | Trinidad, Riberalta, Guayaramerín, San Borja, Rurrenabaque, Santa Ana del Yacuma, San Ignacio de Moxos y Magdalena (ajustar a las agencias reales) |
| Socio | Cada cuenta tiene producto, localidad de residencia y monto habitual propios |

## Reglas de detección

| Regla | Qué busca | Umbral por defecto | Puntos |
|---|---|---|---|
| Monto inusual | Importe muy superior al perfil del socio (z-score del log del monto) | z ≥ 4 y ≥ Bs 800 | 45–70 |
| Ráfaga | Muchas operaciones en pocos segundos | 5 en 60 s | 35 |
| Operación repetida | Misma cuenta, monto y canal | 5 min | 25 |
| Cambio de localidad | Localidades distintas en un lapso imposible | 30 min | 40 |
| Depósitos fraccionados | Varios depósitos justo bajo un umbral interno | 3 en [Bs 3.500, 5.000) en 3 días | 40 |
| Cuenta dormida | Monto alto tras un largo periodo sin movimientos | ≥ 60 días y ≥ Bs 2.000 | 35 |
| Ahorro infantil | Retiro alto en cuentas de menores | ≥ Bs 500 | 40 |
| Isolation Forest (opcional) | Combinación rara de monto, hora y frecuencia | 0,1 % más atípico | 20 |

Nivel de riesgo: **Alto** ≥ 60 puntos · **Medio** ≥ 35 · **Bajo** el resto.

**Importante:** los umbrales son referenciales. En especial el umbral de fraccionamiento debe definirlo el área de riesgos y cumplimiento de la institución según la normativa vigente.

## Flujo del piloto (modo sombra)

El sistema se presenta como un piloto: recibe las operaciones, genera alertas y **una persona decide**. Nada actúa sobre cuentas.

```
Operaciones del día ─► Procesamiento (Pandas/Spark) ─► Alertas ─► Bandeja de casos ─► Cumplimiento ─► Resumen y auditoría
```

**Bandeja de casos.** Las alertas de nivel Alto y Medio se convierten en casos con estados: *Nueva → En revisión → Observada / Escalada / Descartada → Cerrada con hallazgos / sin hallazgos*. Escalar, descartar, observar o cerrar exige un comentario. Todo queda en una **bitácora de auditoría** (quién, cuándo, qué y por qué). Los casos se guardan en SQLite (`data/cases_*.db`).

**Roles (demostración, sin autenticación real):**

| Rol | Ve | Puede hacer |
|---|---|---|
| Analista | Bandeja, alertas, simulador y panel | Tomar, descartar, observar y escalar casos |
| Cumplimiento | Bandeja de escalados, auditoría, alertas y panel | Cerrar con o sin hallazgos, o devolver al analista |
| Gerencia | Resumen del día, panel, motor Big Data y propuesta | Solo lectura; descarga el resumen diario |

**Simular un día nuevo.** El botón de la barra lateral agrega las operaciones de un día más con los mismos perfiles de socio, vuelve a analizar y crea los casos nuevos. Es determinista: con la misma semilla se obtienen los mismos datos. **Reiniciar demo** borra casos, bitácora y días simulados para ensayar de nuevo.

**Historial simulado.** Al cargar, los casos de hace más de 7 días aparecen ya resueltos por analistas ficticios (la bitácora lo indica como "Datos simulados"); los últimos 7 días quedan abiertos. Así hay métricas de descarte y hallazgos desde el primer minuto.

## Pestañas por rol

- **Bandeja de casos:** filtros, detalle con historial del socio, acciones según el rol e historial del caso.
- **Auditoría:** bitácora completa, filtrable y descargable en CSV.
- **Resumen del día:** indicadores, alertas de 14 días, las más críticas y descarga del resumen en Markdown.
- **Alertas:** tabla filtrable con todas las alertas (también las de nivel Bajo) y detalle.
- **Simulador en vivo:** siete escenarios (retiro de Bs 45.000, ahorro infantil, cuenta dormida, fraccionamiento, ráfaga, cambio de localidad y operación normal).
- **Panel general, Motor Big Data y Propuesta CACTRI.**

## Guion de demostración (4 minutos)

1. **Analista:** abre la *Bandeja de casos*, elige uno de riesgo alto y revisa el historial del socio.
2. **Escalar:** toma el caso, escríbele un comentario y escálalo a cumplimiento.
3. **Cumplimiento:** cambia de rol, abre el escalado y ciérralo con hallazgos. Muestra la pestaña *Auditoría*.
4. **Día nuevo:** pulsa **Simular un día nuevo** y muestra los casos nuevos.
5. **Simulador:** como analista, **Retiro inusual de Bs 45.000** y luego *Operación normal*, que no alerta.
6. **Gerencia:** muestra el *Resumen del día* y descarga el informe. Cierra con *Motor Big Data* y Spark.

## Estructura

```
app.py                  Dashboard Streamlit con vistas por rol
sentinel/
  config.py             Productos, localidades, reglas, umbrales y pesos
  generator.py          Generador de operaciones simuladas (NumPy)
  rules.py              Motor Pandas/NumPy + Isolation Forest
  spark_engine.py       Mismas reglas con PySpark (funciones de ventana)
  scoring.py            Puntaje, nivel y explicación en lenguaje natural
  simulator.py          Simulador de una operación contra el historial del socio
  pipeline.py           Orquestación, días simulados, Parquet y evaluación por regla
  cases.py              Bandeja de casos, estados, roles y auditoría (SQLite)
  report.py             Resumen diario en Markdown
  charts.py, ui.py      Gráficos Plotly y estilos
scripts/                Generar datos y correr Spark desde terminal
tests/                  Pruebas con pytest
docs/PROPUESTA_CACTRI.md  Documento de la propuesta para el docente
```

## Pruebas

```bash
pytest -q
```

## Límites

- Los datos y las localidades son simulados; las operaciones normales ocurren en la localidad de residencia de cada socio.
- No conozco los sistemas internos, el volumen real ni las agencias exactas de CACTRI.
- Ráfagas y fraccionamientos se marcan desde la N-ésima operación, por eso su cobertura es parcial.
- Isolation Forest solo está disponible con el motor Pandas.
- Reglas de fase 2 (prepago atípico, desembolso retirado al instante, ingreso incoherente, pagos de terceros en banca comunal y estacionalidad agropecuaria) requieren datos que la simulación no incluye.
- Los roles son una demostración: no hay usuarios, contraseñas ni permisos reales.
- Las decisiones del historial de casos son simuladas.
- Un uso real exige autorización de la institución, datos anonimizados y validación de cumplimiento.

## Despliegue y GitHub

`docker build -t sentinel . && docker run -p 8501:8501 sentinel`, o Streamlit Community Cloud (sin Spark).

```bash
git init && git add . && git commit -m "BigData Sentinel para CACTRI"
git branch -M main && git remote add origin https://github.com/TU_USUARIO/bigdata-sentinel-cactri.git
git push -u origin main
```
