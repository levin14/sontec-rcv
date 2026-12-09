"""Carga de la Base de Medicamentos: CODIGO CUMS y CODIGO ATC con reglas flexibles (obligatorios, sin
espacios en los extremos, longitud máxima, SIN formato) y cruces del paso 3 con los catálogos como
ADVERTENCIAS que no bloquean la carga."""
import io
from datetime import date, timedelta

import pytest
from openpyxl import load_workbook
from sqlalchemy import text

from app.services import carga_service as cs
from tests.conftest import assert_estandar, excel, prestador, subir_carga

COD = "522240091401"        # CENTRO DE SALUD CUASPUD-CARLOSAMA (NARIÑO / CUASPUD)
H_MED = cs.MED_ENCABEZADOS
QA_CUMS, QA_ATC = "QA-CUMS-0001", "QAATC01"      # medicamento de prueba que SÍ está en los dos catálogos


@pytest.fixture
def pss(db):
    return prestador(db, COD)


@pytest.fixture
def catalogos_qa(db):
    """El medicamento QA en cum_ium_catalogo y en el catálogo de la NT (se revierte al terminar la prueba)."""
    db.execute(text("INSERT INTO cum_ium_catalogo (codigo, nombre_generico) VALUES (:c, 'MEDICAMENTO QA')"),
               {"c": QA_CUMS})
    db.execute(text("INSERT INTO nt_cv_catalogo_medicamentos (codigo_cum, codigo_atc, nombre) "
                    "VALUES (:c, :a, 'MEDICAMENTO QA')"), {"c": QA_CUMS, "a": QA_ATC})


def fila_medicamento(p: dict, **cambios) -> dict:
    """Fila VÁLIDA de la base de medicamentos para el prestador `p` (se modifica con **cambios)."""
    base = {"tipo_id": "CC", "identificacion": "QAMED001", "nombre_completo": "PACIENTE DE PRUEBA",
            "fecha_nacimiento": date(1960, 5, 1), "genero": "F", "departamento": p["departamento"],
            "municipio": p["municipio"], "direccion": None, "zona": "U1", "telefono": None, "regimen": "S",
            "FECHA PRESTACION": date(2026, 1, 15), "CODIGO CUMS": QA_CUMS, "CODIGO ATC": QA_ATC,
            "NOMBRE MEDICAMENTO": "MEDICAMENTO QA", "nit_prestador": p["nit"],
            "cod_habilitacion": p["codigo_habilitacion"], "razon_social": p["razon_social"],
            "codigoSiris": "123456", "ModalidadPago": "PGP"}
    base.update(cambios)
    return base


def _med(filas):
    return excel(H_MED, [[f.get(h) for h in H_MED] for f in filas], hoja=cs.MED_HOJA)


def _cargar(client, h, filas):
    j = assert_estandar(subir_carga(client, h, "medicamentos", _med(filas)), 200)
    return j["data"], j["message"]


def _motivos(lista):
    return {(e["columna"], e["motivo"]) for e in lista}


def _guardados(db, id_carga):
    return db.execute(text("SELECT identificacion, codigo_cum, codigo_atc, fecha_prestacion, regimen, "
                           "\"ModalidadPago\" FROM base_medicamentos WHERE id_carga = :c ORDER BY id"),
                      {"c": id_carga}).all()


# ───────────────────────────── Plantilla ─────────────────────────────
def test_plantilla_medicamentos_tiene_las_20_columnas(client, h_admin):
    r = client.get("/api/admin/cargas/plantilla", params={"tipo": "medicamentos"}, headers=h_admin)
    assert r.status_code == 200
    ws = load_workbook(io.BytesIO(r.content)).active
    assert ws.title == "BASE MEDICAMENTOS"
    assert [c.value for c in ws[1]] == [
        "tipo_id", "identificacion", "nombre_completo", "fecha_nacimiento", "genero", "departamento",
        "municipio", "direccion", "zona", "telefono", "regimen", "FECHA PRESTACION", "CODIGO CUMS",
        "CODIGO ATC", "NOMBRE MEDICAMENTO", "nit_prestador", "cod_habilitacion", "razon_social",
        "codigoSiris", "ModalidadPago"]
    r = client.get("/api/admin/cargas/plantilla-columnas", params={"tipo": "medicamentos"}, headers=h_admin)
    assert assert_estandar(r, 200)["data"]["columnas"] == H_MED


# ───────────────────────────── Carga válida ─────────────────────────────
def test_carga_valida_sin_advertencias(client, db, h_admin, pss, catalogos_qa):
    data, msg = _cargar(client, h_admin, [fila_medicamento(pss, identificacion="QAMED1"),
                                          fila_medicamento(pss, identificacion="QAMED2", regimen="C",
                                                           ModalidadPago="cápita")])
    assert data["cargado"] is True and data["filas_ok"] == 2, data
    assert data["advertencias"] == [] and data["total_advertencias"] == 0
    assert "advertencia" not in msg
    assert [tuple(r) for r in _guardados(db, data["id_carga"])] == [
        ("QAMED1", QA_CUMS, QA_ATC, date(2026, 1, 15), "Subsidiado", "PGP"),
        ("QAMED2", QA_CUMS, QA_ATC, date(2026, 1, 15), "Contributivo", "Cápita")]
    assert db.execute(text("SELECT tipo_base FROM base_cargas WHERE id = :c"),
                      {"c": data["id_carga"]}).scalar() == "MEDICAMENTOS"


# ───────────────────────────── CODIGO CUMS y CODIGO ATC ─────────────────────────────
@pytest.mark.parametrize("vacio", [None, "", "   ", "NULL", "-"])
def test_cums_y_atc_vacios_bloquean_la_carga(client, db, h_admin, pss, vacio):
    data, _ = _cargar(client, h_admin, [fila_medicamento(pss, **{"CODIGO CUMS": vacio, "CODIGO ATC": vacio})])
    assert data["cargado"] is False and data["paso_fallido"] == 2
    assert {("CODIGO CUMS", "Campo obligatorio vacío."), ("CODIGO ATC", "Campo obligatorio vacío.")} <= _motivos(
        data["errores"])
    assert db.execute(text("SELECT COUNT(*) FROM base_medicamentos WHERE identificacion = 'QAMED001'")).scalar() == 0


def test_cums_numerico_sin_guion_y_atc_con_espacios_o_minusculas_se_normalizan(client, db, h_admin, pss):
    filas = [fila_medicamento(pss, identificacion="QAMED1", **{"CODIGO CUMS": 19936296, "CODIGO ATC": "  n02ba01 "}),
             fila_medicamento(pss, identificacion="QAMED2", **{"CODIGO CUMS": "  20061998  ", "CODIGO ATC": "a10ba02"}),
             # Sin formato: cualquier texto de hasta 30 / 20 caracteres
             fila_medicamento(pss, identificacion="QAMED3", **{"CODIGO CUMS": "X" * 30, "CODIGO ATC": "atc libre 20 c"})]
    data, _ = _cargar(client, h_admin, filas)
    assert data["cargado"] is True and data["filas_ok"] == 3, data
    guardados = [(r[0], r[1], r[2]) for r in _guardados(db, data["id_carga"])]
    assert guardados == [("QAMED1", "19936296", "N02BA01"), ("QAMED2", "20061998", "A10BA02"),
                         ("QAMED3", "X" * 30, "ATC LIBRE 20 C")]


def test_cums_y_atc_solo_validan_longitud_maxima(client, h_admin, pss):
    data, _ = _cargar(client, h_admin, [fila_medicamento(pss, **{"CODIGO CUMS": "1" * 31, "CODIGO ATC": "A" * 21})])
    assert data["cargado"] is False and data["paso_fallido"] == 2
    assert _motivos(data["errores"]) == {
        ("CODIGO CUMS", "Supera la longitud máxima de la columna (30 caracteres)."),
        ("CODIGO ATC", "Supera la longitud máxima de la columna (20 caracteres).")}


# ───────────────────────────── Paso 3: advertencias ─────────────────────────────
def test_medicamento_fuera_del_catalogo_se_carga_con_advertencia(client, db, h_admin, pss):
    data, msg = _cargar(client, h_admin, [fila_medicamento(pss, **{"CODIGO CUMS": "QA-NO-EXISTE",
                                                                    "CODIGO ATC": "QAZZZ99"})])
    assert data["cargado"] is True and data["filas_ok"] == 1, data
    assert data["errores"] == [] and data["total_errores"] == 0
    assert _motivos(data["advertencias"]) == {("CODIGO CUMS", cs.MSG_CUMS_FUERA_CUM_IUM),
                                              ("CODIGO CUMS / CODIGO ATC", cs.MSG_FUERA_CATALOGO_NT)}
    assert data["total_advertencias"] == 2 and "2 advertencia(s) (no bloquean la carga)" in msg
    assert _guardados(db, data["id_carga"])[0][1] == "QA-NO-EXISTE"


def test_coincide_por_atc_con_el_catalogo_de_la_nt(client, h_admin, pss, catalogos_qa):
    """Basta que coincida el CUMS o el ATC con el catálogo de la NT (aquí el ATC, en minúsculas)."""
    data, _ = _cargar(client, h_admin, [fila_medicamento(pss, **{"CODIGO CUMS": "QA-OTRO", "CODIGO ATC": "qaatc01"})])
    assert data["cargado"] is True
    assert _motivos(data["advertencias"]) == {("CODIGO CUMS", cs.MSG_CUMS_FUERA_CUM_IUM)}


def test_errores_bloquean_y_advertencias_se_informan_aparte(client, db, h_admin, pss):
    filas = [fila_medicamento(pss, identificacion="QAMED1", cod_habilitacion="000000000000"),   # error
             fila_medicamento(pss, identificacion="QAMED2", **{"CODIGO CUMS": "QA-NO-EXISTE"})]  # advertencia
    data, msg = _cargar(client, h_admin, filas)
    assert data["cargado"] is False and data["paso_fallido"] == 3
    assert _motivos(data["errores"]) == {("cod_habilitacion", "El prestador no está registrado en la tabla prestadores.")}
    assert ("CODIGO CUMS", cs.MSG_CUMS_FUERA_CUM_IUM) in _motivos(data["advertencias"])
    assert not any(e["motivo"] in (cs.MSG_CUMS_FUERA_CUM_IUM, cs.MSG_FUERA_CATALOGO_NT) for e in data["errores"])
    assert "No se cargó ningún registro" in msg and "advertencia(s)" in msg
    assert db.execute(text("SELECT COUNT(*) FROM base_medicamentos WHERE identificacion IN ('QAMED1','QAMED2')")).scalar() == 0


# ───────────────────────────── Demás validaciones ─────────────────────────────
@pytest.mark.parametrize("campo, valor, motivo", [
    ("genero", "X", "Valor no permitido (solo F o M)."),
    ("zona", "U9", "Valor no permitido (solo R1, R2, U1, U2)."),
    ("regimen", "Subsidiado", "Valor no permitido (solo S o C)."),
    ("ModalidadPago", "Evento", "Valor no permitido (solo Cápita o PGP)."),
    ("fecha_nacimiento", "31/02/1990", "Fecha inválida (use AAAA-MM-DD o DD/MM/AAAA)."),
    ("FECHA PRESTACION", "2026-13-01", "Fecha inválida (use AAAA-MM-DD o DD/MM/AAAA)."),
    ("FECHA PRESTACION", date.today() + timedelta(days=1), "La fecha de prestación no puede ser posterior a hoy."),
    ("NOMBRE MEDICAMENTO", "", "Campo obligatorio vacío."),
])
def test_valores_no_permitidos(client, h_admin, pss, campo, valor, motivo):
    data, _ = _cargar(client, h_admin, [fila_medicamento(pss, **{campo: valor})])
    assert data["cargado"] is False and data["paso_fallido"] == 2
    assert (campo, motivo) in _motivos(data["errores"]), data["errores"]


def test_estructura_exacta_en_el_paso_1(client, h_admin, pss):
    enc = [h for h in H_MED if h != "CODIGO ATC"]
    j = assert_estandar(subir_carga(client, h_admin, "medicamentos", excel(enc, [["x"] * len(enc)])), 200)
    assert j["data"]["cargado"] is False and j["data"]["paso_fallido"] == 1
    assert j["data"]["advertencias"] == []


def test_duplicados_no_se_cargan_dos_veces(client, db, h_admin, pss, catalogos_qa):
    filas = [fila_medicamento(pss, identificacion="QAMED1"),
             fila_medicamento(pss, identificacion="QAMED1"),                                   # repetida en el archivo
             fila_medicamento(pss, identificacion="QAMED1", **{"FECHA PRESTACION": date(2026, 2, 15)})]
    data, _ = _cargar(client, h_admin, filas)
    assert data["cargado"] is True and data["filas_ok"] == 2 and data["omitidos_duplicado"] == 1
    # Volver a cargar el mismo archivo: todo duplicado, no se inserta nada nuevo
    data2, _ = _cargar(client, h_admin, filas)
    assert data2["cargado"] is True and data2["filas_ok"] == 0 and data2["omitidos_duplicado"] == 3
    assert {d["codigo_cum"] for d in data2["duplicados"]} == {QA_CUMS}
    assert db.execute(text("SELECT COUNT(*) FROM base_medicamentos WHERE identificacion = 'QAMED1'")).scalar() == 2
