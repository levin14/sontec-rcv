"""Configuración común de las pruebas de SONTEC.

AISLAMIENTO: cada prueba corre dentro de UNA transacción de PostgreSQL que se REVIERTE al
terminar. Los servicios pueden llamar a db.commit() (se convierte en un SAVEPOINT), así que
nada de lo que hagan las pruebas (usuarios, cargas, NT, cambios de estado…) queda en la BD.

Requisitos: la BD de desarrollo configurada en backend/.env, con las migraciones aplicadas
y los datos de ejemplo (prestadores, catálogo de servicios, NT de ejemplo).
"""
import io
import shutil
from datetime import date

import pytest
from fastapi.testclient import TestClient
from openpyxl import Workbook
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.security import crear_token, pwd_context
from app.db.session import engine, get_db
from app.main import app

CLAVE_PRUEBA = "Prueba2026"          # contraseña de los usuarios que crean las pruebas


@pytest.fixture(autouse=True, scope="session")
def carpeta_plantillas(tmp_path_factory):
    """Las pruebas usan una carpeta TEMPORAL de plantillas (PLANTILLAS_DIR): no tocan la del sistema.
    Cada plantilla registrada en plantillas_nt queda representada por la plantilla versionada
    (app/data/plantillas_nt), para que «Descargar NT-RCCVM (Excel)» encuentre su archivo."""
    from app.core.config import settings
    from app.services.plantilla_nt_service import archivo_de_plantilla
    carpeta = tmp_path_factory.mktemp("plantillas_nt")
    anterior, settings.PLANTILLAS_DIR = settings.PLANTILLAS_DIR, str(carpeta)
    origen = archivo_de_plantilla("PLANTILLA 1")
    with engine.connect() as c:
        if origen is not None and c.execute(text("SELECT to_regclass('plantillas_nt')")).scalar():
            for (ruta,) in c.execute(text("SELECT ruta_archivo FROM plantillas_nt")):
                shutil.copyfile(origen, carpeta / ruta)
    yield carpeta
    settings.PLANTILLAS_DIR = anterior


@pytest.fixture
def db():
    """Sesión dentro de una transacción externa que se revierte al final de la prueba."""
    conexion = engine.connect()
    transaccion = conexion.begin()
    sesion = Session(bind=conexion, join_transaction_mode="create_savepoint", autoflush=False)
    try:
        yield sesion
    finally:
        sesion.close()
        transaccion.rollback()
        conexion.close()


@pytest.fixture
def client(db):
    """Cliente HTTP de la API que usa la sesión transaccional de la prueba."""
    app.dependency_overrides[get_db] = lambda: db
    try:
        with TestClient(app) as c:
            yield c
    finally:
        app.dependency_overrides.clear()


# ───────────────────────────── usuarios de prueba ─────────────────────────────
def crear_usuario(db, rol: str, tipo: str = "EPS", activo: bool = True, nombre: str | None = None) -> dict:
    """Crea un usuario con el rol indicado (por nombre) y devuelve {id, usuario, headers}."""
    id_rol = db.execute(text("SELECT id FROM roles WHERE nombre = :r"), {"r": rol}).scalar()
    assert id_rol, f"No existe el rol {rol}"
    nombre = nombre or f"qa_{rol.lower()[:6]}_{tipo.lower()}"
    id_u = db.execute(text("""
        INSERT INTO usuarios (id_rol, tipo_usuario, nombre_usuario, nombre, apellido, email,
                              password_hash, activo)
        VALUES (:rol, :tipo, :u, 'QA', 'Pruebas', :email, :ph, :activo) RETURNING id"""),
        {"rol": id_rol, "tipo": tipo, "u": nombre, "email": f"{nombre}@pruebas.local",
         "ph": pwd_context.hash(CLAVE_PRUEBA), "activo": activo}).scalar()
    token = crear_token({"sub": str(id_u), "rol": id_rol, "tipo": tipo})
    return {"id": id_u, "usuario": nombre, "headers": {"Authorization": f"Bearer {token}"}}


@pytest.fixture
def admin(db):
    return crear_usuario(db, "Administrador")


@pytest.fixture
def h_admin(admin):
    return admin["headers"]


# ───────────────────────────── datos de ejemplo ─────────────────────────────
def nt_por_codigo(db, codigo: str) -> int | None:
    return db.execute(text("SELECT id FROM notas_tecnicas WHERE codigo_nt = :c"), {"c": codigo}).scalar()


def nt_en_estado(db, estado: str) -> dict | None:
    """Primera NT de ejemplo en el estado pedido (o None)."""
    r = db.execute(text("SELECT id, codigo_nt FROM notas_tecnicas WHERE estado = :e ORDER BY id LIMIT 1"),
                   {"e": estado}).mappings().first()
    return dict(r) if r else None


def prestador(db, cod: str) -> dict:
    return dict(db.execute(text("SELECT * FROM prestadores WHERE codigo_habilitacion = :c"), {"c": cod}).mappings().first())


def assert_estandar(r, codigo: int | None = None):
    """La respuesta cumple el formato estándar {success, data, message, code}."""
    j = r.json()
    assert {"success", "data", "message", "code"} <= set(j), j
    if codigo is not None:
        assert r.status_code == codigo, (r.status_code, j)
        assert j["code"] == codigo
        assert j["success"] is (200 <= codigo < 300)
    return j


# ───────────────────────────── archivos Excel en memoria ─────────────────────────────
def excel(encabezados: list, filas: list, hoja: str | None = None) -> bytes:
    wb = Workbook()
    ws = wb.active
    if hoja:
        ws.title = hoja
    ws.append(encabezados)
    for f in filas:
        ws.append(f)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def fila_susceptible(p: dict, **cambios) -> dict:
    """Fila VÁLIDA de población susceptible para el prestador `p` (se modifica con **cambios)."""
    base = {"tipo_id": "CC", "identificacion": "QA0000001", "nombre_completo": "PACIENTE DE PRUEBA",
            "fecha_nacimiento": date(1960, 5, 1), "genero": "F", "estado": "Activo",
            "desc_tipo_poblacion": "No indígena", "departamento": p["departamento"],
            "municipio": p["municipio"], "zona": "U1", "telefono": None, "regimen": "S",
            "nit_prestador": p["nit"], "cod_habilitacion": p["codigo_habilitacion"],
            "razon_social": p["razon_social"], "patologia": "HTA", "estadio_erc": "1",
            "codigoSiris": "123456", "ModalidadPago": "PGP"}
    base.update(cambios)
    return base


def subir_carga(client, headers, tipo: str, contenido: bytes):
    return client.post("/api/admin/cargas", headers=headers, data={"tipo": tipo},
                       files={"archivo": ("prueba.xlsx", contenido,
                                          "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")})
