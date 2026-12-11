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
    filas = [fila_susceptible(p, identificacion="QANT1", patologia="HTA", estadio_erc="1", genero="F",
                              direccion="CALLE QA 1"),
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
    assert d["codigo_nt"].startswith("NT-RCCVM-") and d["pob_susceptible"] == 3
    assert _estado(db, d["id"]) == "EN_CREACION"
    # «Guardar Nota Técnica» deja la población ASIGNADA a la NT (userAsignado = código NT)
    marcados = {r[0] for r in db.execute(text("SELECT user_asignado FROM base_pob_suceptible "
                                              "WHERE identificacion IN ('QANT1','QANT2','QANT3')"))}
    assert marcados == {d["codigo_nt"]} and d["poblacion_asignada"] == 3


def test_actualizar_datos_asigna_los_registros_nuevos(client, db, h_admin, poblacion_pgp):
    """«Actualizar datos» agrega la población nueva del prestador y también la deja asignada a la NT."""
    d = assert_estandar(_generar(client, h_admin), 200)["data"]
    p = prestador(db, COD)
    h = cs.PLANTILLA_HEADERS["susceptible"]
    # Un paciente PGP (misma modalidad de la NT) y uno Cápita: solo el PGP debe entrar
    assert_estandar(subir_carga(client, h_admin, "susceptible", excel(
        h, [[fila_susceptible(p, identificacion="QANT4").get(c) for c in h],
            [fila_susceptible(p, identificacion="QANT5", ModalidadPago="Cápita").get(c) for c in h]])), 200)
    r = assert_estandar(client.post(f"/api/notas/{d['id']}/actualizar", headers=h_admin, json={"confirmar": True}), 200)
    assert r["data"]["nuevos"] == 1, r["data"]        # solo QANT4 (PGP)
    assert db.execute(text("SELECT user_asignado FROM base_pob_suceptible WHERE identificacion = 'QANT5'")).scalar()         in (None, ""), "la población Cápita no debe entrar en una NT PGP"
    assert db.execute(text("SELECT user_asignado FROM base_pob_suceptible WHERE identificacion = 'QANT4'")).scalar() \
        == d["codigo_nt"]
    # Nada de lo que quedó en la NT sigue pendiente
    pendientes_en_nt = db.execute(text("""
        SELECT COUNT(*) FROM nt_cv_base_susceptible s JOIN base_pob_suceptible b
          ON b.identificacion = s.identificacion AND TRIM(b.cod_habilitacion) = TRIM(s.codigo_habilitacion)
        WHERE s.id_nota_tecnica = :id AND (b.user_asignado IS NULL OR b.user_asignado = '')"""), {"id": d["id"]}).scalar()
    assert pendientes_en_nt == 0


def test_reservar_poblacion_rechaza_si_otra_nt_la_tomo(db, poblacion_pgp):
    """Si entre el cálculo y el guardado otra NT tomó parte de la población, no se guarda (409)."""
    from app.core.responses import ErrorNegocio
    from app.services.nota_tecnica_service import NotaTecnicaService
    svc = NotaTecnicaService(db)
    filas = svc.pob.filas_pendientes(FILTROS)
    assert len(filas) == 3
    db.execute(text("UPDATE base_pob_suceptible SET user_asignado = 'NT-RCCVM-OTRA' WHERE id = :id"), {"id": filas[0]["id"]})
    with pytest.raises(ErrorNegocio) as e:
        svc._reservar_poblacion("NT-RCCVM-QA", filas)
    assert e.value.code == 409
    # El mensaje dice a qué NT quedó asignada esa población
    assert "NT-RCCVM-OTRA (1)" in e.value.message, e.value.message


def test_generar_sin_poblacion_pendiente_422(client, h_admin):
    r = client.post("/api/notas/generar", headers=h_admin,
                    json={"filtros": {"cod": "999999999999"}, "periodo_meses": 12})
    assert_estandar(r, 422)


def test_generar_dos_veces_misma_poblacion_falla(client, h_admin, poblacion_pgp):
    """Corregido: al guardar la 1.ª NT su población queda asignada; la 2.ª ya no la encuentra pendiente."""
    assert_estandar(_generar(client, h_admin), 200)
    r = _generar(client, h_admin)
    assert r.status_code == 422, "la 2.ª NT no debería poder usar la misma población"
    assert "No hay población pendiente por asignar para generar la NT" in r.json()["message"]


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


def test_evaluacion_exige_numero_de_contrato(client, db, h_admin, poblacion_pgp):
    """«Asignar contrato» admite el número vacío, pero sin N.º Contrato la NT no puede pasar a
    Evaluación (422) y sigue «Concertada»; con el número registrado, sí pasa (y queda en auditoría)."""
    id_nt = assert_estandar(_generar(client, h_admin), 200)["data"]["id"]
    assert_estandar(client.post(f"/api/notas/{id_nt}/enviar-concertacion", headers=h_admin), 200)
    assert_estandar(client.post(f"/api/notas/{id_nt}/asignar-contrato", headers=h_admin,
                                json={"numero_contrato": "  ", "fecha_inicio": "2027-01-01",
                                      "fecha_fin": "2027-12-31"}), 200)
    assert _estado(db, id_nt) == "CONCERTADA"
    r = assert_estandar(client.post(f"/api/notas/{id_nt}/enviar-evaluacion", headers=h_admin), 422)
    assert "no tiene N.º de contrato" in r["message"]
    assert _estado(db, id_nt) == "CONCERTADA"
    # Se registra el número de contrato → ahora sí pasa a Evaluación
    db.execute(text("UPDATE nt_cv_datos_basicos SET numero_contrato = 'QA-EV-1' WHERE id_nota_tecnica = :i"), {"i": id_nt})
    assert_estandar(client.post(f"/api/notas/{id_nt}/enviar-evaluacion", headers=h_admin), 200)
    assert _estado(db, id_nt) == "EN_EVALUACION"
    assert db.execute(text("SELECT COUNT(*) FROM auditoria_log WHERE tabla = 'notas_tecnicas' AND id_registro = :i "
                           "AND despues->>'estado' = 'EN_EVALUACION'"), {"i": id_nt}).scalar() >= 1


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


def test_resumen_envio_detalle_y_validacion(client, db, h_admin, poblacion_pgp):
    """Modal «Enviar a concertación»: detalle de la NT y si el ciclo permite enviarla (misma validación)."""
    d = assert_estandar(_generar(client, h_admin), 200)["data"]
    r = assert_estandar(client.get(f"/api/notas/{d['id']}/resumen-envio", headers=h_admin), 200)["data"]
    assert (r["codigo_nt"], r["estado"], r["estado_destino"], r["puede_enviar"]) == \
        (d["codigo_nt"], "EN_CREACION", "REVISION_PSS", True)
    assert r["codigo_habilitacion"] == COD and r["pob_susceptible"] == 3 and r["poblacion_asignada"] == 3
    assert r["valor_total"] == r["valor_total_servicios"] + r["valor_total_medicamentos"]
    # Desglose patología × estadio (fixture: HTA estadio 1, DM estadio 2, MIXTO sin estadio)
    pe = r["poblacion_pat_estadio"]
    assert pe["patologias"] == ["DM", "HTA", "MIXTO"]
    assert pe["estadios"] == ["1", "2", "3A", "3B", "4", "5", "SIN ESTADIO"]
    assert (pe["conteos"]["HTA"]["1"], pe["conteos"]["DM"]["2"], pe["conteos"]["MIXTO"]["SIN ESTADIO"]) == (1, 1, 1)
    assert pe["total"] == 3 == sum(pe["total_patologia"].values()) == sum(pe["total_estadio"].values())
    # Enviada: el detalle indica que ya no se puede y el envío repetido se rechaza en el backend
    assert_estandar(client.post(f"/api/notas/{d['id']}/enviar-concertacion", headers=h_admin), 200)
    r2 = assert_estandar(client.get(f"/api/notas/{d['id']}/resumen-envio", headers=h_admin), 200)["data"]
    assert r2["puede_enviar"] is False and r2["motivo"]
    assert client.post(f"/api/notas/{d['id']}/enviar-concertacion", headers=h_admin).json()["success"] is False
    assert db.execute(text("SELECT COUNT(*) FROM auditoria_log WHERE tabla = 'notas_tecnicas' AND id_registro = :i "
                           "AND accion = 'ENVIAR_CONCERTACION'"), {"i": d["id"]}).scalar() == 1


# ─────────── Versión de Concertación: exclusiones LOCALES (no tocan Proyección) ───────────
def _filas(db, id_nt):
    """{id: (excluido, tarifa)} de los servicios de la NT."""
    return {r[0]: (r[1], r[2]) for r in db.execute(text(
        "SELECT id, excluido_concertacion, tarifa FROM nt_cv_servicios_nt WHERE id_nota_tecnica = :i"), {"i": id_nt})}


def _valor(db, id_nt):
    return db.execute(text("SELECT valor_total_servicios + valor_total_medicamentos FROM notas_tecnicas "
                           "WHERE id = :i"), {"i": id_nt}).scalar()


def _periodo(db, id_nt):
    return db.execute(text("SELECT periodo_meses FROM nt_cv_datos_basicos WHERE id_nota_tecnica = :i"),
                      {"i": id_nt}).scalar()


def _en_concertacion(client, db, h, con_med=True):
    """NT en Concertación con 2 medicamentos de prueba (el catálogo de desarrollo puede estar vacío).
    con_med=False: NT SIN medicamentos (se quitan los que Nueva NT toma del catálogo, si está cargado)."""
    id_nt = assert_estandar(_generar(client, h), 200)["data"]["id"]
    if not con_med:
        db.execute(text("DELETE FROM nt_cv_medicamentos_nt WHERE id_nota_tecnica = :n"), {"n": id_nt})
        from app.repositories.nota_items_repository import NotaItemsRepository
        NotaItemsRepository(db).recalcular_totales(id_nt)
    if con_med:
        for cum in ("QA-CC-1", "QA-CC-2"):
            cat = db.execute(text("INSERT INTO nt_cv_catalogo_medicamentos (codigo_cum, nombre) VALUES (:c, :c) "
                                  "RETURNING id"), {"c": cum}).scalar()
            db.execute(text("INSERT INTO nt_cv_medicamentos_nt (id_nota_tecnica, id_catalogo, poblacion, costo_unitario) "
                            "VALUES (:n, :c, 3, 100)"), {"n": id_nt, "c": cat})
        # Insertados directo en la BD: se recalcula el valor para que la NT quede coherente al enviarla
        from app.repositories.nota_items_repository import NotaItemsRepository
        NotaItemsRepository(db).recalcular_totales(id_nt)
    assert_estandar(client.post(f"/api/notas/{id_nt}/enviar-concertacion", headers=h), 200)
    return id_nt


def test_excluir_en_concertacion_y_devolver_restaura_todo(client, db, h_admin, poblacion_pgp):
    """Se envían N servicios; Concertación excluye 2, cambia una tarifa y el período; al DEVOLVER la NT
    vuelve con los N servicios, las tarifas y el período enviados y el mismo valor (564 → 564)."""
    id_nt = _en_concertacion(client, db, h_admin)
    enviados, valor_enviado, periodo_enviado = _filas(db, id_nt), _valor(db, id_nt), _periodo(db, id_nt)
    ids = sorted(enviados)
    meds = [r[0] for r in db.execute(text("SELECT id FROM nt_cv_medicamentos_nt WHERE id_nota_tecnica = :i ORDER BY id"),
                                     {"i": id_nt})]
    # Concertación: tarifa por CUPS + excluir 2 servicios y 1 medicamento + otro período
    cups = db.execute(text("SELECT c.codigo_cups FROM nt_cv_servicios_nt s JOIN nt_cv_catalogo_servicios c "
                           "ON c.id = s.id_catalogo WHERE s.id = :i"), {"i": ids[-1]}).scalar()
    assert_estandar(client.put(f"/api/notas/{id_nt}/tarifa-cups", headers=h_admin,
                               json={"codigo_cups": cups, "tarifa": 777}), 200)
    d = assert_estandar(client.put(f"/api/notas/{id_nt}/ajustes-concertacion", headers=h_admin, json={
        "periodo_meses": 6, "excluir_servicios": ids[:2], "excluir_medicamentos": meds[:1]}), 200)["data"]
    assert (d["excluidos_svc"], d["excluidos_med"]) == (2, 1)
    # Las filas NO se borran: siguen todas, 2 marcadas; el valor ya no las cuenta
    filas = _filas(db, id_nt)
    assert set(filas) == set(enviados) and sum(1 for f in filas.values() if f[0]) == 2
    vigentes = db.execute(text("SELECT COALESCE(SUM(costo_total),0) FROM nt_cv_servicios_nt "
                               "WHERE id_nota_tecnica = :i AND NOT excluido_concertacion"), {"i": id_nt}).scalar()
    assert db.execute(text("SELECT valor_total_servicios FROM notas_tecnicas WHERE id = :i"), {"i": id_nt}).scalar() == vigentes
    # Detalle del modal «Contrato»: cuenta solo lo vigente y muestra lo excluido aparte
    rc = assert_estandar(client.get(f"/api/notas/{id_nt}/resumen-envio", headers=h_admin), 200)["data"]
    assert (rc["servicios"], rc["servicios_excluidos"]) == (len(enviados) - 2, 2)
    assert (rc["medicamentos"], rc["medicamentos_excluidos"]) == (len(meds) - 1, 1)
    assert rc["valor_total"] == _valor(db, id_nt)
    # Restaurar uno en Concertación
    assert_estandar(client.put(f"/api/notas/{id_nt}/ajustes-concertacion", headers=h_admin, json={
        "periodo_meses": 6, "restaurar_servicios": ids[:1]}), 200)
    assert sum(1 for f in _filas(db, id_nt).values() if f[0]) == 1

    # DEVOLVER → la NT de Proyección queda EXACTAMENTE como se envió
    r = assert_estandar(client.post(f"/api/notas/{id_nt}/devolver", headers=h_admin,
                                    json={"observaciones": "Ajustar población"}), 200)["data"]
    assert r["restaurado"]["servicios_restaurados"] == 1 and r["restaurado"]["medicamentos_restaurados"] == 1
    assert _filas(db, id_nt) == enviados                      # mismas filas, sin marcas, tarifas enviadas
    assert _periodo(db, id_nt) == periodo_enviado and _valor(db, id_nt) == valor_enviado
    assert db.execute(text("SELECT COUNT(*) FROM nt_cv_medicamentos_nt WHERE id_nota_tecnica = :i "
                           "AND excluido_concertacion"), {"i": id_nt}).scalar() == 0
    assert db.execute(text("SELECT COUNT(*) FROM auditoria_log WHERE id_registro = :i AND accion IN "
                           "('EXCLUSION_CONCERTACION', 'RESTAURAR_AL_DEVOLVER')"), {"i": id_nt}).scalar() == 3
    # En Proyección el listado muestra todas las filas vigentes
    items = assert_estandar(client.get(f"/api/notas/{id_nt}/servicios", headers=h_admin), 200)["data"]["items"]
    assert len(items) == len(enviados) and not any(i["excluido_concertacion"] for i in items)


def test_contrato_conserva_exclusiones_y_evaluacion_las_omite(client, db, h_admin, poblacion_pgp):
    id_nt = _en_concertacion(client, db, h_admin, con_med=False)
    ids = sorted(_filas(db, id_nt))
    assert_estandar(client.put(f"/api/notas/{id_nt}/ajustes-concertacion", headers=h_admin,
                               json={"periodo_meses": 12, "excluir_servicios": ids[:3]}), 200)
    assert_estandar(client.post(f"/api/notas/{id_nt}/asignar-contrato", headers=h_admin, json={
        "numero_contrato": "QA-EXC", "fecha_inicio": "2027-01-01", "fecha_fin": "2027-12-31"}), 200)
    assert sum(1 for f in _filas(db, id_nt).values() if f[0]) == 3          # la versión contratada las conserva
    from app.repositories.evaluacion_repository import EvaluacionRepository
    actividades = EvaluacionRepository(db).actividades_nt(id_nt)
    assert len(actividades) == len(ids) - 3 and not {a["id_servicio_nt"] for a in actividades} & set(ids[:3])
    # Ya con contrato no se pueden excluir más (bloqueo por etapa)
    assert_estandar(client.put(f"/api/notas/{id_nt}/ajustes-concertacion", headers=h_admin,
                               json={"periodo_meses": 12, "excluir_servicios": ids[3:4]}), 409)


def test_excluir_fila_de_otra_nt_404_sin_cambios(client, db, h_admin, poblacion_pgp):
    id_nt = _en_concertacion(client, db, h_admin, con_med=False)
    ids = sorted(_filas(db, id_nt))
    assert_estandar(client.put(f"/api/notas/{id_nt}/ajustes-concertacion", headers=h_admin,
                               json={"periodo_meses": 12, "excluir_servicios": [ids[0], 99999999]}), 404)
    assert not any(f[0] for f in _filas(db, id_nt).values())


def test_calcular_concertacion_suma_solo_vigentes_para_el_periodo(client, db, h_admin, poblacion_pgp):
    """«Calcular» / «Guardar ajustes» en Concertación: el valor = Σ función única (período ajustado) de los
    servicios VIGENTES + Σ costo del período de los medicamentos vigentes (sin los excluidos)."""
    from app.services.calculo_servicio import calcular_medicamento, calcular_servicio, total_medicamentos
    id_nt = _en_concertacion(client, db, h_admin)
    ids = sorted(_filas(db, id_nt))
    med = db.execute(text("SELECT id FROM nt_cv_medicamentos_nt WHERE id_nota_tecnica = :i ORDER BY id LIMIT 1"),
                     {"i": id_nt}).scalar()
    # Medicamentos de la NT: los 2 de prueba más los del catálogo activo (si el catálogo está cargado)
    n_meds = db.execute(text("SELECT COUNT(*) FROM nt_cv_medicamentos_nt WHERE id_nota_tecnica = :i"),
                        {"i": id_nt}).scalar()
    assert_estandar(client.put(f"/api/notas/{id_nt}/ajustes-concertacion", headers=h_admin, json={
        "periodo_meses": 5, "excluir_servicios": ids[:4], "excluir_medicamentos": [med]}), 200)
    svc = db.execute(text("""SELECT s.poblacion_esperada, s.tarifa, c.frec_gpc
        FROM nt_cv_servicios_nt s JOIN nt_cv_catalogo_servicios c ON c.id = s.id_catalogo
        WHERE s.id_nota_tecnica = :i AND NOT s.excluido_concertacion"""), {"i": id_nt}).all()
    meds = db.execute(text("""SELECT poblacion, frec_mensual_cache, costo_unitario FROM nt_cv_medicamentos_nt
        WHERE id_nota_tecnica = :i AND NOT excluido_concertacion"""), {"i": id_nt}).all()
    esperado_svc = sum(calcular_servicio(5, g, p, t)["valor_total"] for p, t, g in svc)
    esperado_med = total_medicamentos(calcular_medicamento(p, f, cu, 5)["costo_periodo"] for p, f, cu in meds)
    assert len(svc) == len(ids) - 4 and len(meds) == n_meds - 1
    assert db.execute(text("SELECT valor_total_servicios, valor_total_medicamentos FROM notas_tecnicas WHERE id = :i"),
                      {"i": id_nt}).one() == (esperado_svc, esperado_med)


# ───────── PERIODO del contrato = DATEDIF(inicio; fin + 1; "M") (Plantilla 2027 V2) ─────────
def test_asignar_contrato_fija_periodo_por_datedif_y_recalcula(client, db, h_admin, poblacion_pgp):
    """Vigencia 01/01/2027–30/06/2027 → PERIODO 6: periodo_meses = 6 y el valor contratado se recalcula
    con ese período (servicios Σ O + medicamentos Σ N)."""
    from app.services.calculo_servicio import calcular_medicamento, calcular_servicio, total_medicamentos
    id_nt = _en_concertacion(client, db, h_admin)
    d = assert_estandar(client.post(f"/api/notas/{id_nt}/asignar-contrato", headers=h_admin, json={
        "numero_contrato": "QA-DATEDIF", "fecha_inicio": "2027-01-01", "fecha_fin": "2027-06-30"}), 200)["data"]
    assert d["periodo_meses"] == 6
    assert db.execute(text("SELECT periodo_meses FROM nt_cv_datos_basicos WHERE id_nota_tecnica = :i"),
                      {"i": id_nt}).scalar() == 6
    svc = db.execute(text("""SELECT s.poblacion_esperada, s.tarifa, c.frec_gpc FROM nt_cv_servicios_nt s
        JOIN nt_cv_catalogo_servicios c ON c.id = s.id_catalogo
        WHERE s.id_nota_tecnica = :i AND NOT s.excluido_concertacion"""), {"i": id_nt}).all()
    meds = db.execute(text("""SELECT poblacion, frec_mensual_cache, costo_unitario FROM nt_cv_medicamentos_nt
        WHERE id_nota_tecnica = :i AND NOT excluido_concertacion"""), {"i": id_nt}).all()
    esperado = (sum(calcular_servicio(6, g, p, t)["valor_total"] for p, t, g in svc)
                + total_medicamentos(calcular_medicamento(p, f, cu, 6)["costo_periodo"] for p, f, cu in meds))
    assert d["valor_total"] == esperado
    assert db.execute(text("SELECT valor_nota_tecnica FROM nt_cv_datos_basicos WHERE id_nota_tecnica = :i"),
                      {"i": id_nt}).scalar() == esperado


def test_asignar_contrato_de_menos_de_un_mes_422(client, db, h_admin, poblacion_pgp):
    """PERIODO > 0: una vigencia de menos de un mes completo (DATEDIF = 0) se rechaza sin cambios."""
    id_nt = _en_concertacion(client, db, h_admin, con_med=False)
    j = assert_estandar(client.post(f"/api/notas/{id_nt}/asignar-contrato", headers=h_admin, json={
        "numero_contrato": "QA-CORTO", "fecha_inicio": "2027-03-10", "fecha_fin": "2027-03-20"}), 422)
    assert "al menos un mes" in j["message"]
    assert _estado(db, id_nt) == "REVISION_PSS"


def test_migracion_0009_lleva_las_nt_de_concertacion_a_la_v2(client, db, h_admin, poblacion_pgp):
    """NT en Concertación con tarifas anteriores ($0) y valor viejo: la 0009 aplica la tarifa del
    catálogo por CUPS (salvo las ajustadas en Concertación), recalcula sin las excluidas y audita."""
    import importlib.util
    from pathlib import Path

    from app.services.calculo_servicio import calcular_servicio

    ruta = Path(__file__).resolve().parents[1] / "migrations" / "versions" / "0009_nt_concertacion_v2.py"
    spec = importlib.util.spec_from_file_location("m0009", ruta)
    m0009 = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m0009)

    id_nt = _en_concertacion(client, db, h_admin, con_med=False)
    ids = sorted(_filas(db, id_nt))
    # Estado anterior a la V2: tarifas en $0 sin versión enviada y un valor guardado viejo
    db.execute(text("UPDATE nt_cv_servicios_nt SET tarifa = 0, tarifa_enviada = NULL WHERE id_nota_tecnica = :i"),
               {"i": id_nt})
    # Una fila con tarifa AJUSTADA en Concertación (enviada 0 → 777) y otra excluida
    db.execute(text("UPDATE nt_cv_servicios_nt SET tarifa = 777, tarifa_enviada = 0 WHERE id = :i"), {"i": ids[-1]})
    db.execute(text("UPDATE nt_cv_servicios_nt SET excluido_concertacion = TRUE WHERE id = :i"), {"i": ids[0]})
    db.execute(text("UPDATE notas_tecnicas SET valor_total_servicios = 1, valor_total_medicamentos = 0 WHERE id = :i"),
               {"i": id_nt})

    r = m0009.recalcular(db.connection())[id_nt]
    filas = db.execute(text("""
        SELECT s.id, s.tarifa, s.tarifa_enviada, s.poblacion_esperada, s.excluido_concertacion, c.frec_gpc,
               c.tarifa_referencia
          FROM nt_cv_servicios_nt s JOIN nt_cv_catalogo_servicios c ON c.id = s.id_catalogo
         WHERE s.id_nota_tecnica = :i"""), {"i": id_nt}).mappings().all()
    for f in filas:
        if f["id"] == ids[-1]:
            assert (f["tarifa"], f["tarifa_enviada"]) == (777, 0)                  # ajuste respetado
        else:
            assert f["tarifa"] == f["tarifa_enviada"] == f["tarifa_referencia"]    # catálogo por CUPS
    p = _periodo(db, id_nt)
    esperado = sum(calcular_servicio(p, f["frec_gpc"], f["poblacion_esperada"], f["tarifa"])["valor_total"]
                   for f in filas if not f["excluido_concertacion"])
    assert r["antes"] == 1 and r["despues"] == esperado == _valor(db, id_nt)
    assert r["tarifas"] == len(ids) - 1
    assert db.execute(text("SELECT COUNT(*) FROM auditoria_log WHERE id_registro = :i AND accion = 'RECALCULO_V2'"),
                      {"i": id_nt}).scalar() == 1
    # Idempotente: una segunda ejecución no cambia nada ni vuelve a auditar
    assert m0009.recalcular(db.connection())[id_nt] == {"antes": esperado, "despues": esperado, "tarifas": 0}
    assert db.execute(text("SELECT COUNT(*) FROM auditoria_log WHERE id_registro = :i AND accion = 'RECALCULO_V2'"),
                      {"i": id_nt}).scalar() == 1


# ───────── Excel de la NT desde Concertación = versión de Concertación ─────────
def test_excel_de_concertacion_refleja_tarifa_por_cups_y_exclusiones(client, db, h_admin, poblacion_pgp):
    """«Descargar NT-RCCVM (Excel)» en Concertación: la hoja NT_RCV de la Plantilla 2027 V2 (PLANTILLA 1)
    trae la tarifa asignada por CUPS como VALOR UNITARIO en TODAS las filas de ese CUPS, con su VALOR
    TOTAL (O = N × L) recalculado; NO trae los servicios excluidos; y el VALOR CONTRATADO = valor guardado.
    La versión enviada (snapshot / tarifa_enviada) no cambia."""
    import io

    from openpyxl import load_workbook

    from app.services.calculo_servicio import calcular_servicio
    from app.services.plantilla_nt_service import archivo_de_plantilla
    if archivo_de_plantilla("PLANTILLA 1") is None:
        pytest.skip("El archivo de la PLANTILLA 1 no está en app/data/plantillas_nt (se versiona en el repositorio)")
    db.execute(text("UPDATE prestadores SET plantilla = 'PLANTILLA 1' WHERE TRIM(codigo_habilitacion) = :c"),
               {"c": COD})
    id_nt = _en_concertacion(client, db, h_admin, con_med=False)
    filas = db.execute(text("""SELECT s.id, TRIM(c.codigo_cups) AS cups, s.tarifa_enviada
        FROM nt_cv_servicios_nt s JOIN nt_cv_catalogo_servicios c ON c.id = s.id_catalogo
        WHERE s.id_nota_tecnica = :i ORDER BY s.id"""), {"i": id_nt}).mappings().all()
    # CUPS con varias filas (para comprobar «todas las filas del CUPS»)
    por_cups: dict = {}
    for f in filas:
        por_cups.setdefault(f["cups"], []).append(f["id"])
    cups = max(por_cups, key=lambda k: len(por_cups[k]))
    assert len(por_cups[cups]) > 1
    enviadas = {f["id"]: f["tarifa_enviada"] for f in filas}
    # Concertación: tarifa 4.321 al CUPS y se excluyen 2 servicios de OTROS CUPS («Guardar ajustes»)
    assert_estandar(client.put(f"/api/notas/{id_nt}/tarifa-cups", headers=h_admin,
                               json={"codigo_cups": cups, "tarifa": 4321}), 200)
    excluidos = [f["id"] for f in filas if f["cups"] != cups][:2]
    assert_estandar(client.put(f"/api/notas/{id_nt}/ajustes-concertacion", headers=h_admin,
                               json={"periodo_meses": 12, "excluir_servicios": excluidos}), 200)

    r = client.get(f"/api/notas/{id_nt}/poblacion-excel", headers=h_admin)
    assert r.status_code == 200, r.text
    ws = load_workbook(io.BytesIO(r.content), data_only=True)["NT_RCV"]
    vigentes = db.execute(text("""SELECT TRIM(c.codigo_cups), c.frec_gpc, s.poblacion_esperada, s.tarifa
        FROM nt_cv_servicios_nt s JOIN nt_cv_catalogo_servicios c ON c.id = s.id_catalogo
        WHERE s.id_nota_tecnica = :i AND NOT s.excluido_concertacion ORDER BY s.id"""), {"i": id_nt}).all()
    assert len(vigentes) == len(filas) - 2
    # Una fila por servicio VIGENTE (fila 28 en adelante) y luego «Costo total:»
    assert ws[f"N{28 + len(vigentes)}"].value == "Costo total:"
    p, total = _periodo(db, id_nt), 0
    for i, (c, gpc, pob, tar) in enumerate(vigentes, start=28):
        assert str(ws[f"G{i}"].value) == c and ws[f"N{i}"].value == tar
        o = calcular_servicio(p, gpc, pob, tar)["valor_total"]
        assert ws[f"O{i}"].value == o
        if c == cups:
            assert tar == 4321 and o == 4321 * ws[f"L{i}"].value          # O = VALOR UNITARIO × L
        total += o
    assert sum(1 for v in vigentes if v[0] == cups) == len(por_cups[cups])   # todas las filas del CUPS
    assert ws[f"O{28 + len(vigentes)}"].value == total == _valor(db, id_nt)
    fila_valor = next(f for f in range(3, 21) if str(ws.cell(f, 2).value or "").upper().startswith("VALOR"))
    assert ws.cell(fila_valor, 3).value == _valor(db, id_nt)                 # VALOR CONTRATADO
    # La versión enviada no cambia (al devolver se restauran tarifas y filas)
    assert dict(db.execute(text("SELECT id, tarifa_enviada FROM nt_cv_servicios_nt WHERE id_nota_tecnica = :i"),
                           {"i": id_nt}).all()) == enviadas


def test_direccion_de_la_poblacion_llega_a_la_foto_y_al_excel_de_la_nt(client, db, h_admin, poblacion_pgp):
    """La DIRECCION cargada en población susceptible se copia a la foto de la NT
    (nt_cv_base_susceptible) y sale en la columna Q (DIRECCION) de BASE POBLACION SUCEPTIBLE."""
    import io

    from openpyxl import load_workbook

    from app.services.plantilla_nt_service import archivo_de_plantilla
    id_nt = assert_estandar(_generar(client, h_admin), 200)["data"]["id"]
    foto = dict(db.execute(text("SELECT identificacion, direccion FROM nt_cv_base_susceptible "
                                "WHERE id_nota_tecnica = :i"), {"i": id_nt}).all())
    assert foto == {"QANT1": "CALLE QA 1", "QANT2": None, "QANT3": None}
    if archivo_de_plantilla("PLANTILLA 1") is None:
        pytest.skip("El archivo de la PLANTILLA 1 no está en app/data/plantillas_nt (se versiona en el repositorio)")
    db.execute(text("UPDATE prestadores SET plantilla = 'PLANTILLA 1' WHERE TRIM(codigo_habilitacion) = :c"),
               {"c": COD})
    r = client.get(f"/api/notas/{id_nt}/poblacion-excel", headers=h_admin)
    assert r.status_code == 200, r.text
    ws = load_workbook(io.BytesIO(r.content), read_only=True)["BASE POBLACION SUCEPTIBLE"]
    filas = {f[2]: f[16] for f in ws.iter_rows(min_row=2, max_row=4, values_only=True)}   # C → Q
    assert filas == {"QANT1": "CALLE QA 1", "QANT2": None, "QANT3": None}
    # PATOLOGIA (T) como en la BD: «MIXTO», no «MIXTOS» (la hoja de la NT cuenta «MIXTO» en H4 y C24)
    pats = {f[2]: f[19] for f in ws.iter_rows(min_row=2, max_row=4, values_only=True)}   # C → T
    assert pats == {"QANT1": "HTA", "QANT2": "DM", "QANT3": "MIXTO"}
