"""Control plantillas (Administración): carga y validación de plantillas Excel de NT, administración
(predeterminada, activar/inactivar, eliminar) e integración con Prestadores y con «Descargar NT-RCCVM (Excel)».

Las pruebas usan la carpeta TEMPORAL de plantillas que fija conftest (PLANTILLAS_DIR) y la plantilla
versionada de app/data/plantillas_nt como archivo de ejemplo."""
import io

import pytest
from openpyxl import Workbook
from sqlalchemy import text

from tests.conftest import assert_estandar, crear_usuario

URL = "/api/admin/plantillas-nt"
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _plantilla_versionada() -> bytes:
    from app.services.plantilla_nt_service import archivo_de_plantilla
    ruta = archivo_de_plantilla("PLANTILLA 1")
    if ruta is None:
        pytest.skip("La plantilla versionada no está en app/data/plantillas_nt")
    return ruta.read_bytes()


def _cargar(client, headers, nombre="QA Plantilla", contenido=None, archivo="qa.xlsx", descripcion="De prueba"):
    return client.post(URL, headers=headers, data={"nombre": nombre, "descripcion": descripcion},
                       files={"archivo": (archivo, contenido if contenido is not None else _plantilla_versionada(), XLSX)})


def _libro(hojas: list[str]) -> bytes:
    wb = Workbook()
    wb.active.title = hojas[0]
    for h in hojas[1:]:
        wb.create_sheet(h)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _predeterminada(db):
    return db.execute(text("SELECT id FROM plantillas_nt WHERE predeterminada")).scalar()


# ───────────────────────────── Cargar ─────────────────────────────
def test_carga_valida_guarda_archivo_y_registro(client, db, h_admin):
    from app.core.config import settings
    j = assert_estandar(_cargar(client, h_admin, nombre="QA Carga válida"), 200)
    fila = db.execute(text("SELECT * FROM plantillas_nt WHERE id = :i"), {"i": j["data"]["id"]}).mappings().one()
    assert fila["nombre"] == "QA Carga válida" and fila["nombre_archivo"] == "qa.xlsx" and fila["activa"]
    assert fila["ruta_archivo"] != "qa.xlsx" and fila["ruta_archivo"].endswith(".xlsx")     # nombre interno único
    assert (settings.plantillas_dir / fila["ruta_archivo"]).read_bytes() == _plantilla_versionada()
    # Aparece en el listado y se descarga con su nombre original
    lista = assert_estandar(client.get(URL, headers=h_admin), 200)["data"]
    assert any(p["id"] == fila["id"] and p["prestadores"] == 0 for p in lista)
    r = client.get(f"{URL}/{fila['id']}/archivo", headers=h_admin)
    assert r.status_code == 200 and r.content == _plantilla_versionada()
    assert "qa.xlsx" in r.headers["content-disposition"]


def test_archivo_sin_hojas_obligatorias_no_se_guarda(client, db, h_admin):
    from app.core.config import settings
    antes = set(settings.plantillas_dir.iterdir())
    j = assert_estandar(_cargar(client, h_admin, nombre="QA Sin hojas", contenido=_libro(["Hoja1", "FILTROS"])), 422)
    for hoja in ("NT_RCV", "BASE POBLACION SUCEPTIBLE", "BASE POBLACÓN OBJETO"):
        assert hoja in j["message"]                       # dice qué hojas faltan
    assert "«FILTROS»" not in j["message"]
    assert db.execute(text("SELECT COUNT(*) FROM plantillas_nt WHERE nombre = 'QA Sin hojas'")).scalar() == 0
    assert set(settings.plantillas_dir.iterdir()) == antes   # no quedó ningún archivo


@pytest.mark.parametrize("hojas", [
    # Nombres nuevos (con los espacios y el punto que traen en la plantilla) y sin FILTROS
    ["DEFINICION DE VARIABLES", "NT_RCCVM", "POBLACION SUCEPTIBLE", "POBLACION OBJETO",
     "GUIAS DE PRACTICAS CLINCIAS ", "ANEXO 1 IND. PYR ", "FICHA TECNICA IPR"],
    ["DEFINICION DE VARIABLES", "NT_RCCVM", "POBLACIÓN SUCEPTIBLE", "POBLACION  OBJETO",
     "GUIAS DE PRACTICAS CLINICA", "ANEXO 1 IND. PYR.", "ficha tecnica ipr"],
    # Nombres anteriores (Plantilla 2027 V2)
    ["DEFINICION DE VARIABLES", "NT_RCV", "BASE POBLACION SUCEPTIBLE", "BASE POBLACÓN OBJETO", "FILTROS",
     "GUIAS DE PRACTICAS CLINCIAS", "ANEXO 1 INDICADORES DE RESULTAD", "FICHA TECNICA DE INDICADORES"],
])
def test_hojas_con_nombre_nuevo_o_anterior_se_aceptan(hojas):
    from app.services.plantilla_nt_excel import validar_plantilla
    assert validar_plantilla(_libro(hojas)) == []


def test_mensaje_muestra_el_nombre_nuevo_y_el_anterior():
    from app.services.plantilla_nt_excel import validar_plantilla
    problemas = validar_plantilla(_libro(["DEFINICION DE VARIABLES", "NT_RCCVM", "POBLACION OBJETO",
                                          "GUIAS DE PRACTICAS CLINICA", "ANEXO 1 IND. PYR", "FICHA TECNICA IPR"]))
    assert problemas == ["falta la hoja «POBLACION SUCEPTIBLE» (o «BASE POBLACION SUCEPTIBLE»)"]
    problemas = validar_plantilla(_libro(["DEFINICION DE VARIABLES", "POBLACION SUCEPTIBLE", "POBLACION OBJETO",
                                          "GUIAS DE PRACTICAS CLINICA", "ANEXO 1 IND. PYR", "FICHA TECNICA IPR"]))
    assert problemas == ["falta la hoja «NT_RCCVM» (o «NT_RCV OK» o «NT_RCV»)"]


def test_hoja_nt_sin_encabezados_en_la_fila_27_se_acepta(client, h_admin):
    """Solo se validan las hojas: la fila 27 de la hoja de la NT ya no se revisa (1.7.1)."""
    from app.services.plantilla_nt_excel import HOJAS_PLANTILLA_CARGADA, validar_plantilla
    contenido = _libro(["NT_RCV", *HOJAS_PLANTILLA_CARGADA])
    assert validar_plantilla(contenido) == []
    assert_estandar(_cargar(client, h_admin, nombre="QA Sin encabezados", contenido=contenido), 200)


@pytest.mark.parametrize("archivo, contenido, texto", [
    ("plantilla.xls", b"x" * 10, ".xlsx"),            # solo .xlsx
    ("plantilla.xlsx", b"no es excel", "no es un libro de Excel"),
])
def test_archivo_no_valido_422(client, h_admin, archivo, contenido, texto):
    j = assert_estandar(_cargar(client, h_admin, nombre="QA Inválida", contenido=contenido, archivo=archivo), 422)
    assert texto in j["message"]


def test_archivo_mayor_a_20_mb_422(client, h_admin, monkeypatch):
    from app.services import control_plantillas_service as srv
    monkeypatch.setattr(srv, "TAMANO_MAXIMO", 1000)
    j = assert_estandar(_cargar(client, h_admin, nombre="QA Grande"), 422)
    assert "20 MB" in j["message"]


def test_nombre_obligatorio_y_unico(client, h_admin):
    assert_estandar(_cargar(client, h_admin, nombre="   "), 422)
    assert_estandar(_cargar(client, h_admin, nombre="QA Única"), 200)
    j = assert_estandar(_cargar(client, h_admin, nombre="qa  única"), 409)     # sin distinguir mayúsculas/espacios
    assert "Ya existe" in j["message"]


# ───────────────────────────── Administrar ─────────────────────────────
def test_no_se_elimina_ni_inactiva_una_plantilla_en_uso(client, db, h_admin):
    id_pl = assert_estandar(_cargar(client, h_admin, nombre="QA En uso"), 200)["data"]["id"]
    ids = [r[0] for r in db.execute(text("SELECT id FROM prestadores ORDER BY id LIMIT 2"))]
    db.execute(text("UPDATE prestadores SET id_plantilla = :p WHERE id = ANY(:ids)"), {"p": id_pl, "ids": ids})
    j = assert_estandar(client.delete(f"{URL}/{id_pl}", headers=h_admin), 409)
    assert "2 prestadores" in j["message"]
    j = assert_estandar(client.put(f"{URL}/{id_pl}/estado", headers=h_admin, json={"activa": False}), 409)
    assert "2 prestadores" in j["message"]
    assert db.execute(text("SELECT activa FROM plantillas_nt WHERE id = :i"), {"i": id_pl}).scalar() is True
    # Sin prestadores: se inactiva, se activa y se elimina (registro y archivo)
    db.execute(text("UPDATE prestadores SET id_plantilla = NULL WHERE id_plantilla = :p"), {"p": id_pl})
    assert_estandar(client.put(f"{URL}/{id_pl}/estado", headers=h_admin, json={"activa": False}), 200)
    assert_estandar(client.put(f"{URL}/{id_pl}/estado", headers=h_admin, json={"activa": True}), 200)
    from app.core.config import settings
    ruta = db.execute(text("SELECT ruta_archivo FROM plantillas_nt WHERE id = :i"), {"i": id_pl}).scalar()
    assert_estandar(client.delete(f"{URL}/{id_pl}", headers=h_admin), 200)
    assert db.execute(text("SELECT COUNT(*) FROM plantillas_nt WHERE id = :i"), {"i": id_pl}).scalar() == 0
    assert not (settings.plantillas_dir / ruta).exists()


def test_la_predeterminada_no_se_elimina_ni_inactiva(client, db, h_admin):
    id_pre = _predeterminada(db)
    assert id_pre, "La migración debe dejar una plantilla predeterminada"
    j = assert_estandar(client.delete(f"{URL}/{id_pre}", headers=h_admin), 409)
    assert "predeterminada" in j["message"] and "prestador" in j["message"]
    assert_estandar(client.put(f"{URL}/{id_pre}/estado", headers=h_admin, json={"activa": False}), 409)


def test_cambio_de_predeterminada_deja_una_sola(client, db, h_admin):
    anterior = _predeterminada(db)
    nueva = assert_estandar(_cargar(client, h_admin, nombre="QA Nueva predeterminada"), 200)["data"]["id"]
    assert_estandar(client.put(f"{URL}/{nueva}/predeterminada", headers=h_admin), 200)
    assert [r[0] for r in db.execute(text("SELECT id FROM plantillas_nt WHERE predeterminada"))] == [nueva]
    # La anterior ya se puede inactivar (si no la tiene asignada ningún prestador)
    if anterior and not db.execute(text("SELECT COUNT(*) FROM prestadores WHERE id_plantilla = :i"), {"i": anterior}).scalar():
        assert_estandar(client.put(f"{URL}/{anterior}/estado", headers=h_admin, json={"activa": False}), 200)
    # Una inactiva no puede ser predeterminada
    otra = assert_estandar(_cargar(client, h_admin, nombre="QA Inactiva"), 200)["data"]["id"]
    assert_estandar(client.put(f"{URL}/{otra}/estado", headers=h_admin, json={"activa": False}), 200)
    assert_estandar(client.put(f"{URL}/{otra}/predeterminada", headers=h_admin), 409)


def test_solo_el_administrador_usa_control_plantillas(client, db):
    proy = crear_usuario(db, "Proyeccion")
    assert_estandar(client.get(URL, headers=proy["headers"]), 403)
    assert_estandar(_cargar(client, proy["headers"], nombre="QA Sin permiso"), 403)


# ───────────────────────────── Prestadores ─────────────────────────────
def _pss(**c):
    base = {"codigo_habilitacion": "999900000077", "razon_social": "IPS QA PLANTILLAS", "departamento": "NARIÑO",
            "municipio": "PASTO", "codigo_dane": "52001", "zona": "TODAS", "activo": True}
    base.update(c)
    return base


def test_prestador_con_plantilla_activa_e_inactiva(client, db, h_admin):
    id_pl = assert_estandar(_cargar(client, h_admin, nombre="QA Para prestador"), 200)["data"]["id"]
    activas = assert_estandar(client.get(f"{URL}/activas", headers=h_admin), 200)["data"]
    assert any(p["id"] == id_pl for p in activas)
    id_p = assert_estandar(client.post("/api/admin/prestadores", headers=h_admin, json=_pss(id_plantilla=id_pl)), 200)["data"]["id"]
    lista = assert_estandar(client.get("/api/admin/prestadores", headers=h_admin, params={"q": "IPS QA PLANTILLAS"}), 200)["data"]
    assert [(p["id"], p["plantilla_nombre"]) for p in lista] == [(id_p, "QA Para prestador")]
    # Inexistente o inactiva → 422
    assert_estandar(client.put(f"/api/admin/prestadores/{id_p}", headers=h_admin, json=_pss(id_plantilla=999999)), 422)
    otra = assert_estandar(_cargar(client, h_admin, nombre="QA Inactiva prestador"), 200)["data"]["id"]
    assert_estandar(client.put(f"{URL}/{otra}/estado", headers=h_admin, json={"activa": False}), 200)
    assert_estandar(client.put(f"/api/admin/prestadores/{id_p}", headers=h_admin, json=_pss(id_plantilla=otra)), 422)
    # Sin plantilla → NULL (se usará la predeterminada)
    assert_estandar(client.put(f"/api/admin/prestadores/{id_p}", headers=h_admin, json=_pss(id_plantilla=None)), 200)
    assert db.execute(text("SELECT id_plantilla FROM prestadores WHERE id = :i"), {"i": id_p}).scalar() is None


# ───────────────────────────── Descargar NT-RCCVM (Excel) ─────────────────────────────
def _nt(db):
    r = db.execute(text("SELECT id, id_prestador FROM notas_tecnicas ORDER BY id LIMIT 1")).first()
    if not r:
        pytest.skip("No hay NT de ejemplo")
    return r


@pytest.fixture
def plantilla_usada(monkeypatch):
    """Registra la ruta del archivo de plantilla con que se genera cada Excel (y lo genera de verdad)."""
    from app.services import plantilla_nt_excel as pe
    usadas, original = [], pe.generar

    def _generar(susceptible, objeto, plantilla, *a, **k):
        usadas.append(plantilla)
        return original(susceptible, objeto, plantilla, *a, **k)
    monkeypatch.setattr(pe, "generar", _generar)
    return usadas


def test_descarga_nt_usa_la_plantilla_del_prestador(client, db, h_admin, plantilla_usada):
    from app.core.config import settings
    id_nt, id_p = _nt(db)
    id_pl = assert_estandar(_cargar(client, h_admin, nombre="QA Del prestador"), 200)["data"]["id"]
    db.execute(text("UPDATE prestadores SET id_plantilla = :p WHERE id = :i"), {"p": id_pl, "i": id_p})
    r = client.get(f"/api/notas/{id_nt}/poblacion-excel", headers=h_admin)
    assert r.status_code == 200, r.text
    ruta = db.execute(text("SELECT ruta_archivo FROM plantillas_nt WHERE id = :i"), {"i": id_pl}).scalar()
    assert plantilla_usada == [settings.plantillas_dir / ruta]


def test_descarga_nt_sin_asignacion_usa_la_predeterminada(client, db, h_admin, plantilla_usada):
    from app.core.config import settings
    id_nt, id_p = _nt(db)
    nueva = assert_estandar(_cargar(client, h_admin, nombre="QA Predeterminada NT"), 200)["data"]["id"]
    assert_estandar(client.put(f"{URL}/{nueva}/predeterminada", headers=h_admin), 200)
    db.execute(text("UPDATE prestadores SET id_plantilla = NULL WHERE id = :i"), {"i": id_p})
    r = client.get(f"/api/notas/{id_nt}/poblacion-excel", headers=h_admin)
    assert r.status_code == 200, r.text
    ruta = db.execute(text("SELECT ruta_archivo FROM plantillas_nt WHERE id = :i"), {"i": nueva}).scalar()
    assert plantilla_usada == [settings.plantillas_dir / ruta]


def test_descarga_nt_con_archivo_faltante_da_error_claro(client, db, h_admin):
    from app.core.config import settings
    id_nt, id_p = _nt(db)
    id_pl = assert_estandar(_cargar(client, h_admin, nombre="QA Archivo borrado"), 200)["data"]["id"]
    db.execute(text("UPDATE prestadores SET id_plantilla = :p WHERE id = :i"), {"p": id_pl, "i": id_p})
    ruta = db.execute(text("SELECT ruta_archivo FROM plantillas_nt WHERE id = :i"), {"i": id_pl}).scalar()
    (settings.plantillas_dir / ruta).unlink()
    j = assert_estandar(client.get(f"/api/notas/{id_nt}/poblacion-excel", headers=h_admin), 409)
    assert j["message"] == "La plantilla «QA Archivo borrado» no se encuentra; vuelva a cargarla en Control plantillas."
