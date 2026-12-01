"""Usuarios y Roles · Prestadores (catálogo geo, plantilla, duplicados, filtros)."""
import pytest

from tests.conftest import assert_estandar, prestador


# ───────────────────────────── Usuarios ─────────────────────────────
def _usuario(**c):
    base = {"id_rol": 2, "tipo_usuario": "EPS", "nombre_usuario": "qa_nuevo", "nombre": "QA", "apellido": "Nuevo",
            "email": "qa_nuevo@pruebas.local", "password": "Segura2026", "activo": True}
    base.update(c)
    return base


def test_crear_usuario_valido(client, h_admin):
    assert_estandar(client.post("/api/admin/usuarios", headers=h_admin, json=_usuario()), 200)


def test_crear_usuario_clave_debil_422(client, h_admin):
    assert_estandar(client.post("/api/admin/usuarios", headers=h_admin, json=_usuario(password="123")), 422)


def test_crear_usuario_duplicado_409(client, h_admin):
    client.post("/api/admin/usuarios", headers=h_admin, json=_usuario())
    r = client.post("/api/admin/usuarios", headers=h_admin, json=_usuario(email="otro@pruebas.local"))
    assert_estandar(r, 409)


def test_crear_usuario_correo_duplicado_409(client, h_admin):
    client.post("/api/admin/usuarios", headers=h_admin, json=_usuario())
    r = client.post("/api/admin/usuarios", headers=h_admin, json=_usuario(nombre_usuario="qa_otro"))
    assert_estandar(r, 409)


def test_crear_usuario_correo_invalido_422(client, h_admin):
    assert_estandar(client.post("/api/admin/usuarios", headers=h_admin, json=_usuario(email="no-es-correo")), 422)


def test_crear_rol_nombre_corto_422(client, h_admin):
    assert_estandar(client.post("/api/admin/roles", headers=h_admin, json={"nombre": "ab"}), 422)


def test_crear_rol_duplicado_409(client, h_admin):
    assert_estandar(client.post("/api/admin/roles", headers=h_admin, json={"nombre": "Administrador"}), 409)


# ───────────────────────────── Prestadores ─────────────────────────────
def _pss(**c):
    base = {"codigo_habilitacion": "999900000001", "razon_social": "IPS DE PRUEBA QA", "nit": "900000001",
            "departamento": "NARIÑO", "municipio": "PASTO", "zona": "Rural", "plantilla": "PLANTILLA 1", "activo": True}
    base.update(c)
    return base


def test_prestador_valido(client, h_admin):
    j = assert_estandar(client.post("/api/admin/prestadores", headers=h_admin, json=_pss()), 200)
    assert j["data"]


@pytest.mark.parametrize("cambios", [
    {"departamento": "BOYACÁ", "municipio": "TUNJA"},          # departamento fuera del catálogo
    {"municipio": "EL TAMBO"},                                  # municipio retirado de NARIÑO
    {"departamento": "PUTUMAYO", "municipio": "PASTO"},         # municipio de otro departamento
    {"plantilla": "PLANTILLA 9"},                               # plantilla inexistente
    {"codigo_habilitacion": "  "},                              # obligatorio
    {"razon_social": ""},                                       # obligatorio
])
def test_prestador_invalido_422(client, h_admin, cambios):
    assert_estandar(client.post("/api/admin/prestadores", headers=h_admin, json=_pss(**cambios)), 422)


def test_prestador_tildes_y_minusculas_aceptadas(client, h_admin):
    """«Nariño» / «Túquerres» / «plantilla 2» se aceptan (comparación normalizada)."""
    j = assert_estandar(client.post("/api/admin/prestadores", headers=h_admin,
                                    json=_pss(departamento="Nariño", municipio="Túquerres", plantilla="plantilla 2")), 200)
    assert j["data"]


@pytest.mark.parametrize("entrada, guardado", [
    ("AMBAS", "AMBAS"), ("RURAL", "RURAL"), ("URBANA", "URBANA"),
    ("Urbano", "URBANA"), ("Rural", "RURAL"),      # valores anteriores: se guardan con la opción nueva
    ("", "AMBAS"),                                 # sin zona → AMBAS (valor por defecto)
])
def test_prestador_zona_se_guarda_normalizada(client, h_admin, db, entrada, guardado):
    """Zona del prestador: AMBAS / RURAL / URBANA (Nuevo y Editar Prestador)."""
    from sqlalchemy import text
    id_ = assert_estandar(client.post("/api/admin/prestadores", headers=h_admin, json=_pss(zona=entrada)), 200)["data"]["id"]
    assert db.execute(text("SELECT zona FROM prestadores WHERE id = :i"), {"i": id_}).scalar() == guardado


def test_prestador_zona_invalida_422(client, h_admin):
    assert_estandar(client.post("/api/admin/prestadores", headers=h_admin, json=_pss(zona="Marina")), 422)


def test_prestador_codigo_duplicado_409(client, h_admin, db):
    existente = prestador(db, "867600001702")
    r = client.post("/api/admin/prestadores", headers=h_admin, json=_pss(codigo_habilitacion=existente["codigo_habilitacion"]))
    assert_estandar(r, 409)


def test_prestadores_filtro_geo_normalizado(client, h_admin):
    a = assert_estandar(client.get("/api/admin/prestadores", headers=h_admin, params={"depto": "NARIÑO"}), 200)["data"]
    b = assert_estandar(client.get("/api/admin/prestadores", headers=h_admin, params={"depto": "narino"}), 200)["data"]
    assert a and len(a) == len(b)
    c = client.get("/api/admin/prestadores", headers=h_admin, params={"depto": "PUTUMAYO", "mun": "SANTIAGO"}).json()["data"]
    assert all(p["departamento"].upper() == "PUTUMAYO" for p in c)


def test_catalogo_geo_narino_27_municipios(client, h_admin):
    deps = assert_estandar(client.get("/api/catalogos/geo", headers=h_admin), 200)["data"]["departamentos"]
    narino = next(d for d in deps if d["nombre"] == "NARIÑO")
    assert len(narino["municipios"]) == 27
    assert all(m == m.upper() and not any(ch in m for ch in "ÁÉÍÓÚ") for m in narino["municipios"])
