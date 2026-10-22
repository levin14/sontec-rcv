"""Endpoints de selección de población por filtros (modal Selec. Población)."""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.core.deps import require_permiso
from app.core.responses import ok
from app.services.poblacion_service import PoblacionService
from app.repositories.poblacion_repository import PoblacionRepository

router = APIRouter(prefix="/api/poblacion", tags=["Población"])


@router.get("/departamentos", dependencies=[Depends(require_permiso("nt_cv", "ver"))])
def departamentos(db: Session = Depends(get_db)):
    return ok(PoblacionService(db).departamentos())


@router.get("/municipios", dependencies=[Depends(require_permiso("nt_cv", "ver"))])
def municipios(departamento: str | None = None, db: Session = Depends(get_db)):
    return ok(PoblacionService(db).municipios(departamento))


@router.get("/prestadores", dependencies=[Depends(require_permiso("nt_cv", "ver"))])
def prestadores(departamento: str | None = None, municipio: str | None = None,
                db: Session = Depends(get_db)):
    return ok(PoblacionService(db).prestadores(departamento, municipio))


@router.get("/cargas", dependencies=[Depends(require_permiso("nt_cv", "ver"))])
def cargas(cod: str | None = None, db: Session = Depends(get_db)):
    return ok(PoblacionService(db).cargas(cod))


@router.get("/conteos", dependencies=[Depends(require_permiso("nt_cv", "ver"))])
def conteos(cod: str | None = None, depto: str | None = None, mun: str | None = None,
            regimen: str | None = None, id_carga: int | None = None,
            identificacion: str | None = None, db: Session = Depends(get_db)):
    """Metric-cards: pendiente / asignada / total, según filtros combinados."""
    f = {"cod": cod, "depto": depto, "mun": mun, "regimen": regimen,
         "id_carga": id_carga, "identificacion": identificacion}
    return ok(PoblacionService(db).metric_cards(f))


@router.get("/consulta", dependencies=[Depends(require_permiso("nt_cv", "ver"))])
def consulta(cod: str | None = None, depto: str | None = None, mun: str | None = None,
             regimen: str | None = None, id_carga: int | None = None,
             identificacion: str | None = None, estado: str = "todos",
             pagina: int = 1, por_pagina: int = 25, db: Session = Depends(get_db)):
    """Consulta de Población (módulo Consulta Población). Filtros combinados +
    estado de asignación (pendiente/asignada/concertada/todos) + paginación."""
    f = {"cod": cod, "depto": depto, "mun": mun, "regimen": regimen,
         "id_carga": id_carga, "identificacion": identificacion}
    return ok(PoblacionRepository(db).consultar(f, estado, pagina, por_pagina))
