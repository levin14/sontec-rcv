"""Endpoints de los ítems de una Nota Técnica NT-RCV:
servicios/tecnologías, medicamentos y bases de población (susceptible/objeto).

Rutas bajo /api/notas/{id_nt}/… — toda operación acotada a esa NT.
"""
from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.core.deps import require_permiso
from app.core.responses import ok
from app.services.nota_items_service import NotaItemsService

router = APIRouter(prefix="/api/notas", tags=["Ítems de la NT"])


# ── Esquemas de entrada ──
class ServicioAddIn(BaseModel):
    id_catalogo: int
    poblacion_esperada: int = 0
    tarifa: int | None = None


class ServicioEditIn(BaseModel):
    poblacion_esperada: int = 0
    tarifa: int = 0


class MedicamentoAddIn(BaseModel):
    id_catalogo: int
    poblacion: int = 0
    costo_unitario: int | None = None


class MedicamentoEditIn(BaseModel):
    poblacion: int = 0
    costo_unitario: int = 0


# ═══════════════ SERVICIOS Y TECNOLOGÍAS ═══════════════
@router.get("/{id_nt}/servicios", dependencies=[Depends(require_permiso("nt_cv", "ver"))])
def listar_servicios(id_nt: int, db: Session = Depends(get_db)):
    return ok(NotaItemsService(db).listar_servicios(id_nt), "Servicios de la NT.")


@router.post("/{id_nt}/servicios", dependencies=[Depends(require_permiso("nt_cv", "editar"))])
def agregar_servicio(id_nt: int, body: ServicioAddIn, db: Session = Depends(get_db)):
    r = NotaItemsService(db).agregar_servicio(id_nt, body.id_catalogo, body.poblacion_esperada, body.tarifa)
    return ok(r, "Servicio agregado a la NT.")


@router.put("/{id_nt}/servicios/{id_item}", dependencies=[Depends(require_permiso("nt_cv", "editar"))])
def editar_servicio(id_nt: int, id_item: int, body: ServicioEditIn, db: Session = Depends(get_db)):
    r = NotaItemsService(db).editar_servicio(id_nt, id_item, body.poblacion_esperada, body.tarifa)
    return ok(r, "Servicio actualizado.")


@router.delete("/{id_nt}/servicios/{id_item}", dependencies=[Depends(require_permiso("nt_cv", "editar"))])
def eliminar_servicio(id_nt: int, id_item: int, db: Session = Depends(get_db)):
    r = NotaItemsService(db).eliminar_servicio(id_nt, id_item)
    return ok(r, "Servicio eliminado.")


# ═══════════════ MEDICAMENTOS ═══════════════
@router.get("/{id_nt}/medicamentos", dependencies=[Depends(require_permiso("nt_cv", "ver"))])
def listar_medicamentos(id_nt: int, db: Session = Depends(get_db)):
    return ok(NotaItemsService(db).listar_medicamentos(id_nt), "Medicamentos de la NT.")


@router.post("/{id_nt}/medicamentos", dependencies=[Depends(require_permiso("nt_cv", "editar"))])
def agregar_medicamento(id_nt: int, body: MedicamentoAddIn, db: Session = Depends(get_db)):
    r = NotaItemsService(db).agregar_medicamento(id_nt, body.id_catalogo, body.poblacion, body.costo_unitario)
    return ok(r, "Medicamento agregado a la NT.")


@router.put("/{id_nt}/medicamentos/{id_item}", dependencies=[Depends(require_permiso("nt_cv", "editar"))])
def editar_medicamento(id_nt: int, id_item: int, body: MedicamentoEditIn, db: Session = Depends(get_db)):
    r = NotaItemsService(db).editar_medicamento(id_nt, id_item, body.poblacion, body.costo_unitario)
    return ok(r, "Medicamento actualizado.")


@router.delete("/{id_nt}/medicamentos/{id_item}", dependencies=[Depends(require_permiso("nt_cv", "editar"))])
def eliminar_medicamento(id_nt: int, id_item: int, db: Session = Depends(get_db)):
    r = NotaItemsService(db).eliminar_medicamento(id_nt, id_item)
    return ok(r, "Medicamento eliminado.")


# ═══════════════ BASE POBLACIÓN SUSCEPTIBLE ═══════════════
@router.get("/{id_nt}/poblacion-susceptible", dependencies=[Depends(require_permiso("nt_cv", "ver"))])
def poblacion_susceptible(id_nt: int, patologia: str | None = None, estadio: str | None = None,
                          q: str | None = None, pagina: int = 1, por_pagina: int = 25,
                          db: Session = Depends(get_db)):
    f = {"patologia": patologia, "estadio": estadio, "q": q}
    return ok(NotaItemsService(db).poblacion_susceptible(id_nt, f, pagina, por_pagina),
              "Población susceptible de la NT.")


# ═══════════════ BASE POBLACIÓN OBJETO ═══════════════
@router.get("/{id_nt}/poblacion-objeto", dependencies=[Depends(require_permiso("nt_cv", "ver"))])
def poblacion_objeto(id_nt: int, pagina: int = 1, por_pagina: int = 25, db: Session = Depends(get_db)):
    return ok(NotaItemsService(db).poblacion_objeto(id_nt, pagina, por_pagina),
              "Población objeto de la NT.")
