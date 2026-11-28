"""Nueva Nota Técnica RCV + Concertación: ciclo de vida completo de una NT.

Flujo: cargar población (PGP) → preview → generar (En proyección) → enviar a Concertación →
asignar tarifa por CUPS / ajustes → asignar contrato (Concertada, marca userAsignado) →
enviar a Evaluación. También devolver y las validaciones de cada paso.
"""
import pytest
from sqlalchemy import text

from app.services import carga_service as cs
from tests.conftest import assert_estandar, excel, fila_susceptible, prestador, subir_carga

COD = "522240091401"        # CENTRO DE SALUD CUASPUD-CARLOSAMA
FILTROS = {"cod": COD, "modalidad_pago": "PGP"}


@pytest.fixture
def poblacion_pgp(client, db, h_admin):
    """Carga 3 pacientes PGP pendientes (HTA estadio 1, DM estadio 2 y MIXTO sin estadio)."""
    p = prestador(db, COD)
    filas = [fila_susceptible(p, identificacion="QANT1", patologia="HTA", estadio_erc="1", genero="F"),
             fila_susceptible(p, identificacion="QANT2", patologia="DM", estadio_erc="2", genero="M"),
             fila_susceptible(p, identificacion="QANT3", patologia="MIXTO", estadio_erc="SIN ESTADIO", genero="F")]
    h = cs.PLANTILLA_HEADERS["susceptible"]
    data = assert_estandar(subir_carga(client, h_admin, "susceptible",
                                       excel(h, [[f.get(c) for c in h] for f in filas])), 200)["data"]
    assert data["cargado"] is True and data["filas_ok"] == 3, data
    return ["QANT1", "QANT2", "QANT3"]


def _estado(db, id_nt):
    return db.execute(text("SELECT estado FROM notas_tecnicas WHERE id = :i"), {"i": id_nt}).scalar()


def _generar(client, h, periodo=12):
    return client.post("/api/notas/generar", headers=h,
                       json={"filtros": FILTROS, "periodo_meses": periodo, "modalidad_pago": "PGP"})


# ───────────────────────────── Nueva NT ─────────────────────────────
def test_preview_cuenta_la_poblacion_filtrada(client, h_admin, poblacion_pgp):
    d = assert_estandar(client.post("/api/notas/preview", headers=h_admin,
                                    json={"filtros": FILTROS, "periodo_meses": 12}), 200)["data"]
    assert d["totales"]["susceptible"] == 3
    assert d["sexo"] == {"femenino": 2, "masculino": 1}
    assert d["servicios"], "el preview debe traer el catálogo de servicios con su población"


def test_preview_sin_prestador_422(client, h_admin):
    assert_estandar(client.post("/api/notas/preview", headers=h_admin,
                                json={"filtros": {}, "periodo_meses": 12}), 422)


def test_generar_crea_nt_en_proyeccion(client, db, h_admin, poblacion_pgp):
    d = assert_estandar(_generar(client, h_admin), 200)["data"]
    assert d["codigo_nt"].startswith("NT-RCV-") and d["pob_susceptible"] == 3
    assert _estado(db, d["id"]) == "EN_CREACION"
    # userAsignado aún NO se marca: se marca al asignar el contrato
    marcados = db.execute(text("SELECT COUNT(*) FROM base_pob_suceptible WHERE identificacion IN ('QANT1','QANT2','QANT3') "
                               "AND user_asignado IS NOT NULL")).scalar()
    assert marcados == 0


def test_generar_sin_poblacion_pendiente_422(client, h_admin):
    r = client.post("/api/notas/generar", headers=h_admin,
                    json={"filtros": {"cod": "999999999999"}, "periodo_meses": 12})
    assert_estandar(r, 422)


@pytest.mark.xfail(strict=True, reason="BUG: la población no se reserva al generar; se pueden crear dos NT "
                                       "con los mismos pacientes antes de asignar el contrato")
def test_generar_dos_veces_misma_poblacion_falla(client, h_admin, poblacion_pgp):
    assert_estandar(_generar(client, h_admin), 200)
    assert _generar(client, h_admin).status_code == 422, "la 2.ª NT no debería poder usar la misma población"


def test_generar_con_telefono_largo(client, db, h_admin):
    """Un teléfono de 21 caracteres no rompe «Generar NT» (foto de la NT ampliada en la migración 0002)."""
    p = prestador(db, COD)
    h = cs.PLANTILLA_HEADERS["susceptible"]
    fila = fila_susceptible(p, identificacion="QATEL", telefono="3122725752 3207267191")
    assert_estandar(subir_carga(client, h_admin, "susceptible", excel(h, [[fila.get(c) for c in h]])), 200)
    assert_estandar(_generar(client, h_admin), 200)


@pytest.mark.xfail(strict=True, reason="MEJORA: un período fuera de 1–12 se corrige en silencio en vez de rechazarse")
def test_generar_periodo_fuera_de_rango_422(client, h_admin, poblacion_pgp):
    assert _generar(client, h_admin, periodo=24).status_code == 422


# ───────────────────────────── Ciclo completo ─────────────────────────────
def test_ciclo_completo_hasta_evaluacion(client, db, h_admin, poblacion_pgp):
    nt = assert_estandar(_generar(client, h_admin), 200)["data"]
    id_nt, codigo = nt["id"], nt["codigo_nt"]

    # ① → ② Enviar a Concertación
    assert_estandar(client.post(f"/api/notas/{id_nt}/enviar-concertacion", headers=h_admin), 200)
    assert _estado(db, id_nt) == "REVISION_PSS"

    # Tarifa por CUPS: aplica a TODAS las filas de la NT con ese código
    cups = db.execute(text("""SELECT c.codigo_cups FROM nt_cv_servicios_nt s JOIN nt_cv_catalogo_servicios c
                              ON c.id = s.id_catalogo WHERE s.id_nota_tecnica = :i LIMIT 1"""), {"i": id_nt}).scalar()
    d = assert_estandar(client.put(f"/api/notas/{id_nt}/tarifa-cups", headers=h_admin,
                                   json={"codigo_cups": cups, "tarifa": 12345}), 200)["data"]
    assert d["filas_actualizadas"] >= 1
    tarifas = {r[0] for r in db.execute(text("""SELECT s.tarifa FROM nt_cv_servicios_nt s JOIN nt_cv_catalogo_servicios c
                 ON c.id = s.id_catalogo WHERE s.id_nota_tecnica = :i AND c.codigo_cups = :c"""), {"i": id_nt, "c": cups})}
    assert tarifas == {12345}
    assert_estandar(client.put(f"/api/notas/{id_nt}/tarifa-cups", headers=h_admin,
                               json={"codigo_cups": cups, "tarifa": -1}), 422)
    assert_estandar(client.put(f"/api/notas/{id_nt}/tarifa-cups", headers=h_admin,
                               json={"codigo_cups": "000000", "tarifa": 10}), 404)

    # Ajustes de Concertación (período 1–12)
    assert_estandar(client.put(f"/api/notas/{id_nt}/ajustes-concertacion", headers=h_admin,
                               json={"periodo_meses": 13}), 422)
    assert_estandar(client.put(f"/api/notas/{id_nt}/ajustes-concertacion", headers=h_admin,
                               json={"periodo_meses": 6, "fase_atencion": "Tratamiento"}), 200)

    # Asignar contrato: fechas obligatorias y fin ≥ inicio
    url = f"/api/notas/{id_nt}/asignar-contrato"
    assert_estandar(client.post(url, headers=h_admin, json={"numero_contrato": "QA-1"}), 422)
    assert_estandar(client.post(url, headers=h_admin, json={"numero_contrato": "QA-1", "fecha_inicio": "2027-06-30",
                                                            "fecha_fin": "2027-01-01"}), 422)
    d = assert_estandar(client.post(url, headers=h_admin, json={"numero_contrato": "QA-1", "fecha_inicio": "2027-01-01",
                                                                "fecha_fin": "2027-06-30"}), 200)["data"]
    assert _estado(db, id_nt) == "CONCERTADA" and d["poblacion_marcada"] == 3
    marcados = {r[0] for r in db.execute(text("SELECT user_asignado FROM base_pob_suceptible "
                                              "WHERE identificacion IN ('QANT1','QANT2','QANT3')"))}
    assert marcados == {codigo}, "userAsignado debe quedar con el código de la NT"

    # Desde Concertada ya no se puede devolver
    assert client.post(f"/api/notas/{id_nt}/devolver", headers=h_admin,
                       json={"observaciones": "no"}).status_code >= 400

    # ② → ③ Enviar a Evaluación
    assert_estandar(client.post(f"/api/notas/{id_nt}/enviar-evaluacion", headers=h_admin), 200)
    assert _estado(db, id_nt) == "EN_EVALUACION"

    # Seguimiento: línea de tiempo con los hitos recorridos
    s = assert_estandar(client.get(f"/api/seguimiento-nt/notas/{id_nt}", headers=h_admin), 200)["data"]
    assert s["nt"]["codigo_nt"] == codigo and s["dias_total"] >= 0
    # Creada, Concertación y Concertada completados; «En evaluación» es el hito actual
    assert [h["estado"] for h in s["hitos"]][:4] == ["completado", "completado", "completado", "actual"]


def test_devolver_exige_observaciones_y_vuelve_a_proyeccion(client, db, h_admin, poblacion_pgp):
    id_nt = assert_estandar(_generar(client, h_admin), 200)["data"]["id"]
    client.post(f"/api/notas/{id_nt}/enviar-concertacion", headers=h_admin)
    assert_estandar(client.post(f"/api/notas/{id_nt}/devolver", headers=h_admin, json={"observaciones": "  "}), 422)
    assert_estandar(client.post(f"/api/notas/{id_nt}/devolver", headers=h_admin,
                                json={"observaciones": "Revisar tarifas"}), 200)
    assert _estado(db, id_nt) == "DEVUELTA"
    dev = assert_estandar(client.get(f"/api/notas/{id_nt}/devoluciones", headers=h_admin), 200)["data"]
    assert any("Revisar tarifas" in str(x) for x in dev)


def test_nt_en_concertacion_no_edita_servicios(client, db, h_admin, poblacion_pgp):
    """En Concertación, servicios y población quedan bloqueados para Proyección."""
    id_nt = assert_estandar(_generar(client, h_admin), 200)["data"]["id"]
    client.post(f"/api/notas/{id_nt}/enviar-concertacion", headers=h_admin)
    item = db.execute(text("SELECT id FROM nt_cv_servicios_nt WHERE id_nota_tecnica = :i LIMIT 1"), {"i": id_nt}).scalar()
    r = client.delete(f"/api/notas/{id_nt}/servicios/{item}", headers=h_admin)
    assert r.status_code in (409, 422), r.json()


@pytest.mark.xfail(strict=True, reason="BUG: GET /api/notas/{id} responde 404 con success=true "
                                       "(routers/notas.py usa ok(None, …, 404) en vez de fail)")
def test_nt_inexistente_404(client, h_admin):
    assert_estandar(client.get("/api/notas/99999999", headers=h_admin), 404)
