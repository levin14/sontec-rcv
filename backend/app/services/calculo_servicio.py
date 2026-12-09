"""Cálculo ÚNICO de un servicio/tecnología de la Nota Técnica (Plantilla_Nota_Tecnica_2027_V2, hoja NT_RCV).

TODO el backend usa estas funciones (Nueva NT, Editar NT, Concertación, catálogo «Modificar
Tecnologías», detalle y Excel): la fórmula vive solo aquí. El frontend usa la réplica exacta en
frontend/src/utils/calculoServicio.js (mismas reglas y mismos redondeos; las pruebas de
tests/test_calculo_servicio.py fijan los valores esperados).

PERIODO (C14 de la V2) = DATEDIF(fecha inicio; fecha fin + 1; "M") → periodo_contrato(). Sin fechas de
contrato se usa el período de la NT (periodo_meses). Siempre ≥ 1 (nunca se divide por cero).

Columnas de servicios de la V2 (fila 27) y sus fórmulas, sea P = PERIODO:
  A PATOLOGIA · B ESTADIO · C SERVICIOS HABILITADOS · D SEXO · E AGRUPADOR · F DESCRIPCIÓN DEL AGRUPADOR
  G CÓDIGO CUPS · H DESCRIPCIÓN DEL SERVICIO
  I  POBLACION SUSCEPTIBLE            población esperada del servicio
  J  PERIODICIDAD                     ANUAL, SEMESTRAL, TRIMESTRAL, MENSUAL, BIENAL, «A LOS n MESES…»
  K  FRECUENCIA DE USO                = MIN(P; REDONDEAR.MAS(P / divisor; 0))
                                        divisor: MENSUAL 1, TRIMESTRAL 3, SEMESTRAL 6, ANUAL 12, BIENAL 24,
                                        «A LOS n MESES DE …» 12 (además BIMESTRAL 2 y CUATRIMESTRAL 4)
  L  N° INTERVENCIONES ANUAL          = K × I
  M  N° INTERVENCIONES MENSUAL        = L / P
  N  VALOR UNITARIO                   tarifa del catálogo por CUPS (ajustable en Concertación)
  O  VALOR TOTAL                      = N × L
Total de servicios (O592) = Σ O.

Medicamentos (bloque de la V2: encabezados en la fila 594, datos desde la 595), en este orden:
  A CODIGO CUMS · B CODIGO ATC · C PRINCIPIO ACTIVO · D FORMA FARMACEUTICA · E CONCENTRACION
  F VIAS DE ADMINISTRACION · G FRECUENCIA DIARIA · H FRECUENCIA MENSUAL · I POBLACION
  J TOTAL MEDICAMENTOS MENSUAL = H × I       K TOTAL MEDICAMENTOS ANUAL (período) = J × P ($C$14)
  L COSTO UNITARIO
  M COSTO MENSUAL              = J × L       N COSTO ANUAL (período)              = K × L
  Ninguna de estas fórmulas redondea (el costo unitario puede traer decimales).
Total de medicamentos (N687) = Σ N, redondeado a pesos UNA sola vez → total_medicamentos().

VALOR CONTRATADO (C15) = Σ O servicios + Σ N medicamentos.
"""
from __future__ import annotations

import math
import re
import unicodedata
from datetime import date, timedelta

# Divisor (meses) de cada periodicidad en FRECUENCIA DE USO = MIN(P; REDONDEAR.MAS(P / divisor)).
# Los de la V2 son ANUAL 12, SEMESTRAL 6, MENSUAL 1, TRIMESTRAL 3, BIENAL 24 y los controles
# «A LOS n MESES DE …» 12. BIMESTRAL y CUATRIMESTRAL siguen la misma regla (meses del ciclo).
DIVISOR_MESES = {
    "MENSUAL": 1,
    "BIMESTRAL": 2,
    "TRIMESTRAL": 3,
    "CUATRIMESTRAL": 4,
    "SEMESTRAL": 6,
    "ANUAL": 12,
    "BIENAL": 24,
    # ÚNICA VEZ y los controles de seguimiento «A LOS 3 MESES DE LA PRIMERA», «A LOS 2 MESES DE LA
    # SEGUNDA»… (se guardan con su texto original): divisor 12, como en la V2.
    "UNICA VEZ": 12,
}
DIVISOR_POR_DEFECTO = 12          # periodicidad no reconocida → como ANUAL (una vez al año)
PERIODICIDADES = list(DIVISOR_MESES)          # opciones del formulario «Nuevo servicio»
PERIODO_REFERENCIA = 12                       # frecuencias de referencia que guarda el catálogo
SEXOS = ("AMBOS", "FEMENINO", "MASCULINO")    # columna D (SEXO) del catálogo de servicios

# Redondeos (iguales en el frontend)
DEC_FRECUENCIA = 6        # columnas NUMERIC de frecuencias (frec_anual_cache / frec_mensual_cache)
DEC_INTERVENCIONES = 4    # L y M (M puede tener decimales: L / P)
DEC_MEDICAMENTO = 4       # J, K, M y N de medicamentos: SIN redondear a pesos (como Excel); 4 decimales
                          # solo para quitar el ruido de la coma flotante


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
    """«ÚNICA VEZ» o un control de seguimiento «A LOS n MESES DE …» (divisor 12, como en la V2)."""
    n = normalizar_periodicidad(valor)
    return n == "UNICA VEZ" or re.fullmatch(r"A LOS \d+ MESES? .+", n) is not None


def periodicidad_valida(valor) -> bool:
    return normalizar_periodicidad(valor) in DIVISOR_MESES or es_unica_vez(valor)


def divisor_periodicidad(periodicidad) -> int:
    """Meses del divisor de la periodicidad (12 si no se reconoce: «A LOS n MESES…», ANUAL…)."""
    return DIVISOR_MESES.get(normalizar_periodicidad(periodicidad), DIVISOR_POR_DEFECTO)


def periodo_valido(periodo) -> int:
    """PERIODO en meses, entero ≥ 1 (vacío, 0 o negativo → 1: nunca se divide por cero)."""
    try:
        return max(1, int(periodo or 0))
    except (TypeError, ValueError):
        return 1


def periodo_contrato(fecha_inicio: date | None, fecha_fin: date | None) -> int | None:
    """PERIODO de la V2: =DATEDIF(inicio; fin + 1; "M") (meses completos entre el inicio y el día
    siguiente al fin). Ej.: 01/01/2026 – 31/12/2026 → 12; 15/01/2026 – 14/07/2026 → 6.
    Sin alguna de las fechas → None (se usa el período de la NT). Puede dar 0 si el contrato dura
    menos de un mes: quien lo use debe validarlo (PERIODO > 0)."""
    if not fecha_inicio or not fecha_fin:
        return None
    fin = fecha_fin + timedelta(days=1)
    meses = (fin.year - fecha_inicio.year) * 12 + (fin.month - fecha_inicio.month)
    if fin.day < fecha_inicio.day:          # el último mes no está completo
        meses -= 1
    return max(0, meses)


def frecuencia_uso(periodicidad, periodo) -> int:
    """K = MIN(P; REDONDEAR.MAS(P / divisor; 0)). Entero exacto (sin errores de coma flotante)."""
    p = periodo_valido(periodo)
    d = divisor_periodicidad(periodicidad)
    return min(p, -(-p // d))               # -(-a // b) = techo de a / b en enteros


def frecuencias(periodicidad, periodo) -> tuple[int, float]:
    """(K, K / P): frecuencia de uso en el período y su equivalente mensual (lo que se guarda en
    frec_anual_cache / frec_mensual_cache y usa Seguimiento: programado del mes = población × K / P)."""
    p = periodo_valido(periodo)
    k = frecuencia_uso(periodicidad, p)
    return k, k / p


def frecuencias_referencia(periodicidad) -> tuple[float, float]:
    """Frecuencias que guarda el catálogo (período de referencia de 12 meses), redondeadas."""
    k, km = frecuencias(periodicidad, PERIODO_REFERENCIA)
    return float(k), redondear(km, DEC_FRECUENCIA)


def _no_negativo(valor) -> float:
    try:
        return max(0.0, float(valor or 0))
    except (TypeError, ValueError):
        return 0.0


def calcular_servicio(periodo, periodicidad, poblacion, valor_unitario) -> dict:
    """Calcula una fila de servicios con las fórmulas de la V2, en orden de dependencia:
    PERIODO → K FRECUENCIA DE USO → L INTERVENCIONES ANUAL → M INTERVENCIONES MENSUAL → O VALOR TOTAL.
    Población o valor unitario vacíos o negativos → 0 (población 0 → L, M y O en 0).
    O se calcula con L SIN redondear (como Excel) y se entrega en pesos enteros.
    Devuelve también frec_anual (= K), frec_mensual (= K / P) y costo_total (= O) para la BD."""
    p = periodo_valido(periodo)
    i = _no_negativo(poblacion)
    n = _no_negativo(valor_unitario)
    k = frecuencia_uso(periodicidad, p)
    l_ = k * i
    m = l_ / p
    o = redondear(n * l_)
    return {
        "periodo": p,
        "frecuencia_uso": k,                                        # K
        "intervenciones_anual": redondear(l_, DEC_INTERVENCIONES),  # L
        "intervenciones_mensual": redondear(m, DEC_INTERVENCIONES), # M
        "valor_unitario": redondear(n),                             # N
        "valor_total": o,                                           # O = N × L
        # Columnas de la BD (nt_cv_servicios_nt): frec_anual_cache, frec_mensual_cache, costo_total
        "frec_anual": k,
        "frec_mensual": redondear(k / p, DEC_FRECUENCIA),
        "costo_total": o,
    }


def calcular_medicamento(poblacion, frec_mensual, costo_unitario, periodo=12) -> dict:
    """Medicamento con las fórmulas de la V2 (bloque de medicamentos de NT_RCV), en orden de dependencia:
    J = H × I (total mensual), K = J × P (total del período), M = J × L (costo mensual),
    N = K × L (costo del período). Lo que suma al VALOR CONTRATADO es N (=SUM(N…), N687).
    Como en la plantilla, NO se redondea por fila (M y N conservan los decimales del costo unitario);
    el total se redondea a pesos una sola vez con total_medicamentos(). Negativos o vacíos → 0.
    Es la ÚNICA fórmula de medicamentos: la usan el detalle de la NT, los totales (Resumen NT,
    Concertación) y el Excel descargado; el frontend tiene la réplica exacta (calculoServicio.js)."""
    p = periodo_valido(periodo)
    i = _no_negativo(poblacion)
    h = _no_negativo(frec_mensual)
    l_ = _no_negativo(costo_unitario)
    j = h * i
    k = j * p
    return {
        "total_mensual": redondear(j, DEC_MEDICAMENTO),             # J = H × I
        "total_periodo": redondear(k, DEC_MEDICAMENTO),             # K = J × P
        "costo_mensual": redondear(j * l_, DEC_MEDICAMENTO),        # M = J × L
        "costo_periodo": redondear(k * l_, DEC_MEDICAMENTO),        # N = K × L (suma al valor de la NT)
    }


def total_medicamentos(costos_periodo) -> int:
    """Σ N (=SUM(N595:N685) de la V2, N687) redondeado a pesos UNA sola vez: el total de medicamentos
    que suma al valor de la NT."""
    return redondear(sum(float(c or 0) for c in costos_periodo))


def a_numero(valor):
    """Valor NUMERIC de la BD (Decimal) → int si no tiene decimales o float si los tiene, para el
    JSON de la API y el snapshot de la versión enviada (vacío → None)."""
    if valor is None:
        return None
    f = float(valor)
    return int(f) if f.is_integer() else f
