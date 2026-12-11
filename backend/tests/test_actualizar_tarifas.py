"""«Actualizar tarifas» (Modificar Tecnologías): VALOR UNITARIO por CUPS y COSTO UNITARIO por CUMS de las NT ya
generadas, desde un Excel validado en 3 pasos. Validar no guarda nada; Aplicar actualiza en una transacción,
deja los totales al día (trigger del script 46), no toca tarifa_enviada ni el catálogo, audita cada ítem y
registra la carga en base_cargas (script 48)."""
import io
import json
from pathlib import Path

import pytest
from openpyxl import load_workbook
from sqlalchemy import text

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
def scripts_46_48(db):
    """Aplica los scripts 46 (trigger de totales) y 48 (tipos de carga) DENTRO de la transacción de la prueba."""
    cur = db.connection().connection.cursor()
    for nombre in ("46_trigger_totales_nt.sql", "48_base_cargas_tarifas.sql"):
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


def _procesar(client, h, tipo, anio, contenido, modo="validar"):
    """Llama al endpoint NDJSON y devuelve (eventos de avance, respuesta final)."""
    r = client.post("/api/catalogos/tarifas/procesar", headers=h, data={"tipo": tipo, "anio": anio, "modo": modo},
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
        _fila(p, "890204", 1000, municipio="NO EXISTE"),    # 6: municipio fuera del catálogo
        _fila(p, "890205", 1000), _fila(p, "890205", 2000),  # 7-8: repetido con otra tarifa
    ]
    d = _procesar(client, h_admin, "cups", 2027, _archivo("cups", filas))[1]["data"]
    assert d["paso_fallido"] == 2
    por_fila = {e["fila"]: e for e in d["errores"]}
    assert por_fila[2]["motivo"] == "Campo obligatorio vacío."
    assert "entero" in por_fila[3]["motivo"]
    assert "negativa" in por_fila[4]["motivo"]
    assert "número" in por_fila[5]["motivo"]
    assert por_fila[6]["columna"] == "municipio"
    assert "repetido" in por_fila[8]["motivo"]


def test_cums_admite_4_decimales_y_no_5(client, db, h_admin):
    p = prestador(db, COD)
    d = _procesar(client, h_admin, "cums", 2027, _archivo("cums", [_fila(p, "A-1", "12,34567")]))[1]["data"]
    assert d["paso_fallido"] == 2 and "4 decimales" in d["errores"][0]["motivo"]


# ───────────────────────────── paso 3 ─────────────────────────────
def test_cruce_prestador_y_catalogo(client, db, h_admin, nt_nueva):  # noqa: F811
    p = prestador(db, COD)
    malo = _procesar(client, h_admin, "cups", _anio(db, nt_nueva),
                     _archivo("cups", [_fila(p, "890201", 1000, nit="111")]))[1]["data"]
    assert malo["paso_fallido"] == 3 and malo["errores"][0]["columna"] == "nit"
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
    carga = db.execute(text("SELECT tipo_base, estado FROM base_cargas WHERE id = :i"), {"i": d["id_carga"]}).first()
    assert tuple(carga) == ("TARIFAS_CUPS", "OK")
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
    r = client.post("/api/catalogos/tarifas/procesar", headers=h_admin, data={"tipo": "cups", "anio": 2020},
                    files={"archivo": ("t.xlsx", b"x", "application/octet-stream")})
    assert_estandar(r, 422)
