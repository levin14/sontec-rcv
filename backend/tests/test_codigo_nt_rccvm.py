"""Prefijo del Código NT: NT-RCV- → NT-RCCVM- (versión 1.7.0).

· Una NT nueva se genera como NT-RCCVM-{año}{consecutivo} y sigue la numeración del año, también
  la de las NT que aún tengan el prefijo anterior (backend nuevo antes del script 45).
· El filtro por año reconoce los dos prefijos.
· El script database/45_prefijo_codigo_nt_rccvm.sql convierte una NT existente sin perder su
  población asignada (user_asignado), su contrato ni su evaluación; es idempotente y se detiene si
  quedaría un código repetido.
· Los Excel descargados se llaman con el código nuevo y no queda «NT-RCV» visible.
"""
import io
import re
from pathlib import Path

import pytest
from openpyxl import load_workbook
from sqlalchemy import text

from app.core import codigo_nt
from app.core.anio_nt import sql_anio_codigo
from app.repositories.nota_tecnica_repository import NotaTecnicaRepository
from app.services.periodo_nt_service import PeriodoNTService, obtener_anio
from tests.conftest import assert_estandar
from tests.test_ciclo_nt import _generar, poblacion_pgp  # noqa: F401  (fixture de población PGP)
from tests.test_evaluacion_excel import _calcular

RAIZ = Path(__file__).resolve().parents[2]
SCRIPT_45 = RAIZ / "database" / "45_prefijo_codigo_nt_rccvm.sql"


def _consecutivo_max(db, anio: int) -> int:
    """Mayor consecutivo del año entre los dos prefijos (0 si no hay)."""
    return db.execute(text("""
        SELECT COALESCE(MAX(CAST(SUBSTRING(codigo_nt FROM :p) AS INTEGER)), 0)
          FROM notas_tecnicas WHERE codigo_nt ~ :p"""), {"p": codigo_nt.patron_consecutivo(anio)}).scalar()


def _ejecutar_script_45(db):
    """Ejecuta el script 45 tal cual, sin su BEGIN/COMMIT: corre dentro de la transacción de la
    prueba (se revierte al final). Cursor del driver sin parámetros: el script usa %1$I de format()."""
    sql = "\n".join(l for l in SCRIPT_45.read_text(encoding="utf-8").splitlines()
                    if l.strip() not in ("BEGIN;", "COMMIT;"))
    db.flush()
    cur = db.connection().connection.cursor()
    try:
        cur.execute(sql)
    finally:
        cur.close()


def _a_prefijo_anterior(db, id_nt: int, codigo: str) -> str:
    """Deja la NT como estaba antes de la 1.7.0: el código con NT-RCV- en todos los lugares donde
    se guarda (código, versión enviada, población asignada y auditoría)."""
    viejo = codigo.replace("NT-RCCVM-", "NT-RCV-")
    db.execute(text("UPDATE notas_tecnicas SET codigo_nt = :v, "
                    "snapshot_enviado = REPLACE(snapshot_enviado::text, :n, :v)::jsonb WHERE id = :i"),
               {"v": viejo, "n": codigo, "i": id_nt})
    for tabla in ("base_pob_suceptible", "base_pob_objeto"):
        db.execute(text(f"UPDATE {tabla} SET user_asignado = :v WHERE user_asignado = :n"), {"v": viejo, "n": codigo})
    for col in ("antes", "despues"):
        db.execute(text(f"UPDATE auditoria_log SET {col} = REPLACE({col}::text, :n, :v)::jsonb "
                        f"WHERE {col}::text LIKE '%' || :n || '%'"), {"v": viejo, "n": codigo})
    return viejo


# ───────────────────────────── formato y generador ─────────────────────────────
def test_formato_del_codigo():
    assert codigo_nt.codigo(2027, 1) == "NT-RCCVM-20270001"
    assert codigo_nt.codigo(2027, 12345) == "NT-RCCVM-202712345"
    assert len(codigo_nt.codigo(2035, 9999)) == 17          # cabe en VARCHAR(30) (user_asignado)


def test_nueva_nt_usa_nt_rccvm_y_sigue_la_numeracion(client, db, h_admin, poblacion_pgp):
    anio = obtener_anio(db)
    esperado = codigo_nt.codigo(anio, _consecutivo_max(db, anio) + 1)
    assert assert_estandar(client.get("/api/periodo-nt", headers=h_admin), 200)["data"]["proximo_codigo"] == esperado

    nt = assert_estandar(_generar(client, h_admin), 200)["data"]
    assert nt["codigo_nt"] == esperado and re.fullmatch(rf"NT-RCCVM-{anio}\d{{4}}", nt["codigo_nt"])

    # Una NT todavía con el prefijo anterior (backend 1.7.0 antes del script 45): la numeración la cuenta
    n = _consecutivo_max(db, anio) + 50
    db.execute(text("UPDATE notas_tecnicas SET codigo_nt = :c WHERE id = :i"),
               {"c": f"NT-RCV-{anio}{n:04d}", "i": nt["id"]})
    siguiente = codigo_nt.codigo(anio, n + 1)
    assert NotaTecnicaRepository(db).generar_codigo_nt() == siguiente
    assert PeriodoNTService(db).estado()["proximo_codigo"] == siguiente

    # Y con el prefijo nuevo sigue igual
    db.execute(text("UPDATE notas_tecnicas SET codigo_nt = :c WHERE id = :i"),
               {"c": codigo_nt.codigo(anio, n + 7), "i": nt["id"]})
    assert NotaTecnicaRepository(db).generar_codigo_nt() == codigo_nt.codigo(anio, n + 8)


def test_filtro_por_anio_reconoce_los_dos_prefijos(db):
    anios = db.execute(text(f"""
        SELECT {sql_anio_codigo('v.c')} FROM (VALUES (1, 'NT-RCCVM-20270001'), (2, 'NT-RCV-20260003'),
               (3, 'plantilla_NT-RCV.xlsx'), (4, 'NT-QA')) AS v(o, c) ORDER BY v.o""")).scalars().all()
    assert anios == [2027, 2026, None, None]


# ───────────────────────────── script 45 ─────────────────────────────
def test_script_45_migra_la_nt_y_conserva_poblacion_contrato_y_evaluacion(client, db, h_admin, poblacion_pgp):
    # NT completa: Concertación → contrato → Evaluación con una evaluación calculada
    nt = assert_estandar(_generar(client, h_admin), 200)["data"]
    id_nt, codigo = nt["id"], nt["codigo_nt"]
    assert_estandar(client.post(f"/api/notas/{id_nt}/enviar-concertacion", headers=h_admin), 200)
    assert_estandar(client.post(f"/api/notas/{id_nt}/asignar-contrato", headers=h_admin, json={
        "numero_contrato": "QA-RCCVM", "fecha_inicio": "2027-01-01", "fecha_fin": "2027-06-30"}), 200)
    assert_estandar(client.post(f"/api/notas/{id_nt}/enviar-evaluacion", headers=h_admin), 200)
    datos_rips = dict(db.execute(text("""
        SELECT nt.id, db.numero_contrato, p.nit, p.departamento, p.municipio, c.patologia, c.estadio, c.codigo_cups
          FROM notas_tecnicas nt JOIN prestadores p ON p.id = nt.id_prestador
          JOIN nt_cv_datos_basicos db ON db.id_nota_tecnica = nt.id
          JOIN nt_cv_servicios_nt s ON s.id_nota_tecnica = nt.id
          JOIN nt_cv_catalogo_servicios c ON c.id = s.id_catalogo
         WHERE nt.id = :i ORDER BY s.id LIMIT 1"""), {"i": id_nt}).mappings().first())
    id_ev = assert_estandar(_calcular(client, h_admin, datos_rips), 200)["data"]["id"]

    # Estado anterior a la 1.7.0 (código NT-RCV- en todas partes) + un texto que NO es un código
    viejo = _a_prefijo_anterior(db, id_nt, codigo)
    assert db.execute(text("SELECT snapshot_enviado::text LIKE '%' || :v || '%' FROM notas_tecnicas WHERE id = :i"),
                      {"v": viejo, "i": id_nt}).scalar(), "la versión enviada debe llevar el código"
    id_aud = db.execute(text("SELECT MAX(id) FROM auditoria_log WHERE despues::text LIKE '%' || :v || '%'"),
                        {"v": viejo}).scalar()
    assert id_aud, "la auditoría de la NT debe llevar el código"
    db.execute(text("""UPDATE auditoria_log SET despues = despues || '{"archivo": "plantilla_NT-RCV.xlsx"}'::jsonb
                       WHERE id = :i"""), {"i": id_aud})
    poblacion = text("SELECT user_asignado FROM base_pob_suceptible WHERE identificacion = ANY(:ids)")
    ident = {"ids": ["QANT1", "QANT2", "QANT3"]}
    assert {r[0] for r in db.execute(poblacion, ident)} == {viejo}

    _ejecutar_script_45(db)

    # Mismo id, código nuevo con el mismo año y consecutivo
    fila = db.execute(text("SELECT codigo_nt, estado, snapshot_enviado::text AS snap FROM notas_tecnicas WHERE id = :i"),
                      {"i": id_nt}).mappings().first()
    assert fila["codigo_nt"] == codigo and fila["estado"] == "EN_EVALUACION"
    assert codigo in fila["snap"] and "NT-RCV-" not in fila["snap"]
    # Población asignada, contrato y evaluación siguen enlazados a la NT
    assert {r[0] for r in db.execute(poblacion, ident)} == {codigo}
    assert db.execute(text("SELECT numero_contrato FROM nt_cv_datos_basicos WHERE id_nota_tecnica = :i"),
                      {"i": id_nt}).scalar() == "QA-RCCVM"
    assert db.execute(text("SELECT id FROM nt_evaluaciones WHERE id_nota_tecnica = :i"), {"i": id_nt}).scalar() == id_ev
    # Auditoría convertida, salvo el texto que no es un código
    aud = db.execute(text("SELECT despues::text FROM auditoria_log WHERE id = :i"), {"i": id_aud}).scalar()
    assert codigo in aud and viejo not in aud and "plantilla_NT-RCV.xlsx" in aud
    assert db.execute(text("""SELECT COUNT(*) FROM auditoria_log
                              WHERE antes::text LIKE '%' || :v || '%' OR despues::text LIKE '%' || :v || '%'"""),
                      {"v": viejo}).scalar() == 0
    # Descripción del parámetro del año
    assert "NT-RCV-" not in (db.execute(text(
        "SELECT descripcion FROM parametros_sistema WHERE clave = 'anio_codigo_nt'")).scalar() or "")

    # Idempotente: una segunda ejecución no cambia nada
    _ejecutar_script_45(db)
    assert db.execute(text("SELECT codigo_nt FROM notas_tecnicas WHERE id = :i"), {"i": id_nt}).scalar() == codigo

    # Excel descargados con el código nuevo (nombre del archivo y celda «Id»). El nombre lleva además el
    # código DANE del municipio del prestador (script 47), si lo tiene
    dane = db.execute(text("SELECT p.codigo_dane FROM notas_tecnicas nt JOIN prestadores p ON p.id = nt.id_prestador "
                           "WHERE nt.id = :i"), {"i": id_nt}).scalar()
    sufijo = f"-{dane}" if dane else ""
    r = client.get(f"/api/notas/{id_nt}/poblacion-excel", headers=h_admin)
    assert r.status_code == 200, r.text
    assert f'filename="{codigo}{sufijo}.xlsx"' in r.headers["content-disposition"]
    libro = load_workbook(io.BytesIO(r.content))
    ws = libro["NT_RCV OK"] if "NT_RCV OK" in libro.sheetnames else libro["NT_RCV"]
    assert ws["C4"].value == codigo
    x = client.get(f"/api/evaluacion-nt/{id_ev}/excel", headers=h_admin)
    assert x.status_code == 200 and f'filename="evaluacion-{codigo}{sufijo}-2027-T1.xlsx"' in x.headers["content-disposition"]


def test_script_45_se_detiene_si_quedaria_un_codigo_repetido(db):
    ids = db.execute(text("SELECT id FROM notas_tecnicas ORDER BY id LIMIT 2")).scalars().all()
    if len(ids) < 2:
        pytest.skip("Se necesitan 2 NT en la BD de prueba")
    db.execute(text("UPDATE notas_tecnicas SET codigo_nt = 'NT-RCV-20990001' WHERE id = :i"), {"i": ids[0]})
    db.execute(text("UPDATE notas_tecnicas SET codigo_nt = 'NT-RCCVM-20990001' WHERE id = :i"), {"i": ids[1]})
    with pytest.raises(Exception, match="Script 45 detenido"):
        _ejecutar_script_45(db)


# ───────────────────────────── texto visible ─────────────────────────────
def test_no_queda_nt_rcv_visible(client, h_admin):
    """Ni el frontend ni los mensajes de la API muestran «NT-RCV». Solo se admite en los comentarios
    que explican el prefijo anterior y en la expresión que lo reconoce (filtro por año)."""
    restos = []
    archivos = [RAIZ / "frontend" / "index.html", *(RAIZ / "frontend" / "src").rglob("*.js*")]
    for f in archivos:
        for n, linea in enumerate(f.read_text(encoding="utf-8").splitlines(), 1):
            if "NT-RCV" in linea and "anterior" not in linea:
                restos.append(f"{f.relative_to(RAIZ)}:{n}: {linea.strip()}")
    assert not restos, "\n".join(restos)
    assert "Descargar NT-RCCVM (Excel)" in (RAIZ / "frontend/src/pages/notas/FormNota.jsx").read_text(encoding="utf-8")
    assert assert_estandar(client.get("/api/notas", headers=h_admin), 200)["message"] == "Listado de NT-RCCVM."
