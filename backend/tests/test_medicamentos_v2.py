"""Medicamentos con las columnas y fórmulas de la Plantilla Nota Tecnica 2027 V2 (hoja NT_RCV, fila 594):
J = H × I · K = J × P · M = J × L · N = K × L, sin redondeo por fila; el total se redondea una vez.
Catálogo cargado desde la plantilla (script 41, clave CODIGO CUMS + CONCENTRACION) y Excel descargado."""
import io
import warnings
from decimal import Decimal
from pathlib import Path

import pytest
from openpyxl import load_workbook
from sqlalchemy import text

from app.services.calculo_servicio import calcular_medicamento, total_medicamentos
from scripts.generar_sql_catalogo_medicamentos import PLANTILLA, clave, generar_sql, leer_medicamentos
from tests.conftest import assert_estandar
from tests.test_costos_servicios import nt_nueva  # noqa: F401  (fixture: NT nueva en ① Proyección)


def _filas_excel_plantilla() -> dict:
    """Bloque de medicamentos de la plantilla con los RESULTADOS que guardó Excel (A–N), por CUMS+concentración."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        wb = load_workbook(PLANTILLA, read_only=True, data_only=True)
    try:
        filas, en_bloque = {}, False
        for f in wb["NT_RCV"].iter_rows(min_col=1, max_col=14, values_only=True):
            if not en_bloque:
                en_bloque = str(f[0] or "").strip() == "CODIGO CUMS"
                continue
            if not f[0]:
                break
            filas[clave(f[0], f[4])] = f
        return filas
    finally:
        wb.close()


# ───────────────────── Fórmulas: iguales a Excel ─────────────────────
@pytest.mark.parametrize("cums", [
    "20061998-3",        # 1 × 30, población 16, costo 9.148
    "19914312-20",       # insulina: frecuencia mensual 3, población 5, costo 37.958
    "19973061-5",        # espironolactona: 2 diarias / 60 mensuales, población 4
])
def test_tres_medicamentos_reales_calculan_igual_que_excel(cums):
    """FRECUENCIA MENSUAL, TOTAL MENSUAL, TOTAL ANUAL, COSTO MENSUAL y COSTO ANUAL de 3 medicamentos reales
    de la plantilla (período 12 = C14): los mismos valores que guardó Excel."""
    fila = next(f for k, f in _filas_excel_plantilla().items() if k[0] == cums)
    h, i, j, k, l_, m, n = fila[7], fila[8], fila[9], fila[10], fila[11], fila[12], fila[13]
    assert i > 0, "el ejemplo debe tener población en la plantilla"
    c = calcular_medicamento(poblacion=i, frec_mensual=h, costo_unitario=l_, periodo=12)
    assert (c["total_mensual"], c["total_periodo"], c["costo_mensual"], c["costo_periodo"]) == (j, k, m, n)


def test_costo_unitario_con_decimales_sin_redondeo_por_fila():
    """PRAZOSINA (costo 51,8075 en la plantilla) con población 1: M = 30 × 51,8075 = 1.554,225 y
    N = 360 × 51,8075 = 18.650,7, exactamente como Excel (antes el costo se guardaba entero: 52)."""
    c = calcular_medicamento(poblacion=1, frec_mensual=30, costo_unitario=51.8075, periodo=12)
    assert c == {"total_mensual": 30, "total_periodo": 360, "costo_mensual": 1554.225, "costo_periodo": 18650.7}
    # Con el período del contrato (K = J × $C$14)
    assert calcular_medicamento(1, 30, 51.8075, periodo=6)["costo_periodo"] == 9325.35


def test_total_de_medicamentos_se_redondea_una_sola_vez():
    """=SUM(N…) suma los valores sin redondear: 0,4 + 0,4 = 0,8 → $1 (redondeando cada fila daría $0)."""
    assert total_medicamentos([0.4, 0.4]) == 1
    assert total_medicamentos([18650.7, 1554.225]) == 20205
    assert total_medicamentos([]) == 0


# ───────────────────── Catálogo de la plantilla (script 41) ─────────────────────
def test_catalogo_de_la_plantilla_tiene_91_medicamentos():
    meds = leer_medicamentos()
    assert len(meds) == 91
    assert sum(m["costo_unitario_referencia"] for m in meds) == Decimal("628785.8075")
    # CUMS repetidos en la plantilla: se distinguen por la concentración
    assert len({clave(m["codigo_cum"], m["concentracion"]) for m in meds}) == 91
    assert sum(1 for m in meds if m["codigo_cum"] in ("19977867-2", "19980565-2")) == 4
    prazosina = next(m for m in meds if m["codigo_cum"] == "20014493-9")
    assert (prazosina["codigo_atc"], prazosina["principio_activo"], prazosina["costo_unitario_referencia"]) == (
        "C02CA01", "PRAZOSINA", Decimal("51.8075"))          # sin el espacio final de la plantilla


def _ejecutar_script(db, sql: str):
    """Ejecuta el script generado dentro de la transacción de la prueba (sin su BEGIN / COMMIT)."""
    cuerpo = sql.replace("\nBEGIN;\n", "\n").replace("\nCOMMIT;\n", "\n")
    cur = db.connection().connection.cursor()
    cur.execute("DROP TABLE IF EXISTS catalogo_med_v2")
    cur.execute(cuerpo)


def test_script_41_actualiza_inserta_y_no_borra_los_usados(db):
    id_nt = db.execute(text("SELECT MIN(id) FROM notas_tecnicas")).scalar()
    if not id_nt:
        pytest.skip("No hay ninguna NT en la base de desarrollo")
    nuevo = lambda cum, conc, cu: db.execute(text(  # noqa: E731
        "INSERT INTO nt_cv_catalogo_medicamentos (codigo_cum, nombre, concentracion, costo_unitario_referencia) "
        "VALUES (:c, :c, :k, :cu) RETURNING id"), {"c": cum, "k": conc, "cu": cu}).scalar()
    # Ya existe con la misma clave (espacios y minúsculas distintos) y una NT lo usa → se ACTUALIZA (mismo id)
    db.execute(text("DELETE FROM nt_cv_medicamentos_nt m USING nt_cv_catalogo_medicamentos c "
                    "WHERE c.id = m.id_catalogo AND c.codigo_cum = '20014493-9'"))
    db.execute(text("DELETE FROM nt_cv_catalogo_medicamentos WHERE codigo_cum = '20014493-9'"))
    existente = nuevo(" 20014493-9 ", "1 mg", 1)
    usado = nuevo("QA-FUERA-USADO", "1 MG", 10)                 # no está en la plantilla y una NT lo usa
    libre = nuevo("QA-FUERA-LIBRE", "1 MG", 10)                 # no está en la plantilla y nadie lo usa
    for cat in (existente, usado):
        db.execute(text("INSERT INTO nt_cv_medicamentos_nt (id_nota_tecnica, id_catalogo, poblacion, costo_unitario) "
                        "VALUES (:n, :c, 2, 1)"), {"n": id_nt, "c": cat})
    sql = generar_sql(leer_medicamentos(), Path(PLANTILLA).name)
    for _ in range(2):                                          # idempotente: dos veces, mismo resultado
        _ejecutar_script(db, sql)
        activos, suma = db.execute(text("SELECT COUNT(*), SUM(costo_unitario_referencia) "
                                        "FROM nt_cv_catalogo_medicamentos WHERE activo")).one()
        assert (activos, suma) == (91, Decimal("628785.8075"))
        fila = db.execute(text("SELECT codigo_cum, codigo_atc, costo_unitario_referencia, activo "
                               "FROM nt_cv_catalogo_medicamentos WHERE id = :i"), {"i": existente}).one()
        assert tuple(fila) == ("20014493-9", "C02CA01", Decimal("51.8075"), True)
        assert db.execute(text("SELECT activo FROM nt_cv_catalogo_medicamentos WHERE id = :i"),
                          {"i": usado}).scalar() is False   # usado por una NT: queda inactivo, no se borra
        assert db.execute(text("SELECT COUNT(*) FROM nt_cv_catalogo_medicamentos WHERE id = :i"),
                          {"i": libre}).scalar() == 0       # sin uso: se borra
    # La NT conserva sus medicamentos con su costo (el script no toca las NT)
    assert db.execute(text("SELECT COUNT(*) FROM nt_cv_medicamentos_nt WHERE id_nota_tecnica = :n "
                           "AND id_catalogo IN (:a, :b) AND costo_unitario = 1"),
                      {"n": id_nt, "a": existente, "b": usado}).scalar() == 2


# ───────────────────── Nueva NT: población desde la Base de Medicamentos ─────────────────────
def test_nueva_nt_toma_la_poblacion_de_la_base_y_costo_unitario_0(db, nt_nueva):  # noqa: F811
    """Nueva NT agrega los medicamentos activos del catálogo con la POBLACION calculada desde la Base de
    Medicamentos (0 si el CUMS no tiene registros para la NT) y COSTO UNITARIO 0 (no se toma del catálogo;
    se asigna con «Actualizar tarifas»). Ninguno de los dos se recibe del formulario."""
    from app.services import poblacion_medicamentos
    calculada = poblacion_medicamentos.calcular_para_nt(db, nt_nueva)["por_catalogo"]
    filas = db.execute(text("""SELECT m.id_catalogo, m.poblacion, m.costo_unitario, c.costo_unitario_referencia
        FROM nt_cv_medicamentos_nt m JOIN nt_cv_catalogo_medicamentos c ON c.id = m.id_catalogo
        WHERE m.id_nota_tecnica = :n"""), {"n": nt_nueva}).all()
    activos = db.execute(text("SELECT COUNT(*) FROM nt_cv_catalogo_medicamentos WHERE activo")).scalar()
    assert len(filas) == activos
    assert all(pob == calculada.get(cat, 0) for cat, pob, _, _ in filas)
    assert all(cu == 0 for _, _, cu, _ in filas)


# ───────────────────── NT: pantalla, BD y Excel ─────────────────────
def _medicamentos_qa(client, db, h, id_nt) -> list[dict]:
    """La NT queda SOLO con 3 medicamentos de prueba (con decimales y valores grandes), agregados desde la API
    (entran con COSTO UNITARIO 0). La POBLACION (Base de Medicamentos) y el COSTO UNITARIO («Actualizar
    tarifas») se fijan aquí directo en la BD y se recalculan los totales."""
    from app.repositories.nota_items_repository import NotaItemsRepository
    db.execute(text("DELETE FROM nt_cv_medicamentos_nt WHERE id_nota_tecnica = :n"), {"n": id_nt})
    casos = [("QA-MED-1", "C02CA01", 1, 30, 7, 51.8075),          # costo con decimales (PRAZOSINA)
             ("QA-MED-2", "A10BK03", 1, 30, 1000, 6000),          # antes desbordaba costo_anual (entero)
             ("QA-MED-3", "C03DA01", 2, 60, 4, 162)]
    for cum, atc, fd, fm, pob, cu in casos:
        cat = db.execute(text(
            "INSERT INTO nt_cv_catalogo_medicamentos (codigo_cum, codigo_atc, nombre, principio_activo, "
            "forma_farmaceutica, concentracion, via_administracion, frec_diaria, frec_mensual, costo_unitario_referencia) "
            "VALUES (:c, :a, :c, :c, 'TABLETA', '1 MG', 'ORAL', :fd, :fm, :cu) RETURNING id"),
            {"c": cum, "a": atc, "fd": fd, "fm": fm, "cu": cu}).scalar()
        assert_estandar(client.post(f"/api/notas/{id_nt}/medicamentos", headers=h,
                                    json={"id_catalogo": cat}), 200)   # costo: 0 (no el del catálogo)
        assert db.execute(text("SELECT costo_unitario FROM nt_cv_medicamentos_nt WHERE id_nota_tecnica = :n "
                               "AND id_catalogo = :c"), {"n": id_nt, "c": cat}).scalar() == 0
        db.execute(text("UPDATE nt_cv_medicamentos_nt SET poblacion = :p, costo_unitario = :cu "
                        "WHERE id_nota_tecnica = :n AND id_catalogo = :c"),
                   {"p": pob, "cu": cu, "n": id_nt, "c": cat})
    NotaItemsRepository(db).recalcular_totales(id_nt)
    return casos


def test_nt_con_decimales_y_valores_grandes_calcula_sin_desborde(client, db, h_admin, nt_nueva):  # noqa: F811
    casos = _medicamentos_qa(client, db, h_admin, nt_nueva)
    d = assert_estandar(client.get(f"/api/notas/{nt_nueva}/medicamentos", headers=h_admin), 200)["data"]
    p = d["periodo_meses"]
    items = {m["codigo_cum"]: m for m in d["items"]}
    for cum, atc, fd, fm, pob, cu in casos:
        m = items[cum]
        assert (m["codigo_atc"], m["frec_diaria"], m["frec_mensual"], m["costo_unitario"]) == (atc, fd, fm, cu)
        c = calcular_medicamento(pob, fm, cu, p)
        assert (m["total_mensual"], m["total_periodo"], m["costo_mensual"], m["costo_periodo"]) == (
            c["total_mensual"], c["total_periodo"], c["costo_mensual"], c["costo_periodo"])
        # costo_anual (columna GENERADA): la misma fórmula de 12 meses, ahora en NUMERIC (sin desborde)
        assert m["costo_anual"] == pytest.approx(pob * fm * 12 * cu)
    esperado = total_medicamentos(calcular_medicamento(pob, fm, cu, p)["costo_periodo"] for *_, fm, pob, cu in casos)
    assert d["resumen"]["valor_total_medicamentos"] == esperado
    assert db.execute(text("SELECT valor_total_medicamentos FROM notas_tecnicas WHERE id = :i"),
                      {"i": nt_nueva}).scalar() == esperado


def test_guardar_nt_no_cambia_poblacion_ni_costo_de_medicamentos(client, db, h_admin, nt_nueva):  # noqa: F811
    _medicamentos_qa(client, db, h_admin, nt_nueva)
    meds = assert_estandar(client.get(f"/api/notas/{nt_nueva}/medicamentos", headers=h_admin), 200)["data"]["items"]
    m = next(x for x in meds if x["codigo_cum"] == "QA-MED-1")
    assert_estandar(client.post(f"/api/notas/{nt_nueva}/guardar", headers=h_admin, json={
        "medicamentos": [{"id": m["id"], "poblacion": 3, "costo_unitario": 12.3456}]}), 200)
    # Población (Base de Medicamentos) y costo unitario con decimales (Actualizar tarifas): no se editan a mano
    assert tuple(db.execute(text("SELECT poblacion, costo_unitario FROM nt_cv_medicamentos_nt WHERE id = :i"),
                            {"i": m["id"]}).one()) == (7, Decimal("51.8075"))


def test_excel_tiene_las_14_columnas_y_los_mismos_totales_que_la_pantalla(client, db, h_admin, nt_nueva):  # noqa: F811
    from app.services.plantilla_nt_service import archivo_de_plantilla
    if archivo_de_plantilla("PLANTILLA 1") is None:
        pytest.skip("El archivo de la PLANTILLA 1 no está en app/data/plantillas_nt")
    _medicamentos_qa(client, db, h_admin, nt_nueva)
    d = assert_estandar(client.get(f"/api/notas/{nt_nueva}/medicamentos", headers=h_admin), 200)["data"]
    pantalla = {m["codigo_cum"]: m for m in d["items"]}

    r = client.get(f"/api/notas/{nt_nueva}/poblacion-excel", headers=h_admin)
    assert r.status_code == 200, r.text
    libro = load_workbook(io.BytesIO(r.content))                 # fórmulas
    valores = load_workbook(io.BytesIO(r.content), data_only=True)   # resultados guardados
    ws, wv = libro["NT_RCV"], valores["NT_RCV"]
    hdr = next(f for f in range(1, ws.max_row + 1) if ws.cell(f, 1).value == "CODIGO CUMS")
    assert [ws.cell(hdr, c).value for c in range(1, 15)] == [
        "CODIGO CUMS", "CODIGO ATC", "PRINCIPIO ACTIVO", "FORMA FARMACEUTICA", "CONCENTRACION",
        "VIAS DE ADMINISTRACION", "FRECUENCIA DIARIA", "FRECUENCIA MENSUAL", "POBLACION",
        "TOTAL MEDICAMENTOS MENSUAL", "TOTAL MEDICAMENTOS ANUAL", "COSTO UNITARIO", "COSTO MENSUAL", "COSTO ANUAL"]
    filas = range(hdr + 1, hdr + 1 + len(pantalla))
    for i in filas:
        m = pantalla[wv.cell(i, 1).value]
        assert wv.cell(i, 2).value == m["codigo_atc"]                        # CODIGO ATC desde la BD
        assert wv.cell(i, 12).value == m["costo_unitario"]                    # COSTO UNITARIO con decimales
        # Fórmulas de la plantilla y resultados iguales a la pantalla
        assert [ws.cell(i, c).value for c in (10, 11, 13, 14)] == [
            f"=H{i}*I{i}", f"=J{i}*$C$14", f"=J{i}*L{i}", f"=K{i}*L{i}"]
        assert [wv.cell(i, c).value for c in (10, 11, 13, 14)] == [
            m["total_mensual"], m["total_periodo"], m["costo_mensual"], m["costo_periodo"]]
    t1, t2 = hdr + len(pantalla) + 1, hdr + len(pantalla) + 2
    assert ws.cell(t2, 14).value == f"=SUM(N{hdr + 1}:N{hdr + len(pantalla)})"
    # Mismo total de medicamentos que la pantalla (Excel muestra el valor en pesos)
    assert round(wv.cell(t2, 14).value) == d["resumen"]["valor_total_medicamentos"]
    assert round(wv.cell(t1, 14).value) == total_medicamentos(m["costo_mensual"] for m in pantalla.values())
    assert not any("#REF!" in str(c.value) for fila in ws.iter_rows() for c in fila if c.value)
