"""Endpoints de los ítems de una Nota Técnica NT-RCCVM:
servicios/tecnologías, medicamentos y bases de población (susceptible/objeto).

Rutas bajo /api/notas/{id_nt}/… — toda operación acotada a esa NT.
"""
import io
from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.core.deps import require_permiso, get_current_claims
from app.core.responses import ok
from app.services.nombre_archivo import MEDIA_XLSX, cabeceras_descarga
from app.services.nota_items_service import NotaItemsService

router = APIRouter(prefix="/api/notas", tags=["Ítems de la NT"])


# ── Esquemas de entrada ──
class ServicioAddIn(BaseModel):
    id_catalogo: int
    poblacion_esperada: int | None = None   # sin valor → se calcula con la población de la NT
    tarifa: int | None = None               # se ignora: el servicio entra con VALOR UNITARIO 0 (Actualizar tarifas)


class TarifaCupsIn(BaseModel):
    codigo_cups: str
    tarifa: int


# Medicamentos: la POBLACION (Base de Medicamentos) y el COSTO UNITARIO (catálogo) no se reciben del
# navegador; si llegan, se ignoran (pydantic descarta los campos que no están en el esquema).
class MedicamentoAddIn(BaseModel):
    id_catalogo: int


class GuardarNTIn(BaseModel):
    """Ajustes pendientes de «Editar NT» que se guardan juntos con el botón «Guardar»."""
    eliminar_servicios: list[int] = []
    eliminar_medicamentos: list[int] = []


# ═══════════════ GUARDAR (Editar NT, ① Proyección) ═══════════════
@router.post("/{id_nt}/guardar", dependencies=[Depends(require_permiso("nt_cv", "editar"))])
def guardar_nt(id_nt: int, body: GuardarNTIn, claims: dict = Depends(get_current_claims),
               db: Session = Depends(get_db)):
    r = NotaItemsService(db).guardar_proyeccion(
        id_nt, body.eliminar_servicios, body.eliminar_medicamentos, int(claims["sub"]))
    return ok(r, "Nota técnica guardada.")


# ═══════════════ SERVICIOS Y TECNOLOGÍAS ═══════════════
@router.get("/{id_nt}/servicios", dependencies=[Depends(require_permiso("nt_cv", "ver", tambien=("concertacion",)))])
def listar_servicios(id_nt: int, db: Session = Depends(get_db)):
    return ok(NotaItemsService(db).listar_servicios(id_nt), "Servicios de la NT.")


@router.post("/{id_nt}/servicios", dependencies=[Depends(require_permiso("nt_cv", "editar"))])
def agregar_servicio(id_nt: int, body: ServicioAddIn, db: Session = Depends(get_db)):
    r = NotaItemsService(db).agregar_servicio(id_nt, body.id_catalogo, body.poblacion_esperada, body.tarifa)
    return ok(r, "Servicio agregado a la NT.")


# Formulario «Agregar Servicio / Tecnología»: Pob.Esp. calculada, tarifa y si ya está en la NT.
# (Ruta propia, fuera de /servicios/{id_item}, para no chocar con el id numérico de la fila.)
@router.get("/{id_nt}/poblacion-servicio", dependencies=[Depends(require_permiso("nt_cv", "ver"))])
def poblacion_servicio(id_nt: int, id_catalogo: int, db: Session = Depends(get_db)):
    return ok(NotaItemsService(db).poblacion_servicio(id_nt, id_catalogo), "Población del servicio en la NT.")


@router.delete("/{id_nt}/servicios/{id_item}", dependencies=[Depends(require_permiso("nt_cv", "editar"))])
def eliminar_servicio(id_nt: int, id_item: int, db: Session = Depends(get_db)):
    r = NotaItemsService(db).eliminar_servicio(id_nt, id_item)
    return ok(r, "Servicio eliminado.")


# Concertación: asignar una tarifa a TODAS las filas de la NT con el mismo CUPS.
# (Ruta propia, fuera de /servicios/{id_item}, para no chocar con el id numérico de la fila.)
@router.put("/{id_nt}/tarifa-cups", dependencies=[Depends(require_permiso("concertacion", "editar"))])
def asignar_tarifa_cups(id_nt: int, body: TarifaCupsIn,
                        claims: dict = Depends(get_current_claims), db: Session = Depends(get_db)):
    r = NotaItemsService(db).asignar_tarifa_cups(id_nt, body.codigo_cups, body.tarifa, int(claims["sub"]))
    return ok(r, f"Tarifa asignada a {r['filas_actualizadas']} fila(s) del CUPS {r['codigo_cups']}.")


# ═══════════════ MEDICAMENTOS ═══════════════
@router.get("/{id_nt}/medicamentos", dependencies=[Depends(require_permiso("nt_cv", "ver", tambien=("concertacion",)))])
def listar_medicamentos(id_nt: int, db: Session = Depends(get_db)):
    return ok(NotaItemsService(db).listar_medicamentos(id_nt), "Medicamentos de la NT.")


@router.post("/{id_nt}/medicamentos", dependencies=[Depends(require_permiso("nt_cv", "editar"))])
def agregar_medicamento(id_nt: int, body: MedicamentoAddIn, db: Session = Depends(get_db)):
    r = NotaItemsService(db).agregar_medicamento(id_nt, body.id_catalogo)
    return ok(r, "Medicamento agregado a la NT.")


# (Se quitó PUT /{id_nt}/medicamentos/{id_item}: solo editaba población y costo unitario, que ya no se
#  editan a mano)


@router.delete("/{id_nt}/medicamentos/{id_item}", dependencies=[Depends(require_permiso("nt_cv", "editar"))])
def eliminar_medicamento(id_nt: int, id_item: int, db: Session = Depends(get_db)):
    r = NotaItemsService(db).eliminar_medicamento(id_nt, id_item)
    return ok(r, "Medicamento eliminado.")


# ═══════════════ EXCEL de población por NT ═══════════════
@router.get("/{id_nt}/poblacion-excel", dependencies=[Depends(require_permiso("nt_cv", "ver", tambien=("concertacion",)))])
def poblacion_excel(id_nt: int, db: Session = Depends(get_db)):
    """Descarga la PLANTILLA OFICIAL de Nota Técnica (Plantilla Nota Tecnica 2027 V1)
    con las hojas BASE POBLACION SUCEPTIBLE / BASE POBLACÓN OBJETO llenas con la
    población de la NT y la hoja NT_RCV OK intacta."""
    contenido, nombre, sin_dane = NotaItemsService(db).excel_poblacion(id_nt)
    # Nombre: NT-RCCVM-20270001-52356.xlsx (sin código DANE: sin sufijo + cabecera X-Sin-Codigo-Dane)
    return StreamingResponse(io.BytesIO(contenido), media_type=MEDIA_XLSX,
                             headers=cabeceras_descarga(nombre, sin_dane))


# ═══════════════ BASE POBLACIÓN SUSCEPTIBLE ═══════════════
@router.get("/{id_nt}/poblacion-susceptible", dependencies=[Depends(require_permiso("nt_cv", "ver", tambien=("concertacion",)))])
def poblacion_susceptible(id_nt: int, patologia: str | None = None, estadio: str | None = None,
                          q: str | None = None, pagina: int = 1, por_pagina: int = 25,
                          db: Session = Depends(get_db)):
    f = {"patologia": patologia, "estadio": estadio, "q": q}
    return ok(NotaItemsService(db).poblacion_susceptible(id_nt, f, pagina, por_pagina),
              "Población susceptible de la NT.")


# ═══════════════ BASE POBLACIÓN OBJETO ═══════════════
@router.get("/{id_nt}/poblacion-objeto", dependencies=[Depends(require_permiso("nt_cv", "ver", tambien=("concertacion",)))])
def poblacion_objeto(id_nt: int, pagina: int = 1, por_pagina: int = 25, db: Session = Depends(get_db)):
    return ok(NotaItemsService(db).poblacion_objeto(id_nt, pagina, por_pagina),
              "Población objeto de la NT.")
