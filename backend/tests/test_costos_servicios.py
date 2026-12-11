"""Costos de servicios en la NT y en el catálogo con la función única (fórmulas de la Plantilla 2027 V2)."""
import pytest
from sqlalchemy import text

from app.services import carga_service as cs
from app.services.calculo_servicio import calcular_medicamento, calcular_servicio, total_medicamentos
from tests.conftest import assert_estandar, excel, fila_susceptible, prestador, subir_carga

COD = "522240091401"


def _valor_esperado(db, id_nt):
    """Σ VALOR TOTAL de cada servicio vigente (como el =SUM(O…) de la V2), recalculado con la función única."""
    p = db.execute(text("SELECT periodo_meses FROM nt_cv_datos_basicos WHERE id_nota_tecnica = :i"), {"i": id_nt}).scalar()
    filas = db.execute(text("""SELECT c.frec_gpc, s.poblacion_esperada, s.tarifa, s.costo_total, s.excluido_concertacion
        FROM nt_cv_servicios_nt s JOIN nt_cv_catalogo_servicios c ON c.id = s.id_catalogo
        WHERE s.id_nota_tecnica = :i"""), {"i": id_nt}).all()
    total = 0
    for gpc, pob, tar, costo, excluido in filas:
        r = calcular_servicio(p, gpc, pob, tar)
        assert costo == r["valor_total"], "la columna VALOR TOTAL debe ser O = valor unitario × intervenciones anuales"
        if not excluido:
            total += r["valor_total"]
    return total


def _valor_nt(db, id_nt):
    return db.execute(text("""SELECT nt.valor_total_servicios, db.valor_nota_tecnica FROM notas_tecnicas nt
        JOIN nt_cv_datos_basicos db ON db.id_nota_tecnica = nt.id WHERE nt.id = :i"""), {"i": id_nt}).first()


def asignar_tarifas(db, id_nt):
    """Las NT nacen con VALOR UNITARIO 0: asigna a cada servicio la tarifa del catálogo por CUPS directo en la
    BD (como lo haría «Actualizar tarifas») y recalcula los totales. Se revierte al terminar la prueba."""
    from app.repositories.nota_items_repository import NotaItemsRepository
    db.execute(text("""UPDATE nt_cv_servicios_nt s SET tarifa = c.tarifa_referencia
        FROM nt_cv_catalogo_servicios c WHERE c.id = s.id_catalogo AND s.id_nota_tecnica = :i"""), {"i": id_nt})
    NotaItemsRepository(db).recalcular_totales(id_nt)


@pytest.fixture
def nt_nueva(client, db, h_admin):
    p = prestador(db, COD)
    # Tarifas > 0 en el catálogo (dentro de la transacción de la prueba): la NT NO las toma (nace en 0);
    # las pruebas que necesitan valores los asignan con asignar_tarifas o «Actualizar tarifas»
    db.execute(text("UPDATE nt_cv_catalogo_servicios SET tarifa_referencia = 1000 + id % 97 WHERE tarifa_referencia = 0"))
    h = cs.PLANTILLA_HEADERS["susceptible"]
    filas = [fila_susceptible(p, identificacion=f"QACOS{i}", patologia=pat, estadio_erc=est)
             for i, (pat, est) in enumerate([("HTA", "1"), ("DM", "2"), ("MIXTO", "SIN ESTADIO")])]
    assert_estandar(subir_carga(client, h_admin, "susceptible", excel(h, [[f.get(c) for c in h] for f in filas])), 200)
    d = assert_estandar(client.post("/api/notas/generar", headers=h_admin,
                                    json={"filtros": {"cod": COD, "modalidad_pago": "PGP"}, "periodo_meses": 12}), 200)["data"]
    return d["id"]


def test_generar_deja_valores_unitarios_y_totales_en_0(client, db, h_admin, nt_nueva):
    """La NT nueva nace con VALOR UNITARIO (servicios) y COSTO UNITARIO (medicamentos) en 0 aunque el catálogo
    tenga valores, con los totales en 0 y el contador de ítems sin tarifa del resumen de envío."""
    tarifas = db.execute(text("SELECT DISTINCT tarifa FROM nt_cv_servicios_nt WHERE id_nota_tecnica = :i"),
                         {"i": nt_nueva}).scalars().all()
    costos = db.execute(text("SELECT DISTINCT costo_unitario FROM nt_cv_medicamentos_nt WHERE id_nota_tecnica = :i"),
                        {"i": nt_nueva}).scalars().all()
    assert tarifas == [0] and set(costos) <= {0}
    assert db.execute(text("SELECT COUNT(*) FROM nt_cv_catalogo_servicios WHERE activo AND tarifa_referencia > 0")).scalar()
    assert tuple(_valor_nt(db, nt_nueva)) == (0, 0) and _valor_esperado(db, nt_nueva) == 0
    n_svc, n_med = db.execute(text("""SELECT
        (SELECT COUNT(*) FROM nt_cv_servicios_nt WHERE id_nota_tecnica = :i AND NOT excluido_concertacion),
        (SELECT COUNT(*) FROM nt_cv_medicamentos_nt WHERE id_nota_tecnica = :i AND NOT excluido_concertacion)"""),
        {"i": nt_nueva}).one()
    r = assert_estandar(client.get(f"/api/notas/{nt_nueva}/resumen-envio", headers=h_admin), 200)["data"]
    assert (r["servicios_sin_tarifa"], r["medicamentos_sin_tarifa"]) == (n_svc, n_med) and n_svc > 0
    assert r["puede_enviar"]                         # sin tarifa se advierte, pero se puede enviar


def test_con_tarifas_asignadas_usa_la_formula_de_la_plantilla(client, db, h_admin, nt_nueva):
    asignar_tarifas(db, nt_nueva)
    esperado = _valor_esperado(db, nt_nueva)
    assert esperado > 0
    assert tuple(_valor_nt(db, nt_nueva)) == (esperado, esperado)     # medicamentos en 0: valor NT = servicios
    r = assert_estandar(client.get(f"/api/notas/{nt_nueva}/resumen-envio", headers=h_admin), 200)["data"]
    assert r["servicios_sin_tarifa"] == db.execute(text(
        "SELECT COUNT(*) FROM nt_cv_servicios_nt WHERE id_nota_tecnica = :i AND tarifa = 0"), {"i": nt_nueva}).scalar()


def test_listado_de_servicios_trae_columnas_calculadas(client, h_admin, nt_nueva):
    d = assert_estandar(client.get(f"/api/notas/{nt_nueva}/servicios", headers=h_admin), 200)["data"]
    assert d["periodo_meses"] == 12
    s = next(x for x in d["items"] if x["poblacion_esperada"] > 0)
    r = calcular_servicio(12, s["frec_gpc"], s["poblacion_esperada"], s["tarifa"])
    for k in ("frecuencia_uso", "intervenciones_anual", "intervenciones_mensual", "valor_unitario", "valor_total"):
        assert s[k] == pytest.approx(r[k]), k
    # Columnas de la V2 que vienen del catálogo (incluida SEXO)
    assert {"patologia", "estadio", "servicios_habilitados", "sexo", "agrupador", "desc_agrupador",
            "codigo_cups", "descripcion", "frec_gpc"} <= set(s)


def test_cambiar_periodo_en_concertacion_recalcula_con_roundup(client, db, h_admin, nt_nueva):
    asignar_tarifas(db, nt_nueva)
    tarifas = lambda: dict(db.execute(text(  # noqa: E731
        "SELECT id, tarifa FROM nt_cv_servicios_nt WHERE id_nota_tecnica = :i"), {"i": nt_nueva}).all())
    antes = tarifas()
    client.post(f"/api/notas/{nt_nueva}/enviar-concertacion", headers=h_admin)
    d = assert_estandar(client.put(f"/api/notas/{nt_nueva}/ajustes-concertacion", headers=h_admin,
                                   json={"periodo_meses": 6}), 200)["data"]
    esperado = _valor_esperado(db, nt_nueva)
    assert d["valor_nota_tecnica"] == esperado == _valor_nt(db, nt_nueva)[1] and esperado > 0
    assert tarifas() == antes                       # el cambio de período no toca los valores unitarios
    # Las actividades ANUALES cuentan una vez en 6 meses: K = MIN(6; ROUNDUP(6/12)) = 1
    fa = db.execute(text("""SELECT DISTINCT s.frec_anual_cache FROM nt_cv_servicios_nt s JOIN nt_cv_catalogo_servicios c
        ON c.id = s.id_catalogo WHERE s.id_nota_tecnica = :i AND c.frec_gpc = 'ANUAL'"""), {"i": nt_nueva}).scalars().all()
    assert [float(x) for x in fa] == [1.0]


def test_tarifa_por_cups_recalcula_con_la_formula(client, db, h_admin, nt_nueva):
    client.post(f"/api/notas/{nt_nueva}/enviar-concertacion", headers=h_admin)
    cups = db.execute(text("""SELECT c.codigo_cups FROM nt_cv_servicios_nt s JOIN nt_cv_catalogo_servicios c ON c.id = s.id_catalogo
        WHERE s.id_nota_tecnica = :i AND s.poblacion_esperada > 0 LIMIT 1"""), {"i": nt_nueva}).scalar()
    r = assert_estandar(client.put(f"/api/notas/{nt_nueva}/tarifa-cups", headers=h_admin,
                                   json={"codigo_cups": cups, "tarifa": 99999}), 200)["data"]
    assert r["valor_total_servicios"] == _valor_esperado(db, nt_nueva)


# ───────────────────────────── Catálogo «Modificar Tecnologías» ─────────────────────────────
def _svc(**c):
    base = {"patologia": "DM", "estadio": "1y2", "codigo_cups": "QA0001", "descripcion": "SERVICIO QA",
            "servicios_habilitados": 1, "frec_gpc": "TRIMESTRAL", "frec_anual": 999, "frec_mensual": 999,
            "desc_agrupador": "LABORATORIO CLÍNICO", "agrupador": "XX",
            "tarifa_referencia": 1000, "activo": True}
    base.update(c)
    return base


def test_catalogo_calcula_frecuencias_de_referencia(client, db, h_admin):
    """Las frecuencias NO se toman del formulario: se calculan de la periodicidad (12 meses)."""
    assert_estandar(client.post("/api/catalogos/servicios", headers=h_admin, json=_svc(frec_gpc="trimestral")), 200)
    fila = db.execute(text("SELECT frec_gpc, frec_anual, frec_mensual FROM nt_cv_catalogo_servicios WHERE codigo_cups='QA0001'")).first()
    assert fila[0] == "TRIMESTRAL" and float(fila[1]) == 4 and float(fila[2]) == pytest.approx(0.333333)


@pytest.mark.parametrize("desc, codigo", [
    ("CONSULTA, MEDICIONES ANATÓMICAS, FISIOLÓGICAS, EXÁMENES MANUALES Y ANATOMOPATOLÓGICOS", "89"),
    ("IMAGENOLOGÍA CON OTRAS TÉCNICAS NO RADIOLÓGICAS", "88"),
    ("LABORATORIO CLÍNICO", "90"),
])
def test_catalogo_agrupador_guarda_su_codigo(client, db, h_admin, desc, codigo):
    """El código del agrupador sale de la descripción elegida (el «XX» del formulario se ignora)."""
    assert_estandar(client.post("/api/catalogos/servicios", headers=h_admin, json=_svc(desc_agrupador=desc)), 200)
    fila = db.execute(text("SELECT agrupador, desc_agrupador FROM nt_cv_catalogo_servicios WHERE codigo_cups='QA0001'")).first()
    assert tuple(fila) == (codigo, desc)


@pytest.mark.parametrize("cambios", [{"frec_gpc": "CADA RATO"}, {"frec_gpc": ""}, {"servicios_habilitados": -1},
                                     {"servicios_habilitados": 1.5}, {"tarifa_referencia": -10},
                                     {"desc_agrupador": "OTRO AGRUPADOR"}, {"desc_agrupador": ""}])
def test_catalogo_valida_entradas(client, h_admin, cambios):
    assert_estandar(client.post("/api/catalogos/servicios", headers=h_admin, json=_svc(**cambios)), 422)


def test_catalogo_editar_y_eliminar_audita_sin_error(client, db, h_admin):
    """Editar/eliminar guarda en auditoría el registro anterior (NUMERIC → Decimal) sin error 500."""
    id_ = assert_estandar(client.post("/api/catalogos/servicios", headers=h_admin, json=_svc()), 200)["data"]["id"]
    assert_estandar(client.put(f"/api/catalogos/servicios/{id_}", headers=h_admin, json=_svc(tarifa_referencia=2500)), 200)
    antes = db.execute(text("""SELECT antes FROM auditoria_log WHERE tabla='nt_cv_catalogo_servicios'
        AND id_registro=:i AND accion='UPDATE' ORDER BY id DESC LIMIT 1"""), {"i": id_}).scalar()
    assert antes["frec_anual"] == 4 and antes["tarifa_referencia"] == 1000
    assert_estandar(client.delete(f"/api/catalogos/svc/{id_}", headers=h_admin), 200)


@pytest.mark.parametrize("gpc, guardado", [
    ("Única vez", "UNICA VEZ"),
    ("A LOS 3 MESES DE LA PRIMERA", "A LOS 3 MESES DE LA PRIMERA"),
    ("A LOS 3 MESES  DE INICIAL", "A LOS 3 MESES DE INICIAL"),      # doble espacio del Excel
])
def test_catalogo_acepta_unica_vez(client, db, h_admin, gpc, guardado):
    """Controles de seguimiento («A LOS n MESES DE …») = ÚNICA VEZ: H = 1 en el período de referencia."""
    assert_estandar(client.post("/api/catalogos/servicios", headers=h_admin, json=_svc(frec_gpc=gpc)), 200)
    fila = db.execute(text("SELECT frec_gpc, frec_anual, frec_mensual FROM nt_cv_catalogo_servicios WHERE codigo_cups='QA0001'")).first()
    assert fila[0] == guardado and float(fila[1]) == 1 and float(fila[2]) == pytest.approx(0.083333)


@pytest.mark.parametrize("enviada", ["MIXTO", "MIXTOS", "mixto"])
def test_catalogo_guarda_mixto(client, db, h_admin, enviada):
    """La BD solo admite MIXTO; «MIXTOS» (valor anterior) se acepta y se guarda como MIXTO."""
    assert_estandar(client.post("/api/catalogos/servicios", headers=h_admin, json=_svc(patologia=enviada)), 200)
    assert db.execute(text("SELECT patologia FROM nt_cv_catalogo_servicios WHERE codigo_cups='QA0001'")).scalar() == "MIXTO"


# ───────────── Guardar en todos los registros del mismo CUPS ─────────────
@pytest.fixture
def grupo_cups(client, db, h_admin):
    """3 registros con el CUPS QA0001 (distinta patología/estadio/frecuencia) → ids."""
    ids = []
    for pat, est, gpc in [("DM", "1y2", "ANUAL"), ("HTA", "3A", "SEMESTRAL"), ("MIXTO", "5", "MENSUAL")]:
        r = client.post("/api/catalogos/servicios", headers=h_admin, json=_svc(patologia=pat, estadio=est, frec_gpc=gpc))
        ids.append(assert_estandar(r, 200)["data"]["id"])
    return ids


def _filas_qa(db):
    return db.execute(text("""SELECT id, patologia, estadio, frec_gpc, tarifa_referencia, descripcion
        FROM nt_cv_catalogo_servicios WHERE codigo_cups='QA0001' ORDER BY id""")).all()


def test_resumen_mismo_cups(client, h_admin, grupo_cups):
    d = assert_estandar(client.get(f"/api/catalogos/servicios/{grupo_cups[0]}/mismo-cups", headers=h_admin), 200)["data"]
    assert d["codigo_cups"] == "QA0001" and d["total"] == 3
    assert d["valores"]["frec_gpc"] == ["ANUAL", "MENSUAL", "SEMESTRAL"]


def test_guardar_tarifa_aplica_a_todo_el_cups(client, db, h_admin, grupo_cups):
    """Solo el campo cambiado (tarifa) se iguala; patología, estadio y frecuencia de cada fila se conservan."""
    r = assert_estandar(client.put(f"/api/catalogos/servicios/{grupo_cups[0]}", headers=h_admin,
                                   json=_svc(frec_gpc="ANUAL", tarifa_referencia=7777, campos_cups=["tarifa_referencia"])), 200)
    assert r["data"]["actualizados"] == 3 and r["message"] == "Servicio QA0001 actualizado en 3 registros."
    filas = _filas_qa(db)
    assert [f.tarifa_referencia for f in filas] == [7777] * 3
    assert [(f.patologia, f.estadio, f.frec_gpc) for f in filas] == [("DM", "1y2", "ANUAL"), ("HTA", "3A", "SEMESTRAL"), ("MIXTO", "5", "MENSUAL")]
    n = db.execute(text("""SELECT COUNT(*) FROM auditoria_log WHERE tabla='nt_cv_catalogo_servicios'
        AND accion='UPDATE_CUPS' AND id_registro = ANY(:ids)"""), {"ids": grupo_cups[1:]}).scalar()
    assert n == 2


def test_guardar_frecuencia_y_descripcion_en_el_cups(client, db, h_admin, grupo_cups):
    assert_estandar(client.put(f"/api/catalogos/servicios/{grupo_cups[1]}", headers=h_admin,
                               json=_svc(patologia="HTA", estadio="3A", frec_gpc="TRIMESTRAL", descripcion="NUEVA DESC",
                                         campos_cups=["frec_gpc", "descripcion"])), 200)
    filas = _filas_qa(db)
    assert {(f.frec_gpc, f.descripcion) for f in filas} == {("TRIMESTRAL", "NUEVA DESC")}
    assert [f.tarifa_referencia for f in filas] == [1000] * 3
    fa = db.execute(text("SELECT DISTINCT frec_anual FROM nt_cv_catalogo_servicios WHERE codigo_cups='QA0001'")).scalars().all()
    assert [float(x) for x in fa] == [4.0]                      # frecuencias recalculadas con la periodicidad


def test_guardar_sin_campos_cambiados_solo_el_registro(client, db, h_admin, grupo_cups):
    """Sin campos marcados solo cambia el registro editado (aquí, su descripción)."""
    r = assert_estandar(client.put(f"/api/catalogos/servicios/{grupo_cups[0]}", headers=h_admin,
                                   json=_svc(frec_gpc="ANUAL", descripcion="SOLO ESTE")), 200)
    assert r["data"]["actualizados"] == 1 and r["message"] == "Servicio QA0001 actualizado."
    assert [f.descripcion for f in _filas_qa(db)] == ["SOLO ESTE", "SERVICIO QA", "SERVICIO QA"]


def test_tarifa_es_unica_por_cups(client, db, h_admin, grupo_cups):
    """Catálogo de tarifas por CUPS: la tarifa se iguala en todo el CUPS aunque no se marque el campo,
    y un registro nuevo con un CUPS existente también la iguala (con auditoría por registro)."""
    r = assert_estandar(client.put(f"/api/catalogos/servicios/{grupo_cups[0]}", headers=h_admin,
                                   json=_svc(frec_gpc="ANUAL", tarifa_referencia=5555)), 200)
    assert r["data"]["actualizados"] == 3
    assert [f.tarifa_referencia for f in _filas_qa(db)] == [5555] * 3
    assert_estandar(client.post("/api/catalogos/servicios", headers=h_admin,
                                json=_svc(patologia="DM", estadio="5", tarifa_referencia=6000)), 200)
    assert {f.tarifa_referencia for f in _filas_qa(db)} == {6000}


@pytest.mark.parametrize("sexo, guardado", [(None, "AMBOS"), ("femenino", "FEMENINO"), ("MASCULINO", "MASCULINO")])
def test_catalogo_guarda_sexo(client, db, h_admin, sexo, guardado):
    cuerpo = _svc(**({"sexo": sexo} if sexo else {}))
    assert_estandar(client.post("/api/catalogos/servicios", headers=h_admin, json=cuerpo), 200)
    assert db.execute(text("SELECT sexo FROM nt_cv_catalogo_servicios WHERE codigo_cups='QA0001'")).scalar() == guardado


def test_catalogo_sexo_no_valido_422(client, h_admin):
    assert_estandar(client.post("/api/catalogos/servicios", headers=h_admin, json=_svc(sexo="OTRO")), 422)


def test_guardar_mismo_cups_campo_no_permitido_422_sin_cambios(client, db, h_admin, grupo_cups):
    """Todo o nada: con un campo no permitido no se guarda ni el registro editado."""
    assert_estandar(client.put(f"/api/catalogos/servicios/{grupo_cups[0]}", headers=h_admin,
                               json=_svc(tarifa_referencia=9, campos_cups=["patologia"])), 422)
    assert [f.tarifa_referencia for f in _filas_qa(db)] == [1000] * 3


def test_editar_servicio_inexistente_404(client, h_admin):
    assert_estandar(client.put("/api/catalogos/servicios/99999999", headers=h_admin, json=_svc()), 404)


# ───────── Editar NT · «Agregar Servicio / Tecnología» (formulario único con el catálogo) ─────────
def test_agregar_servicio_calcula_poblacion_y_no_duplica(client, db, h_admin, nt_nueva):
    """Pob.Esp. con la población de la NT (misma regla que Nueva NT), VALOR UNITARIO 0 (no se toma del catálogo
    ni del navegador; se asigna con «Actualizar tarifas») y 409 si ya está."""
    items = assert_estandar(client.get(f"/api/notas/{nt_nueva}/servicios", headers=h_admin), 200)["data"]["items"]
    s = next(x for x in items if x["poblacion_esperada"] > 0)
    # Se quita de la NT y se vuelve a agregar con el formulario
    assert_estandar(client.delete(f"/api/notas/{nt_nueva}/servicios/{s['id']}", headers=h_admin), 200)
    info = assert_estandar(client.get(f"/api/notas/{nt_nueva}/poblacion-servicio", headers=h_admin,
                                      params={"id_catalogo": s["id_catalogo"]}), 200)["data"]
    tarifa_cat = db.execute(text("SELECT tarifa_referencia FROM nt_cv_catalogo_servicios WHERE id = :i"),
                            {"i": s["id_catalogo"]}).scalar()
    assert tarifa_cat > 0                            # el catálogo conserva su valor de referencia
    assert info == {"id_catalogo": s["id_catalogo"], "poblacion_esperada": s["poblacion_esperada"],
                    "tarifa": 0, "ya_en_nt": False}
    # Sin población: el backend usa la calculada; la tarifa enviada se ignora (nace en 0)
    assert_estandar(client.post(f"/api/notas/{nt_nueva}/servicios", headers=h_admin,
                                json={"id_catalogo": s["id_catalogo"], "tarifa": 9999}), 200)
    fila = db.execute(text("SELECT poblacion_esperada, tarifa FROM nt_cv_servicios_nt "
                           "WHERE id_nota_tecnica = :n AND id_catalogo = :c"),
                      {"n": nt_nueva, "c": s["id_catalogo"]}).one()
    assert tuple(fila) == (s["poblacion_esperada"], 0)
    # Repetir el mismo servicio: 409 (antes se sobrescribía en silencio)
    assert_estandar(client.post(f"/api/notas/{nt_nueva}/servicios", headers=h_admin,
                                json={"id_catalogo": s["id_catalogo"]}), 409)
    assert _get_ya(client, h_admin, nt_nueva, s["id_catalogo"]) is True


def _get_ya(client, h, id_nt, id_cat):
    return client.get(f"/api/notas/{id_nt}/poblacion-servicio", headers=h,
                      params={"id_catalogo": id_cat}).json()["data"]["ya_en_nt"]


def test_poblacion_servicio_catalogo_inexistente_422(client, h_admin, nt_nueva):
    assert_estandar(client.get(f"/api/notas/{nt_nueva}/poblacion-servicio", headers=h_admin,
                               params={"id_catalogo": 99999999}), 422)


def test_nt_enviada_queda_en_solo_lectura_en_el_backend(client, db, h_admin, nt_nueva):
    """«Ver NT» = solo lectura: enviada a Concertación, la API rechaza (409) toda edición de Proyección,
    aunque se llame directamente (el frontend ya no ofrece «Editar NT» en ese estado)."""
    items = assert_estandar(client.get(f"/api/notas/{nt_nueva}/servicios", headers=h_admin), 200)["data"]["items"]
    assert_estandar(client.post(f"/api/notas/{nt_nueva}/enviar-concertacion", headers=h_admin), 200)
    rutas = [
        ("post", f"/api/notas/{nt_nueva}/servicios", {"id_catalogo": items[0]["id_catalogo"]}),
        ("delete", f"/api/notas/{nt_nueva}/servicios/{items[0]['id']}", None),
        ("post", f"/api/notas/{nt_nueva}/actualizar", {"confirmar": True}),
    ]
    for metodo, ruta, cuerpo in rutas:
        r = getattr(client, metodo)(ruta, headers=h_admin, **({"json": cuerpo} if cuerpo else {}))
        assert_estandar(r, 409)
    # Las rutas retiradas ya no existen
    assert client.get(f"/api/notas/{nt_nueva}/version", headers=h_admin).status_code in (404, 405)
    assert client.put(f"/api/notas/{nt_nueva}/servicios/{items[0]['id']}", headers=h_admin,
                      json={"poblacion_esperada": 1, "tarifa": 1}).status_code in (404, 405)


# ───────── Editar NT · botón «Guardar» (ajustes pendientes en una transacción) ─────────
def _guardar(client, h, id_nt, **body):
    return client.post(f"/api/notas/{id_nt}/guardar", headers=h, json=body)


def test_guardar_nt_aplica_pendientes_recalcula_y_audita(client, db, h_admin, nt_nueva):
    svc = assert_estandar(client.get(f"/api/notas/{nt_nueva}/servicios", headers=h_admin), 200)["data"]["items"]
    # 2 medicamentos de prueba en la NT (el catálogo de desarrollo puede estar vacío; se revierten al final)
    for cum in ("QA-CUM-1", "QA-CUM-2"):
        cat = db.execute(text("INSERT INTO nt_cv_catalogo_medicamentos (codigo_cum, nombre) VALUES (:c, :c) "
                              "RETURNING id"), {"c": cum}).scalar()
        db.execute(text("INSERT INTO nt_cv_medicamentos_nt (id_nota_tecnica, id_catalogo, poblacion, costo_unitario) "
                        "VALUES (:n, :c, 3, 100)"), {"n": nt_nueva, "c": cat})
    meds = assert_estandar(client.get(f"/api/notas/{nt_nueva}/medicamentos", headers=h_admin), 200)["data"]["items"]
    meds = [m for m in meds if m["codigo_cum"].startswith("QA-CUM-")]   # los 2 de prueba (población 3)
    assert len(meds) == 2
    cuerpo = {"eliminar_servicios": [svc[0]["id"]], "eliminar_medicamentos": [meds[0]["id"]],
              # población y costo de medicamentos enviados desde el navegador: se ignoran
              "medicamentos": [{"id": meds[1]["id"], "poblacion": 7, "costo_unitario": 1234}]}
    d = assert_estandar(_guardar(client, h_admin, nt_nueva, **cuerpo), 200)["data"]
    assert (d["servicios_eliminados"], d["medicamentos_eliminados"]) == (1, 1)
    # Persistido y acotado a la NT
    assert db.execute(text("SELECT COUNT(*) FROM nt_cv_servicios_nt WHERE id = :i"), {"i": svc[0]["id"]}).scalar() == 0
    assert db.execute(text("SELECT COUNT(*) FROM nt_cv_medicamentos_nt WHERE id = :i"),
                      {"i": meds[0]["id"]}).scalar() == 0
    assert tuple(db.execute(text("SELECT poblacion, costo_unitario FROM nt_cv_medicamentos_nt WHERE id = :i"),
                            {"i": meds[1]["id"]}).one()) == (3, 100)   # población y costo no se editan a mano
    # Medicamentos recalculados como la V2: costo del PERÍODO de la fila = 30 × 3 × 12 × 100
    # (frec. mensual por defecto 30) y el total = Σ de los medicamentos de la NT (incluidos los que Nueva NT
    # tomó del catálogo, si está cargado), redondeado una sola vez
    meds_nt = db.execute(text("SELECT id, poblacion, frec_mensual_cache, costo_unitario FROM nt_cv_medicamentos_nt "
                              "WHERE id_nota_tecnica = :n AND NOT excluido_concertacion"), {"n": nt_nueva}).all()
    costos = {i: calcular_medicamento(pob, fm, cu, 12)["costo_periodo"] for i, pob, fm, cu in meds_nt}
    assert costos[meds[1]["id"]] == 30 * 3 * 12 * 100
    assert d["valor_total_medicamentos"] == total_medicamentos(costos.values())
    # Recalculado: el valor de servicios guardado = Σ de su columna «Valor total»
    s, m = _valor_nt(db, nt_nueva)
    assert s == db.execute(text("SELECT COALESCE(SUM(costo_total),0) FROM nt_cv_servicios_nt "
                                "WHERE id_nota_tecnica = :n"), {"n": nt_nueva}).scalar()
    assert d["valor_total_servicios"] == s
    # Auditoría
    assert db.execute(text("SELECT COUNT(*) FROM auditoria_log WHERE tabla = 'notas_tecnicas' AND id_registro = :n "
                           "AND accion = 'GUARDAR_PROYECCION'"), {"n": nt_nueva}).scalar() == 1


def test_guardar_nt_todo_o_nada_con_fila_ajena(client, db, h_admin, nt_nueva):
    svc = assert_estandar(client.get(f"/api/notas/{nt_nueva}/servicios", headers=h_admin), 200)["data"]["items"]
    assert_estandar(_guardar(client, h_admin, nt_nueva, eliminar_servicios=[svc[0]["id"], 99999999]), 404)
    assert db.execute(text("SELECT COUNT(*) FROM nt_cv_servicios_nt WHERE id = :i"), {"i": svc[0]["id"]}).scalar() == 1


def test_guardar_nt_bloqueado_fuera_de_proyeccion(client, h_admin, nt_nueva):
    assert_estandar(client.post(f"/api/notas/{nt_nueva}/enviar-concertacion", headers=h_admin), 200)
    assert_estandar(_guardar(client, h_admin, nt_nueva), 409)


@pytest.mark.parametrize("sexo, esperado", [("AMBOS", 3), (None, 3), ("FEMENINO", 2), ("MASCULINO", 1)])
def test_poblacion_por_servicio_respeta_sexo(sexo, esperado):
    """Columna SEXO de la V2: AMBOS cuenta a todos; FEMENINO / MASCULINO solo a ese sexo."""
    from app.services.nota_tecnica_service import poblacion_por_servicio
    filas = [{"patologia": "DM", "estadio_erc": "SIN ESTADIO", "genero": g} for g in ("F", "f ", "M")]
    filas.append({"patologia": "HTA", "estadio_erc": "SIN ESTADIO", "genero": "F"})      # otra patología
    assert poblacion_por_servicio(filas, {"patologia": "DM", "estadio": "SIN ESTADIO", "sexo": sexo}) == esperado
