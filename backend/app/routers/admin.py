"""Endpoints de Administración: usuarios, roles/permisos, prestadores y cargas."""
import io
import json
from fastapi import APIRouter, Depends, UploadFile, File, Form
from fastapi.encoders import jsonable_encoder
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.core.deps import require_permiso, get_current_claims
from app.core.responses import ok
from app.services.admin_service import AdminService
from app.services.carga_service import CargaService

router = APIRouter(prefix="/api/admin", tags=["Administración"])
MOD_U = "admin_usuarios"
MOD_P = "admin_prestadores"
MOD_B = "admin_bases"


class UsuarioIn(BaseModel):
    id_rol: int | None = None; tipo_usuario: str; nombre_usuario: str; nombre: str; apellido: str = ""; email: str
    id_prestador: int | None = None; cargo: str | None = None; telefono: str | None = None
    activo: bool = True; password: str | None = None


class PrestadorIn(BaseModel):
    codigo_habilitacion: str; razon_social: str
    nit: str | None = None; nivel_atencion: str | None = None; tipo: str | None = None
    departamento: str | None = None; municipio: str | None = None; direccion: str | None = None
    codigo_dane: str | None = None    # código DANE del municipio (5 dígitos, texto); obligatorio al crear
    telefono: str | None = None; email: str | None = None; zona: str | None = None; activo: bool = True
    id_plantilla: int | None = None   # plantillas_nt.id (Control plantillas); None → la predeterminada


class RolIn(BaseModel):
    nombre: str
    descripcion: str | None = None


class PermisoItem(BaseModel):
    id_modulo: int; ver: bool = False; crear: bool = False; editar: bool = False; eliminar: bool = False


class PermisosIn(BaseModel):
    permisos: list[PermisoItem]


# ─────────── USUARIOS ───────────
@router.get("/usuarios", dependencies=[Depends(require_permiso(MOD_U, "ver"))])
def usuarios(q: str | None = None, id_rol: int | None = None, tipo: str | None = None,
             activo: str | None = None, db: Session = Depends(get_db)):
    f = {"id_rol": id_rol, "tipo": tipo, "activo": activo}
    return ok(AdminService(db).listar_usuarios(q, f))


@router.post("/usuarios", dependencies=[Depends(require_permiso(MOD_U, "crear"))])
def crear_usuario(body: UsuarioIn, claims: dict = Depends(get_current_claims), db: Session = Depends(get_db)):
    return ok(AdminService(db).guardar_usuario(None, body.model_dump(), int(claims["sub"])), "Usuario creado.")


@router.put("/usuarios/{id_}", dependencies=[Depends(require_permiso(MOD_U, "editar"))])
def editar_usuario(id_: int, body: UsuarioIn, claims: dict = Depends(get_current_claims), db: Session = Depends(get_db)):
    return ok(AdminService(db).guardar_usuario(id_, body.model_dump(), int(claims["sub"])), "Usuario actualizado.")


# ─────────── ROLES / PERMISOS ───────────
@router.get("/roles", dependencies=[Depends(require_permiso(MOD_U, "ver"))])
def roles(db: Session = Depends(get_db)):
    return ok(AdminService(db).roles())


@router.post("/roles", dependencies=[Depends(require_permiso(MOD_U, "crear"))])
def crear_rol(body: RolIn, claims: dict = Depends(get_current_claims), db: Session = Depends(get_db)):
    return ok(AdminService(db).crear_rol(body.nombre, body.descripcion, int(claims["sub"])), "Rol creado.")


@router.put("/roles/{id_rol}", dependencies=[Depends(require_permiso(MOD_U, "editar"))])
def editar_rol(id_rol: int, body: RolIn, claims: dict = Depends(get_current_claims), db: Session = Depends(get_db)):
    return ok(AdminService(db).actualizar_rol(id_rol, body.nombre, body.descripcion, int(claims["sub"])), "Rol actualizado.")


@router.get("/modulos", dependencies=[Depends(require_permiso(MOD_U, "ver"))])
def modulos(db: Session = Depends(get_db)):
    return ok(AdminService(db).modulos())


@router.get("/roles/{id_rol}/permisos", dependencies=[Depends(require_permiso(MOD_U, "ver"))])
def permisos(id_rol: int, db: Session = Depends(get_db)):
    return ok(AdminService(db).permisos(id_rol))


@router.put("/roles/{id_rol}/permisos", dependencies=[Depends(require_permiso(MOD_U, "editar"))])
def guardar_permisos(id_rol: int, body: PermisosIn, claims: dict = Depends(get_current_claims), db: Session = Depends(get_db)):
    data = AdminService(db).guardar_permisos(id_rol, [p.model_dump() for p in body.permisos], int(claims["sub"]))
    return ok(data, "Permisos actualizados.")


# ─────────── PRESTADORES ───────────
# El listado también lo usa Usuarios y Roles (vincular un usuario IPS a su prestador)
@router.get("/prestadores", dependencies=[Depends(require_permiso(MOD_P, "ver", tambien=(MOD_U,)))])
def prestadores(q: str | None = None, depto: str | None = None, mun: str | None = None,
                db: Session = Depends(get_db)):
    # depto / mun: filtros opcionales por departamento y municipio del prestador
    return ok(AdminService(db).listar_prestadores(q, depto, mun))


@router.post("/prestadores", dependencies=[Depends(require_permiso(MOD_P, "crear"))])
def crear_prestador(body: PrestadorIn, claims: dict = Depends(get_current_claims), db: Session = Depends(get_db)):
    return ok(AdminService(db).guardar_prestador(None, body.model_dump(), int(claims["sub"])), "Prestador creado.")


@router.put("/prestadores/{id_}", dependencies=[Depends(require_permiso(MOD_P, "editar"))])
def editar_prestador(id_: int, body: PrestadorIn, claims: dict = Depends(get_current_claims), db: Session = Depends(get_db)):
    return ok(AdminService(db).guardar_prestador(id_, body.model_dump(), int(claims["sub"])), "Prestador actualizado.")


# ─────────── GEO (dependiente: departamento -> municipios) ───────────
@router.get("/geo/departamentos", dependencies=[Depends(require_permiso(MOD_P, "ver"))])
def geo_departamentos(db: Session = Depends(get_db)):
    return ok(AdminService(db).geo_departamentos())


@router.get("/geo/municipios", dependencies=[Depends(require_permiso(MOD_P, "ver"))])
def geo_municipios(departamento: str = "", db: Session = Depends(get_db)):
    return ok(AdminService(db).geo_municipios(departamento) if departamento else [])


# ─────────── CARGAS (Excel) ───────────
@router.get("/cargas", dependencies=[Depends(require_permiso(MOD_B, "ver"))])
def cargas(db: Session = Depends(get_db)):
    return ok(AdminService(db).listar_cargas())


@router.get("/cargas/plantilla", dependencies=[Depends(require_permiso(MOD_B, "ver"))])
def descargar_plantilla(tipo: str = "susceptible", db: Session = Depends(get_db)):
    """Descarga un Excel modelo con los encabezados esperados del tipo indicado."""
    data = CargaService(db).plantilla_bytes(tipo)
    nombre = f"plantilla_{tipo}.xlsx"
    return StreamingResponse(
        io.BytesIO(data),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{nombre}"'},
    )


@router.get("/cargas/plantilla-columnas", dependencies=[Depends(require_permiso(MOD_B, "ver"))])
def plantilla_columnas(tipo: str = "susceptible", db: Session = Depends(get_db)):
    """Devuelve los encabezados de la plantilla (BASENT) para el tipo indicado,
    sin id, id_carga ni columnas de control. Permite al frontend sincronizarse."""
    cols = CargaService(db).plantilla_columnas(tipo)
    return ok({"tipo": tipo, "columnas": cols}, f"{len(cols)} columnas de plantilla.")


# (Se quitó POST /cargas/validar: «Cargar» valida la estructura en su paso 1)


class UsuarioEnSusceptibleIn(BaseModel):
    """Usuario del archivo de población objeto que ya está en la Población Susceptible (modal de carga)."""
    fila: int | None = None
    tipo_id: str | None = None
    identificacion: str | None = None
    nombre: str | None = None
    razon_social: str | None = None
    cod_habilitacion: str | None = None


@router.post("/cargas/listado-susceptible", dependencies=[Depends(require_permiso(MOD_B, "ver"))])
def listado_en_susceptible(usuarios: list[UsuarioEnSusceptibleIn]):
    """«Descargar listado (Excel)»: los usuarios del archivo de población objeto que ya están en la
    Población Susceptible (los que muestra el modal de resultado), para depurar el archivo."""
    data = CargaService.listado_en_susceptible_bytes([u.model_dump() for u in usuarios])
    return StreamingResponse(
        io.BytesIO(data),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="usuarios_en_poblacion_susceptible.xlsx"'},
    )


@router.post("/cargas", dependencies=[Depends(require_permiso(MOD_B, "crear"))])
async def subir_carga(tipo: str = Form(...), archivo: UploadFile = File(...),
                      claims: dict = Depends(get_current_claims), db: Session = Depends(get_db)):
    """Carga en 3 pasos SIN informar el avance (una sola respuesta al final). El frontend usa
    /cargas/procesar, que hace lo mismo informando el avance."""
    contenido = await archivo.read()
    data = CargaService(db).cargar_excel(tipo, archivo.filename, contenido, int(claims["sub"]))
    # Si un paso falló, no se insertó nada: se devuelve el reporte con el estado de cada paso
    return ok(data, CargaService.mensaje_resultado(data))


def _linea(data: dict, message: str = "", success: bool = True, code: int = 200) -> str:
    """Una línea NDJSON con la respuesta estándar { success, data, message, code }."""
    return json.dumps({"success": success, "data": jsonable_encoder(data), "message": message, "code": code},
                      ensure_ascii=False) + "\n"


@router.post("/cargas/procesar", dependencies=[Depends(require_permiso(MOD_B, "crear"))])
async def procesar_carga(tipo: str = Form(...), archivo: UploadFile = File(...),
                         claims: dict = Depends(get_current_claims), db: Session = Depends(get_db)):
    """Carga en 3 pasos (estructura → datos → cruce con la base y aceptación) INFORMANDO EL AVANCE.

    Responde en streaming NDJSON (application/x-ndjson): una línea por evento, cada una con la
    respuesta estándar { success, data, message, code }:
      · avance:    data = { tipo: 'progreso', paso, etapa, porcentaje, mensaje }
      · resultado: data = { tipo: 'resultado', cargado, pasos, errores, duplicados, cambios_ips, … }
                   (siempre es la ÚLTIMA línea)
      · error inesperado: success = false, code = 500 (no se cargó nada: se revierte la transacción).
    El tipo de base se valida ANTES de empezar (error 422 con la respuesta estándar normal).
    Si el usuario corta la conexión antes del final, el generador se cierra sin «commit» y la
    transacción se revierte: no queda nada cargado."""
    servicio = CargaService(db)
    servicio._validar_tipo(tipo)
    contenido = await archivo.read()
    nombre, actor = archivo.filename, int(claims["sub"])

    def eventos():
        try:
            for ev in servicio.procesar(tipo, nombre, contenido, actor):
                if ev["tipo"] == "progreso":
                    yield _linea(ev, ev["mensaje"])
                else:
                    yield _linea(ev, CargaService.mensaje_resultado(ev))
        except Exception as ex:   # error inesperado: no se cargó nada
            db.rollback()
            yield _linea(None, f"Error interno durante la carga; no se cargó ningún registro. Detalle: {ex}",
                         success=False, code=500)
        finally:
            # FastAPI cierra la sesión de get_db ANTES de enviar el cuerpo de un StreamingResponse;
            # la sesión se reabre sola al usarla (SQLAlchemy 2) y aquí se cierra al terminar.
            db.close()

    return StreamingResponse(eventos(), media_type="application/x-ndjson",
                             # sin caché ni búfer en proxys (nginx): cada evento llega al momento
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
