"""Endpoints de selección de población por filtros (modal Selec. Población)."""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.core.deps import require_permiso
from app.core.responses import ok
from app.services.poblacion_service import PoblacionService
from app.repositories.poblacion_repository import PoblacionRepository

router = APIRouter(prefix="/api/poblacion", tags=["Población"])

# Listas de filtros (departamento / municipio / prestador): las usan Notas Técnicas,
# Consulta Población y Gráficas de población; basta con permiso en cualquiera.
FILTROS = require_permiso("nt_cv", "ver", tambien=("consulta_poblacion", "graficas_poblacion"))


@router.get("/departamentos", dependencies=[Depends(FILTROS)])
def departamentos(db: Session = Depends(get_db)):
    return ok(PoblacionService(db).departamentos())


@router.get("/municipios", dependencies=[Depends(FILTROS)])
def municipios(departamento: str | None = None, db: Session = Depends(get_db)):
    return ok(PoblacionService(db).municipios(departamento))


@router.get("/prestadores", dependencies=[Depends(FILTROS)])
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


@router.get("/graficas", dependencies=[Depends(require_permiso("graficas_poblacion", "ver"))])
def graficas(cod: str | None = None, depto: str | None = None, mun: str | None = None,
             regimen: str | None = None, anio: int | None = None, db: Session = Depends(get_db)):
    """Agregados de la población susceptible para el módulo Gráficas de población.
    anio (opcional): misma regla que Consulta Población: la asignada cuenta solo si su Código NT
    es de ese año; la pendiente (sin NT) se cuenta siempre. Sin anio = todos los años."""
    f = {"cod": cod, "depto": depto, "mun": mun, "regimen": regimen, "anio": anio}
    return ok(PoblacionRepository(db).graficas(f))


@router.get("/graficas/geo", dependencies=[Depends(require_permiso("graficas_poblacion", "ver"))])
def graficas_geo(depto: str | None = None, cod: str | None = None, regimen: str | None = None,
                 anio: int | None = None, db: Session = Depends(get_db)):
    """Gráfica geográfica con drill-down: sin `depto` → población por DEPARTAMENTO; con `depto` →
    población por MUNICIPIO de ese departamento. Cada barra: asignada / pendiente / total.
    Respeta prestador, régimen y año (misma regla de año que el resto del módulo)."""
    f = {"depto": depto, "cod": cod, "regimen": regimen, "anio": anio}
    data = PoblacionRepository(db).graficas_geo(f)
    nivel = f"municipios de {data['departamento']}" if data["nivel"] == "municipio" else "departamentos"
    return ok(data, f"Población por {nivel}.")


@router.get("/consulta", dependencies=[Depends(require_permiso("consulta_poblacion", "ver"))])
def consulta(cod: str | None = None, depto: str | None = None, mun: str | None = None,
             regimen: str | None = None, id_carga: int | None = None,
             identificacion: str | None = None, estado: str = "todos",
             anio: int | None = None,
             pagina: int = 1, por_pagina: int = 25, db: Session = Depends(get_db)):
    """Consulta de Población (módulo Consulta Población). Filtros combinados +
    estado de asignación (pendiente/asignada/concertada/todos) + paginación.
    anio (opcional): año de la NT asignada (código NT); la población pendiente se
    muestra siempre. Sin anio = todos los años."""
    f = {"cod": cod, "depto": depto, "mun": mun, "regimen": regimen,
         "id_carga": id_carga, "identificacion": identificacion, "anio": anio}
    return ok(PoblacionRepository(db).consultar(f, estado, pagina, por_pagina))
