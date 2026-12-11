"""Fórmulas de la Plantilla_Nota_Tecnica_2027_V2 (hoja NT_RCV): función única calcular_servicio.

Los mismos casos se usan como referencia para la réplica del frontend
(frontend/src/utils/calculoServicio.js).
"""
from datetime import date

import pytest

from app.services.calculo_servicio import (calcular_medicamento, calcular_servicio, frecuencia_uso, frecuencias,
                                           frecuencias_referencia, periodicidad_valida, periodo_contrato)


@pytest.mark.parametrize("gpc, periodo, k", [
    # K = MIN(P; REDONDEAR.MAS(P / divisor; 0))
    ("ANUAL", 12, 1),
    ("ANUAL", 6, 1),                     # REDONDEAR.MAS(0,5) = 1: una vez en el período
    ("ANUAL", 18, 2),                    # contrato de 18 meses → 2 veces
    ("SEMESTRAL", 12, 2),
    ("SEMESTRAL", 8, 2),                 # REDONDEAR.MAS(1,33) = 2
    ("TRIMESTRAL", 12, 4),
    ("TRIMESTRAL", 7, 3),                # REDONDEAR.MAS(2,33) = 3
    ("MENSUAL", 12, 12),
    ("MENSUAL", 3, 3),
    ("BIENAL", 12, 1),                   # REDONDEAR.MAS(0,5) = 1 (antes daba 0,5)
    ("BIENAL", 30, 2),
    ("A LOS 3 MESES DE LA PRIMERA", 12, 1),   # divisor 12, como en la V2
    ("A LOS 3 MESES  DE INICIAL", 6, 1),
    (" trimestral ", 12, 4),             # sin distinguir mayúsculas ni espacios
    ("OTRA COSA", 8, 1),                 # periodicidad desconocida → divisor 12
    ("MENSUAL", 1, 1),                   # MIN(P; …): nunca más veces que meses
])
def test_frecuencia_de_uso(gpc, periodo, k):
    assert frecuencia_uso(gpc, periodo) == k
    assert frecuencias(gpc, periodo) == (k, pytest.approx(k / periodo))


def test_frecuencias_referencia_del_catalogo():
    """El catálogo guarda K y K / 12 para 12 meses."""
    assert frecuencias_referencia("ANUAL") == (1.0, 0.083333)
    assert frecuencias_referencia("SEMESTRAL") == (2.0, 0.166667)
    assert frecuencias_referencia("TRIMESTRAL") == (4.0, 0.333333)
    assert frecuencias_referencia("BIENAL") == (1.0, 0.083333)
    assert frecuencias_referencia("MENSUAL") == (12.0, 1.0)


def test_ejemplo_fila_28_de_la_v2():
    """Fila 28 de NT_RCV V2: DM 1y2, 890301 CONSULTA DE CONTROL POR MEDICINA GENERAL, TRIMESTRAL,
    VALOR UNITARIO 18.000, población 54 (=$D$22+$E$22 de la plantilla), período 12 (01/01–31/12/2026).
    La V2 calcula K = 4, L = 216, M = 18, O = 3.888.000 (valores guardados en el .xlsx)."""
    r = calcular_servicio(12, "TRIMESTRAL", 54, 18000)
    assert (r["frecuencia_uso"], r["intervenciones_anual"], r["intervenciones_mensual"]) == (4, 216, 18)
    assert (r["valor_unitario"], r["valor_total"]) == (18000, 3888000)
    assert r["costo_total"] == r["valor_total"]           # lo que se guarda y suma al valor de la NT


def test_ejemplo_numerico_con_decimales():
    """P = 12, TRIMESTRAL, población 10, N = 18.000 → K 4, L 40, M 3,3333, O 720.000."""
    r = calcular_servicio(12, "TRIMESTRAL", 10, 18000)
    assert (r["frecuencia_uso"], r["intervenciones_anual"]) == (4, 40)
    assert r["intervenciones_mensual"] == pytest.approx(3.3333)
    assert r["valor_total"] == 720000


def test_valor_total_usa_intervenciones_anuales_no_mensuales():
    """O = N × L (anual). Antes era tarifa × cumplimiento MENSUAL × servicios habilitados."""
    r = calcular_servicio(12, "MENSUAL", 5, 1000)
    assert r["intervenciones_anual"] == 60 and r["valor_total"] == 60000


@pytest.mark.parametrize("periodo", [0, None, -3, "x"])
def test_periodo_invalido_no_divide_por_cero(periodo):
    r = calcular_servicio(periodo, "ANUAL", 5, 1000)
    assert r["periodo"] == 1 and r["frecuencia_uso"] == 1 and r["intervenciones_mensual"] == 5


@pytest.mark.parametrize("poblacion", [0, None, -4])
def test_poblacion_cero_da_cero(poblacion):
    r = calcular_servicio(12, "MENSUAL", poblacion, 50000)
    assert r["frecuencia_uso"] == 12
    assert r["intervenciones_anual"] == r["intervenciones_mensual"] == r["valor_total"] == 0


def test_valor_unitario_negativo_o_vacio_da_cero():
    assert calcular_servicio(12, "ANUAL", 10, None)["valor_total"] == 0
    assert calcular_servicio(12, "ANUAL", 10, -5)["valor_total"] == 0


def test_precision_m_con_decimales():
    """M = L / P con 4 decimales; O se calcula con L exacta (no con M redondeada)."""
    r = calcular_servicio(7, "SEMESTRAL", 3, 13500)       # K = MIN(7; ROUNDUP(7/6)) = 2 → L = 6
    assert r["intervenciones_mensual"] == pytest.approx(0.8571) and r["valor_total"] == 81000


@pytest.mark.parametrize("ini, fin, meses", [
    (date(2026, 1, 1), date(2026, 12, 31), 12),           # el de la V2 (C12:C13)
    (date(2026, 1, 15), date(2026, 7, 14), 6),
    (date(2026, 1, 1), date(2027, 6, 30), 18),            # más de 12 meses
    (date(2026, 1, 31), date(2026, 2, 28), 1),            # DATEDIF(31/01; 01/03; "M") = 1
    (date(2026, 3, 10), date(2026, 3, 20), 0),            # menos de un mes → 0 (se valida al usarlo)
    (date(2024, 2, 29), date(2025, 2, 27), 11),           # año bisiesto: 28/02/2025 < 29 → 11
])
def test_periodo_contrato_como_datedif(ini, fin, meses):
    assert periodo_contrato(ini, fin) == meses


def test_periodo_contrato_sin_fechas():
    assert periodo_contrato(None, date(2026, 1, 1)) is None and periodo_contrato(date(2026, 1, 1), None) is None


def test_medicamento_como_la_v2():
    """Bloque de medicamentos: J = H × I, K = J × P, M = J × L, N = K × L (suma al valor: N)."""
    m = calcular_medicamento(poblacion=50, frec_mensual=30, costo_unitario=28, periodo=12)
    assert m == {"total_mensual": 1500, "total_periodo": 18000, "costo_mensual": 42000, "costo_periodo": 504000}
    assert calcular_medicamento(0, 30, 28)["costo_periodo"] == 0
    assert calcular_medicamento(10, 30, 28, periodo=6)["costo_periodo"] == 10 * 30 * 6 * 28


def test_periodicidad_valida():
    assert periodicidad_valida("Semestral") and periodicidad_valida("BIENAL")
    assert not periodicidad_valida("cada rato") and not periodicidad_valida("")


def test_redondeo_igual_que_javascript():
    """,5 se redondea hacia arriba (como Math.round del frontend), no al par."""
    from app.services.calculo_servicio import redondear
    assert redondear(2.5) == 3 and redondear(833.5) == 834 and redondear(0.0000005, 6) == 0.000001


@pytest.mark.parametrize("gpc", ["ÚNICA VEZ", "unica vez", "A LOS 3 MESES DE LA PRIMERA",
                                 "A LOS 2 MESES DE LA SEGUNDA", "A LOS 3 MESES  DE INICIAL"])
@pytest.mark.parametrize("periodo", [1, 6, 12])
def test_unica_vez_cuenta_una_vez_en_el_periodo(gpc, periodo):
    from app.services.calculo_servicio import es_unica_vez
    assert periodicidad_valida(gpc) and es_unica_vez(gpc)
    assert frecuencia_uso(gpc, periodo) == 1


@pytest.mark.parametrize("gpc", ["A LOS MESES", "CADA RATO", "A LOS 3"])
def test_textos_no_validos_de_periodicidad(gpc):
    assert not periodicidad_valida(gpc)


@pytest.mark.parametrize("periodo, k, l, m, o", [
    # Fila real (NT-RCCVM-20270006): 890301 CONSULTA DE CONTROL… MEDICINA GENERAL, TRIMESTRAL, población 17,
    # valor unitario 50.000. K = MIN(P; REDONDEAR.MAS(P / 3)) → 10, 11 y 12 meses dan K = 4.
    (12, 4, 68, 5.6667, 3400000),
    (11, 4, 68, 6.1818, 3400000),        # mismo valor que 12 meses: solo cambia M (L / P)
    (7, 3, 51, 7.2857, 2550000),
    (6, 2, 34, 5.6667, 1700000),
])
def test_calcular_por_periodo_fila_trimestral(periodo, k, l, m, o):
    r = calcular_servicio(periodo, "TRIMESTRAL", 17, 50000)
    assert (r["frecuencia_uso"], r["intervenciones_anual"], r["valor_total"]) == (k, l, o)
    assert r["intervenciones_mensual"] == pytest.approx(m)


def test_con_redondeo_hacia_arriba_solo_mensual_cambia_entre_10_y_12_meses():
    """Por qué «Calcular» con 11 meses puede dar el MISMO valor que con 12: REDONDEAR.MAS(P / divisor)
    no cambia entre 10 y 12 meses salvo en las periodicidades de divisor 1 (MENSUAL)."""
    for gpc in ("ANUAL", "SEMESTRAL", "TRIMESTRAL", "BIENAL", "A LOS 3 MESES DE LA PRIMERA"):
        assert frecuencia_uso(gpc, 10) == frecuencia_uso(gpc, 11) == frecuencia_uso(gpc, 12)
    assert (frecuencia_uso("MENSUAL", 11), frecuencia_uso("MENSUAL", 12)) == (11, 12)
