"""Fórmulas de servicios y tecnologías (plantilla NT_RCV): función única calcular_servicio.

Los mismos casos se usan como referencia para la réplica del frontend
(frontend/src/utils/calculoServicio.js).
"""
import pytest

from app.services.calculo_servicio import (calcular_servicio, frecuencias, frecuencias_referencia,
                                           periodicidad_valida)


@pytest.mark.parametrize("gpc, periodo, h, i", [
    ("ANUAL", 12, 1, 1 / 12),
    ("ANUAL", 6, 1, 1 / 6),              # una vez en el período, aunque sea de 6 meses (no se prorratea)
    ("SEMESTRAL", 12, 2, 1 / 6),
    ("TRIMESTRAL", 12, 4, 1 / 3),
    ("TRIMESTRAL", 6, 2, 1 / 3),
    ("MENSUAL", 12, 12, 1),
    ("MENSUAL", 3, 3, 1),
    ("BIENAL", 12, 0.5, 1 / 24),
    (" trimestral ", 12, 4, 1 / 3),      # sin distinguir mayúsculas ni espacios
    ("OTRA COSA", 8, 1, 1 / 8),          # periodicidad desconocida → como ANUAL
])
def test_frecuencias(gpc, periodo, h, i):
    fa, fm = frecuencias(gpc, periodo)
    assert fa == pytest.approx(h) and fm == pytest.approx(i)


def test_frecuencias_referencia_igual_al_catalogo_actual():
    """El catálogo guarda las frecuencias para 12 meses (anual 4 / mensual 0,333333 en TRIMESTRAL)."""
    assert frecuencias_referencia("ANUAL") == (1.0, 0.083333)
    assert frecuencias_referencia("SEMESTRAL") == (2.0, 0.166667)
    assert frecuencias_referencia("TRIMESTRAL") == (4.0, 0.333333)
    assert frecuencias_referencia("BIENAL") == (0.5, 0.041667)
    assert frecuencias_referencia("MENSUAL") == (12.0, 1.0)


def test_ejemplo_plantilla_trimestral():
    """Fila 28 de la plantilla: DM 1y2, 890301, TRIMESTRAL, C=1, tarifa 20.000, población 7, P=12."""
    r = calcular_servicio(12, "TRIMESTRAL", 7, 20000, 1)
    assert r["frec_anual"] == 4 and r["frec_mensual"] == pytest.approx(0.333333)
    assert r["cumplimiento_anual"] == 28                  # K = 7 × 4 × 100 %
    assert r["cumplimiento_mensual"] == pytest.approx(2.3333)   # L = 7 × 1/3
    assert r["costo_total"] == 46667                      # N = 20.000 × 2,3333… × 1 (mensual)
    assert r["valor_periodo"] == 560000                   # N × 12 = 20.000 × 7 × 4


def test_servicios_habilitados_multiplica_el_costo():
    # población 12 → cumplimiento mensual exacto (1): sin efecto del redondeo a pesos
    uno = calcular_servicio(12, "ANUAL", 12, 1000, 1)
    dos = calcular_servicio(12, "ANUAL", 12, 1000, 2)
    assert dos["costo_total"] == 2 * uno["costo_total"] and dos["valor_periodo"] == 2 * uno["valor_periodo"]


def test_porcentaje_solo_afecta_cumplimiento_anual():
    r = calcular_servicio(12, "TRIMESTRAL", 10, 1000, 1, pct_cumplimiento=80)
    assert r["cumplimiento_anual"] == 32                  # 10 × 4 × 80 %
    assert r["costo_total"] == calcular_servicio(12, "TRIMESTRAL", 10, 1000, 1)["costo_total"]


@pytest.mark.parametrize("periodo", [0, None, -3])
def test_periodo_invalido_no_divide_por_cero(periodo):
    r = calcular_servicio(periodo, "ANUAL", 5, 1000)
    assert r["periodo"] == 1 and r["frec_anual"] == 1 and r["frec_mensual"] == 1


@pytest.mark.parametrize("poblacion", [0, None, -4])
def test_poblacion_cero_da_cero(poblacion):
    r = calcular_servicio(12, "MENSUAL", poblacion, 50000, 1)
    assert r["cumplimiento_anual"] == r["cumplimiento_mensual"] == r["costo_total"] == r["valor_periodo"] == 0


def test_anual_con_periodo_corto_no_se_prorratea():
    """ANUAL en 11 meses: una actividad completa (antes SONTEC calculaba 11/12)."""
    assert calcular_servicio(11, "ANUAL", 12, 10000)["valor_periodo"] == 120000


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
    from app.services.calculo_servicio import es_unica_vez, frecuencias, periodicidad_valida
    assert periodicidad_valida(gpc) and es_unica_vez(gpc)
    h, i = frecuencias(gpc, periodo)
    assert h == 1 and i == pytest.approx(1 / periodo)


@pytest.mark.parametrize("gpc", ["A LOS MESES", "CADA RATO", "A LOS 3"])
def test_textos_no_validos_de_periodicidad(gpc):
    from app.services.calculo_servicio import periodicidad_valida
    assert not periodicidad_valida(gpc)
