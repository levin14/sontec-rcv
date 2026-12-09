"""Endpoints de gestión de catálogos de tecnologías (servicios/medicamentos)."""
from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.core.deps import require_permiso, get_current_claims
from app.core.responses import ok
from app.services import geo_catalogo
from app.services.catalogo_service import CatalogoService
from app.repositories.catalogo_repository import CatalogoRepository

router = APIRouter(prefix="/api/catalogos", tags=["Catálogos de tecnologías"])
MOD = "modificar_tecnologias"


class ServicioIn(BaseModel):
    patologia: str; estadio: str; codigo_cups: str; descripcion: str
    servicios_habilitados: int = 1
    sexo: str = "AMBOS"                 # columna D (SEXO) de la V2: AMBOS | FEMENINO | MASCULINO
    agrupador: str | None = None; desc_agrupador: str | None = None; frec_gpc: str | None = None
    frec_anual: float = 1.0; frec_mensual: float = 0.083333
    tarifa_referencia: int = 0; activo: bool = True
    # Al editar: campos cambiados que se copian a todos los registros con el mismo CUPS
    # (descripcion, desc_agrupador, frec_gpc, tarifa_referencia, servicios_habilitados)
    campos_cups: list[str] | None = None


class MedicamentoIn(BaseModel):
    codigo_cum: str; nombre: str
    codigo_atc: str | None = None                              # CODIGO ATC (Plantilla 2027 V2)
    forma_farmaceutica: str | None = None; principio_activo: str | None = None
    concentracion: str | None = None; via_administracion: str | None = None
    # Frecuencias y costo unitario con decimales, como la plantilla
    frec_diaria: float = 1; frec_mensual: float = 30
    costo_unitario_referencia: float = 0; activo: bool = True


# ── Catálogo ÚNICO de departamentos y municipios (fuente de verdad: app/data/departamentos_municipios.json) ──
# Lo consumen TODOS los selectores y filtros de departamento/municipio del frontend (hook useGeo).
# Basta con tener sesión: es un catálogo de apoyo, sin datos sensibles.
@router.get("/geo", dependencies=[Depends(get_current_claims)])
def geo():
    return ok(geo_catalogo.catalogo(), "Catálogo de departamentos y municipios.")


# ── Listados ──
# También los usa Notas Técnicas para "Agregar tecnología / medicamento" a una NT
@router.get("/servicios", dependencies=[Depends(require_permiso(MOD, "ver", tambien=("nt_cv",)))])
def listar_servicios(q: str | None = None, patologia: str | None = None, estadio: str | None = None,
                     cups: str | None = None, activo: str | None = None, pagina: int = 1,
                     por_pagina: int = 25, db: Session = Depends(get_db)):
    f = {"q": q, "patologia": patologia, "estadio": estadio, "cups": cups, "activo": activo}
    return ok(CatalogoService(db).listar("svc", f, pagina, por_pagina))


@router.get("/medicamentos", dependencies=[Depends(require_permiso(MOD, "ver", tambien=("nt_cv",)))])
def listar_medicamentos(q: str | None = None, via: str | None = None, activo: str | None = None,
                        pagina: int = 1, por_pagina: int = 25, db: Session = Depends(get_db)):
    f = {"q": q, "via": via, "activo": activo}
    return ok(CatalogoService(db).listar("med", f, pagina, por_pagina))


# ── Crear / actualizar ──
@router.post("/servicios", dependencies=[Depends(require_permiso(MOD, "crear"))])
def crear_servicio(body: ServicioIn, claims: dict = Depends(get_current_claims), db: Session = Depends(get_db)):
    return ok(CatalogoService(db).guardar_servicio(None, body.model_dump(), int(claims["sub"])), "Servicio creado.")


@router.put("/servicios/{id_}", dependencies=[Depends(require_permiso(MOD, "editar"))])
def editar_servicio(id_: int, body: ServicioIn, claims: dict = Depends(get_current_claims), db: Session = Depends(get_db)):
    r = CatalogoService(db).guardar_servicio(id_, body.model_dump(), int(claims["sub"]))
    n = r["actualizados"]
    return ok(r, f"Servicio {r['codigo_cups']} actualizado" + (f" en {n} registros." if n > 1 else "."))


@router.get("/servicios/{id_}/mismo-cups", dependencies=[Depends(require_permiso(MOD, "editar"))])
def resumen_mismo_cups(id_: int, db: Session = Depends(get_db)):
    """Cuántos registros comparten el CUPS del servicio (para confirmar antes de guardar)."""
    return ok(CatalogoService(db).resumen_cups(id_))


@router.post("/medicamentos", dependencies=[Depends(require_permiso(MOD, "crear"))])
def crear_medicamento(body: MedicamentoIn, claims: dict = Depends(get_current_claims), db: Session = Depends(get_db)):
    return ok(CatalogoService(db).guardar_medicamento(None, body.model_dump(), int(claims["sub"])), "Medicamento creado.")


@router.put("/medicamentos/{id_}", dependencies=[Depends(require_permiso(MOD, "editar"))])
def editar_medicamento(id_: int, body: MedicamentoIn, claims: dict = Depends(get_current_claims), db: Session = Depends(get_db)):
    return ok(CatalogoService(db).guardar_medicamento(id_, body.model_dump(), int(claims["sub"])), "Medicamento actualizado.")


# ── Eliminar (lógico si está en uso) ──
@router.delete("/{tipo}/{id_}", dependencies=[Depends(require_permiso(MOD, "eliminar"))])
def eliminar(tipo: str, id_: int, claims: dict = Depends(get_current_claims), db: Session = Depends(get_db)):
    data = CatalogoService(db).eliminar(tipo, id_, int(claims["sub"]))
    return ok(data, data["mensaje"])


# ── Búsqueda CUPS / CUM para los selectores del formulario ──
@router.get("/cups", dependencies=[Depends(require_permiso(MOD, "ver"))])
def buscar_cups(q: str = "", db: Session = Depends(get_db)):
    return ok(CatalogoRepository(db).buscar_cups(q) if len(q) >= 2 else [])


@router.get("/cum", dependencies=[Depends(require_permiso(MOD, "ver"))])
def buscar_cum(q: str = "", db: Session = Depends(get_db)):
    return ok(CatalogoRepository(db).buscar_cum(q) if len(q) >= 2 else [])
