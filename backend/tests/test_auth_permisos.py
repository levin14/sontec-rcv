"""Autenticación (login JWT) y permisos (RBAC)."""
import pytest
from sqlalchemy import text

from tests.conftest import CLAVE_PRUEBA, assert_estandar, crear_usuario


# ───────────────────────────── Login ─────────────────────────────
def test_login_correcto_entrega_token(client, admin):
    r = client.post("/api/auth/login", json={"nombre_usuario": admin["usuario"], "password": CLAVE_PRUEBA})
    j = assert_estandar(r, 200)
    assert j["data"]["token"] and j["data"]["usuario"]["nombre_usuario"] == admin["usuario"]
    assert "password_hash" not in j["data"]["usuario"]          # nunca se expone el hash


def test_login_clave_incorrecta_401(client, admin):
    r = client.post("/api/auth/login", json={"nombre_usuario": admin["usuario"], "password": "Mala1234"})
    assert_estandar(r, 401)


def test_login_usuario_inexistente_mismo_mensaje(client, admin):
    """No debe revelar si el usuario existe (mismo mensaje que clave incorrecta)."""
    r1 = client.post("/api/auth/login", json={"nombre_usuario": "no_existe_qa", "password": "x"})
    r2 = client.post("/api/auth/login", json={"nombre_usuario": admin["usuario"], "password": "x"})
    assert r1.status_code == r2.status_code == 401
    assert r1.json()["message"] == r2.json()["message"]


def test_login_cuerpo_invalido_422(client):
    assert_estandar(client.post("/api/auth/login", json={"nombre_usuario": "solo"}), 422)


@pytest.mark.xfail(strict=True, reason="BUG: no hay bloqueo por intentos fallidos (las columnas "
                                       "intentos_fallidos/bloqueado_hasta existen pero el login no las usa)")
def test_login_bloquea_tras_intentos_fallidos(client, admin):
    for _ in range(5):
        client.post("/api/auth/login", json={"nombre_usuario": admin["usuario"], "password": "Mala1234"})
    r = client.post("/api/auth/login", json={"nombre_usuario": admin["usuario"], "password": CLAVE_PRUEBA})
    assert r.status_code in (423, 429), "tras 5 intentos fallidos la cuenta debería bloquearse"


# ───────────────────────────── Token ─────────────────────────────
def test_me_sin_token_401(client):
    assert_estandar(client.get("/api/auth/me"), 401)


def test_me_token_invalido_401(client):
    assert_estandar(client.get("/api/auth/me", headers={"Authorization": "Bearer xxx.yyy.zzz"}), 401)


def test_me_con_token_200(client, h_admin):
    assert_estandar(client.get("/api/auth/me", headers=h_admin), 200)


def test_usuario_desactivado_pierde_acceso_inmediato(client, db, admin):
    """El permiso se valida con el estado ACTUAL del usuario, no con el del token."""
    db.execute(text("UPDATE usuarios SET activo = FALSE WHERE id = :i"), {"i": admin["id"]})
    assert_estandar(client.get("/api/notas", headers=admin["headers"]), 401)


def test_cambiar_password_debil_422(client, admin):
    r = client.post("/api/auth/cambiar-password", headers=admin["headers"],
                    json={"actual": CLAVE_PRUEBA, "nueva": "corta"})
    assert_estandar(r, 422)


def test_cambiar_password_actual_incorrecta_400(client, admin):
    r = client.post("/api/auth/cambiar-password", headers=admin["headers"],
                    json={"actual": "NoEsLaClave1", "nueva": "NuevaClave2026"})
    assert_estandar(r, 400)


# ───────────────────────────── RBAC por rol ─────────────────────────────
@pytest.mark.parametrize("rol, ruta, esperado", [
    ("Concertacion", "/api/concertacion", 200),
    ("Concertacion", "/api/admin/usuarios", 403),            # no administra usuarios
    ("Concertacion", "/api/evaluacion-nt/notas", 403),
    ("Proyeccion", "/api/notas", 200),
    ("Proyeccion", "/api/concertacion", 403),
    ("Supervisión", "/api/nt-evaluadas/notas", 200),
    ("Supervisión", "/api/evaluacion-nt/notas", 403),         # consulta, no evalúa
    ("Evaluación", "/api/evaluacion-nt/notas", 200),
    ("Evaluación", "/api/nt-evaluadas/notas", 403),
    ("Administrador", "/api/admin/usuarios", 200),
])
def test_rbac_por_rol(client, db, rol, ruta, esperado):
    u = crear_usuario(db, rol)
    assert_estandar(client.get(ruta, headers=u["headers"]), esperado)


def test_rbac_proyeccion_no_asigna_tarifa(client, db):
    """Asignar tarifa por CUPS es de Concertación (editar)."""
    u = crear_usuario(db, "Proyeccion")
    r = client.put("/api/notas/1/tarifa-cups", headers=u["headers"], json={"codigo_cups": "890301", "tarifa": 1})
    assert_estandar(r, 403)


def test_endpoints_publicos_solo_health_y_login(client):
    assert client.get("/api/health").status_code == 200
    assert client.get("/api/notas").status_code == 401
    assert client.get("/api/admin/prestadores").status_code == 401
