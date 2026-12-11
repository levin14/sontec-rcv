"""Filtros de «Generar NT» para la Población Objeto y la Base de Medicamentos (services/filtro_prestador).

Las dos se filtran como la Población Susceptible: código de habilitación, razón social, departamento,
municipio, régimen, zona y modalidad de pago (sin mayúsculas, tildes ni espacios sobrantes).
La Población Objeto, además, excluye los registros ya asignados a otra NT (user_asignado).
Generar NT (vista previa), Guardar, Editar NT (pestaña Población Objeto, Recalcular) y el Excel dan lo
mismo."""
import io

import pytest
from openpyxl import load_workbook
from sqlalchemy import text

from app.services import carga_service as cs
from tests.conftest import assert_estandar, excel, fila_susceptible, prestador, subir_carga

COD = "522240091401"          # prestador de prueba (CUASPUD, NARIÑO), el mismo de test_poblacion_medicamentos
PREFIJO = "QAFOB"             # identificaciones de la Población Objeto de estas pruebas


# ───────────────────────── Ayudas ─────────────────────────
def _carga(db, tipo: str) -> int:
    return db.execute(text("INSERT INTO base_cargas (tipo_base, nombre_archivo) VALUES (:t, 'qa.xlsx') "
                           "RETURNING id"), {"t": tipo}).scalar()


def _objeto(db, n: int, sufijo: str, p: dict, **cambios):
    """n registros de Población Objeto del prestador `p` (Subsidiado, U1, Cápita salvo `cambios`)."""
    v = {"cod": p["codigo_habilitacion"], "razon": p["razon_social"], "dep": p["departamento"],
         "mun": p["municipio"], "reg": "Subsidiado", "zona": "U1", "mod": "Cápita", "asig": None}
    v.update(cambios)
    db.execute(text("""
        INSERT INTO base_pob_objeto (id_carga, tipo_id, identificacion, genero, cod_habilitacion, razon_social,
            departamento, municipio, regimen, zona, "ModalidadPago", user_asignado)
        SELECT :carga, 'CC', :pre || :suf || g, 'F', :cod, :razon, :dep, :mun, :reg, :zona, :mod, :asig
        FROM generate_series(1, :n) g
    """), dict(v, carga=_carga(db, "POB_OBJETO"), pre=PREFIJO, suf=sufijo, n=n))


def _catalogo(db, cum: str) -> int:
    return db.execute(text(
        "INSERT INTO nt_cv_catalogo_medicamentos (codigo_cum, codigo_atc, nombre, principio_activo, "
        "forma_farmaceutica, concentracion, via_administracion, frec_diaria, frec_mensual, costo_unitario_referencia) "
        "VALUES (:c, 'C09AA01', :c, :c, 'TABLETA', '1 MG', 'ORAL', 1, 30, 100) RETURNING id"), {"c": cum}).scalar()


def _medicamentos(db, cum: str, n: int, p: dict, **cambios):
    """n registros de la Base de Medicamentos con ese CUMS (Subsidiado, U1, Cápita salvo `cambios`)."""
    v = {"cod": p["codigo_habilitacion"], "razon": p["razon_social"], "dep": p["departamento"],
         "mun": p["municipio"], "reg": "Subsidiado", "zona": "U1", "mod": "Cápita"}
    v.update(cambios)
    db.execute(text("""
        INSERT INTO base_medicamentos (id_carga, tipo_id, identificacion, fecha_prestacion, codigo_cum,
            codigo_atc, nombre_medicamento, cod_habilitacion, razon_social, departamento, municipio,
            regimen, zona, "ModalidadPago")
        SELECT :carga, 'CC', 'QAFMED' || g, CURRENT_DATE - 1, :cum, 'C09AA01', 'MEDICAMENTO QA',
               :cod, :razon, :dep, :mun, :reg, :zona, :mod
        FROM generate_series(1, :n) g
    """), dict(v, carga=_carga(db, "MEDICAMENTOS"), cum=cum, n=n))


def _susceptible(client, h, p: dict, modalidad: str = "Cápita"):
    """Población susceptible pendiente del prestador (Subsidiado, U1) para poder generar la NT."""
    hs = cs.PLANTILLA_HEADERS["susceptible"]
    filas = [fila_susceptible(p, identificacion=f"QAFSUS{i}", ModalidadPago=modalidad) for i in range(2)]
    assert_estandar(subir_carga(client, h, "susceptible", excel(hs, [[f.get(c) for c in hs] for f in filas])), 200)


def _filtros(p: dict, modalidad: str = "Cápita", zona: str = "URBANA") -> dict:
    """Lo que envía Nueva NT al pulsar «Generar NT»."""
    return {"cod": p["codigo_habilitacion"], "depto": p["departamento"], "mun": p["municipio"],
            "regimen": "Subsidiado", "zona": zona, "modalidad_pago": modalidad}


def _preview(client, h, p, **kw) -> dict:
    return assert_estandar(client.post("/api/notas/preview", headers=h, json={
        "filtros": _filtros(p, **kw), "periodo_meses": 12}), 200)["data"]


def _qa(filas) -> int:
    """Registros de Población Objeto de estas pruebas en una lista de filas."""
    return sum(1 for r in filas if str(r.get("identificacion") or "").startswith(PREFIJO))


# ───────────────────────── Modalidad de pago ─────────────────────────
def test_objeto_y_medicamentos_con_otra_modalidad_no_se_cuentan(client, db, h_admin):
    """NT Cápita: los registros PGP del mismo código de habilitación no cuentan (ni en Objeto ni en
    Medicamentos), en la vista previa, al guardar, en Editar NT y al recalcular."""
    p = prestador(db, COD)
    _susceptible(client, h_admin, p)
    antes = _preview(client, h_admin, p)["totales"]["objeto"]
    _objeto(db, 3, "C", p)                                   # Cápita: cuentan
    _objeto(db, 2, "P", p, mod="PGP")                         # otra modalidad
    _objeto(db, 1, "M", p, mod=" CAPITA ")                    # Cápita escrito distinto: cuenta
    cat = _catalogo(db, "QA-FOB-MOD")
    _medicamentos(db, "QA-FOB-MOD", 4, p)                     # Cápita: cuentan
    _medicamentos(db, "QA-FOB-MOD", 5, p, mod="PGP")          # otra modalidad
    _medicamentos(db, "QA-FOB-MOD", 1, p, mod="cápita")       # Cápita escrito distinto: cuenta

    d = _preview(client, h_admin, p)
    assert d["totales"]["objeto"] - antes == 4
    assert _qa(d["pob_objeto"]) == 4
    assert d["pob_por_medicamento"][str(cat)] == 5

    # Guardar Nota Técnica: lo mismo que la vista previa
    nt = assert_estandar(client.post("/api/notas/generar", headers=h_admin, json={
        "filtros": _filtros(p), "periodo_meses": 12, "modalidad_pago": "Cápita"}), 200)["data"]
    pob_objeto = db.execute(text("SELECT pob_objeto FROM nt_cv_datos_basicos WHERE id_nota_tecnica = :n"),
                            {"n": nt["id"]}).scalar()
    assert pob_objeto - antes == 4
    assert db.execute(text("SELECT poblacion FROM nt_cv_medicamentos_nt WHERE id_nota_tecnica = :n "
                           "AND id_catalogo = :c"), {"n": nt["id"], "c": cat}).scalar() == 5
    # Editar NT: pestaña Población Objeto y «Recalcular población y costo de medicamentos»
    tab = assert_estandar(client.get(f"/api/notas/{nt['id']}/poblacion-objeto?por_pagina=500",
                                     headers=h_admin), 200)["data"]
    assert tab["conteos"]["total"] == pob_objeto and _qa(tab["data"]) == 4
    assert_estandar(client.post(f"/api/notas/{nt['id']}/medicamentos/recalcular-poblacion", headers=h_admin), 200)
    assert db.execute(text("SELECT poblacion FROM nt_cv_medicamentos_nt WHERE id_nota_tecnica = :n "
                           "AND id_catalogo = :c"), {"n": nt["id"], "c": cat}).scalar() == 5


def test_nt_pgp_solo_cuenta_los_registros_pgp(client, db, h_admin):
    p = prestador(db, COD)
    antes = _preview(client, h_admin, p, modalidad="PGP")["totales"]["objeto"]
    _objeto(db, 3, "C", p)
    _objeto(db, 2, "P", p, mod="PGP")
    cat = _catalogo(db, "QA-FOB-PGP")
    _medicamentos(db, "QA-FOB-PGP", 4, p)
    _medicamentos(db, "QA-FOB-PGP", 5, p, mod="pgp")
    d = _preview(client, h_admin, p, modalidad="PGP")
    assert d["totales"]["objeto"] - antes == 2
    assert d["pob_por_medicamento"][str(cat)] == 5


# ───────────────────────── Los demás campos del filtro ─────────────────────────
def test_filtra_por_razon_social_regimen_zona_departamento_y_municipio(client, db, h_admin):
    """Mismo código de habilitación y modalidad, pero otro campo distinto → no cuenta. Las variantes de
    escritura (mayúsculas, tildes, espacios) sí cuentan."""
    p = prestador(db, COD)
    _susceptible(client, h_admin, p)
    antes = _preview(client, h_admin, p)["totales"]["objeto"]
    cat = _catalogo(db, "QA-FOB-CAMPOS")
    otros = [{"razon": "OTRA IPS DE PRUEBA"}, {"reg": "Contributivo"}, {"zona": "R1"},
             {"dep": "CAUCA"}, {"mun": "PASTO"}]
    for i, cambio in enumerate(otros):                       # 1 registro por campo distinto: no cuentan
        _objeto(db, 1, f"X{i}", p, **cambio)
        _medicamentos(db, "QA-FOB-CAMPOS", 1, p, **cambio)
    variantes = {"razon": "  " + "  ".join(p["razon_social"].lower().split()) + " ",
                 "reg": "SUBSIDIADO", "zona": "u2", "dep": p["departamento"].lower(), "mun": f" {p['municipio']} "}
    _objeto(db, 2, "V", p, **variantes)                     # mismos datos escritos distinto: cuentan
    _medicamentos(db, "QA-FOB-CAMPOS", 2, p, **variantes)
    _objeto(db, 1, "N", p)
    _medicamentos(db, "QA-FOB-CAMPOS", 1, p)

    d = _preview(client, h_admin, p)
    assert d["totales"]["objeto"] - antes == 3 and _qa(d["pob_objeto"]) == 3
    assert d["pob_por_medicamento"][str(cat)] == 3
    # Zona TODAS: el registro R1 (y solo él) se suma
    d = _preview(client, h_admin, p, zona="TODAS")
    assert _qa(d["pob_objeto"]) == 4 and d["pob_por_medicamento"][str(cat)] == 4


# ───────────────────────── user_asignado (solo Población Objeto) ─────────────────────────
def test_objeto_excluye_los_asignados_a_otra_nt(client, db, h_admin):
    p = prestador(db, COD)
    _susceptible(client, h_admin, p)
    _objeto(db, 3, "L", p)                                   # sin asignar: cuentan
    _objeto(db, 2, "A", p, asig="NT-RCCVM-QA-OTRA")          # asignados a otra NT
    _objeto(db, 1, "E", p, asig="")                          # vacío = sin asignar: cuenta
    d = _preview(client, h_admin, p)
    assert _qa(d["pob_objeto"]) == 4

    nt = assert_estandar(client.post("/api/notas/generar", headers=h_admin, json={
        "filtros": _filtros(p), "periodo_meses": 12, "modalidad_pago": "Cápita"}), 200)["data"]
    # Asignados a ESTA NT: siguen siendo suyos en Editar NT; los de la otra NT, no
    db.execute(text("UPDATE base_pob_objeto SET user_asignado = :c WHERE identificacion = :i"),
               {"c": nt["codigo_nt"], "i": f"{PREFIJO}L1"})
    tab = assert_estandar(client.get(f"/api/notas/{nt['id']}/poblacion-objeto?por_pagina=500",
                                     headers=h_admin), 200)["data"]
    assert _qa(tab["data"]) == 4
    assert not any(str(r["identificacion"]).startswith(f"{PREFIJO}A") for r in tab["data"])


# ───────────────────────── Excel = pantalla ─────────────────────────
def test_excel_trae_la_misma_poblacion_objeto_que_la_pantalla(client, db, h_admin):
    from app.services import plantilla_nt_excel as plantilla
    from app.services.plantilla_nt_service import archivo_de_plantilla
    if archivo_de_plantilla("PLANTILLA 1") is None:
        pytest.skip("El archivo de la PLANTILLA 1 no está en app/data/plantillas_nt")
    p = prestador(db, COD)
    _susceptible(client, h_admin, p)
    _objeto(db, 3, "C", p)
    _objeto(db, 2, "P", p, mod="PGP")
    _objeto(db, 1, "A", p, asig="NT-RCCVM-QA-OTRA")
    nt = assert_estandar(client.post("/api/notas/generar", headers=h_admin, json={
        "filtros": _filtros(p), "periodo_meses": 12, "modalidad_pago": "Cápita"}), 200)["data"]
    tab = assert_estandar(client.get(f"/api/notas/{nt['id']}/poblacion-objeto?por_pagina=500",
                                     headers=h_admin), 200)["data"]
    r = client.get(f"/api/notas/{nt['id']}/poblacion-excel", headers=h_admin)
    assert r.status_code == 200, r.text
    ws = load_workbook(io.BytesIO(r.content), data_only=True)[plantilla.HOJA_OBJETO]
    en_excel = [ws.cell(f, 3).value for f in range(2, ws.max_row + 1) if ws.cell(f, 3).value]
    assert sorted(en_excel) == sorted(x["identificacion"] for x in tab["data"])
    assert sum(1 for i in en_excel if str(i).startswith(PREFIJO)) == 3
