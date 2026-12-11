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
    ("patologia", "ASMA", "Valor no permitido (solo HTA, DM, MIXTO o ERC)."),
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
            "tipo_poblacion": "No indígena", "telefono": "-", "nit_prestador": p["nit"],
            "cod_habilitacion": p["codigo_habilitacion"], "razon_social": p["razon_social"],
            "departamento": p["departamento"], "municipio": p["municipio"], "direccion": "NULL",
            "regimen": "C", "estado": "Activo", "ModalidadPago": "Cápita"}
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
    # ModalidadPago (script 44): obligatoria y solo Cápita o PGP, como en la base de medicamentos
    ({"ModalidadPago": None}, "ModalidadPago", "Campo obligatorio vacío."),
    ({"ModalidadPago": "Evento"}, "ModalidadPago", "Valor no permitido (solo Cápita o PGP)."),
])
def test_objeto_invalido(client, h_admin, pss, cambios, columna, motivo):
    data, err = _errores(subir_carga(client, h_admin, "objeto", _obj([_fila_obj(pss, **cambios)])))
    assert data["cargado"] is False and (columna, motivo) in err, err


@pytest.mark.parametrize("valor, guardado", [("capita", "Cápita"), (" CÁPITA ", "Cápita"), ("pgp", "PGP")])
def test_objeto_guarda_la_modalidad_de_pago_en_su_forma_canonica(client, db, h_admin, pss, valor, guardado):
    data, err = _errores(subir_carga(client, h_admin, "objeto", _obj([_fila_obj(pss, ModalidadPago=valor)])))
    assert data["cargado"] is True, err
    assert db.execute(text('SELECT "ModalidadPago" FROM base_pob_objeto WHERE id_carga = :c'),
                      {"c": data["id_carga"]}).scalar() == guardado


def test_objeto_recargado_completa_la_modalidad_de_los_registros_anteriores(client, db, h_admin, pss):
    """Registros cargados antes del script 44 (ModalidadPago NULL): al volver a cargar el archivo son
    duplicados (no se insertan otra vez) y reciben la modalidad del archivo. Una modalidad ya cargada
    no se cambia."""
    filas = [_fila_obj(pss, identificacion="QAMODA1"), _fila_obj(pss, identificacion="QAMODA2")]
    data, _ = _errores(subir_carga(client, h_admin, "objeto", _obj(filas)))
    assert data["cargado"] is True
    db.execute(text("""UPDATE base_pob_objeto SET "ModalidadPago" = NULL WHERE identificacion = 'QAMODA1'"""))

    r = subir_carga(client, h_admin, "objeto", _obj([_fila_obj(pss, identificacion=i, ModalidadPago="PGP")
                                                      for i in ("QAMODA1", "QAMODA2")]))
    data, _ = _errores(r)
    assert data["cargado"] is True and data["omitidos_duplicado"] == 2 and data["modalidad_completada"] == 1
    assert "1 registro(s) ya cargado(s) completado(s) con su ModalidadPago" in r.json()["message"]
    assert dict(db.execute(text("""SELECT identificacion, "ModalidadPago" FROM base_pob_objeto
                                   WHERE identificacion IN ('QAMODA1', 'QAMODA2')""")).all()) == {
        "QAMODA1": "PGP",          # estaba vacía: se completa
        "QAMODA2": "Cápita",       # ya tenía modalidad: no cambia
    }


def test_objeto_estructura_incorrecta(client, h_admin, pss):
    """Columnas en otro orden → se rechaza por estructura."""
    enc = list(reversed(cs.OBJ_ENCABEZADOS))
    r = subir_carga(client, h_admin, "objeto", excel(enc, [list(reversed(_fila_obj(pss)))], cs.OBJ_HOJA))
    j = r.json()
    assert r.status_code in (200, 422) and (j["data"] is None or j["data"].get("cargado") is False), j


# ──────────── Objeto: mismas reglas de la susceptible + controles propios ────────────
def test_objeto_aplica_las_reglas_de_la_susceptible(client, db, h_admin, pss):
    """SEXO, AREA y TIPO DE POBLACION sin distinguir mayúsculas y fecha AAAA-MM-DD (reglas de la
    susceptible): se aceptan y se guardan en su forma canónica."""
    data, err = _errores(subir_carga(client, h_admin, "objeto", _obj([_fila_obj(
        pss, identificacion="QAREGLAS", genero=" f ", zona="u1", tipo_poblacion="no INDIGENA",
        fecha_nacimiento="1960-05-01", edad="66")])))
    assert data["cargado"] is True, err
    fila = db.execute(text("SELECT genero, zona, tipo_poblacion, fecha_nacimiento, edad FROM base_pob_objeto "
                           "WHERE id_carga = :c"), {"c": data["id_carga"]}).first()
    assert tuple(fila) == ("F", "U1", "No indígena", date(1960, 5, 1), 66)


@pytest.mark.parametrize("cambios, columna, motivo", [
    # Reglas compartidas: mismos mensajes que la población susceptible
    ({"fecha_nacimiento": "31/02/1990"}, "FECHA NACIMIENTO", "Fecha inválida (use AAAA-MM-DD o DD/MM/AAAA)."),
    ({"zona": "U9"}, "AREA DE RESIDENCIA", "Valor no permitido (solo R1, R2, U1, U2)."),
    ({"edad": "abc"}, "EDAD", "Debe ser un número entero."),
    # Controles propios de población objeto (se conservan)
    ({"fecha_nacimiento": "01/01/2999"}, "FECHA NACIMIENTO", "La fecha de nacimiento no puede ser posterior a hoy."),
    ({"codigoSiris": "12A"}, "CODIGO SIRIS", "Debe ser numérico (solo dígitos)."),
    ({"edad": None}, "EDAD", "Campo obligatorio vacío."),
])
def test_objeto_reglas_compartidas_y_controles_propios(client, h_admin, pss, cambios, columna, motivo):
    data, err = _errores(subir_carga(client, h_admin, "objeto", _obj([_fila_obj(pss, **cambios)])))
    assert data["cargado"] is False and data["paso_fallido"] == 2 and (columna, motivo) in err, err


def test_objeto_prestador_con_los_mensajes_de_la_susceptible(client, h_admin, pss):
    data, err = _errores(subir_carga(client, h_admin, "objeto", _obj([_fila_obj(pss, cod_habilitacion="000000000000")])))
    assert data["paso_fallido"] == 3
    assert ("CODIGO HABILITACION", "El prestador no está registrado en la tabla prestadores.") in err, err


# ──────────── Objeto: cruce contra la Población Susceptible (paso 3) ────────────
MSG_EN_SUS = ("El usuario {} {} (fila {}) ya se encuentra en la base de Población Susceptible; "
              "no debe cargarse en Población Objeto.")


def _cargar_susceptible(client, h_admin, pss, **cambios):
    """Deja un usuario en base_pob_suceptible (carga real) para cruzarlo con la población objeto."""
    data, err = _errores(subir_carga(client, h_admin, "susceptible", _sus([fila_susceptible(pss, **cambios)])))
    assert data["cargado"] is True, err


def test_objeto_valido_no_esta_en_susceptible_y_trae_resumen_del_cruce(client, db, h_admin, pss):
    # Misma identificación pero OTRO tipo de documento: no es el mismo usuario
    _cargar_susceptible(client, h_admin, pss, identificacion="QAOBJV1", tipo_id="TI")
    data, err = _errores(subir_carga(client, h_admin, "objeto", _obj([
        _fila_obj(pss, identificacion="QAOBJV1", tipo_id="CC"), _fila_obj(pss, identificacion="QAOBJV2")])))
    assert data["cargado"] is True and data["filas_ok"] == 2, err
    assert data["en_susceptible"] == []
    assert data["resumen_cruce"] == {"total_filas": 2, "filas_validas": 2, "en_susceptible": 0, "otros_errores": 0}


def test_objeto_usuario_en_susceptible_bloquea_la_carga_y_se_lista(client, db, h_admin, pss):
    _cargar_susceptible(client, h_admin, pss, identificacion="QAENSUS1", tipo_id="CC")
    antes = db.execute(text("SELECT COUNT(*) FROM base_pob_objeto")).scalar()
    filas = [_fila_obj(pss, identificacion="QAOBJOK"),                                         # fila 2: válida
             _fila_obj(pss, identificacion="QAENSUS1", nombre_completo="USUARIO REPETIDO"),     # fila 3: en susceptible
             _fila_obj(pss, identificacion="QAOBJMAL", cod_habilitacion="000000000000")]        # fila 4: otro error
    data, err = _errores(subir_carga(client, h_admin, "objeto", _obj(filas)))
    assert data["cargado"] is False and data["paso_fallido"] == 3, data
    assert ("IDENTIFICACION", MSG_EN_SUS.format("CC", "QAENSUS1", 3)) in err, err
    assert data["en_susceptible"] == [{
        "fila": 3, "tipo_id": "CC", "identificacion": "QAENSUS1", "nombre": "USUARIO REPETIDO",
        "razon_social": pss["razon_social"].strip(), "cod_habilitacion": pss["codigo_habilitacion"].strip()}]
    assert data["resumen_cruce"] == {"total_filas": 3, "filas_validas": 1, "en_susceptible": 1, "otros_errores": 1}
    assert "1 usuario(s) ya están en la Población Susceptible" in subir_carga(
        client, h_admin, "objeto", _obj(filas)).json()["message"]
    assert db.execute(text("SELECT COUNT(*) FROM base_pob_objeto")).scalar() == antes     # no se cargó nada


def test_objeto_en_susceptible_con_espacios_y_minusculas(client, h_admin, pss):
    """Tipo de documento e identificación se comparan sin espacios en los extremos y en mayúsculas."""
    _cargar_susceptible(client, h_admin, pss, identificacion="QAENSUS2", tipo_id="CC")
    data, err = _errores(subir_carga(client, h_admin, "objeto", _obj([
        _fila_obj(pss, identificacion="  qaensus2 ", tipo_id=" cc ")])))
    assert data["cargado"] is False and data["paso_fallido"] == 3, data
    assert [(u["fila"], u["tipo_id"], u["identificacion"]) for u in data["en_susceptible"]] == [(2, "cc", "qaensus2")]
    assert ("IDENTIFICACION", MSG_EN_SUS.format("cc", "qaensus2", 2)) in err, err


def test_procesar_objeto_en_susceptible_informa_avance_y_resumen(client, h_admin, pss):
    _cargar_susceptible(client, h_admin, pss, identificacion="QAENSUS3")
    _, lineas = _procesar(client, h_admin, "objeto", _obj([_fila_obj(pss, identificacion="QAENSUS3")]))
    final = lineas[-1]["data"]
    assert final["cargado"] is False and final["paso_fallido"] == 3
    assert [p["estado"] for p in final["pasos"]] == ["validado", "validado", "con_errores"]
    assert final["resumen_cruce"]["en_susceptible"] == 1 and len(final["en_susceptible"]) == 1
    assert any("Población Susceptible" in j["data"]["mensaje"] for j in lineas[:-1])


def test_susceptible_no_cambia_ni_se_cruza_con_objeto(client, db, h_admin, pss):
    """La población susceptible conserva su comportamiento: no se compara contra la población objeto
    ni trae el resumen del cruce de objeto."""
    data_obj, err = _errores(subir_carga(client, h_admin, "objeto", _obj([_fila_obj(pss, identificacion="QACRUCE1")])))
    assert data_obj["cargado"] is True, err
    data, err = _errores(subir_carga(client, h_admin, "susceptible",
                                     _sus([fila_susceptible(pss, identificacion="QACRUCE1")])))
    assert data["cargado"] is True and data["filas_ok"] == 1, err
    assert "en_susceptible" not in data and "resumen_cruce" not in data


def test_descargar_listado_en_susceptible_excel(client, h_admin):
    from openpyxl import load_workbook
    import io
    usuarios = [{"fila": 3, "tipo_id": "CC", "identificacion": "QAENSUS1", "nombre": "USUARIO REPETIDO",
                 "razon_social": "IPS DE PRUEBA", "cod_habilitacion": "522240091401"}]
    r = client.post("/api/admin/cargas/listado-susceptible", json=usuarios, headers=h_admin)
    assert r.status_code == 200 and r.headers["content-type"].startswith(
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    filas = list(load_workbook(io.BytesIO(r.content)).active.iter_rows(values_only=True))
    assert filas[0] == ("Fila", "Tipo documento", "Identificación", "Nombre",
                        "Prestador en Población Susceptible", "Código habilitación")
    assert filas[1] == (3, "CC", "QAENSUS1", "USUARIO REPETIDO", "IPS DE PRUEBA", "522240091401")


# ───────────────────── Plantillas de cargue (Descargar plantilla) ─────────────────────
def _plantilla(client, h_admin, tipo):
    from openpyxl import load_workbook
    import io
    r = client.get("/api/admin/cargas/plantilla", params={"tipo": tipo}, headers=h_admin)
    assert r.status_code == 200, r.text
    return load_workbook(io.BytesIO(r.content)).active


ESTRUCTURA_OFICIAL_SUS = [
    "tipo_id", "identificacion", "nombre_completo", "fecha_nacimiento", "edad", "curso_vida", "genero",
    "estado", "desc_tipo_poblacion", "departamento", "municipio", "direccion", "zona", "telefono", "regimen",
    "nit_prestador", "cod_habilitacion", "razon_social", "patologia", "creatinina", "fecha_creatinina", "tfg",
    "estadio_erc", "codigoSiris", "ModalidadPago",
]


def test_plantilla_susceptible_estructura_oficial_25_columnas_sin_tipo_poblacion(client, h_admin):
    ws = _plantilla(client, h_admin, "susceptible")
    assert ws.title == "POB_SUSCEPTIBLE"
    enc = [c.value for c in ws[1]]
    assert enc == ESTRUCTURA_OFICIAL_SUS and len(enc) == 25 and "tipo_poblacion" not in enc
    # El endpoint de columnas y la validación esperan la misma estructura
    r = client.get("/api/admin/cargas/plantilla-columnas", params={"tipo": "susceptible"}, headers=h_admin)
    assert assert_estandar(r, 200)["data"]["columnas"] == ESTRUCTURA_OFICIAL_SUS
    assert cs.CargaService._esperados("susceptible") == ESTRUCTURA_OFICIAL_SUS


def test_susceptible_archivo_con_tipo_poblacion_falla_en_paso_1(client, h_admin, pss):
    """Un archivo con la estructura anterior (26 columnas, con tipo_poblacion) ya no se acepta."""
    viejo = H_SUS[:8] + ["tipo_poblacion"] + H_SUS[8:]
    fila = fila_susceptible(pss, tipo_poblacion="1")
    data, err = _errores(subir_carga(client, h_admin, "susceptible", excel(viejo, [[fila.get(h) for h in viejo]])))
    assert data["cargado"] is False and data["paso_fallido"] == 1, data
    assert any(m.startswith("Columna no permitida") or m.startswith("Orden incorrecto") for _, m in err), err


def test_susceptible_lee_la_hoja_pob_susceptible_aunque_no_sea_la_activa(client, db, h_admin, pss):
    from openpyxl import Workbook
    import io
    wb = Workbook()
    wb.active.title = "INSTRUCCIONES"
    ws = wb.create_sheet("POB_SUSCEPTIBLE")
    ws.append(H_SUS)
    f = fila_susceptible(pss, identificacion="QAHOJA")
    ws.append([f.get(h) for h in H_SUS])
    buf = io.BytesIO()
    wb.save(buf)
    data, err = _errores(subir_carga(client, h_admin, "susceptible", buf.getvalue()))
    assert data["cargado"] is True and data["filas_ok"] == 1, err


def test_plantilla_susceptible_direccion_junto_a_municipio_y_formulas_en_5_filas(client, h_admin):
    ws = _plantilla(client, h_admin, "susceptible")
    enc = [c.value for c in ws[1]]
    assert enc == H_SUS and enc[enc.index("municipio") + 1] == "direccion"
    # EDAD (E) y CURSO DE VIDA (F) con fórmula solo en las filas 2 a 6; fecha de nacimiento en D
    assert (enc[3], enc[4], enc[5]) == ("fecha_nacimiento", "edad", "curso_vida")
    for f in range(2, 7):
        assert ws[f"E{f}"].value == f'=DATEDIF(D{f},TODAY(),"y")'
        cv = ws[f"F{f}"].value
        assert cv.startswith(f'=IF(E{f}<>"",IF(E{f}<=5,"Primera infancia: 0–5 años"') and cv.endswith('"Vejez: 60 años y más"))))),"")')
        assert f'IF(E{f}<=28,"Juventud: 18–28 años",IF(E{f}<=59,"Adultez: 29–59 años"' in cv
    assert ws.max_row == 6 and ws["E7"].value is None and ws["F7"].value is None
    # Ninguna otra columna trae fórmula
    assert {c.column_letter for fila in ws.iter_rows(min_row=2) for c in fila if c.value is not None} == {"E", "F"}


def test_plantilla_objeto_direccion_junto_a_municipio_sin_formulas(client, h_admin):
    ws = _plantilla(client, h_admin, "objeto")
    enc = [c.value for c in ws[1]]
    assert enc == cs.OBJ_ENCABEZADOS and enc[enc.index("MUNICIPIO") + 1] == "DIRECCION"
    assert ws.max_row == 1                     # las fórmulas son solo de la plantilla susceptible


def test_susceptible_guarda_direccion_y_descarta_filas_solo_con_formula(client, db, h_admin, pss):
    """Una fila de la plantilla con fórmula pero sin diligenciar (Excel deja EDAD 126 y «VEJEZ…»)
    no cuenta como fila de datos; la DIRECCION se guarda y es opcional."""
    filas = [[f.get(h) for h in H_SUS] for f in (
        fila_susceptible(pss, identificacion="QADIR1", direccion="  CRA 5 # 10-20 ", edad=66,
                         curso_vida="VEJEZ : 60 años y más"),
        fila_susceptible(pss, identificacion="QADIR2"))]
    solo_formula = [None] * len(H_SUS)
    solo_formula[cs.SUS_IDX["edad"]], solo_formula[cs.SUS_IDX["curso_vida"]] = 126, "VEJEZ : 60 años y más"
    data, err = _errores(subir_carga(client, h_admin, "susceptible", excel(H_SUS, filas + [solo_formula] * 2)))
    assert data["cargado"] is True and data["filas_ok"] == 2, (data, err)
    dirs = dict(db.execute(text("SELECT identificacion, direccion FROM base_pob_suceptible WHERE id_carga = :c"),
                           {"c": data["id_carga"]}).all())
    assert dirs == {"QADIR1": "CRA 5 # 10-20", "QADIR2": None}


def test_susceptible_direccion_mas_larga_que_la_columna(client, h_admin, pss):
    data, err = _errores(subir_carga(client, h_admin, "susceptible",
                                     _sus([fila_susceptible(pss, direccion="X" * 251)])))
    assert data["cargado"] is False
    assert ("DIRECCION", "Supera la longitud máxima de la columna (250 caracteres).") in err, err


# ───────────────────── Tipo de población ─────────────────────
# Las dos bases: solo «Indígena» / «No indígena» (antes «Comunidades indígenas» / «Otro grupo poblacional»)
NO_INDIGENA_NFD = "No indígena"          # tilde combinada (NFD)


def _msg_desc(fila, valor, columna="desc_tipo_poblacion"):
    """Mensaje de la validación del tipo de población: el mismo en las dos bases (en población objeto,
    con la columna TIPO DE POBLACION)."""
    return (f"Valor no permitido en {columna} (fila {fila}): '{valor}'. "
            "Solo se permite 'Indígena' o 'No indígena'.")


@pytest.mark.parametrize("valor, guardado", [
    ("No indígena", "No indígena"), ("  no INDÍGENA ", "No indígena"), ("NO INDIGENA", "No indígena"),
    (NO_INDIGENA_NFD, "No indígena"),
    ("Indígena", "Indígena"), ("indigena", "Indígena"), (" INDÍGENA  ", "Indígena"),
])
def test_susceptible_desc_tipo_poblacion_permitidos(client, db, h_admin, pss, valor, guardado):
    data, err = _errores(subir_carga(client, h_admin, "susceptible",
                                     _sus([fila_susceptible(pss, identificacion="QATP1", desc_tipo_poblacion=valor)])))
    assert data["cargado"] is True, err
    fila = db.execute(text("SELECT desc_tipo_poblacion, tipo_poblacion FROM base_pob_suceptible WHERE id_carga = :c"),
                      {"c": data["id_carga"]}).first()
    assert tuple(fila) == (guardado, None)         # tipo_poblacion ya no viene en la plantilla


@pytest.mark.parametrize("valor, mostrado", [
    ("Otro grupo poblacional", "Otro grupo poblacional"), ("Comunidades indígenas", "Comunidades indígenas"),
    ("No-indígena", "No-indígena"), ("Indigenas", "Indigenas"), ("NULL", "NULL"), (None, ""), ("   ", "   "),
])
def test_susceptible_desc_tipo_poblacion_no_permitido(client, db, h_admin, pss, valor, mostrado):
    antes = db.execute(text("SELECT COUNT(*) FROM base_pob_suceptible")).scalar()
    data, err = _errores(subir_carga(client, h_admin, "susceptible",
                                     _sus([fila_susceptible(pss, identificacion="QATP0"),
                                           fila_susceptible(pss, identificacion="QATP2", desc_tipo_poblacion=valor)])))
    assert data["cargado"] is False and data["paso_fallido"] == 2, data
    # Un solo error (no se duplica como «Campo obligatorio vacío.»), en la fila 3, con el valor hallado
    assert err == {("desc_tipo_poblacion", _msg_desc(3, mostrado))}, err
    assert db.execute(text("SELECT COUNT(*) FROM base_pob_suceptible")).scalar() == antes


@pytest.mark.parametrize("valor", ["Otro grupo poblacional", "Comunidades indígenas"])
def test_objeto_rechaza_valores_anteriores(client, h_admin, pss, valor):
    data, err = _errores(subir_carga(client, h_admin, "objeto", _obj([_fila_obj(pss, tipo_poblacion=valor)])))
    assert data["cargado"] is False
    assert ("TIPO DE POBLACION", _msg_desc(2, valor, "TIPO DE POBLACION")) in err, err


@pytest.mark.parametrize("valor", ["Indígena", " No indígena "])
def test_objeto_acepta_indigena_y_no_indigena(client, db, h_admin, pss, valor):
    data, err = _errores(subir_carga(client, h_admin, "objeto",
                                     _obj([_fila_obj(pss, identificacion="QAOBJTP", tipo_poblacion=valor)])))
    assert data["cargado"] is True, err
    assert db.execute(text("SELECT tipo_poblacion FROM base_pob_objeto WHERE id_carga = :c"),
                      {"c": data["id_carga"]}).scalar() == valor.strip()


def test_nt_cuenta_no_indigena_aparte_de_indigena():
    """«No indígena» contiene «indígena»: no debe contarse como indígena en el Tipo de Población de la NT."""
    from app.services.nota_tecnica_service import NotaTecnicaService
    filas = [{"desc_tipo_poblacion": v} for v in
             ("Comunidades indígenas", "Indígena", "No indígena", "NO INDIGENA", "No indígena", "Otro grupo poblacional")]
    assert NotaTecnicaService(None)._agregados(filas)["tipo"] == {"indigena": 2, "otro_grupo": 4}


# ───────────────────── Catálogo geo ampliado (departamentos y municipios agregados) ─────────────────────
@pytest.mark.parametrize("dep, mun", [("VICHADA", "CUMARIBO"), ("valle del cauca", "Cali"),
                                      ("BOGOTA", "BOGOTA D.C."), ("PUTUMAYO", "LEGUIZAMO"), ("CAUCA", "TORIBIO")])
def test_susceptible_acepta_departamentos_y_municipios_agregados(client, h_admin, pss, dep, mun):
    data, err = _errores(subir_carga(client, h_admin, "susceptible",
                                     _sus([fila_susceptible(pss, departamento=dep, municipio=mun)])))
    assert data["cargado"] is True, err


def test_susceptible_municipio_agregado_en_otro_departamento(client, h_admin, pss):
    data, err = _errores(subir_carga(client, h_admin, "susceptible",
                                     _sus([fila_susceptible(pss, departamento="VAUPES", municipio="CALI")])))
    assert data["cargado"] is False
    assert any(c == "Municipio" and "no pertenece al departamento" in m for c, m in err), err


def test_susceptible_acepta_patologia_erc(client, db, h_admin, pss):
    """PATOLOGIA admite ERC (además de HTA, DM y MIXTO), sin importar mayúsculas; se guarda «ERC»."""
    filas = [[f.get(h) for h in H_SUS] for f in (
        fila_susceptible(pss, identificacion="QAERC1", patologia="ERC"),
        fila_susceptible(pss, identificacion="QAERC2", patologia=" erc "))]
    data, err = _errores(subir_carga(client, h_admin, "susceptible", excel(H_SUS, filas)))
    assert data["cargado"] is True and data["filas_ok"] == 2, (data, err)
    pats = {r[0] for r in db.execute(text("SELECT patologia FROM base_pob_suceptible WHERE id_carga = :c"),
                                     {"c": data["id_carga"]})}
    assert pats == {"ERC"}
