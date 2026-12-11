"""POBLACION de los medicamentos de la NT calculada desde la Base de Medicamentos cargada y COSTO
UNITARIO en 0 al crear (se asigna con «Actualizar tarifas»); ninguno de los dos se recibe del navegador.

POBLACION = registros (COUNT) de base_medicamentos con el CODIGO CUMS del medicamento que coinciden con
la NT en código de habilitación, razón social, departamento, municipio, régimen, zona y ModalidadPago
(sin espacios sobrantes, mayúsculas ni tildes; filtro ÚNICO de services/filtro_prestador, probado en
test_filtros_objeto_medicamentos.py). Se calcula al crear la NT y con «Recalcular población de medicamentos» (solo en
① Proyección); enviada o concertada queda congelada. Pantalla y Excel muestran el mismo valor."""
import io
from decimal import Decimal

import pytest
from openpyxl import load_workbook
from sqlalchemy import text

from app.services import carga_service as cs
from app.services.calculo_servicio import calcular_medicamento, total_medicamentos
from tests.conftest import assert_estandar, excel, fila_susceptible, prestador, subir_carga

COD = "522240091401"          # prestador de prueba (CUASPUD, NARIÑO), el mismo de test_costos_servicios
AVISO_FUERA = "medicamentos de la base no están en el catálogo; agréguelos en Modificar Tecnologías"


# ───────────────────────── Ayudas ─────────────────────────
def _catalogo(db, cum: str, conc: str = "1 MG", cu: float = 51.8075) -> int:
    """Medicamento de prueba activo en el catálogo (se revierte al terminar la prueba)."""
    return db.execute(text(
        "INSERT INTO nt_cv_catalogo_medicamentos (codigo_cum, codigo_atc, nombre, principio_activo, "
        "forma_farmaceutica, concentracion, via_administracion, frec_diaria, frec_mensual, costo_unitario_referencia) "
        "VALUES (:c, 'C09AA01', :c, :c, 'TABLETA', :k, 'ORAL', 1, 30, :cu) RETURNING id"),
        {"c": cum, "k": conc, "cu": cu}).scalar()


def _carga(db) -> int:
    return db.execute(text("INSERT INTO base_cargas (tipo_base, nombre_archivo) "
                           "VALUES ('MEDICAMENTOS', 'qa_medicamentos.xlsx') RETURNING id")).scalar()


def _base(db, id_carga: int, cum: str, n: int, cod: str, dep: str, mun: str, mod: str,
          razon: str | None = None, regimen: str = "Subsidiado", zona: str = "U1"):
    """n registros de la Base de Medicamentos con ese CUMS (una sola consulta). Razón social, régimen y
    zona: por defecto los de la NT de prueba (prestador COD, población susceptible Subsidiado y U1)."""
    db.execute(text("""
        INSERT INTO base_medicamentos (id_carga, tipo_id, identificacion, fecha_prestacion, codigo_cum,
            codigo_atc, nombre_medicamento, cod_habilitacion, razon_social, departamento, municipio,
            regimen, zona, "ModalidadPago")
        SELECT :carga, 'CC', 'QAMED' || g, CURRENT_DATE - 1, :cum, 'C09AA01', 'MEDICAMENTO QA',
               :cod, :razon, :dep, :mun, :reg, :zona, :mod
        FROM generate_series(1, :n) g
    """), {"carga": id_carga, "cum": cum, "n": n, "cod": cod, "dep": dep, "mun": mun, "mod": mod,
           "razon": razon if razon is not None else prestador(db, COD)["razon_social"],
           "reg": regimen, "zona": zona})


def _crear_nt(client, db, h, modalidad: str = "PGP") -> dict:
    """Carga población susceptible del prestador y guarda la NT (Nueva NT → Guardar)."""
    p = prestador(db, COD)
    hs = cs.PLANTILLA_HEADERS["susceptible"]
    filas = [fila_susceptible(p, identificacion=f"QAPMED{i}", patologia="HTA", estadio_erc="1",
                              ModalidadPago=modalidad) for i in range(2)]
    assert_estandar(subir_carga(client, h, "susceptible", excel(hs, [[f.get(c) for c in hs] for f in filas])), 200)
    return assert_estandar(client.post("/api/notas/generar", headers=h, json={
        "filtros": {"cod": COD, "modalidad_pago": modalidad}, "periodo_meses": 12,
        "modalidad_pago": modalidad}), 200)["data"]


def _preview(client, h, modalidad: str = "PGP") -> dict:
    return assert_estandar(client.post("/api/notas/preview", headers=h, json={
        "filtros": {"cod": COD, "modalidad_pago": modalidad}, "periodo_meses": 12}), 200)["data"]


def _pob(db, id_nt: int, id_cat: int):
    return db.execute(text("SELECT poblacion FROM nt_cv_medicamentos_nt WHERE id_nota_tecnica = :n "
                           "AND id_catalogo = :c"), {"n": id_nt, "c": id_cat}).scalar()


def _costo(db, id_nt: int, id_cat: int):
    return db.execute(text("SELECT costo_unitario FROM nt_cv_medicamentos_nt WHERE id_nota_tecnica = :n "
                           "AND id_catalogo = :c"), {"n": id_nt, "c": id_cat}).scalar()


def _recalcular(client, h, id_nt: int):
    return client.post(f"/api/notas/{id_nt}/medicamentos/recalcular-poblacion", headers=h)


# ───────────────────────── Conteo por los 4 campos ─────────────────────────
def test_cuenta_solo_los_registros_del_municipio_codigo_y_modalidad_de_la_nt(client, db, h_admin):
    """CUMS 10 veces para la NT y 3 para otro municipio (y otros que no coinciden) → POBLACION 10."""
    p = prestador(db, COD)
    cat = _catalogo(db, "QA-PM-1")
    carga = _carga(db)
    _base(db, carga, "QA-PM-1", 10, COD, p["departamento"], p["municipio"], "PGP")
    _base(db, carga, "QA-PM-1", 3, COD, p["departamento"], "PASTO", "PGP")           # otro municipio
    _base(db, carga, "QA-PM-1", 2, COD, "CAUCA", p["municipio"], "PGP")             # otro departamento
    _base(db, carga, "QA-PM-1", 4, "999999999999", p["departamento"], p["municipio"], "PGP")  # otro prestador
    _base(db, carga, "QA-PM-1", 5, COD, p["departamento"], p["municipio"], "Cápita")  # otra modalidad
    # Vista previa de Nueva NT (botón «Generar NT»)
    assert _preview(client, h_admin)["pob_por_medicamento"][str(cat)] == 10
    # Guardada: la POBLACION queda en la BD y el costo con las fórmulas V2 (costo unitario 0: sin tarifa)
    d = _crear_nt(client, db, h_admin)
    assert _pob(db, d["id"], cat) == 10
    items = assert_estandar(client.get(f"/api/notas/{d['id']}/medicamentos", headers=h_admin), 200)["data"]["items"]
    m = next(x for x in items if x["id_catalogo"] == cat)
    c = calcular_medicamento(10, 30, 0, 12)
    assert (m["poblacion"], m["total_mensual"], m["costo_periodo"]) == (10, c["total_mensual"], c["costo_periodo"])


def test_compara_sin_mayusculas_tildes_ni_espacios(client, db, h_admin):
    """NARIÑO/Nariño, CUASPUD/cuaspud, CAPITA/Cápita, código y CUMS con espacios cuentan juntos."""
    cat = _catalogo(db, "QA-PM-2")
    carga = _carga(db)
    _base(db, carga, "QA-PM-2", 2, COD, "NARIÑO", "CUASPUD", "Cápita")
    _base(db, carga, "QA-PM-2", 2, f" {COD} ", " Nariño ", "cuaspud", "CAPITA")
    _base(db, carga, "qa-pm-2", 1, COD, "NARINO", "Cuaspud ", "capita")
    _base(db, carga, "QA-PM-2", 3, COD, "NARIÑO", "CUASPUD", "PGP")                   # otra modalidad
    d = _crear_nt(client, db, h_admin, modalidad="Cápita")
    assert db.execute(text("SELECT modalidad_pago FROM nt_cv_datos_basicos WHERE id_nota_tecnica = :n"),
                      {"n": d["id"]}).scalar() == "CÁPITA"
    assert _pob(db, d["id"], cat) == 5


# ───────────────────────── Cruce con el catálogo ─────────────────────────
def test_cums_fuera_del_catalogo_no_se_agrega_y_se_advierte(client, db, h_admin):
    p = prestador(db, COD)
    carga = _carga(db)
    _base(db, carga, "QA-NO-CATALOGO", 4, COD, p["departamento"], p["municipio"], "PGP")
    pv = _preview(client, h_admin)
    assert f"1 {AVISO_FUERA}" in pv["advertencias_medicamentos"]
    assert [(f["codigo_cum"], f["registros"]) for f in pv["medicamentos_fuera_catalogo"]] == [("QA-NO-CATALOGO", 4)]
    d = _crear_nt(client, db, h_admin)
    assert f"1 {AVISO_FUERA}" in d["advertencias_medicamentos"]
    # La NT tiene solo los medicamentos activos del catálogo (no se agregó el CUMS de la base)
    n_nt, n_cat = db.execute(text(
        "SELECT (SELECT COUNT(*) FROM nt_cv_medicamentos_nt WHERE id_nota_tecnica = :n), "
        "(SELECT COUNT(*) FROM nt_cv_catalogo_medicamentos WHERE activo)"), {"n": d["id"]}).one()
    assert n_nt == n_cat
    r = assert_estandar(_recalcular(client, h_admin, d["id"]), 200)["data"]
    assert f"1 {AVISO_FUERA}" in r["advertencias"] and r["fuera_catalogo"][0]["codigo_cum"] == "QA-NO-CATALOGO"


def test_cums_repetido_en_el_catalogo_suma_solo_en_el_primero(client, db, h_admin):
    p = prestador(db, COD)
    primero, segundo = _catalogo(db, "QA-PM-REP", "1 MG"), _catalogo(db, "QA-PM-REP", "2 MG")
    _base(db, _carga(db), "QA-PM-REP", 3, COD, p["departamento"], p["municipio"], "PGP")
    d = _crear_nt(client, db, h_admin)
    assert (_pob(db, d["id"], primero), _pob(db, d["id"], segundo)) == (3, 0)
    assert any("QA-PM-REP" in a and f"id {primero}" in a for a in d["advertencias_medicamentos"])


# ───────────────────────── Recalcular y congelar ─────────────────────────
def test_recalcular_en_proyeccion_y_congelada_al_enviar_o_concertar(client, db, h_admin):
    p = prestador(db, COD)
    cat = _catalogo(db, "QA-PM-3")
    _base(db, _carga(db), "QA-PM-3", 10, COD, p["departamento"], p["municipio"], "PGP")
    d = _crear_nt(client, db, h_admin)
    assert _pob(db, d["id"], cat) == 10
    # Carga nueva con 5 registros más; en ① Proyección «Recalcular» la toma y recalcula los totales
    _base(db, _carga(db), "QA-PM-3", 5, COD, p["departamento"], p["municipio"], "PGP")
    r = assert_estandar(_recalcular(client, h_admin, d["id"]), 200)["data"]
    assert _pob(db, d["id"], cat) == 15 and r["actualizados"] >= 1
    meds = db.execute(text("SELECT poblacion, frec_mensual_cache, costo_unitario FROM nt_cv_medicamentos_nt "
                           "WHERE id_nota_tecnica = :n"), {"n": d["id"]}).all()
    esperado = total_medicamentos(calcular_medicamento(a, b, c, 12)["costo_periodo"] for a, b, c in meds)
    assert r["valor_total_medicamentos"] == esperado == db.execute(text(
        "SELECT valor_total_medicamentos FROM notas_tecnicas WHERE id = :n"), {"n": d["id"]}).scalar()
    # Medicamento borrado de la NT que tiene registros en la base: «Recalcular» lo vuelve a agregar (costo 0)
    db.execute(text("DELETE FROM nt_cv_medicamentos_nt WHERE id_nota_tecnica = :n AND id_catalogo = :c"),
               {"n": d["id"], "c": cat})
    assert assert_estandar(_recalcular(client, h_admin, d["id"]), 200)["data"]["agregados"] == 1
    assert (_pob(db, d["id"], cat), _costo(db, d["id"], cat)) == (15, 0)
    # Costo asignado (como «Actualizar tarifas»): «Recalcular» lo conserva aunque el catálogo cambie
    db.execute(text("UPDATE nt_cv_medicamentos_nt SET costo_unitario = 60.25 WHERE id_nota_tecnica = :n "
                    "AND id_catalogo = :c"), {"n": d["id"], "c": cat})
    db.execute(text("UPDATE nt_cv_catalogo_medicamentos SET costo_unitario_referencia = 70 WHERE id = :c"),
               {"c": cat})
    assert_estandar(_recalcular(client, h_admin, d["id"]), 200)
    assert (_pob(db, d["id"], cat), _costo(db, d["id"], cat)) == (15, 60.25)
    # Enviada a Concertación: congelada (otra carga no la cambia y no se puede recalcular)
    assert_estandar(client.post(f"/api/notas/{d['id']}/enviar-concertacion", headers=h_admin), 200)
    _base(db, _carga(db), "QA-PM-3", 7, COD, p["departamento"], p["municipio"], "PGP")
    db.execute(text("UPDATE nt_cv_catalogo_medicamentos SET costo_unitario_referencia = 99 WHERE id = :c"),
               {"c": cat})
    assert_estandar(_recalcular(client, h_admin, d["id"]), 409)   # bloqueo por etapa
    assert (_pob(db, d["id"], cat), _costo(db, d["id"], cat)) == (15, 60.25)
    # Concertada: tampoco cambia
    db.execute(text("UPDATE notas_tecnicas SET estado = 'CONCERTADA' WHERE id = :n"), {"n": d["id"]})
    assert_estandar(_recalcular(client, h_admin, d["id"]), 409)   # bloqueo por etapa
    assert _pob(db, d["id"], cat) == 15


# ───────────────────────── No editables desde el navegador ─────────────────────────
def test_poblacion_y_costo_no_se_reciben_del_navegador(client, db, h_admin):
    """Ningún endpoint acepta POBLACION ni COSTO UNITARIO de un medicamento: Nueva NT (generar), Guardar,
    Agregar y la antigua edición por fila (PUT, ya no existe) dejan la población de la base y el costo en 0
    (ni el enviado ni el del catálogo)."""
    p = prestador(db, COD)
    cat, otro = _catalogo(db, "QA-PM-4", cu=51.8075), _catalogo(db, "QA-PM-5", cu=162)
    _base(db, _carga(db), "QA-PM-4", 6, COD, p["departamento"], p["municipio"], "PGP")
    _base(db, _carga(db), "QA-PM-5", 2, COD, p["departamento"], p["municipio"], "PGP")
    # Nueva NT: el formulario envía población y costo → se ignoran
    hs = cs.PLANTILLA_HEADERS["susceptible"]
    filas = [fila_susceptible(p, identificacion=f"QAPMED{i}", patologia="HTA", estadio_erc="1") for i in range(2)]
    assert_estandar(subir_carga(client, h_admin, "susceptible", excel(hs, [[f.get(c) for c in hs] for f in filas])), 200)
    d = assert_estandar(client.post("/api/notas/generar", headers=h_admin, json={
        "filtros": {"cod": COD, "modalidad_pago": "PGP"}, "periodo_meses": 12, "modalidad_pago": "PGP",
        "medicamentos": [{"id_catalogo": cat, "poblacion": 99, "costo_unitario": 1}]}), 200)["data"]
    assert (_pob(db, d["id"], cat), _costo(db, d["id"], cat)) == (6, Decimal("0"))
    item = db.execute(text("SELECT id FROM nt_cv_medicamentos_nt WHERE id_nota_tecnica = :n AND id_catalogo = :c"),
                      {"n": d["id"], "c": cat}).scalar()
    # Edición por fila: el endpoint ya no existe (solo editaba población y costo)
    r = client.put(f"/api/notas/{d['id']}/medicamentos/{item}", headers=h_admin,
                   json={"poblacion": 99, "costo_unitario": 12.5})
    assert r.status_code == 405
    # Guardar (Editar NT): ignora los valores enviados
    assert_estandar(client.post(f"/api/notas/{d['id']}/guardar", headers=h_admin, json={
        "medicamentos": [{"id": item, "poblacion": 1, "costo_unitario": 20}]}), 200)
    assert (_pob(db, d["id"], cat), _costo(db, d["id"], cat)) == (6, Decimal("0"))
    # Agregar: población de la base y costo 0, no los enviados ni el del catálogo
    db.execute(text("DELETE FROM nt_cv_medicamentos_nt WHERE id_nota_tecnica = :n AND id_catalogo = :c"),
               {"n": d["id"], "c": otro})
    assert_estandar(client.post(f"/api/notas/{d['id']}/medicamentos", headers=h_admin,
                                json={"id_catalogo": otro, "poblacion": 50, "costo_unitario": 1}), 200)
    assert (_pob(db, d["id"], otro), _costo(db, d["id"], otro)) == (2, 0)


# ───────────────────────── Pantalla = Excel ─────────────────────────
def test_pantalla_y_excel_tienen_la_misma_poblacion_y_costos(client, db, h_admin):
    from app.services.plantilla_nt_service import archivo_de_plantilla
    if archivo_de_plantilla("PLANTILLA 1") is None:
        pytest.skip("El archivo de la PLANTILLA 1 no está en app/data/plantillas_nt")
    p = prestador(db, COD)
    cat = _catalogo(db, "QA-PM-6", cu=162)
    _base(db, _carga(db), "QA-PM-6", 10, COD, p["departamento"], p["municipio"], "PGP")
    d = _crear_nt(client, db, h_admin)
    datos = assert_estandar(client.get(f"/api/notas/{d['id']}/medicamentos", headers=h_admin), 200)["data"]
    m = next(x for x in datos["items"] if x["id_catalogo"] == cat)
    assert m["poblacion"] == 10

    r = client.get(f"/api/notas/{d['id']}/poblacion-excel", headers=h_admin)
    assert r.status_code == 200, r.text
    ws = load_workbook(io.BytesIO(r.content))["NT_RCV"]
    wv = load_workbook(io.BytesIO(r.content), data_only=True)["NT_RCV"]
    hdr = next(f for f in range(1, ws.max_row + 1) if ws.cell(f, 1).value == "CODIGO CUMS")
    n = len(datos["items"])
    fila = next(i for i in range(hdr + 1, hdr + 1 + n) if wv.cell(i, 1).value == "QA-PM-6")
    assert wv.cell(fila, 9).value == 10                                    # POBLACION (columna I)
    assert [ws.cell(fila, c).value for c in (10, 11, 13, 14)] == [
        f"=H{fila}*I{fila}", f"=J{fila}*$C$14", f"=J{fila}*L{fila}", f"=K{fila}*L{fila}"]
    assert [wv.cell(fila, c).value for c in (10, 11, 13, 14)] == [
        m["total_mensual"], m["total_periodo"], m["costo_mensual"], m["costo_periodo"]]
    # Todas las filas: misma POBLACION que la pantalla, en el mismo orden
    assert [wv.cell(i, 9).value for i in range(hdr + 1, hdr + 1 + n)] == [x["poblacion"] for x in datos["items"]]
    assert round(wv.cell(hdr + n + 2, 14).value) == datos["resumen"]["valor_total_medicamentos"]
    assert not any("#REF!" in str(c.value) for f in ws.iter_rows() for c in f if c.value)
