"""Código DANE del municipio del prestador (script 47) y nombre de los Excel de la NT:
NT-RCCVM-20270001-52356.xlsx. Solo cambia el NOMBRE DEL ARCHIVO: el Código NT de la base, de las
pantallas, de DATOS BÁSICOS DEL PRESTADOR, de dentro del Excel y de user_asignado sigue igual."""
import io
from pathlib import Path

import pytest
from openpyxl import load_workbook
from sqlalchemy import text

from app.services import geo_catalogo
from app.services.nombre_archivo import nombre_excel_nt, nombre_seguro
from tests.conftest import assert_estandar
from tests.test_costos_servicios import nt_nueva  # noqa: F401  (fixture: NT nueva en ① Proyección)
from tests.test_usuarios_prestadores import _pss

SCRIPT_47 = Path(__file__).resolve().parents[2] / "database" / "47_codigo_dane_prestadores.sql"


def _ejecutar_script_47(db):
    """Ejecuta el script 47 dentro de la transacción de la prueba (sin su BEGIN / COMMIT)."""
    cuerpo = SCRIPT_47.read_text(encoding="utf-8").replace("\nBEGIN;\n", "\n").replace("\nCOMMIT;\n", "\n")
    db.connection().connection.cursor().execute(cuerpo)


def _prestador_sql(db, cod, dep, mun, dane=None) -> int:
    """Prestador con ese código de habilitación (lo crea si no existe) y el código DANE indicado."""
    id_ = db.execute(text("SELECT id FROM prestadores WHERE codigo_habilitacion = :c"), {"c": cod}).scalar()
    if id_ is None:
        id_ = db.execute(text("INSERT INTO prestadores (codigo_habilitacion, razon_social, departamento, municipio) "
                              "VALUES (:c, :r, :d, :m) RETURNING id"),
                         {"c": cod, "r": f"IPS QA DANE {cod}", "d": dep, "m": mun}).scalar()
    db.execute(text("UPDATE prestadores SET codigo_dane = :x WHERE id = :i"), {"x": dane, "i": id_})
    return id_


def _dane(db, id_):
    return db.execute(text("SELECT codigo_dane FROM prestadores WHERE id = :i"), {"i": id_}).scalar()


# ───────────────────── Script 47: llenado inicial ─────────────────────
def test_script_47_llena_el_dane_desde_el_codigo_de_habilitacion(db):
    _ejecutar_script_47(db)          # columna y restricción (idempotente)
    mallamas = _prestador_sql(db, "523560173401", "NARIÑO", "IPIALES")             # Nariño = 52 → 52356
    otro_depto = _prestador_sql(db, "177779999901", "NARIÑO", "PASTO")             # 17 = Caldas ≠ Nariño
    corto = _prestador_sql(db, "52A5699999", "NARIÑO", "PASTO")                    # sin 5 dígitos iniciales
    cero = _prestador_sql(db, "050019999901", "Antioquia", "MEDELLIN")             # empieza con 0
    ya_tenia = _prestador_sql(db, "523569999901", "NARIÑO", "IPIALES", dane="52001")
    for _ in range(2):                                                             # idempotente
        _ejecutar_script_47(db)
        assert _dane(db, mallamas) == "52356"
        assert _dane(db, otro_depto) is None and _dane(db, corto) is None          # quedan para revisar
        assert _dane(db, cero) == "05001"                                          # conserva el cero
        assert _dane(db, ya_tenia) == "52001"                                      # no se sobrescribe
    # La última consulta del script (b: prestadores SIN código) los lista con el motivo
    cuerpo = SCRIPT_47.read_text(encoding="utf-8").replace("\nBEGIN;\n", "\n").replace("\nCOMMIT;\n", "\n")
    cur = db.connection().connection.cursor()
    cur.execute(cuerpo.rsplit("DROP TABLE IF EXISTS tmp_dane_departamento;", 1)[0])
    motivos = {fila[0]: fila[5] for fila in cur.fetchall()}
    assert "no corresponden al departamento (52)" in motivos[otro_depto]
    assert "5 dígitos" in motivos[corto]
    assert mallamas not in motivos


def test_restriccion_solo_acepta_5_digitos(db):
    _ejecutar_script_47(db)
    id_ = _prestador_sql(db, "523560173401", "NARIÑO", "IPIALES")
    for malo in ("5235", "523567", "52A56"):
        with pytest.raises(Exception):
            with db.begin_nested():
                db.execute(text("UPDATE prestadores SET codigo_dane = :x WHERE id = :i"), {"x": malo, "i": id_})


# ───────────────────── Administración → Prestadores ─────────────────────
def test_nuevo_prestador_exige_dane_de_5_digitos(client, h_admin):
    sin = {k: v for k, v in _pss().items() if k != "codigo_dane"}
    assert_estandar(client.post("/api/admin/prestadores", headers=h_admin, json=sin), 422)
    for malo in ("5200", "520011", "52-01"):
        assert_estandar(client.post("/api/admin/prestadores", headers=h_admin, json=_pss(codigo_dane=malo)), 422)


def test_dane_de_otro_departamento_se_guarda_con_advertencia_y_conserva_el_cero(client, db, h_admin):
    d = assert_estandar(client.post("/api/admin/prestadores", headers=h_admin, json=_pss(codigo_dane="05001")), 200)["data"]
    assert d["codigo_dane"] == "05001" and _dane(db, d["id"]) == "05001"
    assert any("no corresponden al departamento NARIÑO (52)" in a for a in d["advertencias"])
    lista = assert_estandar(client.get("/api/admin/prestadores", headers=h_admin, params={"q": "IPS DE PRUEBA QA"}), 200)["data"]
    assert next(p for p in lista if p["id"] == d["id"])["codigo_dane"] == "05001"


def test_editar_prestador_registra_el_cambio_en_auditoria(client, db, h_admin):
    id_ = assert_estandar(client.post("/api/admin/prestadores", headers=h_admin, json=_pss()), 200)["data"]["id"]
    d = assert_estandar(client.put(f"/api/admin/prestadores/{id_}", headers=h_admin, json=_pss(codigo_dane="52356")), 200)["data"]
    assert d["advertencias"] == []
    aud = db.execute(text("SELECT antes, despues FROM auditoria_log WHERE tabla = 'prestadores' AND id_registro = :i "
                          "AND accion = 'UPDATE' ORDER BY id DESC LIMIT 1"), {"i": id_}).one()
    assert aud.antes["codigo_dane"] == "52001" and aud.despues["codigo_dane"] == "52356"
    # Un prestador ya registrado puede seguir sin código (se registra después)
    assert_estandar(client.put(f"/api/admin/prestadores/{id_}", headers=h_admin, json=_pss(codigo_dane=None)), 200)


def test_catalogo_geo_trae_el_codigo_dane_del_departamento(client, h_admin):
    deps = assert_estandar(client.get("/api/catalogos/geo", headers=h_admin), 200)["data"]["departamentos"]
    assert {d["nombre"]: d["codigo_dane"] for d in deps}["NARIÑO"] == "52"
    assert all(d["codigo_dane"] and len(d["codigo_dane"]) == 2 for d in deps)
    assert geo_catalogo.dane_sugerido("523560173401") == "52356"
    assert geo_catalogo.dane_coincide_departamento("17777", "Nariño") is False


# ───────────────────── Nombre de los archivos ─────────────────────
def test_nombre_del_archivo_con_dane_solo_letras_numeros_y_guiones():
    assert nombre_excel_nt("NT-RCCVM-20270001", "52356") == ("NT-RCCVM-20270001-52356.xlsx", False)
    assert nombre_excel_nt("NT-RCCVM-20270001", "05001") == ("NT-RCCVM-20270001-05001.xlsx", False)
    assert nombre_excel_nt("NT-RCCVM-20270001", None) == ("NT-RCCVM-20270001.xlsx", True)
    assert nombre_excel_nt("NT-RCCVM-20270001", "123") == ("NT-RCCVM-20270001.xlsx", True)
    assert nombre_excel_nt("NT-RCCVM-20270001", "52356", prefijo="evaluacion", sufijos=(2027, "T1")) == (
        "evaluacion-NT-RCCVM-20270001-52356-2027-T1.xlsx", False)
    assert nombre_seguro(" NT RCCVM_2027/0001 Ñandú ") == "NT-RCCVM-2027-0001-Nandu"


def _sheet_nt(contenido):
    libro = load_workbook(io.BytesIO(contenido))
    return libro["NT_RCV OK"] if "NT_RCV OK" in libro.sheetnames else libro["NT_RCV"]


def test_descarga_lleva_el_dane_y_el_codigo_nt_no_cambia(client, db, h_admin, nt_nueva):  # noqa: F811
    from app.services.plantilla_nt_service import archivo_de_plantilla
    if archivo_de_plantilla("PLANTILLA 1") is None:
        pytest.skip("El archivo de la PLANTILLA 1 no está en app/data/plantillas_nt")
    codigo, id_p = db.execute(text("SELECT codigo_nt, id_prestador FROM notas_tecnicas WHERE id = :i"),
                              {"i": nt_nueva}).one()
    db.execute(text("UPDATE prestadores SET codigo_dane = '52356' WHERE id = :p"), {"p": id_p})
    r = client.get(f"/api/notas/{nt_nueva}/poblacion-excel", headers=h_admin)
    assert r.status_code == 200, r.text
    assert f'filename="{codigo}-52356.xlsx"' in r.headers["content-disposition"]
    assert "x-sin-codigo-dane" not in r.headers
    # El Código NT sigue igual: base, pantalla, DATOS BÁSICOS (celda «ID» del Excel) y user_asignado
    assert _sheet_nt(r.content)["C4"].value == codigo
    assert db.execute(text("SELECT codigo_nt FROM notas_tecnicas WHERE id = :i"), {"i": nt_nueva}).scalar() == codigo
    assert assert_estandar(client.get(f"/api/notas/{nt_nueva}", headers=h_admin), 200)["data"]["codigo_nt"] == codigo
    assert {u for (u,) in db.execute(text("SELECT DISTINCT user_asignado FROM base_pob_suceptible "
                                          "WHERE identificacion LIKE 'QACOS%'"))} == {codigo}

    # Prestador sin código DANE: sin sufijo y con el aviso para el frontend
    db.execute(text("UPDATE prestadores SET codigo_dane = NULL WHERE id = :p"), {"p": id_p})
    r = client.get(f"/api/notas/{nt_nueva}/poblacion-excel", headers=h_admin)
    assert f'filename="{codigo}.xlsx"' in r.headers["content-disposition"]
    assert r.headers["x-sin-codigo-dane"] == "1"
