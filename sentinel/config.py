"""Configuración central: dominio de la cooperativa, reglas, umbrales y pesos.

Todos los datos son simulados. Las localidades, productos y umbrales son una
propuesta académica y deben validarse con la institución antes de cualquier uso real.
"""
from __future__ import annotations

from dataclasses import dataclass

INSTITUTION = "Cooperativa de Ahorro y Crédito Abierta Trinidad R.L. (CACTRI)"

# Localidades del Beni (simuladas: ajustar a las agencias reales de la institución)
CITIES = [
    "Trinidad", "Riberalta", "Guayaramerín", "San Borja",
    "Rurrenabaque", "Santa Ana del Yacuma", "San Ignacio de Moxos", "Magdalena",
]
CITY_WEIGHTS = [0.50, 0.14, 0.10, 0.08, 0.05, 0.05, 0.05, 0.03]

# Canales de atención
METHODS = ["Ventanilla", "QR", "Transferencia", "Tarjeta"]
METHOD_WEIGHTS = [0.42, 0.30, 0.18, 0.10]

# Productos de CACTRI (cuota de cuentas, actividad relativa y monto mediano en Bs)
PRODUCTS = [
    "Caja de ahorro", "Microcaja", "Ahorro infantil",
    "Microcrédito", "Banca comunal", "Crédito de vivienda", "Crédito de consumo",
]
PRODUCT_SHARE = [0.38, 0.14, 0.10, 0.22, 0.08, 0.04, 0.04]
PRODUCT_ACTIVITY = [1.2, 2.0, 0.3, 0.4, 0.4, 0.2, 0.2]
PRODUCT_MEDIAN = [250.0, 40.0, 35.0, 600.0, 350.0, 1500.0, 500.0]
CHILD_PRODUCT = "Ahorro infantil"
SAVINGS_PRODUCTS = ["Caja de ahorro", "Microcaja", "Ahorro infantil"]

TX_TYPES = ["Depósito", "Retiro", "Pago de cuota"]

# Banderas de reglas y su etiqueta legible
RULES = {
    "flag_amount": "Monto inusual",
    "flag_burst": "Ráfaga de operaciones",
    "flag_dup": "Operación repetida",
    "flag_geo": "Cambio de localidad imposible",
    "flag_split": "Depósitos fraccionados",
    "flag_dormant": "Cuenta dormida que despierta",
    "flag_child": "Retiro atípico en ahorro infantil",
    "flag_ml": "Anomalía estadística (ML)",
}

LEVELS = ["Alto", "Medio", "Bajo"]
LEVEL_COLORS = {"Alto": "#ff5470", "Medio": "#ffb84d", "Bajo": "#5eb1ff"}


@dataclass(frozen=True)
class RuleConfig:
    """Umbrales y pesos de las reglas. Los valores por defecto son referenciales."""

    # --- Monto inusual ---
    z_threshold: float = 4.0       # desviaciones (escala log) sobre el monto habitual del socio
    min_amount: float = 800.0      # monto mínimo (Bs) para considerar "monto inusual"
    std_floor: float = 0.25
    # --- Ráfaga ---
    burst_count: int = 5
    burst_window_s: int = 60
    # --- Repetida ---
    dup_window_s: int = 300
    # --- Cambio de localidad ---
    geo_window_s: int = 1800
    # --- Depósitos fraccionados ---
    split_threshold: float = 5000.0   # umbral INTERNO de revisión (Bs); definirlo con cumplimiento
    split_band: float = 0.70          # se vigila el tramo [70 % del umbral, umbral)
    split_count: int = 3
    split_window_s: int = 3 * 86400
    # --- Cuenta dormida ---
    dormant_days: int = 60
    dormant_min_amount: float = 2000.0
    # --- Ahorro infantil ---
    child_limit: float = 500.0
    # --- ML ---
    ml_contamination: float = 0.001

    # --- Pesos de puntaje (0-100) ---
    w_amount: float = 45.0
    w_amount_extra_max: float = 25.0
    w_burst: float = 35.0
    w_dup: float = 25.0
    w_geo: float = 40.0
    w_split: float = 40.0
    w_dormant: float = 35.0
    w_child: float = 40.0
    w_ml: float = 20.0

    # --- Cortes de nivel ---
    high_cut: int = 60
    medium_cut: int = 35
