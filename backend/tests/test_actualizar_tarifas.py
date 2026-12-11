"""«Actualizar tarifas» (Modificar Tecnologías): VALOR UNITARIO por CUPS y COSTO UNITARIO por CUMS de las NT ya
generadas, desde un Excel validado en 3 pasos. El cruce es SOLO por código de habilitación + código (CUPS /
CUMS); departamento, municipio, NIT y prestador son referencia (si no coinciden, advertencia). Validar no
guarda nada; Aplicar actualiza en una transacción, deja los totales al día (trigger del script 46), no toca
tarifa_enviada ni el catálogo, audita cada ítem y registra la carga en base_cargas (scripts 48 y 49, con
el año de la tarifa). Ningún recálculo posterior borra los valores aplicados."""
import io
import json
from pathlib import Path

import pytest
from openpyxl import load_workbook
from sqlalchemy import text

from app.services import geo_catalogo
from app.services.tarifas_service import columnas
from tests.conftest import assert_estandar, crear_usuario, excel, prestador
from tests.test_costos_servicios import COD, nt_nueva  # noqa: F401  (fixture: NT nueva en ① Proyección)
from tests.test_medicamentos_v2 import _medicamentos_qa
from tests.test_valores_unitarios import _esperado, _guardados

RAIZ = Path(__file__).resolve().parents[2] / "database"


@pytest.fixture(autouse=True)
def sesion_abierta(db, monkeypatch):
    """El endpoint en streaming cierra la sesión al terminar (db.close()); en las pruebas eso revertiría la
    transacción de la prueba entre dos llamadas. Aquí el cierre no hace nada (la prueba revierte al final)."""
    monkeypatch.setattr(db, "close", lambda: None)


@pytest.fixture(autouse=True)
def scripts_46_48_49(db):
    """Aplica los scripts 46 (trigger de totales), 48 (tipos de carga) y 49 (año de la tarifa en base_cargas)
    DENTRO de la transacción de la prueba."""
    cur = db.connection().connection.cursor()
    for nombre in ("46_trigger_totales_nt.sql", "48_base_cargas_tarifas.sql", "49_anio_tarifa_base_cargas.sql"):
        cuerpo = (RAIZ / nombre).read_text(encoding="utf-8").replace("\nBEGIN;\n", "\n").replace("\nCOMMIT;\n", "\n")
        cur.execute(cuerpo)


def _anio(db, id_nt) -> int:
    return int(db.execute(text("SELECT SUBSTRING(codigo_nt FROM 10 FOR 4) FROM notas_tecnicas WHERE id = :i"),
                          {"i": id_nt}).scalar())


def _fila(p, codigo, tarifa, **cambios):
    f = {"departamento": p["departamento"], "municipio": p["municipio"], "nit": p["nit"],
         "codigo_habilitacion": p["codigo_habilitacion"], "prestador": p["razon_social"],
         "codigo": codigo, "tarifa": tarifa}
    f.update(cambios)
    return [f["departamento"], f["municipio"], f["nit"], f["codigo_habilitacion"], f["prestador"], f["codigo"],
            f["tarifa"]]


def _archivo(tipo, filas, hoja=None):
    return excel(columnas(tipo), filas, hoja or ("TARIFAS_CUPS" if tipo == "cups" else "TARIFAS_CUMS"))


def _otro_municipio(p) -> str:
    """Un municipio real del mismo departamento, distinto al del prestador registrado."""
    return next(m for m in geo_catalogo.municipios(p["departamento"])
                if geo_catalogo.norm(m) != geo_catalogo.norm(p["municipio"]))


def _procesar(client, h, tipo, anio, contenido, modo="validar", anio_tarifa=None):
    """Llama al endpoint NDJSON y devuelve (eventos de avance, respuesta final)."""
    datos = {"tipo": tipo, "anio": anio, "modo": modo}
    if anio_tarifa is not None:
        datos["anio_tarifa"] = anio_tarifa
    r = client.post("/api/catalogos/tarifas/procesar", headers=h, data=datos,
                    files={"archivo": ("tarifas.xlsx", contenido,
                                       "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")})
    if r.headers.get("content-type", "").startswith("application/json"):
        return [], r.json()
    lineas = [json.loads(x) for x in r.text.splitlines() if x.strip()]
    for ln in lineas:
        assert {"success", "data", "message", "code"} <= set(ln)
    return [ln["data"] for ln in lineas[:-1]], lineas[-1]


def _cups_de_nt(db, id_nt):
    """Un CUPS de la NT con sus filas (id, tarifa, tarifa_enviada)."""
    cups = db.execute(text("""SELECT c.codigo_cups FROM nt_cv_servicios_nt s JOIN nt_cv_catalogo_servicios c
        ON c.id = s.id_catalogo WHERE s.id_nota_tecnica = :i AND s.poblacion_esperada > 0
        ORDER BY c.codigo_cups LIMIT 1"""), {"i": id_nt}).scalar()
    filas = db.execute(text("""SELECT s.id, s.tarifa, s.tarifa_enviada FROM nt_cv_servicios_nt s
        JOIN nt_cv_catalogo_servicios c ON c.id = s.id_catalogo
        WHERE s.id_nota_tecnica = :i AND c.codigo_cups = :c"""), {"i": id_nt, "c": cups}).all()
    return cups.strip(), filas


# ───────────────────────────── plantilla y paso 1 ─────────────────────────────
@pytest.mark.parametrize("tipo,hoja,col", [("cups", "TARIFAS_CUPS", "codigo_cups"), ("cums", "TARIFAS_CUMS", "codigo_cums")])
def test_plantilla_tiene_hoja_y_columnas_exactas(client, h_admin, tipo, hoja, col):
    r = client.get("/api/catalogos/tarifas/plantilla", headers=h_admin, params={"tipo": tipo})
    assert r.status_code == 200
    assert f"plantilla_tarifas_{tipo}.xlsx" in r.headers["content-disposition"]
    ws = load_workbook(io.BytesIO(r.content))[hoja]
    assert [c.value for c in ws[1]] == ["departamento", "municipio", "nit", "codigo_habilitacion", "prestador",
                                        col, "tarifa"]


def test_archivo_del_otro_tipo_se_informa(client, db, h_admin, nt_nueva):  # noqa: F811
    p = prestador(db, COD)
    _, fin = _procesar(client, h_admin, "cups", 2027, _archivo("cums", [_fila(p, "X", 1)]))
    d = fin["data"]
    assert d["paso_fallido"] == 1 and not d["validado"]
    assert "Tarifas CUMS" in d["errores"][0]["motivo"] and "Tarifas CUPS" in d["errores"][0]["motivo"]


def test_columna_faltante_o_sobrante_falla_en_paso_1(client, db, h_admin):
    p = prestador(db, COD)
    cols = columnas("cups")
    sin_tarifa = excel(cols[:-1], [_fila(p, "890201", 1)[:-1]], "TARIFAS_CUPS")
    assert _procesar(client, h_admin, "cups", 2027, sin_tarifa)[1]["data"]["paso_fallido"] == 1
    de_mas = excel(cols + ["extra"], [_fila(p, "890201", 1) + ["x"]], "TARIFAS_CUPS")
    d = _procesar(client, h_admin, "cups", 2027, de_mas)[1]["data"]
    assert d["paso_fallido"] == 1 and any("no permitida" in e["motivo"] for e in d["errores"])
    vacio = excel(cols, [], "TARIFAS_CUPS")
    assert _procesar(client, h_admin, "cups", 2027, vacio)[1]["data"]["paso_fallido"] == 1


# ───────────────────────────── paso 2 ─────────────────────────────
def test_datos_por_fila(client, db, h_admin):
    p = prestador(db, COD)
    filas = [
        _fila(p, "890201", None),                           # 2: obligatorio vacío
        _fila(p, "890201", 1500.5),                         # 3: CUPS con decimales
        _fila(p, "890202", -1),                             # 4: negativa
        _fila(p, "890203", "abc"),                          # 5: no numérica
        _fila(p, "890204", 1000, municipio="NO EXISTE"),    # 6: municipio fuera del catálogo (referencia)
        _fila(p, "890205", 1000), _fila(p, "890205", 2000),  # 7-8: repetido con otra tarifa
        _fila(p, "890206", 1000, nit=None, prestador=None),  # 9: referencia vacía
        _fila(p, "890207", 1000, codigo_habilitacion=None),  # 10: habilitación vacía (obligatoria)
    ]
    d = _procesar(client, h_admin, "cups", 2027, _archivo("cups", filas))[1]["data"]
    assert d["paso_fallido"] == 2
    por_fila = {e["fila"]: e for e in d["errores"]}
    assert por_fila[2]["motivo"] == "Campo obligatorio vacío."
    assert "entero" in por_fila[3]["motivo"]
    assert "negativa" in por_fila[4]["motivo"]
    assert "número" in por_fila[5]["motivo"]
    assert "repetido" in por_fila[8]["motivo"]
    assert por_fila[10]["columna"] == "codigo_habilitacion"
    # Departamento, municipio, NIT y prestador son referencia: advertencias, no errores
    assert 6 not in por_fila and 9 not in por_fila
    adv = {(a["fila"], a["columna"]) for a in d["advertencias"]}
    assert {(6, "municipio"), (9, "nit"), (9, "prestador")} <= adv


def test_misma_habilitacion_y_codigo_con_otra_tarifa_es_error_aunque_cambie_la_referencia(client, db, h_admin):
    p = prestador(db, COD)
    filas = [_fila(p, "890205", 1000), _fila(p, " 890205 ", 2000, municipio=_otro_municipio(p), nit="111")]
    d = _procesar(client, h_admin, "cups", 2027, _archivo("cups", filas))[1]["data"]
    assert d["paso_fallido"] == 2 and "repetido" in d["errores"][0]["motivo"] and d["errores"][0]["fila"] == 3
    # Igual tarifa: no es error (fila repetida sin conflicto)
    filas = [_fila(p, "890205", 1000), _fila(p, "890205", 1000, nit="111")]
    assert _procesar(client, h_admin, "cups", 2027, _archivo("cups", filas))[1]["data"]["paso_fallido"] != 2


def test_cums_admite_4_decimales_y_no_5(client, db, h_admin):
    p = prestador(db, COD)
    d = _procesar(client, h_admin, "cums", 2027, _archivo("cums", [_fila(p, "A-1", "12,34567")]))[1]["data"]
    assert d["paso_fallido"] == 2 and "4 decimales" in d["errores"][0]["motivo"]


# ───────────────────────────── paso 3 ─────────────────────────────
def test_cruce_prestador_y_catalogo(client, db, h_admin, nt_nueva):  # noqa: F811
    p = prestador(db, COD)
    # Código de habilitación que no está en prestadores: error (bloquea)
    malo = _procesar(client, h_admin, "cups", _anio(db, nt_nueva),
                     _archivo("cups", [_fila(p, "890201", 1000, codigo_habilitacion="999999999998")]))[1]["data"]
    assert malo["paso_fallido"] == 3 and malo["errores"][0]["columna"] == "codigo_habilitacion"
    assert "no existe" in malo["errores"][0]["motivo"] and not malo["aplicado"]
    # NIT, departamento y municipio distintos: advertencias, no bloquean
    d = _procesar(client, h_admin, "cups", _anio(db, nt_nueva),
                  _archivo("cups", [_fila(p, "890201", 1000, nit="111", municipio=_otro_municipio(p))]))[1]["data"]
    assert d["validado"], d["errores"]
    assert {a["columna"] for a in d["advertencias"]} >= {"nit", "municipio"}
    assert all("solo referencia" in a["motivo"] for a in d["advertencias"] if a["columna"] in ("nit", "municipio"))
    # Habilitación escrita como número (Excel quitó el cero) o con espacios: se encuentra
    if COD.startswith("0"):
        d = _procesar(client, h_admin, "cups", _anio(db, nt_nueva),
                      _archivo("cups", [_fila(p, "890201", 1000, codigo_habilitacion=int(COD))]))[1]["data"]
        assert d["validado"], d["errores"]
    d = _procesar(client, h_admin, "cups", _anio(db, nt_nueva),
                  _archivo("cups", [_fila(p, "890201", 1000, codigo_habilitacion=f" {COD} ")]))[1]["data"]
    assert d["validado"], d["errores"]
    # razón social distinta y código fuera del catálogo: advertencias, no bloquean
    d = _procesar(client, h_admin, "cups", _anio(db, nt_nueva),
                  _archivo("cups", [_fila(p, "QA-NO-EXISTE", 1000, prestador="OTRO NOMBRE")]))[1]["data"]
    assert d["validado"], d["errores"]
    motivos = " ".join(a["motivo"] for a in d["advertencias"])
    assert "razón social" in motivos and "catálogo" in motivos
    assert d["resumen"]["sin_codigo"] == 1 and d["sin_codigo"][0]["codigo"] == "QA-NO-EXISTE"


def test_prestador_sin_nt_del_anio(client, db, h_admin, nt_nueva):  # noqa: F811
    p = prestador(db, COD)
    d = _procesar(client, h_admin, "cups", 2035, _archivo("cups", [_fila(p, "890201", 1000)]))[1]["data"]
    assert d["validado"] and d["resumen"]["sin_nt"] == 1 and d["resumen"]["items"] == 0


def test_nt_concertada_no_se_actualiza(client, db, h_admin, nt_nueva):  # noqa: F811
    db.execute(text("UPDATE notas_tecnicas SET estado = 'CONCERTADA' WHERE id = :i"), {"i": nt_nueva})
    p = prestador(db, COD)
    cups, _ = _cups_de_nt(db, nt_nueva)
    d = _procesar(client, h_admin, "cups", _anio(db, nt_nueva), _archivo("cups", [_fila(p, cups, 123)]))[1]["data"]
    codigo = db.execute(text("SELECT codigo_nt FROM notas_tecnicas WHERE id = :i"), {"i": nt_nueva}).scalar()
    assert codigo in [n["codigo_nt"] for n in d["nts_bloqueadas"]]
    assert d["resumen"]["items"] == 0 and d["resumen"]["sin_nt"] == 1


# ───────────────────────────── validar y aplicar ─────────────────────────────
def test_validar_no_guarda_y_aplicar_actualiza_cups(client, db, h_admin, nt_nueva):  # noqa: F811
    anio = _anio(db, nt_nueva)
    p = prestador(db, COD)
    cups, antes = _cups_de_nt(db, nt_nueva)
    db.execute(text("UPDATE nt_cv_servicios_nt SET tarifa_enviada = 777 WHERE id = ANY(:ids)"),
               {"ids": [f.id for f in antes]})
    total_antes = sum(_guardados(db, nt_nueva)[:2])
    assert {f.tarifa for f in antes} == {0}            # la NT nace sin tarifa
    nueva = int(antes[0].tarifa or 0) + 12345
    archivo = _archivo("cups", [_fila(p, cups, nueva)])
    catalogo_antes = db.execute(text("SELECT tarifa_referencia FROM nt_cv_catalogo_servicios WHERE codigo_cups = :c"),
                                {"c": cups}).scalars().all()

    avance, fin = _procesar(client, h_admin, "cups", anio, archivo)
    d = fin["data"]
    assert avance and all(a["tipo"] == "progreso" for a in avance)
    assert d["validado"] and not d["aplicado"] and d["resumen"]["items"] == len(antes)
    nt = next(n for n in d["nts"] if n["id"] == nt_nueva)
    assert nt["items_cambian"] == len(antes) and nt["total_actual"] == total_antes
    assert nt["total_nuevo"] > total_antes
    assert {i["valor_nuevo"] for i in d["items"]} == {nueva}
    # Validar no guardó nada
    assert db.execute(text("SELECT tarifa FROM nt_cv_servicios_nt WHERE id = :i"), {"i": antes[0].id}).scalar() == antes[0].tarifa
    assert sum(_guardados(db, nt_nueva)[:2]) == total_antes

    _, fin = _procesar(client, h_admin, "cups", anio, archivo, "aplicar")
    d = fin["data"]
    assert d["aplicado"] and d["id_carga"], fin["message"]
    filas = db.execute(text("SELECT tarifa, tarifa_enviada FROM nt_cv_servicios_nt WHERE id = ANY(:ids)"),
                       {"ids": [f.id for f in antes]}).all()
    assert {f.tarifa for f in filas} == {nueva} and {f.tarifa_enviada for f in filas} == {777}
    # Totales al día (= recalculo con las funciones únicas) e iguales al total nuevo del resumen
    svc, med = _esperado(db, nt_nueva)
    assert _guardados(db, nt_nueva)[:2] == (svc, med)
    assert svc + med == next(n for n in d["nts"] if n["id"] == nt_nueva)["total_nuevo"]
    # Catálogo sin cambios; auditoría por ítem; carga registrada
    assert db.execute(text("SELECT tarifa_referencia FROM nt_cv_catalogo_servicios WHERE codigo_cups = :c"),
                      {"c": cups}).scalars().all() == catalogo_antes
    aud = db.execute(text("""SELECT antes, despues FROM auditoria_log WHERE accion = 'ACTUALIZAR_TARIFA'
        AND tabla = 'nt_cv_servicios_nt' AND id_registro = ANY(:ids)"""), {"ids": [f.id for f in antes]}).all()
    assert len(aud) == len(antes) and aud[0].despues["tarifa"] == nueva and aud[0].despues["codigo_cups"] == cups
    assert aud[0].despues["anio_tarifa"] == 2026                     # año de la tarifa por defecto
    carga = db.execute(text("SELECT tipo_base, estado, anio_tarifa FROM base_cargas WHERE id = :i"),
                       {"i": d["id_carga"]}).first()
    assert tuple(carga) == ("TARIFAS_CUPS", "OK", 2026)
    # Aplicar otra vez el mismo archivo: nada cambia y no se registra otra carga
    d2 = _procesar(client, h_admin, "cups", anio, archivo, "aplicar")[1]["data"]
    assert not d2["aplicado"] and d2["resumen"]["items"] == 0 and d2["resumen"]["sin_cambio"] == len(antes)


def test_aplicar_cums_con_decimales(client, db, h_admin, nt_nueva):  # noqa: F811
    _medicamentos_qa(client, db, h_admin, nt_nueva)
    p = prestador(db, COD)
    _, fin = _procesar(client, h_admin, "cums", _anio(db, nt_nueva),
                       _archivo("cums", [_fila(p, "QA-MED-1", 60.1234)]), "aplicar")
    d = fin["data"]
    assert d["aplicado"], fin["message"]
    costo = db.execute(text("""SELECT m.costo_unitario FROM nt_cv_medicamentos_nt m JOIN nt_cv_catalogo_medicamentos c
        ON c.id = m.id_catalogo WHERE m.id_nota_tecnica = :i AND c.codigo_cum = 'QA-MED-1'"""), {"i": nt_nueva}).scalar()
    assert float(costo) == pytest.approx(60.1234)
    assert _guardados(db, nt_nueva)[:2] == _esperado(db, nt_nueva)


def test_resultado_excel(client, h_admin):
    r = client.post("/api/catalogos/tarifas/resultado-excel", headers=h_admin,
                    json={"tipo_tarifa": "cups", "anio": 2027, "nts": [{"codigo_nt": "NT-X", "items_cambian": 2}],
                          "items": [], "errores": [{"fila": 2, "columna": "tarifa", "valor": "", "motivo": "x"}]})
    assert r.status_code == 200
    wb = load_workbook(io.BytesIO(r.content))
    assert wb.sheetnames[:2] == ["Resumen NT", "Detalle"] and wb["Resumen NT"]["A2"].value == "NT-X"


def test_sin_permiso_de_edicion_no_accede(client, db):
    # «Proyeccion» no tiene permiso de edición en Modificar Tecnologías
    u = crear_usuario(db, "Proyeccion")
    assert client.get("/api/catalogos/tarifas/plantilla", headers=u["headers"], params={"tipo": "cups"}).status_code == 403
    r = client.post("/api/catalogos/tarifas/procesar", headers=u["headers"], data={"tipo": "cups", "anio": 2027},
                    files={"archivo": ("t.xlsx", b"x", "application/octet-stream")})
    assert r.status_code == 403


def test_parametros_invalidos(client, h_admin):
    assert_estandar(client.get("/api/catalogos/tarifas/plantilla", headers=h_admin, params={"tipo": "x"}), 422)
    for datos in ({"tipo": "cups", "anio": 2020}, {"tipo": "cups", "anio": 2027, "anio_tarifa": 1990}):
        r = client.post("/api/catalogos/tarifas/procesar", headers=h_admin, data=datos,
                        files={"archivo": ("t.xlsx", b"x", "application/octet-stream")})
        assert_estandar(r, 422)


# ───────────────────────────── referencia distinta: se aplica con advertencia ─────────────────────────────
def test_municipio_o_nit_distintos_se_aplican_con_advertencia(client, db, h_admin, nt_nueva):  # noqa: F811
    """Habilitación + CUPS correctos con municipio y NIT distintos al prestador: se aplica, con advertencia,
    y la carga guarda el año de la tarifa elegido (solo referencia: no filtra las NT)."""
    p = prestador(db, COD)
    cups, filas = _cups_de_nt(db, nt_nueva)
    archivo = _archivo("cups", [_fila(p, cups, 4567, municipio=_otro_municipio(p), nit="900000001")])
    _, fin = _procesar(client, h_admin, "cups", _anio(db, nt_nueva), archivo, "aplicar", anio_tarifa=2025)
    d = fin["data"]
    assert d["aplicado"], fin["message"]
    assert d["anio_tarifa"] == 2025 and "advertencia" in fin["message"]
    assert {a["columna"] for a in d["advertencias"]} >= {"nit", "municipio"}
    assert set(db.execute(text("SELECT tarifa FROM nt_cv_servicios_nt WHERE id = ANY(:ids)"),
                          {"ids": [f.id for f in filas]}).scalars()) == {4567}
    assert db.execute(text("SELECT anio_tarifa FROM base_cargas WHERE id = :i"), {"i": d["id_carga"]}).scalar() == 2025


def test_habilitacion_inexistente_se_rechaza_sin_aplicar(client, db, h_admin, nt_nueva):  # noqa: F811
    p = prestador(db, COD)
    cups, filas = _cups_de_nt(db, nt_nueva)
    cargas = db.execute(text("SELECT COUNT(*) FROM base_cargas")).scalar()
    archivo = _archivo("cups", [_fila(p, cups, 4567), _fila(p, cups, 4567, codigo_habilitacion="999999999998")])
    _, fin = _procesar(client, h_admin, "cups", _anio(db, nt_nueva), archivo, "aplicar")
    d = fin["data"]
    assert not d["aplicado"] and d["paso_fallido"] == 3
    assert [(e["fila"], e["columna"]) for e in d["errores"]] == [(3, "codigo_habilitacion")]
    assert set(db.execute(text("SELECT tarifa FROM nt_cv_servicios_nt WHERE id = ANY(:ids)"),
                          {"ids": [f.id for f in filas]}).scalars()) == {0}          # nada se aplicó
    assert db.execute(text("SELECT COUNT(*) FROM base_cargas")).scalar() == cargas


# ───────────────────────────── los recálculos no borran lo aplicado ─────────────────────────────
def test_recalculos_y_cambio_de_periodo_no_borran_las_tarifas_aplicadas(client, db, h_admin, nt_nueva):  # noqa: F811
    """Tras «Actualizar tarifas», «Actualizar población», «Recalcular población de medicamentos», Guardar, el
    envío a Concertación y el cambio de período («Calcular» / «Guardar ajustes») conservan el VALOR UNITARIO y
    el COSTO UNITARIO aplicados; solo cambian los totales por el período."""
    _medicamentos_qa(client, db, h_admin, nt_nueva)
    db.execute(text("UPDATE nt_cv_medicamentos_nt SET costo_unitario = 0 WHERE id_nota_tecnica = :i"),
               {"i": nt_nueva})                                     # como una NT nueva: sin costo
    anio, p = _anio(db, nt_nueva), prestador(db, COD)
    cups, filas_cups = _cups_de_nt(db, nt_nueva)
    for tipo, contenido in (("cups", _archivo("cups", [_fila(p, cups, 8888)])),
                            ("cums", _archivo("cums", [_fila(p, "QA-MED-1", "60,1234")]))):
        _, fin = _procesar(client, h_admin, tipo, anio, contenido, "aplicar")
        assert fin["data"]["aplicado"], fin["message"]
    ids = [f.id for f in filas_cups]
    valores = lambda: (  # noqa: E731
        set(db.execute(text("SELECT tarifa FROM nt_cv_servicios_nt WHERE id = ANY(:ids)"), {"ids": ids}).scalars()),
        float(db.execute(text("""SELECT m.costo_unitario FROM nt_cv_medicamentos_nt m
            JOIN nt_cv_catalogo_medicamentos c ON c.id = m.id_catalogo
            WHERE m.id_nota_tecnica = :i AND c.codigo_cum = 'QA-MED-1'"""), {"i": nt_nueva}).scalar()))
    assert valores() == ({8888}, pytest.approx(60.1234))
    # ① Proyección: Actualizar población (confirmar), Recalcular población de medicamentos y Guardar
    assert_estandar(client.post(f"/api/notas/{nt_nueva}/actualizar", headers=h_admin, json={"confirmar": True}), 200)
    assert_estandar(client.post(f"/api/notas/{nt_nueva}/medicamentos/recalcular-poblacion", headers=h_admin), 200)
    assert_estandar(client.post(f"/api/notas/{nt_nueva}/guardar", headers=h_admin, json={}), 200)
    assert valores() == ({8888}, pytest.approx(60.1234))
    assert _guardados(db, nt_nueva)[:2] == _esperado(db, nt_nueva)
    # Concertación: envío y cambio de período (los totales se recalculan con los mismos valores unitarios)
    assert_estandar(client.post(f"/api/notas/{nt_nueva}/enviar-concertacion", headers=h_admin), 200)
    assert_estandar(client.put(f"/api/notas/{nt_nueva}/ajustes-concertacion", headers=h_admin,
                               json={"periodo_meses": 6}), 200)
    assert db.execute(text("SELECT periodo_meses FROM nt_cv_datos_basicos WHERE id_nota_tecnica = :i"),
                      {"i": nt_nueva}).scalar() == 6
    assert valores() == ({8888}, pytest.approx(60.1234))
    assert _guardados(db, nt_nueva)[:2] == _esperado(db, nt_nueva)


# ───────────────────────────── script 50: NT existentes en 0 ─────────────────────────────
def _script_50(db):
    """Ejecuta database/50 DENTRO de la transacción de la prueba (sin su BEGIN / COMMIT: se revierte)."""
    sql = (RAIZ / "50_tarifas_en_cero_nt_proyeccion.sql").read_text(encoding="utf-8").replace("\r\n", "\n")
    cuerpo = sql.replace("\nBEGIN;\n", "\n").replace("\nCOMMIT;\n", "\n")
    assert "\nBEGIN;" not in cuerpo and "\nCOMMIT;" not in cuerpo     # nunca confirma en la prueba
    cur = db.connection().connection.cursor()
    cur.execute("DROP TABLE IF EXISTS tmp_tarifas_en_cero")
    cur.execute(cuerpo)


def test_script_50_pone_en_0_solo_las_nt_en_proyeccion_y_devueltas(client, db, h_admin, nt_nueva):  # noqa: F811
    from tests.test_costos_servicios import asignar_tarifas
    asignar_tarifas(db, nt_nueva)
    _medicamentos_qa(client, db, h_admin, nt_nueva)                    # costos > 0
    valores = lambda: db.execute(text("""SELECT  -- servicios y medicamentos con valor > 0
        (SELECT COUNT(*) FROM nt_cv_servicios_nt WHERE id_nota_tecnica = :i AND tarifa > 0),
        (SELECT COUNT(*) FROM nt_cv_medicamentos_nt WHERE id_nota_tecnica = :i AND costo_unitario > 0)"""),
        {"i": nt_nueva}).one()
    enviadas = lambda: dict(db.execute(text(  # noqa: E731
        "SELECT id, tarifa_enviada FROM nt_cv_servicios_nt WHERE id_nota_tecnica = :i"), {"i": nt_nueva}).all())
    # En Concertación: el script no la toca
    assert_estandar(client.post(f"/api/notas/{nt_nueva}/enviar-concertacion", headers=h_admin), 200)
    antes, env, totales = valores(), enviadas(), _guardados(db, nt_nueva)
    assert antes[0] > 0 and antes[1] == 3 and set(env.values()) != {0}
    _script_50(db)
    assert (valores(), enviadas(), _guardados(db, nt_nueva)) == (antes, env, totales)
    # Devuelta: valores y totales en 0; la versión enviada (tarifa_enviada) no cambia; queda auditada
    db.execute(text("UPDATE notas_tecnicas SET estado = 'DEVUELTA' WHERE id = :i"), {"i": nt_nueva})
    _script_50(db)
    assert tuple(valores()) == (0, 0) and enviadas() == env
    assert _guardados(db, nt_nueva) == (0, 0, 0) == (*_esperado(db, nt_nueva), 0)
    aud = db.execute(text("SELECT despues FROM auditoria_log WHERE accion = 'TARIFAS_EN_CERO' AND id_registro = :i"),
                     {"i": nt_nueva}).scalars().all()
    assert len(aud) == 1 and (aud[0]["servicios_en_cero"], aud[0]["medicamentos_en_cero"]) == tuple(antes)
    # Idempotente: otra ejecución no cambia nada ni audita de nuevo
    _script_50(db)
    assert db.execute(text("SELECT COUNT(*) FROM auditoria_log WHERE accion = 'TARIFAS_EN_CERO' "
                           "AND id_registro = :i"), {"i": nt_nueva}).scalar() == 1


# ───────────────────────────── Excel «Descargar NT-RCCVM (Excel)» ─────────────────────────────
def test_excel_de_la_nt_refleja_lo_aplicado_con_actualizar_tarifas(client, db, h_admin, nt_nueva):  # noqa: F811
    """Tras aplicar tarifas CUPS y costos CUMS desde «Actualizar tarifas», el Excel descargado trae el VALOR
    UNITARIO (N), el COSTO UNITARIO (L), la POBLACION de medicamentos (I) y los totales de la pantalla."""
    from tests.test_valores_unitarios import _excel, _plantilla_o_skip
    _plantilla_o_skip()
    anio, p = _anio(db, nt_nueva), prestador(db, COD)
    cups, filas_cups = _cups_de_nt(db, nt_nueva)
    # Antes de asignar tarifas: la NT nueva sale en el Excel con VALOR UNITARIO 0 y totales en 0
    x0 = _excel(client, h_admin, nt_nueva)
    assert {n for _, _, n, _, _ in x0["servicios"]} == {0}
    assert set(x0["medicamentos"].values()) <= {0}
    assert (x0["total_servicios"], x0["total_medicamentos"], x0["valor"]) == (0, 0, 0)
    casos = _medicamentos_qa(client, db, h_admin, nt_nueva)          # población asignada a los medicamentos
    nueva_tarifa = int(filas_cups[0].tarifa or 0) + 4321
    for tipo, contenido in (("cups", _archivo("cups", [_fila(p, cups, nueva_tarifa)])),
                            ("cums", _archivo("cums", [_fila(p, "QA-MED-1", "60,1234"),
                                                       _fila(p, "QA-MED-2", 7000)]))):
        _, fin = _procesar(client, h_admin, tipo, anio, contenido, "aplicar")
        assert fin["data"]["aplicado"], fin["message"]

    x = _excel(client, h_admin, nt_nueva)
    # Servicios: todas las filas del CUPS con el valor unitario nuevo (columna N)
    assert {n for c, _, n, _, _ in x["servicios"] if c.strip() == cups} == {nueva_tarifa}
    # Medicamentos: costo unitario nuevo (columna L) y población asignada (columna I)
    assert x["medicamentos"]["QA-MED-1"] == pytest.approx(60.1234)
    assert x["medicamentos"]["QA-MED-2"] == 7000
    assert x["medicamentos"]["QA-MED-3"] == 162                       # sin cambio
    r = client.get(f"/api/notas/{nt_nueva}/poblacion-excel", headers=h_admin)
    wv = load_workbook(io.BytesIO(r.content), data_only=True)["NT_RCV"]
    hm = next(f for f in range(1, wv.max_row + 1) if wv.cell(f, 1).value == "CODIGO CUMS")
    poblacion = {wv.cell(f, 1).value: wv.cell(f, 9).value for f in range(hm + 1, hm + 1 + len(casos))}
    assert poblacion == {cum: pob for cum, _, _, _, pob, _ in casos}
    # Totales del Excel = totales guardados de la NT (los que muestra la pantalla)
    svc, med, valor = _guardados(db, nt_nueva)
    # (la celda de total de medicamentos es =SUM(N…) con decimales; la pantalla la redondea a pesos una vez)
    assert (x["total_servicios"], int(x["total_medicamentos"] + 0.5), x["valor"]) == (svc, med, valor)
