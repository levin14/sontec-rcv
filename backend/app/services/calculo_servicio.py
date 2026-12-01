"""Cálculo ÚNICO de un servicio/tecnología de la Nota Técnica (fórmulas de la plantilla NT_RCV).

TODO el backend usa estas funciones (Nueva NT, Concertación, catálogo «Modificar Tecnologías»,
detalle y Excel): la fórmula vive solo aquí. El frontend usa la réplica exacta en
frontend/src/utils/calculoServicio.js (mismas reglas y mismos redondeos; las pruebas de
tests/test_calculo_servicio.py fijan los valores esperados de ambas).

Sea P = PERIODO (meses a contratar de la NT, 1 a 12). Por cada servicio (columnas de NT_RCV):
  C  SERVICIOS HABILITADOS     factor del servicio (ej. 1)
  G  FRECUENCIA SEGÚN GPC      periodicidad: ANUAL, SEMESTRAL, TRIMESTRAL, MENSUAL, BIENAL…
  H  FRECUENCIA ANUAL          = P / meses del ciclo   (ANUAL → P / P = 1)
  I  FRECUENCIA MENSUAL        = H / P
  J  POBLACION                 población esperada (según patología y estadio)
  K  CUMPLIMIENTO ANUAL        = J × H × %   (% configurable, por defecto 100 %)
  L  CUMPLIMIENTO MENSUAL      = J × I
  M  TARIFA                    precio unitario
  N  COSTO TOTAL               = M × L × C            (Excel: =M28*L28*C28)
TOTAL de servicios de la NT = Σ N de todas las filas    (Excel: =SUM(N28:N…)); SIN multiplicar por P.

Medicamentos (mismas columnas que la plantilla, bloque de medicamentos):
  H  FRECUENCIA MENSUAL · I POBLACION · L COSTO UNITARIO
  J  TOTAL MEDICAMENTOS MENSUAL = H × I       K TOTAL MEDICAMENTOS ANUAL = J × P
  M  COSTO MENSUAL              = J × L       N COSTO ANUAL              = K × L
TOTAL de medicamentos de la NT = Σ M (Excel: =SUM(M…)).   VALOR NT = Σ N servicios + Σ M medicamentos.
"""
from __future__ import annotations

import math
import re
import unicodedata

# Meses que dura el ciclo de cada periodicidad. ANUAL = el período completo (H = P / P = 1:
# una vez en el contrato, aunque dure menos de 12 meses, como en la plantilla).
CICLO_MESES = {
    "MENSUAL": 1,
    "BIMESTRAL": 2,
    "TRIMESTRAL": 3,
    "CUATRIMESTRAL": 4,
    "SEMESTRAL": 6,
    "ANUAL": None,
    "BIENAL": 24,
    # ÚNICA VEZ: actividad que se hace una sola vez en el período (H = 1, igual que ANUAL).
    # Incluye los controles de seguimiento del catálogo escritos como «A LOS 3 MESES DE LA
    # PRIMERA», «A LOS 2 MESES DE LA SEGUNDA»… (se guardan con su texto original).
    "UNICA VEZ": None,
}
PERIODICIDADES = list(CICLO_MESES)            # opciones del formulario «Nuevo servicio»
PERIODO_REFERENCIA = 12                       # frecuencias de referencia que guarda el catálogo
PCT_CUMPLIMIENTO_ANUAL = 100.0                # % del cumplimiento anual esperado (parámetro)

# Redondeos (iguales en el frontend)
DEC_FRECUENCIA = 6        # columnas NUMERIC de frecuencias (frec_anual_cache / frec_mensual_cache)
DEC_CUMPLIMIENTO = 4


def redondear(valor: float, decimales: int = 0):
    """Redondeo «hacia arriba en ,5» igual que Math.round de JavaScript (el round() de Python
    redondea ,5 al par). Así backend y frontend dan exactamente el mismo valor."""
    f = 10 ** decimales
    r = math.floor(valor * f + 0.5) / f
    return int(r) if decimales == 0 else r


def normalizar_periodicidad(valor) -> str:
    """« trimestral » → «TRIMESTRAL»; «Única  vez» → «UNICA VEZ» (sin tildes ni espacios sobrantes)."""
    t = unicodedata.normalize("NFD", " ".join(str(valor or "").split()).upper())
    return "".join(c for c in t if unicodedata.category(c) != "Mn")


def es_unica_vez(valor) -> bool:
    """«ÚNICA VEZ» o un control de seguimiento «A LOS n MESES DE …» (una vez en el período)."""
    n = normalizar_periodicidad(valor)
    return n == "UNICA VEZ" or re.fullmatch(r"A LOS \d+ MESES? .+", n) is not None


def periodicidad_valida(valor) -> bool:
    return normalizar_periodicidad(valor) in CICLO_MESES or es_unica_vez(valor)


def frecuencias(periodicidad, periodo) -> tuple[float, float]:
    """(H, I) = (frecuencia anual, frecuencia mensual) para el período de la NT.
    · Período ≤ 0 o vacío → se usa 1 (nunca se divide por cero).
    · ANUAL, ÚNICA VEZ («A LOS n MESES DE …») o periodicidad desconocida → H = 1 (una vez en el período)."""
    p = max(1, int(periodo or 0))
    ciclo = CICLO_MESES.get(normalizar_periodicidad(periodicidad))
    h = 1.0 if ciclo is None else p / ciclo
    return h, h / p


def frecuencias_referencia(periodicidad) -> tuple[float, float]:
    """Frecuencias que guarda el catálogo (período de referencia de 12 meses), redondeadas."""
    h, i = frecuencias(periodicidad, PERIODO_REFERENCIA)
    return redondear(h, DEC_FRECUENCIA), redondear(i, DEC_FRECUENCIA)


def calcular_servicio(periodo, periodicidad, poblacion, tarifa, servicios_habilitados=1,
                      pct_cumplimiento=PCT_CUMPLIMIENTO_ANUAL) -> dict:
    """Calcula un servicio con las fórmulas de la plantilla, en orden de dependencia:
    PERIODO → FREC. ANUAL → FREC. MENSUAL → (POBLACION) → CUMPL. ANUAL → CUMPL. MENSUAL → COSTO TOTAL.
    Valores negativos o vacíos se toman como 0 (población 0 → cumplimientos y costo en 0).
    Devuelve: frec_anual (H), frec_mensual (I), cumplimiento_anual (K), cumplimiento_mensual (L) y
    costo_total (N = M × L × C, en pesos enteros). Lo que suma al valor de la NT es N (como el Excel).
    Las columnas mostradas se redondean, pero N se calcula con L SIN redondear (como Excel)."""
    p = max(1, int(periodo or 0))
    j = max(0.0, float(poblacion or 0))
    m = max(0.0, float(tarifa or 0))
    c = max(0.0, float(servicios_habilitados if servicios_habilitados is not None else 1))
    pct = max(0.0, float(pct_cumplimiento if pct_cumplimiento is not None else PCT_CUMPLIMIENTO_ANUAL))
    h, i = frecuencias(periodicidad, p)
    k = j * h * pct / 100
    l_ = j * i
    return {
        "periodo": p,
        "frec_anual": redondear(h, DEC_FRECUENCIA),
        "frec_mensual": redondear(i, DEC_FRECUENCIA),
        "cumplimiento_anual": redondear(k, DEC_CUMPLIMIENTO),
        "cumplimiento_mensual": redondear(l_, DEC_CUMPLIMIENTO),
        "costo_total": redondear(m * l_ * c),                 # N = M × L × C (Excel =M*L*C)
    }


def calcular_medicamento(poblacion, frec_mensual, costo_unitario, periodo=12) -> dict:
    """Medicamento con las fórmulas de la plantilla (bloque de medicamentos de NT_RCV):
    J = H × I (total mensual), K = J × P, M = J × L (COSTO MENSUAL), N = K × L.
    Lo que suma al valor de la NT es M (Excel: =SUM(M…)). Negativos o vacíos → 0."""
    p = max(1, int(periodo or 0))
    i = max(0.0, float(poblacion or 0))
    h = max(0.0, float(frec_mensual or 0))
    l_ = max(0.0, float(costo_unitario or 0))
    j = h * i
    return {
        "total_mensual": redondear(j, DEC_CUMPLIMIENTO),          # J
        "total_periodo": redondear(j * p, DEC_CUMPLIMIENTO),      # K
        "costo_mensual": redondear(j * l_),                       # M (suma al valor de la NT)
        "costo_periodo": redondear(j * p * l_),                   # N
    }
