"""VALOR UNITARIO (nt_cv_servicios_nt.tarifa) y COSTO UNITARIO (nt_cv_medicamentos_nt.costo_unitario):
fuente única para la pantalla y el Excel «Descargar NT-RCCVM (Excel)», y totales de la NT siempre al día
(trigger del script 46), también tras un UPDATE directo por SQL. Las NT nacen con valores en 0 y un
cambio del catálogo no las cambia, ni siquiera al recalcular (los valores se asignan con «Actualizar
tarifas» o «Asignar tarifa»)."""
import io
from pathlib import Path

import pytest
from openpyxl import load_workbook
from sqlalchemy import text

from app.services.calculo_servicio import calcular_medicamento, calcular_servicio, total_medicamentos
from tests.conftest import assert_estandar
from tests.test_costos_servicios import nt_nueva  # noqa: F401  (fixture: NT nueva en ① Proyección)
from tests.test_medicamentos_v2 import _medicamentos_qa

SCRIPT_46 = Path(__file__).resolve().parents[2] / "database" / "46_trigger_totales_nt.sql"


@pytest.fixture(autouse=True)
def trigger_46(db):
    """Aplica el script 46 DENTRO de la transacción de la prueba (se revierte al terminar), así la prueba
    usa el trigger del repositorio aunque la base de desarrollo aún no lo tenga."""
    cuerpo = SCRIPT_46.read_text(encoding="utf-8").replace("\nBEGIN;\n", "\n").replace("\nCOMMIT;\n", "\n")
    db.connection().connection.cursor().execute(cuerpo)


def _plantilla_o_skip():
    from app.services.plantilla_nt_service import archivo_de_plantilla
    if archivo_de_plantilla("PLANTILLA 1") is None:
        pytest.skip("El archivo de la PLANTILLA 1 no está en app/data/plantillas_nt")


def _pantalla(client, h, id_nt) -> dict:
    """Lo que muestra la pantalla: filas de servicios y medicamentos y el Resumen NT (totales guardados)."""
    svc = assert_estandar(client.get(f"/api/notas/{id_nt}/servicios", headers=h), 200)["data"]
    med = assert_estandar(client.get(f"/api/notas/{id_nt}/medicamentos", headers=h), 200)["data"]
    return {"servicios": svc["items"], "medicamentos": med["items"], "resumen": svc["resumen"],
            "resumen_med": med["resumen"], "periodo": svc["periodo_meses"]}


def _excel(client, h, id_nt) -> dict:
    """Excel descargado: VALOR UNITARIO por fila de servicios, COSTO UNITARIO por CUMS, fórmulas y totales."""
    r = client.get(f"/api/notas/{id_nt}/poblacion-excel", headers=h)
    assert r.status_code == 200, r.text
    ws = load_workbook(io.BytesIO(r.content))["NT_RCV"]                       # fórmulas
    wv = load_workbook(io.BytesIO(r.content), data_only=True)["NT_RCV"]       # resultados guardados
    hs = next(f for f in range(1, ws.max_row + 1) if ws.cell(f, 14).value == "VALOR UNITARIO")
    ts = next(f for f in range(hs + 1, ws.max_row + 1) if ws.cell(f, 14).value == "Costo total:")
    hm = next(f for f in range(ts + 1, ws.max_row + 1) if ws.cell(f, 1).value == "CODIGO CUMS")
    tm = next(f for f in range(hm + 1, ws.max_row + 1)
              if ws.cell(f, 12).value == "VALOR TOTAL PAQUETE POR PERIODO CONTRATADO")
    # VALOR de la NT (datos básicos): =O<total servicios>+N<total medicamentos>
    valor = next(wv.cell(f, 3).value for f in range(1, hs)
                 if str(ws.cell(f, 3).value or "") == f"=O{ts}+N{tm}")
    return {
        "servicios": [(str(ws.cell(f, 7).value), ws.cell(f, 9).value, wv.cell(f, 14).value, wv.cell(f, 15).value,
                       ws.cell(f, 15).value) for f in range(hs + 1, ts)],
        "medicamentos": {wv.cell(f, 1).value: wv.cell(f, 12).value for f in range(hm + 1, tm - 1)},
        "formula_o": ws.cell(hs + 1, 15).value, "fila_o": hs + 1,
        "total_servicios": wv.cell(ts, 15).value, "total_medicamentos": wv.cell(tm, 14).value, "valor": valor,
    }


def _esperado(db, id_nt) -> tuple[int, int]:
    """Totales recalculados desde las filas con las funciones únicas (como la pantalla y el Excel)."""
    p = db.execute(text("SELECT periodo_meses FROM nt_cv_datos_basicos WHERE id_nota_tecnica = :i"),
                   {"i": id_nt}).scalar()
    svc = sum(calcular_servicio(p, g, pob, tar)["valor_total"] for g, pob, tar in db.execute(text(
        "SELECT c.frec_gpc, s.poblacion_esperada, s.tarifa FROM nt_cv_servicios_nt s "
        "JOIN nt_cv_catalogo_servicios c ON c.id = s.id_catalogo "
        "WHERE s.id_nota_tecnica = :i AND NOT s.excluido_concertacion"), {"i": id_nt}))
    med = total_medicamentos(calcular_medicamento(pob, fm, cu, p)["costo_periodo"] for pob, fm, cu in db.execute(text(
        "SELECT poblacion, frec_mensual_cache, costo_unitario FROM nt_cv_medicamentos_nt "
        "WHERE id_nota_tecnica = :i AND NOT excluido_concertacion"), {"i": id_nt}))
    return svc, med


def _guardados(db, id_nt) -> tuple[int, int, int]:
    return tuple(db.execute(text(
        "SELECT nt.valor_total_servicios, nt.valor_total_medicamentos, b.valor_nota_tecnica FROM notas_tecnicas nt "
        "JOIN nt_cv_datos_basicos b ON b.id_nota_tecnica = nt.id WHERE nt.id = :i"), {"i": id_nt}).one())


def _assert_pantalla_igual_excel(client, db, h, id_nt):
    """Totales de la pantalla = totales guardados = totales del Excel = recalculados desde las filas."""
    svc, med = _esperado(db, id_nt)
    assert _guardados(db, id_nt) == (svc, med, svc + med)
    pant = _pantalla(client, h, id_nt)
    assert (pant["resumen"]["valor_total_servicios"], pant["resumen"]["valor_total_medicamentos"],
            pant["resumen"]["valor_total"]) == (svc, med, svc + med)
    assert sum(s["valor_total"] for s in pant["servicios"] if not s["excluido_concertacion"]) == svc
    x = _excel(client, h, id_nt)
    assert x["total_servicios"] == svc
    assert round(x["total_medicamentos"]) == med
    assert x["valor"] == svc + med
    assert x["formula_o"] == f"=N{x['fila_o']}*L{x['fila_o']}"          # el Excel conserva sus fórmulas
    return pant, x


def _cups_con_poblacion(db, id_nt) -> str:
    return db.execute(text(
        "SELECT TRIM(c.codigo_cups) FROM nt_cv_servicios_nt s JOIN nt_cv_catalogo_servicios c ON c.id = s.id_catalogo "
        "WHERE s.id_nota_tecnica = :i AND s.poblacion_esperada > 0 ORDER BY s.id LIMIT 1"), {"i": id_nt}).scalar()


# ───────────────────── 1) Cambio de tarifa desde la pantalla ─────────────────────
def test_tarifa_cambiada_en_pantalla_sale_en_el_excel_con_el_total_correcto(client, db, h_admin, nt_nueva):  # noqa: F811
    _plantilla_o_skip()
    cups = _cups_con_poblacion(db, nt_nueva)
    assert_estandar(client.post(f"/api/notas/{nt_nueva}/enviar-concertacion", headers=h_admin), 200)
    r = assert_estandar(client.put(f"/api/notas/{nt_nueva}/tarifa-cups", headers=h_admin,
                                   json={"codigo_cups": cups, "tarifa": 77777}), 200)["data"]
    pant, x = _assert_pantalla_igual_excel(client, db, h_admin, nt_nueva)
    assert r["valor_total"] == pant["resumen"]["valor_total"]
    filas = [f for f in x["servicios"] if f[0] == cups]
    assert filas and all(f[2] == 77777 for f in filas)                  # VALOR UNITARIO nuevo en el Excel
    assert all(s["tarifa"] == 77777 for s in pant["servicios"] if str(s["codigo_cups"]).strip() == cups)


# ───────────────────── 2) UPDATE directo por SQL ─────────────────────
def test_update_sql_de_tarifa_y_costo_se_ve_en_pantalla_y_excel_con_totales_correctos(client, db, h_admin,
                                                                                      nt_nueva):  # noqa: F811
    _plantilla_o_skip()
    _medicamentos_qa(client, db, h_admin, nt_nueva)
    cups = _cups_con_poblacion(db, nt_nueva)
    antes = _guardados(db, nt_nueva)
    # Ejemplos A.2 y B.2 de database/ejemplos/actualizar_valores_unitarios.sql (sin tocar los totales)
    n = db.execute(text("""UPDATE nt_cv_servicios_nt s SET tarifa = 123457
          FROM nt_cv_catalogo_servicios c, notas_tecnicas nt
         WHERE c.id = s.id_catalogo AND nt.id = s.id_nota_tecnica AND nt.id = :i
           AND TRIM(c.codigo_cups) = :cups"""), {"i": nt_nueva, "cups": cups}).rowcount
    assert n >= 1
    db.execute(text("""UPDATE nt_cv_medicamentos_nt m SET costo_unitario = 99.1234
          FROM nt_cv_catalogo_medicamentos c
         WHERE c.id = m.id_catalogo AND m.id_nota_tecnica = :i AND TRIM(c.codigo_cum) = 'QA-MED-1'"""),
               {"i": nt_nueva})
    assert _guardados(db, nt_nueva) != antes                             # el trigger recalculó los totales
    pant, x = _assert_pantalla_igual_excel(client, db, h_admin, nt_nueva)
    assert all(f[2] == 123457 for f in x["servicios"] if f[0] == cups)
    assert x["medicamentos"]["QA-MED-1"] == pytest.approx(99.1234)      # COSTO UNITARIO nuevo en el Excel
    m = next(m for m in pant["medicamentos"] if m["codigo_cum"] == "QA-MED-1")
    assert m["costo_unitario"] == pytest.approx(99.1234)
    # costo_total de cada servicio al día (O = N × L)
    for gpc, pob, tar, costo in db.execute(text(
            "SELECT c.frec_gpc, s.poblacion_esperada, s.tarifa, s.costo_total FROM nt_cv_servicios_nt s "
            "JOIN nt_cv_catalogo_servicios c ON c.id = s.id_catalogo WHERE s.id_nota_tecnica = :i"), {"i": nt_nueva}):
        assert costo == calcular_servicio(pant["periodo"], gpc, pob, tar)["valor_total"]


def test_update_sql_en_nt_enviada_no_toca_tarifa_enviada_ni_snapshot(client, db, h_admin, nt_nueva):  # noqa: F811
    cups = _cups_con_poblacion(db, nt_nueva)
    assert_estandar(client.post(f"/api/notas/{nt_nueva}/enviar-concertacion", headers=h_admin), 200)
    snap = db.execute(text("SELECT snapshot_enviado FROM notas_tecnicas WHERE id = :i"), {"i": nt_nueva}).scalar()
    enviadas = dict(db.execute(text("SELECT id, tarifa_enviada FROM nt_cv_servicios_nt WHERE id_nota_tecnica = :i"),
                               {"i": nt_nueva}).all())
    db.execute(text("""UPDATE nt_cv_servicios_nt s SET tarifa = tarifa + 500 FROM nt_cv_catalogo_servicios c
        WHERE c.id = s.id_catalogo AND s.id_nota_tecnica = :i AND TRIM(c.codigo_cups) = :cups"""),
               {"i": nt_nueva, "cups": cups})
    svc, med = _esperado(db, nt_nueva)
    assert _guardados(db, nt_nueva) == (svc, med, svc + med)
    assert db.execute(text("SELECT snapshot_enviado FROM notas_tecnicas WHERE id = :i"),
                      {"i": nt_nueva}).scalar() == snap
    assert dict(db.execute(text("SELECT id, tarifa_enviada FROM nt_cv_servicios_nt WHERE id_nota_tecnica = :i"),
                           {"i": nt_nueva}).all()) == enviadas


def test_trigger_calcula_igual_que_la_aplicacion(client, db, h_admin, nt_nueva):  # noqa: F811
    """El trigger (SQL) y recalcular_totales (Python) dan exactamente los mismos totales, con costos
    unitarios con decimales y valores grandes."""
    from app.repositories.nota_items_repository import NotaItemsRepository
    _medicamentos_qa(client, db, h_admin, nt_nueva)
    db.execute(text("UPDATE notas_tecnicas SET valor_total_servicios = 0, valor_total_medicamentos = 0 WHERE id = :i"),
               {"i": nt_nueva})
    db.execute(text("SELECT fn_nt_recalcular_totales(ARRAY[CAST(:i AS INT)])"), {"i": nt_nueva})
    por_trigger = _guardados(db, nt_nueva)
    py = NotaItemsRepository(db).recalcular_totales(nt_nueva)
    assert por_trigger == (py["valor_total_servicios"], py["valor_total_medicamentos"], py["valor_total"])
    assert py["valor_total_medicamentos"] > 0


# ───────────────────── 3) Cambio del catálogo ─────────────────────
def test_cambio_del_catalogo_no_cambia_las_nt_ni_al_recalcular(client, db, h_admin, nt_nueva):  # noqa: F811
    """El catálogo es solo referencia: cambiarlo no cambia los valores de una NT en proyección (ni con
    «Recalcular población de medicamentos») ni de una concertada. «Actualizar valores unitarios del
    catálogo» ya no existe."""
    from tests.test_costos_servicios import asignar_tarifas
    asignar_tarifas(db, nt_nueva)
    _medicamentos_qa(client, db, h_admin, nt_nueva)
    cups = _cups_con_poblacion(db, nt_nueva)
    cambiar_catalogo = lambda tarifa, costo: (  # noqa: E731
        db.execute(text("UPDATE nt_cv_catalogo_servicios SET tarifa_referencia = :t WHERE TRIM(codigo_cups) = :c"),
                   {"t": tarifa, "c": cups}),
        db.execute(text("UPDATE nt_cv_catalogo_medicamentos SET costo_unitario_referencia = :cu "
                        "WHERE codigo_cum = 'QA-MED-1'"), {"cu": costo}))
    tarifas = lambda: {t for (t,) in db.execute(text(  # noqa: E731
        "SELECT s.tarifa FROM nt_cv_servicios_nt s JOIN nt_cv_catalogo_servicios c ON c.id = s.id_catalogo "
        "WHERE s.id_nota_tecnica = :i AND TRIM(c.codigo_cups) = :c"), {"i": nt_nueva, "c": cups})}
    costo = lambda: float(db.execute(text(  # noqa: E731
        "SELECT m.costo_unitario FROM nt_cv_medicamentos_nt m JOIN nt_cv_catalogo_medicamentos c ON c.id = m.id_catalogo "
        "WHERE m.id_nota_tecnica = :i AND c.codigo_cum = 'QA-MED-1'"), {"i": nt_nueva}).scalar())

    antes_tarifas, antes_costo, antes_totales = tarifas(), costo(), _guardados(db, nt_nueva)
    assert antes_tarifas and 0 not in antes_tarifas and antes_costo == pytest.approx(51.8075)
    # a) Cambiar el catálogo no cambia la NT en proyección, ni siquiera al recalcular
    cambiar_catalogo(55555, 70.5)
    assert_estandar(client.post(f"/api/notas/{nt_nueva}/medicamentos/recalcular-poblacion", headers=h_admin), 200)
    assert (tarifas(), costo()) == (antes_tarifas, antes_costo)
    svc, med = _esperado(db, nt_nueva)
    # (la POBLACION de los medicamentos sí se recuenta desde la base; el total de servicios no cambia)
    assert _guardados(db, nt_nueva) == (svc, med, svc + med) and svc == antes_totales[0]
    # El endpoint «Actualizar valores unitarios del catálogo» ya no existe
    assert client.post(f"/api/notas/{nt_nueva}/servicios/actualizar-tarifas", headers=h_admin).status_code in (404, 405)

    # b) NT concertada: el catálogo nuevo no la cambia y no se puede recalcular
    assert_estandar(client.post(f"/api/notas/{nt_nueva}/enviar-concertacion", headers=h_admin), 200)
    db.execute(text("UPDATE notas_tecnicas SET estado = 'CONCERTADA' WHERE id = :i"), {"i": nt_nueva})
    congelado = _guardados(db, nt_nueva)
    cambiar_catalogo(99999, 12.25)
    assert_estandar(client.post(f"/api/notas/{nt_nueva}/medicamentos/recalcular-poblacion", headers=h_admin), 409)
    assert (tarifas(), costo()) == (antes_tarifas, antes_costo)
    assert _guardados(db, nt_nueva) == congelado
