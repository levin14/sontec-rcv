"""ZONA: filtro de población en Nueva NT RCV (RURAL → R1, R2 · URBANA → U1, U2), «Actualizar datos»
respeta la zona de la NT, y zona del prestador (TODAS / RURAL / URBANA)."""
import pytest
from sqlalchemy import text

from app.core.responses import ErrorNegocio
from app.services import carga_service as cs
from app.services.zona import codigos_zona_poblacion, normalizar_zona_prestador, zona_de_nt
from tests.conftest import assert_estandar, excel, fila_susceptible, prestador, subir_carga

COD = "522240091401"        # CENTRO DE SALUD CUASPUD-CARLOSAMA


def _cargar(client, db, h_admin, filas_zona):
    """Carga pacientes PGP pendientes del prestador: [(identificacion, zona), …]."""
    p = prestador(db, COD)
    h = cs.PLANTILLA_HEADERS["susceptible"]
    filas = [fila_susceptible(p, identificacion=i, zona=z) for i, z in filas_zona]
    data = assert_estandar(subir_carga(client, h_admin, "susceptible",
                                       excel(h, [[f.get(c) for c in h] for f in filas])), 200)["data"]
    assert data["cargado"] is True and data["filas_ok"] == len(filas), data


@pytest.fixture
def poblacion_zonas(client, db, h_admin):
    _cargar(client, db, h_admin, [("QAZR1", "R1"), ("QAZR2", "R2"), ("QAZU1", "U1"), ("QAZU2", "U2")])


def _preview(client, h, zona):
    return client.post("/api/notas/preview", headers=h,
                       json={"filtros": {"cod": COD, "modalidad_pago": "PGP", "zona": zona}, "periodo_meses": 12})


# ───────────────────────────── Mapeo único ─────────────────────────────
def test_mapeo_zona_poblacion():
    assert codigos_zona_poblacion("RURAL") == ("R1", "R2")
    assert codigos_zona_poblacion("urbana") == ("U1", "U2")
    assert codigos_zona_poblacion("") is None and codigos_zona_poblacion(None) is None
    assert codigos_zona_poblacion("TODAS") is None
    assert codigos_zona_poblacion("AMBAS") is None      # nombre anterior de TODAS: también sin filtro
    with pytest.raises(ErrorNegocio) as e:
        codigos_zona_poblacion("MARINA")
    assert e.value.code == 422


def test_zona_de_nt_por_conteos():
    assert zona_de_nt({"pob_r1_rural": 3, "pob_r2_disperso": 1}) == "RURAL"
    assert zona_de_nt({"pob_u1_cabecera": 2}) == "URBANA"
    assert zona_de_nt({"pob_r1_rural": 1, "pob_u2_centro": 1}) is None    # mixta → sin filtro
    assert zona_de_nt({}) is None and zona_de_nt(None) is None


# ───────────────────────────── Nueva NT RCV ─────────────────────────────
@pytest.mark.parametrize("zona, esperado, geo", [
    ("RURAL", 2, {"r1": 1, "r2": 1, "u1": 0, "u2": 0}),
    ("URBANA", 2, {"r1": 0, "r2": 0, "u1": 1, "u2": 1}),
    ("TODAS", 4, {"r1": 1, "r2": 1, "u1": 1, "u2": 1}),  # TODAS (zona del prestador) = sin filtro
    ("AMBAS", 4, {"r1": 1, "r2": 1, "u1": 1, "u2": 1}),  # nombre anterior: igual que TODAS
    ("", 4, {"r1": 1, "r2": 1, "u1": 1, "u2": 1}),     # sin zona = todas
])
def test_preview_filtra_por_zona(client, h_admin, poblacion_zonas, zona, esperado, geo):
    d = assert_estandar(_preview(client, h_admin, zona), 200)["data"]
    assert d["totales"]["susceptible"] == esperado
    assert {k: d["geo"][k] for k in geo} == geo


def test_preview_zona_invalida_422(client, h_admin, poblacion_zonas):
    assert_estandar(_preview(client, h_admin, "MARINA"), 422)


def test_generar_rural_y_actualizar_no_agrega_urbana(client, db, h_admin, poblacion_zonas):
    """Una NT RURAL solo asigna R1/R2; «Actualizar datos» agrega la nueva rural, no la urbana."""
    d = assert_estandar(client.post("/api/notas/generar", headers=h_admin, json={
        "filtros": {"cod": COD, "modalidad_pago": "PGP", "zona": "RURAL"},
        "periodo_meses": 12, "modalidad_pago": "PGP"}), 200)["data"]
    asignados = dict(db.execute(text("SELECT identificacion, COALESCE(user_asignado,'') FROM base_pob_suceptible "
                                     "WHERE identificacion LIKE 'QAZ%'")).all())
    assert asignados == {"QAZR1": d["codigo_nt"], "QAZR2": d["codigo_nt"], "QAZU1": "", "QAZU2": ""}

    _cargar(client, db, h_admin, [("QAZR9", "R1"), ("QAZU9", "U1")])
    r = assert_estandar(client.post(f"/api/notas/{d['id']}/actualizar", headers=h_admin, json={"confirmar": True}), 200)
    assert r["data"]["nuevos"] == 1, r["data"]          # solo QAZR9
    ua = dict(db.execute(text("SELECT identificacion, COALESCE(user_asignado,'') FROM base_pob_suceptible "
                              "WHERE identificacion IN ('QAZR9','QAZU9')")).all())
    assert ua == {"QAZR9": d["codigo_nt"], "QAZU9": ""}


# ───────────────────────────── Prestador ─────────────────────────────
@pytest.mark.parametrize("entrada, guardado", [
    ("TODAS", "TODAS"), ("RURAL", "RURAL"), ("URBANA", "URBANA"),
    ("Rural", "RURAL"), ("Urbano", "URBANA"),            # valores anteriores → opción nueva
    ("AMBAS", "TODAS"), ("Ambos", "TODAS"),               # AMBAS (nombre anterior) → TODAS
    ("", "TODAS"), (None, "TODAS"),                       # sin zona → TODAS (valor por defecto)
])
def test_normalizar_zona_prestador(entrada, guardado):
    assert normalizar_zona_prestador(entrada) == guardado
