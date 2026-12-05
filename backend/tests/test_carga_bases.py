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


def test_susceptible_texto_mas_largo_que_la_columna_se_rechaza_en_paso_2(client, db, h_admin, pss):
    """Un TIPO de más de 5 caracteres ya no llega a la base (antes se cargaban las demás filas y esa
    se contaba como error de inserción): el paso 2 lo rechaza y no se carga NINGUNA fila."""
    antes = db.execute(text("SELECT COUNT(*) FROM base_pob_suceptible")).scalar()
    filas = [fila_susceptible(pss, identificacion=f"QE{i}") for i in range(3)]
    filas[1]["tipo_id"] = "DEMASIADO"
    data, err = _errores(subir_carga(client, h_admin, "susceptible", _sus(filas)))
    assert data["cargado"] is False and data["paso_fallido"] == 2, data
    assert ("TIPO", "Supera la longitud máxima de la columna (5 caracteres).") in err
    assert db.execute(text("SELECT COUNT(*) FROM base_pob_suceptible")).scalar() == antes


def test_archivo_solo_encabezados_falla_en_paso_1(client, h_admin):
    """Sin filas de datos: el paso 1 falla (se informa en el reporte, ya no como error 422)."""
    data, err = _errores(subir_carga(client, h_admin, "susceptible", excel(H_SUS, [])))
    assert data["cargado"] is False and data["paso_fallido"] == 1, data
    assert ("Archivo", "El archivo no contiene filas de datos (solo encabezados).") in err
    assert [p["estado"] for p in data["pasos"]] == ["con_errores", "no_ejecutado", "no_ejecutado"]


def test_archivo_que_no_es_excel_falla_en_paso_1(client, h_admin):
    data, err = _errores(subir_carga(client, h_admin, "susceptible", b"esto no es un xlsx"))
    assert data["paso_fallido"] == 1
    assert ("Archivo", "No se pudo leer el archivo: debe ser un Excel .xlsx válido.") in err


@pytest.mark.parametrize("encabezados, motivo_inicia", [
    ([h for h in H_SUS if h != "zona"], "Falta la columna «zona»"),                     # falta una
    ([H_SUS[1], H_SUS[0]] + H_SUS[2:], "Orden incorrecto"),                               # fuera de orden
    (H_SUS + ["EXTRA"], "Columna no permitida"),                                         # sobra una
])
def test_susceptible_estructura_exacta_paso_1(client, h_admin, pss, encabezados, motivo_inicia):
    """El paso 1 exige EXACTAMENTE las columnas de la plantilla, en orden, y dice cuál está mal."""
    fila = fila_susceptible(pss)
    data, err = _errores(subir_carga(client, h_admin, "susceptible",
                                     excel(encabezados, [[fila.get(h) for h in encabezados]])))
    assert data["cargado"] is False and data["paso_fallido"] == 1, data
    assert any(m.startswith(motivo_inicia) for _, m in err), err


def test_paso_2_con_errores_no_ejecuta_el_paso_3(client, h_admin, pss):
    """Con errores de datos (paso 2) se detiene: el prestador no registrado (paso 3) no se revisa."""
    data, err = _errores(subir_carga(client, h_admin, "susceptible",
                                     _sus([fila_susceptible(pss, genero="X", cod_habilitacion="000000000000")])))
    assert data["paso_fallido"] == 2
    assert err == {("GENERO", "Valor no permitido (solo F o M).")}
    assert [p["estado"] for p in data["pasos"]] == ["validado", "con_errores", "no_ejecutado"]


@pytest.mark.parametrize("campo, valor, motivo", [
    ("edad", "abc", "Debe ser un número entero."),
    ("edad", 45.5, "Debe ser un número entero."),
    ("edad", 130, "Edad fuera de rango (0 a 120)."),
    ("creatinina", "uno", "Debe ser un valor numérico (ej. 1,25)."),
    ("tfg", 100000, "Valor fuera de rango (máximo 99999,999)."),
])
def test_susceptible_numericos_invalidos(client, h_admin, pss, campo, valor, motivo):
    data, err = _errores(subir_carga(client, h_admin, "susceptible", _sus([fila_susceptible(pss, **{campo: valor})])))
    assert data["paso_fallido"] == 2 and any(m == motivo for _, m in err), err


def test_susceptible_fecha_en_texto_dd_mm_aaaa_se_guarda(client, db, h_admin, pss):
    """Una fecha escrita como texto DD/MM/AAAA pasa la validación y se GUARDA (antes quedaba vacía)."""
    data, _ = _errores(subir_carga(client, h_admin, "susceptible",
                                   _sus([fila_susceptible(pss, identificacion="QAFEC", fecha_nacimiento="05/09/1980",
                                                          creatinina="1,25")])))
    assert data["cargado"] is True, data
    fila = db.execute(text("SELECT fecha_nacimiento, creatinina FROM base_pob_suceptible WHERE id_carga = :c"),
                      {"c": data["id_carga"]}).first()
    assert fila[0] == date(1980, 9, 5) and float(fila[1]) == 1.25


# ───────────────────────────── Avance en streaming (/cargas/procesar) ─────────────────────────────
def _procesar(client, headers, tipo, contenido):
    """Llama al endpoint con avance y devuelve (respuesta, lista de líneas NDJSON ya decodificadas)."""
    import json
    r = client.post("/api/admin/cargas/procesar", headers=headers, data={"tipo": tipo},
                    files={"archivo": ("prueba.xlsx", contenido, "application/octet-stream")})
    return r, [json.loads(linea) for linea in r.text.splitlines() if linea.strip()]


def test_procesar_informa_avance_real_y_termina_con_el_resultado(client, db, h_admin, pss):
    n = cs.CargaService.LOTE_INSERCION * 2 + 10          # varios lotes de inserción
    r, lineas = _procesar(client, h_admin, "susceptible",
                          _sus([fila_susceptible(pss, identificacion=f"QP{i:05d}") for i in range(n)]))
    assert r.status_code == 200 and r.headers["content-type"].startswith("application/x-ndjson")
    # Todas las líneas cumplen la respuesta estándar { success, data, message, code }
    assert all({"success", "data", "message", "code"} <= set(j) and j["success"] for j in lineas)
    avance = [j["data"] for j in lineas[:-1]]
    assert all(a["tipo"] == "progreso" for a in avance)
    # El avance pasa por los 3 pasos y la carga, y el porcentaje nunca retrocede
    assert {a["paso"] for a in avance} == {1, 2, 3, 4}
    porcentajes = [a["porcentaje"] for a in avance]
    assert porcentajes == sorted(porcentajes) and porcentajes[-1] == 100
    # La inserción informa lotes reales (no solo inicio y fin)
    assert len([a for a in avance if a["etapa"] == "carga"]) >= 3
    final = lineas[-1]["data"]
    assert final["tipo"] == "resultado" and final["cargado"] is True and final["filas_ok"] == n
    assert [p["estado"] for p in final["pasos"]] == ["validado"] * 3
    assert db.execute(text("SELECT COUNT(*) FROM base_pob_suceptible WHERE id_carga = :c"),
                      {"c": final["id_carga"]}).scalar() == n


def test_procesar_objeto_con_error_de_cruce_no_carga_nada(client, db, h_admin, pss):
    antes = db.execute(text("SELECT COUNT(*) FROM base_pob_objeto")).scalar()
    _, lineas = _procesar(client, h_admin, "objeto", _obj([_fila_obj(pss, cod_habilitacion="000000000000")]))
    final = lineas[-1]["data"]
    assert final["cargado"] is False and final["paso_fallido"] == 3, final
    assert [p["estado"] for p in final["pasos"]] == ["validado", "validado", "con_errores"]
    assert final["errores"][0]["columna"] == "CODIGO HABILITACION"
    assert db.execute(text("SELECT COUNT(*) FROM base_pob_objeto")).scalar() == antes


def test_procesar_tipo_invalido_422(client, h_admin, pss):
    r = client.post("/api/admin/cargas/procesar", headers=h_admin, data={"tipo": "otro"},
                    files={"archivo": ("p.xlsx", _sus([fila_susceptible(pss)]), "application/octet-stream")})
    assert_estandar(r, 422)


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
