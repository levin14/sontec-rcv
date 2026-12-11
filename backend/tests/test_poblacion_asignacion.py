"""Población pendiente por asignar vs asignada (user_asignado) en Consulta Población,
Gráficas de población y el resumen de «Nueva Nota Técnica RCV».

Regla: pendiente = user_asignado NULL o vacío; asignada = con Código NT; pendiente + asignada = total.
"""
import pytest
from sqlalchemy import text

from app.repositories.admin_repository import AdminRepository
from tests.conftest import assert_estandar

COD_QA = "QA-ASIG-0001"      # código de habilitación ficticio: solo existe dentro de la prueba


@pytest.fixture
def poblacion_qa(db, admin):
    """3 registros de un prestador ficticio: 2 pendientes ('' y NULL) y 1 asignado a una NT de 2027."""
    id_carga = AdminRepository(db).crear_carga("POB_SUCEPTIBLE", "qa.xlsx", admin["id"])
    for ident, ua in (("QAZ1", None), ("QAZ2", ""), ("QAZ3", "NT-RCCVM-20279999")):
        db.execute(text("""INSERT INTO base_pob_suceptible (id_carga, identificacion, cod_habilitacion,
                                                           regimen, user_asignado)
                           VALUES (:c, :i, :cod, 'Subsidiado', :ua)"""),
                   {"c": id_carga, "i": ident, "cod": COD_QA, "ua": ua})
    return COD_QA


def _get(client, h, ruta, **params):
    return assert_estandar(client.get(ruta, headers=h, params=params), 200)["data"]


def test_consulta_devuelve_conteos_que_suman_el_total(client, h_admin, poblacion_qa):
    d = _get(client, h_admin, "/api/poblacion/consulta", cod=poblacion_qa, estado="todos")
    assert d["conteos"] == {"total": 3, "pendiente": 2, "asignada": 1}
    # El filtro de estado cambia el listado, pero no los indicadores
    pend = _get(client, h_admin, "/api/poblacion/consulta", cod=poblacion_qa, estado="pendiente")
    asig = _get(client, h_admin, "/api/poblacion/consulta", cod=poblacion_qa, estado="asignada")
    assert pend["total"] == 2 and asig["total"] == 1
    assert pend["conteos"] == asig["conteos"] == d["conteos"]
    assert {r["user_asignado"] for r in asig["data"]} == {"NT-RCCVM-20279999"}


def test_consulta_conteos_respetan_el_anio(client, h_admin, poblacion_qa):
    """Con año: la asignada cuenta solo si su Código NT es de ese año; la pendiente, siempre."""
    d27 = _get(client, h_admin, "/api/poblacion/consulta", cod=poblacion_qa, anio=2027)["conteos"]
    d28 = _get(client, h_admin, "/api/poblacion/consulta", cod=poblacion_qa, anio=2028)["conteos"]
    assert d27 == {"total": 3, "pendiente": 2, "asignada": 1}
    assert d28 == {"total": 2, "pendiente": 2, "asignada": 0}


def test_graficas_totales_y_prestador_pendiente(client, h_admin, poblacion_qa):
    d = _get(client, h_admin, "/api/poblacion/graficas", cod=poblacion_qa)
    assert d["totales"] == {"total": 3, "asignada": 1, "pendiente": 2}
    assert [(p["cod"], p["pendiente"], p["asignada"], p["n"]) for p in d["por_prestador_pendiente"]] == [(COD_QA, 2, 1, 3)]
    assert "por_municipio" not in d          # se reemplazó por el drill-down de /graficas/geo
    # Año sin NT asignadas: solo la pendiente
    assert _get(client, h_admin, "/api/poblacion/graficas", cod=poblacion_qa, anio=2028)["totales"] == \
        {"total": 2, "asignada": 0, "pendiente": 2}


def test_resumen_nueva_nt_cuadra_con_el_conteo_general(client, db, h_admin):
    """La suma de la población por prestador (tabla de Nueva NT) cuadra con el conteo general
    cuando toda la población pertenece a prestadores registrados."""
    general = _get(client, h_admin, "/api/poblacion/conteos")
    assert general["pendiente"] + general["asignada"] == general["total"]
    filas = _get(client, h_admin, "/api/notas/prestadores")
    total = sum(v["total"] for p in filas for v in (p.get("poblacion") or {}).values())
    asignada = sum(v["asignada"] for p in filas for v in (p.get("poblacion") or {}).values())
    huerfanos = db.execute(text("""SELECT COUNT(*) FROM base_pob_suceptible b WHERE NOT EXISTS (
        SELECT 1 FROM prestadores p WHERE TRIM(p.codigo_habilitacion) = TRIM(b.cod_habilitacion))""")).scalar()
    if huerfanos:
        pytest.skip(f"{huerfanos} registro(s) de población sin prestador registrado")
    assert (total, asignada) == (general["total"], general["asignada"])


# ───────────────────── Drill-down geográfico (departamento → municipio) ─────────────────────
@pytest.fixture
def poblacion_geo(db, admin):
    """Prestador ficticio con población escrita de formas distintas ('Nariño' / 'NARIÑO',
    'Túquerres' / 'TUQUERRES') en 2 municipios de NARIÑO y 1 de CALDAS; 1 registro asignado."""
    id_carga = AdminRepository(db).crear_carga("POB_SUCEPTIBLE", "qa_geo.xlsx", admin["id"])
    filas = [("QAG1", "Nariño", "Túquerres", None), ("QAG2", "NARIÑO", "TUQUERRES", "NT-RCCVM-20279998"),
             ("QAG3", "NARIÑO", "IPIALES", None), ("QAG4", "Caldas", "Manizales", None)]
    for ident, dep, mun, ua in filas:
        db.execute(text("""INSERT INTO base_pob_suceptible (id_carga, identificacion, cod_habilitacion, departamento,
                                                           municipio, regimen, user_asignado)
                           VALUES (:c, :i, :cod, :d, :m, 'Subsidiado', :ua)"""),
                   {"c": id_carga, "i": ident, "cod": COD_QA, "d": dep, "m": mun, "ua": ua})
    return COD_QA


def test_geo_por_departamento_agrupa_sin_tildes(client, h_admin, poblacion_geo):
    d = _get(client, h_admin, "/api/poblacion/graficas/geo", cod=poblacion_geo)
    assert d["nivel"] == "departamento" and d["departamento"] is None and d["total"] == 4
    por = {x["k"]: x for x in d["data"]}
    assert set(por) == {"NARIÑO", "CALDAS"}                     # 'Nariño' y 'NARIÑO' son el mismo
    assert (por["NARIÑO"]["n"], por["NARIÑO"]["asignada"], por["NARIÑO"]["pendiente"]) == (3, 1, 2)


def test_geo_drill_down_a_municipios(client, h_admin, poblacion_geo):
    """Con departamento (escrito sin tilde): todos sus municipios, con el nombre del catálogo, y
    suman lo mismo que la barra del departamento. El filtro de municipio no reduce la gráfica."""
    d = _get(client, h_admin, "/api/poblacion/graficas/geo", cod=poblacion_geo, depto="narino")
    assert d["nivel"] == "municipio" and d["departamento"] == "NARIÑO" and d["total"] == 3
    assert {x["k"]: (x["n"], x["asignada"]) for x in d["data"]} == {"TUQUERRES": (2, 1), "IPIALES": (1, 0)}
    # Respeta los demás filtros: año sin NT asignadas → solo la pendiente
    d28 = _get(client, h_admin, "/api/poblacion/graficas/geo", cod=poblacion_geo, depto="NARIÑO", anio=2028)
    assert d28["total"] == 2 and all(x["asignada"] == 0 for x in d28["data"])
    assert _get(client, h_admin, "/api/poblacion/graficas/geo", cod=poblacion_geo, regimen="Contributivo")["data"] == []


def test_prestadores_por_municipio_consulta(client, h_admin, poblacion_geo):
    """Consulta Población: el select «Prestador» depende del municipio (comparación sin tildes) e
    informa en cuántos municipios tiene población (para completar Departamento/Municipio)."""
    def cods(**p):
        return {x["cod_habilitacion"]: x for x in _get(client, h_admin, "/api/poblacion/prestadores", **p)}
    assert COD_QA in cods(departamento="NARIÑO", municipio="TUQUERRES")
    assert COD_QA in cods(departamento="narino", municipio="túquerres")
    assert COD_QA not in cods(departamento="NARIÑO", municipio="PASTO")      # sin población allí
    assert cods(departamento="CALDAS", municipio="MANIZALES")[COD_QA]["n_municipios"] == 1
    assert cods()[COD_QA]["n_municipios"] == 3                                # Túquerres, Ipiales, Manizales
