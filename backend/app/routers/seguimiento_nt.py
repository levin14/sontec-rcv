"""Endpoints del módulo «Seguimiento NT» (línea de tiempo del ciclo de vida de la NT).

Permisos (módulo seguimiento_nt):
  ver → listar las NT con su avance y consultar la línea de tiempo de una NT
Solo lectura: ningún endpoint modifica la NT.
"""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.deps import require_permiso
from app.core.responses import ok
from app.db.session import get_db
from app.services.seguimiento_service import SeguimientoService

router = APIRouter(prefix="/api/seguimiento-nt", tags=["Seguimiento NT"])
MOD = "seguimiento_nt"


@router.get("/notas", dependencies=[Depends(require_permiso(MOD, "ver"))])
def listar(anio: int | None = None, db: Session = Depends(get_db)):
    """NT del ciclo de vida con el hito actual, el % de avance y los días transcurridos.
    anio (opcional): año de la NT según su código; sin anio = todos los años."""
    return ok(SeguimientoService(db).listar(anio))


@router.get("/notas/{id_nt}", dependencies=[Depends(require_permiso(MOD, "ver"))])
def linea_tiempo(id_nt: int, db: Session = Depends(get_db)):
    """Línea de tiempo de una NT: hitos con fecha y usuario, días por hito y por etapa, e historial."""
    return ok(SeguimientoService(db).linea_tiempo(id_nt))
