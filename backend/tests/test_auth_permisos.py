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


def _token_vencido(id_usuario) -> str:
    """Token bien firmado pero con la expiración ya pasada (como uno emitido hace más de 8 horas)."""
    from datetime import datetime, timedelta, timezone
    from jose import jwt
    from app.core.config import settings
    claims = {"sub": str(id_usuario), "exp": datetime.now(timezone.utc) - timedelta(minutes=1)}
    return jwt.encode(claims, settings.JWT_SECRET, algorithm=settings.JWT_ALG)


def test_token_vencido_401(client, admin):
    """Un token vencido se rechaza con 401 (el frontend cierra la sesión y vuelve al login)."""
    h = {"Authorization": f"Bearer {_token_vencido(admin['id'])}"}
    assert_estandar(client.get("/api/auth/me", headers=h), 401)
    assert_estandar(client.get("/api/notas", headers=h), 401)


def test_token_de_otra_firma_401(client, admin):
    """Un token firmado con otra clave no es válido."""
    from jose import jwt
    from app.core.config import settings
    falso = jwt.encode({"sub": str(admin["id"])}, "otra-clave", algorithm=settings.JWT_ALG)
    assert_estandar(client.get("/api/notas", headers={"Authorization": f"Bearer {falso}"}), 401)


def test_solo_salud_y_login_son_publicos():
    """Toda la API exige token salvo la salud del servicio y el login: así, si el token vence o es
    inválido, CUALQUIER petición de cualquier módulo responde 401 y el frontend vuelve al login."""
    from fastapi.routing import APIRoute
    from app.core.deps import get_current_claims
    from app.main import app

    def depende(dep, objetivo):
        return dep.call is objetivo or any(depende(d, objetivo) for d in dep.dependencies)

    publicas = {(m, r.path) for r in app.routes if isinstance(r, APIRoute)
                for m in r.methods if not depende(r.dependant, get_current_claims)}
    assert publicas == {("GET", "/api/health"), ("GET", "/api/health/db"), ("POST", "/api/auth/login")}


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
