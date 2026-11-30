"""Evaluación NT (RIPS: programado vs ejecutado) · NT Evaluadas · Seguimiento · Excel por plantilla.

Usa una NT de ejemplo que ya esté «En evaluación» con número de contrato. Si no hay, las
pruebas de evaluación se omiten (skip) con el motivo.
"""
import io

import pytest
from openpyxl import load_workbook
from sqlalchemy import text

from tests.conftest import assert_estandar, crear_usuario, excel

ENC_RIPS = ["diagnóstico", "EstadiodeERC", "codigo_tecnologia", "mes", "NomDpto", "NomMpio",
            "numero_contrato", "nit_prestador"]


@pytest.fixture
def nt_eval(db):
    """NT «En evaluación» con contrato y al menos una actividad (servicio)."""
    r = db.execute(text("""
        SELECT nt.id, nt.codigo_nt, db.numero_contrato, p.nit, p.departamento, p.municipio,
               c.patologia, c.estadio, c.codigo_cups
        FROM notas_tecnicas nt
        JOIN prestadores p ON p.id = nt.id_prestador
        JOIN nt_cv_datos_basicos db ON db.id_nota_tecnica = nt.id
        JOIN nt_cv_servicios_nt s ON s.id_nota_tecnica = nt.id
        JOIN nt_cv_catalogo_servicios c ON c.id = s.id_catalogo
        WHERE nt.estado = 'EN_EVALUACION' AND db.numero_contrato IS NOT NULL
        ORDER BY nt.id, s.id LIMIT 1""")).mappings().first()
    if not r:
        pytest.skip("No hay una NT «En evaluación» con contrato y servicios en la BD de prueba")
    return dict(r)


def _rips(nt, n_ok=3, extra_sin_conciliar=True):
    """RIPS de prueba: n_ok atenciones que coinciden con la 1.ª actividad + 1 que no coincide."""
    estadio = "1" if nt["estadio"].upper() == "1Y2" else nt["estadio"]
    filas = [[nt["patologia"], estadio, nt["codigo_cups"], "ENERO", nt["departamento"], nt["municipio"],
              nt["numero_contrato"], nt["nit"]] for _ in range(n_ok)]
    if extra_sin_conciliar:
        filas.append([nt["patologia"], estadio, "999999", "ENERO", nt["departamento"], nt["municipio"],
                      nt["numero_contrato"], nt["nit"]])
    return excel(ENC_RIPS, filas, "RIPS CUPS")


def _calcular(client, h, nt, archivo=None, **campos):
    datos = {"id_nt": nt["id"], "anio": 2027, "trimestre": 1, "meses": "ENERO,FEBRERO,MARZO"} | campos
    return client.post("/api/evaluacion-nt/calcular", headers=h, data=datos,
                       files={"archivo": ("rips.xlsx", archivo or _rips(nt),
                                          "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")})


# ───────────────────────────── Evaluación NT ─────────────────────────────
def test_evaluacion_completa_hasta_nt_evaluada(client, db, h_admin, nt_eval):
    ev = assert_estandar(_calcular(client, h_admin, nt_eval), 200)["data"]
    assert ev["estado"] == "BORRADOR" and ev["total_rips"] >= 3
    # La actividad de los RIPS: mismo CUPS, patología y estadio (un CUPS se repite por patología/estadio)
    act = next(d for d in ev["detalle"] if d["codigo_cups"] == nt_eval["codigo_cups"]
               and d["patologia"] == nt_eval["patologia"] and d["estadio"] == nt_eval["estadio"])
    assert act["ejecutado_m1"] >= 3                              # las 3 atenciones de ENERO
    assert any(str(s.get("codigo")) == "999999" for s in ev["sin_conciliar"])

    id_ev = ev["id"]
    assert_estandar(client.get(f"/api/evaluacion-nt/{id_ev}/diagnostico", headers=h_admin,
                               params={"id_detalle": act["id"], "mes": "ENERO"}), 200)
    x = client.get(f"/api/evaluacion-nt/{id_ev}/excel", headers=h_admin)
    assert x.status_code == 200 and x.content[:2] == b"PK"      # es un .xlsx

    assert_estandar(client.put(f"/api/evaluacion-nt/{id_ev}", headers=h_admin,
                               json={"observaciones": "Prueba QA", "observaciones_actividad": {act["id"]: "ok"}}), 200)
    # Finalizar con evaluación en borrador → 409
    assert_estandar(client.post(f"/api/evaluacion-nt/notas/{nt_eval['id']}/finalizar", headers=h_admin), 409)
    assert_estandar(client.post(f"/api/evaluacion-nt/{id_ev}/cerrar", headers=h_admin), 200)
    # Una evaluación cerrada no se recalcula
    assert_estandar(_calcular(client, h_admin, nt_eval), 409)
    assert_estandar(client.post(f"/api/evaluacion-nt/notas/{nt_eval['id']}/finalizar", headers=h_admin), 200)
    assert db.execute(text("SELECT estado FROM notas_tecnicas WHERE id = :i"), {"i": nt_eval["id"]}).scalar() == "EVALUADA"

    # NT Evaluadas (Supervisión): la ve en la consulta y puede abrir el detalle, en solo lectura
    sup = crear_usuario(db, "Supervisión")
    # Sin «anio» = todos los años (el frontend no envía el parámetro cuando el filtro es «Todos»)
    lista = assert_estandar(client.get("/api/nt-evaluadas/notas", headers=sup["headers"]), 200)["data"]
    assert any(n["id"] == nt_eval["id"] for n in lista["notas"])
    assert_estandar(client.get(f"/api/nt-evaluadas/evaluaciones/{id_ev}", headers=sup["headers"]), 200)
    # …pero no puede evaluar
    assert_estandar(_calcular(client, sup["headers"], nt_eval), 403)


@pytest.mark.parametrize("campos, codigo", [
    ({"trimestre": 5}, 422),
    ({"meses": ""}, 422),
    ({"anio": 1990}, 422),
    ({"desde": "2027-03-31", "hasta": "2027-01-01"}, 422),
])
def test_evaluacion_parametros_invalidos(client, h_admin, nt_eval, campos, codigo):
    assert_estandar(_calcular(client, h_admin, nt_eval, **campos), codigo)


def test_evaluacion_rips_sin_columnas_422(client, h_admin, nt_eval):
    malo = excel(["columna_x", "columna_y"], [[1, 2]], "RIPS CUPS")
    assert_estandar(_calcular(client, h_admin, nt_eval, archivo=malo), 422)


def test_evaluacion_nt_fuera_de_etapa_409(client, db, h_admin):
    otra = db.execute(text("SELECT id FROM notas_tecnicas WHERE estado <> 'EN_EVALUACION' LIMIT 1")).scalar()
    if not otra:
        pytest.skip("No hay NT fuera de la etapa de evaluación")
    r = client.post("/api/evaluacion-nt/calcular", headers=h_admin,
                    data={"id_nt": otra, "anio": 2027, "trimestre": 1, "meses": "ENERO"},
                    files={"archivo": ("r.xlsx", excel(ENC_RIPS, [["DM"] * 8], "RIPS CUPS"), "application/octet-stream")})
    assert_estandar(r, 409)


def test_evaluacion_inexistente_404(client, h_admin):
    assert_estandar(client.get("/api/evaluacion-nt/99999999", headers=h_admin), 404)


# ───────────────────────────── Seguimiento ─────────────────────────────
def test_seguimiento_listado_y_linea_de_tiempo(client, db, h_admin):
    lista = assert_estandar(client.get("/api/seguimiento-nt/notas", headers=h_admin), 200)["data"]
    if not lista:
        pytest.skip("No hay NT para el seguimiento")
    id_nt = (lista[0] if isinstance(lista, list) else lista["notas"][0])["id"]
    s = assert_estandar(client.get(f"/api/seguimiento-nt/notas/{id_nt}", headers=h_admin), 200)["data"]
    assert s["hitos"] and s["dias_total"] >= 0 and 0 <= s["avance"] <= 100
    # «Creada» está completada, salvo si la NT sigue en creación (o fue devuelta): entonces es el hito actual
    assert s["hitos"][0]["estado"] in ("completado", "actual")
    assert any(h["estado"] == "actual" for h in s["hitos"]) or s["avance"] == 100


# ───────────────────────────── Excel por plantilla del prestador ─────────────────────────────
def _nt_de_prestador(db):
    r = db.execute(text("SELECT nt.id, nt.codigo_nt, nt.id_prestador FROM notas_tecnicas nt ORDER BY nt.id LIMIT 1")).first()
    if not r:
        pytest.skip("No hay NT de ejemplo")
    return r


def test_excel_con_plantilla_1_lleva_codigo_nt(client, db, h_admin):
    from app.services.plantilla_nt_service import archivo_de_plantilla
    if archivo_de_plantilla("PLANTILLA 1") is None:
        pytest.skip("El archivo de la PLANTILLA 1 no está en app/data/plantillas_nt (no se versiona)")
    id_nt, codigo, id_p = _nt_de_prestador(db)
    db.execute(text("UPDATE prestadores SET plantilla = 'PLANTILLA 1' WHERE id = :i"), {"i": id_p})
    r = client.get(f"/api/notas/{id_nt}/poblacion-excel", headers=h_admin)
    assert r.status_code == 200, r.text
    assert codigo in r.headers.get("content-disposition", "")
    libro = load_workbook(io.BytesIO(r.content))
    ws = libro["NT_RCV OK"] if "NT_RCV OK" in libro.sheetnames else libro["NT_RCV"]   # nombre según la plantilla
    assert ws["C4"].value == codigo                              # Código NT en «ID»
    assert ws["D27"].value and ws["N337"].value == "=SUM(N28:N336)"  # servicios intactos


def test_excel_sin_plantilla_asignada_409(client, db, h_admin):
    id_nt, _, id_p = _nt_de_prestador(db)
    db.execute(text("UPDATE prestadores SET plantilla = NULL WHERE id = :i"), {"i": id_p})
    j = assert_estandar(client.get(f"/api/notas/{id_nt}/poblacion-excel", headers=h_admin), 409)
    assert "Plantilla no disponible" in j["message"]
