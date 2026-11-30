"""Carga de Bases de Población: validaciones de susceptible y objeto (todo o nada)."""
from datetime import date

import pytest
from sqlalchemy import text

from app.services import carga_service as cs
from tests.conftest import assert_estandar, excel, fila_susceptible, prestador, subir_carga

H_SUS = cs.PLANTILLA_HEADERS["susceptible"]
COD = "522240091401"        # CENTRO DE SALUD CUASPUD-CARLOSAMA (NARIÑO / CUASPUD)


def _sus(filas):
    return excel(H_SUS, [[f.get(h) for h in H_SUS] for f in filas])


def _errores(r):
    j = assert_estandar(r, 200)
    return j["data"], {(e["columna"], e["motivo"]) for e in j["data"].get("errores", [])}


@pytest.fixture
def pss(db):
    return prestador(db, COD)


# ───────────────────────────── Susceptible ─────────────────────────────
def test_susceptible_valida_carga_y_guarda_regimen_completo(client, db, h_admin, pss):
    r = subir_carga(client, h_admin, "susceptible",
                    _sus([fila_susceptible(pss, identificacion="QA1", regimen="S"),
                          fila_susceptible(pss, identificacion="QA2", regimen=" C ")]))
    data, err = _errores(r)
    assert data["cargado"] is True and data["filas_ok"] == 2, data
    reg = dict(db.execute(text("SELECT identificacion, regimen FROM base_pob_suceptible WHERE id_carga = :c"),
                          {"c": data["id_carga"]}).all())
    assert reg == {"QA1": "Subsidiado", "QA2": "Contributivo"}


@pytest.mark.parametrize("campo, valor, motivo", [
    ("regimen", "s", "Valor no permitido (solo S o C)."),
    ("regimen", "Subsidiado", "Valor no permitido (solo S o C)."),
    ("genero", "X", "Valor no permitido (solo F o M)."),
    ("zona", "U9", "Valor no permitido (solo R1, R2, U1, U2)."),
    ("patologia", "ASMA", "Valor no permitido (solo HTA, DM o MIXTO)."),
    ("estadio_erc", "7", "Valor no permitido (solo 1, 2, 3A, 3B, 4, 5 o SIN ESTADIO)."),
    ("ModalidadPago", "Evento", "Valor no permitido (solo Cápita o PGP)."),
    ("fecha_nacimiento", "31/02/1990", "Fecha inválida (use AAAA-MM-DD o DD/MM/AAAA)."),
])
def test_susceptible_valores_no_permitidos(client, h_admin, pss, campo, valor, motivo):
    data, err = _errores(subir_carga(client, h_admin, "susceptible", _sus([fila_susceptible(pss, **{campo: valor})])))
    assert data["cargado"] is False
    assert any(m == motivo for _, m in err), err


@pytest.mark.parametrize("vacio", [None, "", "   ", "NULL", "N/A", "-", "​"])
def test_susceptible_obligatorio_vacio(client, h_admin, pss, vacio):
    data, err = _errores(subir_carga(client, h_admin, "susceptible",
                                     _sus([fila_susceptible(pss, nombre_completo=vacio, estado=vacio)])))
    assert data["cargado"] is False
    assert ("NOMBRE COMPLETO", "Campo obligatorio vacío.") in err and ("ESTADO", "Campo obligatorio vacío.") in err


def test_susceptible_geo_contra_catalogo(client, h_admin, pss):
    filas = [fila_susceptible(pss, identificacion="QA1", municipio="EL TAMBO"),           # retirado
             fila_susceptible(pss, identificacion="QA2", departamento="BOYACÁ"),          # fuera del catálogo
             fila_susceptible(pss, identificacion="QA3", departamento="Nariño", municipio=" cuaspud ")]  # válido
    data, err = _errores(subir_carga(client, h_admin, "susceptible", _sus(filas)))
    assert data["cargado"] is False
    filas_con_error = {e["fila"] for e in data["errores"]}
    assert filas_con_error == {2, 3}, data["errores"]          # la fila 4 (QA3) es válida


def test_susceptible_prestador_no_registrado(client, h_admin, pss):
    data, err = _errores(subir_carga(client, h_admin, "susceptible",
                                     _sus([fila_susceptible(pss, cod_habilitacion="000000000000")])))
    assert ("CODHABILITA", "El prestador no está registrado en la tabla prestadores.") in err


def test_susceptible_todo_o_nada(client, db, h_admin, pss):
    """Una fila mala impide cargar TODAS (no se inserta nada)."""
    antes = db.execute(text("SELECT COUNT(*) FROM base_pob_suceptible")).scalar()
    data, _ = _errores(subir_carga(client, h_admin, "susceptible",
                                   _sus([fila_susceptible(pss, identificacion="QA1"),
                                         fila_susceptible(pss, identificacion="QA2", genero="Z")])))
    assert data["cargado"] is False
    assert db.execute(text("SELECT COUNT(*) FROM base_pob_suceptible")).scalar() == antes


def test_susceptible_duplicado_exacto_se_omite(client, h_admin, pss):
    archivo = _sus([fila_susceptible(pss, identificacion="QADUP")])
    subir_carga(client, h_admin, "susceptible", archivo)
    data, _ = _errores(subir_carga(client, h_admin, "susceptible", archivo))
    assert data["cargado"] is True and data["omitidos_duplicado"] == 1 and data["filas_ok"] == 0, data


def test_susceptible_lote_mas_grande_que_un_insert(client, db, h_admin, pss):
    """Más filas que LOTE_INSERCION: se insertan todas (varias sentencias por lotes)."""
    n = cs.CargaService.LOTE_INSERCION + 5
    data, _ = _errores(subir_carga(client, h_admin, "susceptible",
                                   _sus([fila_susceptible(pss, identificacion=f"QL{i:05d}") for i in range(n)])))
    assert data["cargado"] is True and data["filas_ok"] == n, data
    assert db.execute(text("SELECT COUNT(*) FROM base_pob_suceptible WHERE id_carga = :c"),
                      {"c": data["id_carga"]}).scalar() == n


def test_susceptible_fila_que_falla_al_insertar_no_frena_el_lote(client, db, h_admin, pss):
    """Si una fila pasa la validación pero la BD la rechaza (TIPO de más de 5 caracteres), el lote
    se reintenta fila por fila: las buenas se cargan y la mala se cuenta como error de inserción."""
    filas = [fila_susceptible(pss, identificacion=f"QE{i}") for i in range(3)]
    filas[1]["tipo_id"] = "DEMASIADO"
    data, _ = _errores(subir_carga(client, h_admin, "susceptible", _sus(filas)))
    assert data["cargado"] is True and data["filas_ok"] == 2 and data["filas_error"] == 1, data
    assert data["error_insercion_ejemplo"]
    ids = {r[0] for r in db.execute(text("SELECT identificacion FROM base_pob_suceptible WHERE id_carga = :c"),
                                    {"c": data["id_carga"]})}
    assert ids == {"QE0", "QE2"}


def test_validar_estructura_revisa_todas_las_filas(client, h_admin, pss):
    """«Validar estructura» ya no se limita a las primeras 5000 filas: un estadio inválido en la
    fila 5002 se detecta, y un 3 numérico de Excel se informa como «3»."""
    filas = [fila_susceptible(pss, identificacion=f"QV{i:05d}") for i in range(5001)]
    filas[-1]["estadio_erc"] = 3
    r = client.post("/api/admin/cargas/validar", headers=h_admin, data={"tipo": "susceptible"},
                    files={"archivo": ("v.xlsx", _sus(filas), "application/octet-stream")})
    adv = assert_estandar(r, 200)["data"]["advertencias"]
    assert any(a.startswith("1 fila(s) con estadio fuera de") and "(ej.: 3)" in a for a in adv), adv
    assert not any("limitada" in a for a in adv), adv
    assert "Se revisaron las 5.001 fila(s) del archivo." in adv


def test_archivo_solo_encabezados_422(client, h_admin):
    assert_estandar(subir_carga(client, h_admin, "susceptible", excel(H_SUS, [])), 422)


def test_tipo_de_base_invalido_422(client, h_admin, pss):
    assert_estandar(subir_carga(client, h_admin, "otro", _sus([fila_susceptible(pss)])), 422)


# ───────────────────────────── Objeto ─────────────────────────────
def _fila_obj(p, **c):
    base = {"codigoSiris": "123", "tipo_id": "CC", "identificacion": "QAOBJ1", "nombre_completo": "OBJ PRUEBA",
            "genero": "M", "fecha_nacimiento": "01/05/1960", "edad": 66, "zona": "U1",
            "tipo_poblacion": "Otro grupo poblacional", "telefono": "-", "nit_prestador": p["nit"],
            "cod_habilitacion": p["codigo_habilitacion"], "razon_social": p["razon_social"],
            "departamento": p["departamento"], "municipio": p["municipio"], "direccion": "NULL",
            "regimen": "C", "estado": "Activo"}
    base.update(c)
    return [base[col] for _, col in cs.OBJ_COLUMNAS]


def _obj(filas):
    return excel(cs.OBJ_ENCABEZADOS, filas, cs.OBJ_HOJA)


def test_objeto_valido(client, db, h_admin, pss):
    data, _ = _errores(subir_carga(client, h_admin, "objeto", _obj([_fila_obj(pss)])))
    assert data["cargado"] is True, data
    fila = db.execute(text("SELECT regimen, telefono, direccion FROM base_pob_objeto WHERE identificacion='QAOBJ1'")).first()
    assert tuple(fila) == ("Contributivo", None, None)       # «-» y «NULL» se guardan vacíos


@pytest.mark.parametrize("cambios, columna, motivo", [
    ({"estado": "NULL"}, "ESTADO", "Campo obligatorio vacío."),
    ({"tipo_id": "  "}, "TIPO DOCUMENTO", "Campo obligatorio vacío."),
    ({"regimen": "c"}, "REGIMEN", "Valor no permitido (solo S o C)."),
    ({"genero": "Femenino"}, "SEXO", "Valor no permitido (solo F o M)."),
    ({"edad": 150}, "EDAD", "Edad fuera de rango (0 a 120)."),
    ({"identificacion": "12.345"}, "IDENTIFICACION", "Solo se permiten letras y números (sin espacios, puntos ni guiones)."),
])
def test_objeto_invalido(client, h_admin, pss, cambios, columna, motivo):
    data, err = _errores(subir_carga(client, h_admin, "objeto", _obj([_fila_obj(pss, **cambios)])))
    assert data["cargado"] is False and (columna, motivo) in err, err


def test_objeto_estructura_incorrecta(client, h_admin, pss):
    """Columnas en otro orden → se rechaza por estructura."""
    enc = list(reversed(cs.OBJ_ENCABEZADOS))
    r = subir_carga(client, h_admin, "objeto", excel(enc, [list(reversed(_fila_obj(pss)))], cs.OBJ_HOJA))
    j = r.json()
    assert r.status_code in (200, 422) and (j["data"] is None or j["data"].get("cargado") is False), j
