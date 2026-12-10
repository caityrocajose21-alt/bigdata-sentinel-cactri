# Propuesta: BigData Sentinel aplicado a CACTRI R.L.

## 1. Contexto
La Cooperativa de Ahorro y Crédito Abierta Trinidad R.L. (CACTRI) es una institución financiera supervisada por la ASFI, en el Beni. Fue fundada el 20 de julio de 1963 con el apoyo de la Iglesia Católica por 134 socios fundadores. Su enfoque es la cultura del ahorro, la inclusión financiera y el crédito prudente con atención cercana. Ofrece cajas de ahorro, microcaja, ahorro infantil, microcréditos (incluida banca comunal), crédito de vivienda y crédito de consumo.

## 2. Problema
Una cooperativa con equipos pequeños no puede revisar manualmente todas sus operaciones. Necesita priorizar las que se alejan del comportamiento habitual de cada socio, con una explicación clara para decidir rápido.

## 3. Solución
Una plataforma web que analiza un gran volumen de operaciones, calcula el perfil de cada socio y aplica reglas que generan alertas con nivel de riesgo (Alto, Medio, Bajo) y un motivo en lenguaje claro. Un dashboard permite filtrar alertas, ver el historial del socio y simular operaciones en vivo.

## 4. Reglas propuestas
| Regla | Situación que detecta |
|---|---|
| Monto inusual | Retiro de Bs 45.000 en una caja de ahorro cuyo movimiento habitual es de Bs 50 a Bs 500 |
| Ráfaga | Muchas operaciones en pocos segundos |
| Operación repetida | El mismo pago registrado dos veces en minutos |
| Cambio de localidad | Operaciones en Trinidad y Riberalta con minutos de diferencia |
| Depósitos fraccionados | Varios depósitos justo debajo de un umbral interno en pocos días |
| Cuenta dormida | Una cuenta sin movimientos por meses recibe de pronto un monto alto |
| Ahorro infantil | Retiro alto en la cuenta de un menor |

Fase 2 (requiere datos adicionales): prepago atípico, desembolso retirado al instante, ingreso incoherente, pagos de terceros en banca comunal y estacionalidad agropecuaria.

## 5. Tecnologías
Python, Pandas y NumPy para el análisis, PySpark para procesamiento masivo, Scikit-learn (Isolation Forest, opcional), Streamlit y Plotly para el dashboard, GitHub para el repositorio.

## 6. Flujo operativo del piloto
1. Cada día, el sistema central entrega las operaciones (archivo anonimizado, con código de socio).
2. Se procesan contra el perfil histórico de cada socio y se generan alertas con nivel y motivo.
3. Las alertas de nivel Alto y Medio pasan a una **bandeja de casos**.
4. El **analista** toma el caso, revisa el historial del socio y lo descarta, lo deja en observación o lo escala con un comentario.
5. El **oficial de cumplimiento** cierra los casos escalados con o sin hallazgos, o los devuelve al analista.
6. **Gerencia** recibe un resumen diario con alertas, casos pendientes, tasa de descarte y casos con hallazgos.
7. Cada cambio queda en una **bitácora de auditoría**: quién, cuándo, qué y por qué.

## 7. Plan de implementación
1. Alcance y permisos con gerencia, riesgos y cumplimiento.
2. Exportar datos anonimizados (código de socio, sin nombres ni cédulas).
3. Adaptar el modelo a las tablas del sistema central.
4. Calibrar umbrales con la experiencia de la cooperativa y la normativa aplicable.
5. Modo sombra de varios meses: el sistema alerta pero no actúa; se miden falsas alarmas.
6. Flujo de revisión: alerta, analista, decisión. Siempre decide una persona.
7. Despliegue en servidor propio de la institución.

## 8. Demostración en la feria
Con datos 100 % simulados: panel con 1.000.000 de operaciones, procesamiento con Spark, revisión de alertas y simulación de un retiro de Bs 45.000 que genera una alerta de riesgo alto con su motivo. Un analista escala un caso, cumplimiento lo cierra, la bitácora lo registra y un botón simula un día nuevo con casos nuevos. Se cierra con una operación normal que no alerta y el resumen diario de gerencia.

## 9. Limitaciones y ética
- Datos simulados; no se usa información real de socios.
- Las alertas indican anomalías, no fraude ni lavado confirmado.
- Los umbrales son referenciales y deben validarse con la institución.
- El sistema apoya la decisión humana; no la reemplaza.
- Los roles y las decisiones históricas de la demostración son simulados; no hay autenticación real.
- Para usar el nombre y la marca de CACTRI en público conviene contar con su autorización.
