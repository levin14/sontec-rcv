"""Endpoints de gestión de catálogos de tecnologías (servicios/medicamentos) y «Actualizar tarifas»."""
import io

from fastapi import APIRouter, Body, Depends, File, Form, UploadFile
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.core.deps import require_permiso, get_current_claims
from app.core.responses import ok, linea_ndjson
from app.services import geo_catalogo
from app.services.catalogo_service import CatalogoService
from app.services.tarifas_service import ANIO_TARIFA_DEFECTO, TarifasService, TIPOS as TIPOS_TARIFA
from app.repositories.catalogo_repository import CatalogoRepository

XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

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


# ── Actualizar tarifas (pestaña de Modificar Tecnologías): VALOR UNITARIO por CUPS / COSTO UNITARIO por CUMS
#    de las NT ya generadas, desde un Excel. Solo con permiso de edición del módulo. ──
@router.get("/tarifas/plantilla", dependencies=[Depends(require_permiso(MOD, "editar"))])
def plantilla_tarifas(tipo: str = "cups"):
    """plantilla_tarifas_cups.xlsx / plantilla_tarifas_cums.xlsx (hoja y columnas exactas)."""
    tipo = TarifasService.validar_tipo(tipo)
    return StreamingResponse(io.BytesIO(TarifasService.plantilla_bytes(tipo)), media_type=XLSX,
                             headers={"Content-Disposition": f'attachment; filename="{TIPOS_TARIFA[tipo]["archivo"]}"'})


@router.post("/tarifas/procesar", dependencies=[Depends(require_permiso(MOD, "editar"))])
async def procesar_tarifas(tipo: str = Form(...), anio: int = Form(...), modo: str = Form("validar"),
                           anio_tarifa: int = Form(ANIO_TARIFA_DEFECTO),
                           archivo: UploadFile = File(...), claims: dict = Depends(get_current_claims),
                           db: Session = Depends(get_db)):
    """Valida (modo=validar: estructura → datos → cruce y resumen, sin guardar nada) o aplica (modo=aplicar:
    valida de nuevo y, sin errores, actualiza las NT en una sola transacción).
    anio: vigencia de las NT (año del Código NT). anio_tarifa: año de las tarifas (referencia, no filtra).
    Responde en streaming NDJSON, como la Carga de Bases: líneas { success, data, message, code } con
    data.tipo = 'progreso' y, al final, data.tipo = 'resultado'. Tipo, año y modo se validan antes (422)."""
    servicio = TarifasService(db)
    tipo, anio = servicio.validar_tipo(tipo), servicio.validar_anio(anio)
    anio_tarifa = servicio.validar_anio_tarifa(anio_tarifa)
    aplicar = (modo or "").strip().lower() == "aplicar"
    contenido = await archivo.read()
    nombre, actor = archivo.filename, int(claims["sub"])

    def eventos():
        try:
            for ev in servicio.procesar(tipo, anio, nombre, contenido, actor, aplicar, anio_tarifa):
                mensaje = ev["mensaje"] if ev["tipo"] == "progreso" else TarifasService.mensaje_resultado(ev)
                yield linea_ndjson(ev, mensaje)
        except Exception as ex:   # error inesperado: no se cambió nada
            db.rollback()
            yield linea_ndjson(None, f"Error interno; no se aplicó ninguna tarifa. Detalle: {ex}",
                               success=False, code=500)
        finally:
            db.close()            # FastAPI cierra get_db antes de enviar el cuerpo (ver /admin/cargas/procesar)

    return StreamingResponse(eventos(), media_type="application/x-ndjson",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@router.post("/tarifas/resultado-excel", dependencies=[Depends(require_permiso(MOD, "editar"))])
def resultado_tarifas_excel(resultado: dict = Body(...)):
    """«Descargar resultado (Excel)»: el resultado que muestra la pantalla, una hoja por sección."""
    nombre = f"resultado_{resultado.get('tipo_tarifa') or 'tarifas'}_{resultado.get('anio') or ''}.xlsx"
    return StreamingResponse(io.BytesIO(TarifasService.resultado_excel_bytes(resultado)), media_type=XLSX,
                             headers={"Content-Disposition": f'attachment; filename="{nombre}"'})
