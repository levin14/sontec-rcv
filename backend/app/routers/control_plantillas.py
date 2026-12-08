"""Endpoints de «Control plantillas» (Administración): plantillas Excel de Nota Técnica.

  GET    /api/admin/plantillas-nt                     → listado (tabla «Plantillas de Nota Técnica»)
  GET    /api/admin/plantillas-nt/activas             → plantillas activas (select PLANTILLA de Prestadores)
  POST   /api/admin/plantillas-nt                     → cargar (multipart: nombre, descripcion, archivo .xlsx)
  GET    /api/admin/plantillas-nt/{id}/archivo        → descargar el archivo original
  PUT    /api/admin/plantillas-nt/{id}/predeterminada → marcar como predeterminada
  PUT    /api/admin/plantillas-nt/{id}/estado         → activar / inactivar  { activa: bool }
  DELETE /api/admin/plantillas-nt/{id}                → eliminar
Todo exige el permiso del módulo control_plantillas (solo el rol Administrador lo tiene), salvo el
listado de activas, que también lo puede leer quien administra Prestadores.
"""
from fastapi import APIRouter, Depends, File, Form, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.deps import get_current_claims, require_permiso
from app.core.responses import ok
from app.db.session import get_db
from app.services.control_plantillas_service import TAMANO_MAXIMO, ControlPlantillasService

router = APIRouter(prefix="/api/admin/plantillas-nt", tags=["Control plantillas"])
MOD = "control_plantillas"


class EstadoIn(BaseModel):
    activa: bool


@router.get("", dependencies=[Depends(require_permiso(MOD, "ver"))])
def listar(db: Session = Depends(get_db)):
    return ok(ControlPlantillasService(db).listar(), "Plantillas de Nota Técnica.")


@router.get("/activas", dependencies=[Depends(require_permiso("admin_prestadores", "ver", tambien=(MOD,)))])
def activas(db: Session = Depends(get_db)):
    return ok(ControlPlantillasService(db).activas(), "Plantillas activas.")


@router.post("", dependencies=[Depends(require_permiso(MOD, "crear"))])
async def cargar(nombre: str = Form(...), descripcion: str | None = Form(None), archivo: UploadFile = File(...),
                 claims: dict = Depends(get_current_claims), db: Session = Depends(get_db)):
    # Se lee como máximo 1 byte más del límite: basta para saber si lo supera sin cargar todo en memoria
    contenido = await archivo.read(TAMANO_MAXIMO + 1)
    data = ControlPlantillasService(db).cargar(nombre, descripcion, archivo.filename, contenido, int(claims["sub"]))
    return ok(data, f"Plantilla «{data['nombre']}» cargada.")


@router.get("/{id_}/archivo", dependencies=[Depends(require_permiso(MOD, "ver"))])
def descargar(id_: int, db: Session = Depends(get_db)):
    ruta, nombre = ControlPlantillasService(db).archivo(id_)
    return FileResponse(ruta, filename=nombre,
                        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


@router.put("/{id_}/predeterminada", dependencies=[Depends(require_permiso(MOD, "editar"))])
def predeterminada(id_: int, claims: dict = Depends(get_current_claims), db: Session = Depends(get_db)):
    return ok(ControlPlantillasService(db).marcar_predeterminada(id_, int(claims["sub"])),
              "Plantilla marcada como predeterminada.")


@router.put("/{id_}/estado", dependencies=[Depends(require_permiso(MOD, "editar"))])
def estado(id_: int, body: EstadoIn, claims: dict = Depends(get_current_claims), db: Session = Depends(get_db)):
    data = ControlPlantillasService(db).cambiar_estado(id_, body.activa, int(claims["sub"]))
    return ok(data, "Plantilla activada." if body.activa else "Plantilla inactivada.")


@router.delete("/{id_}", dependencies=[Depends(require_permiso(MOD, "eliminar"))])
def eliminar(id_: int, claims: dict = Depends(get_current_claims), db: Session = Depends(get_db)):
    return ok(ControlPlantillasService(db).eliminar(id_, int(claims["sub"])), "Plantilla eliminada.")
