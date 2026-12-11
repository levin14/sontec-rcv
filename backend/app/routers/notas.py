"""Endpoints de la Nota Técnica NT-RCCVM (listado, detalle, generar, actualizar)."""
from fastapi import APIRouter, Depends
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.core import ciclo_nt
from app.core.deps import require_permiso, get_current_claims
from app.core.responses import ok
from app.repositories.nota_tecnica_repository import NotaTecnicaRepository
from app.repositories.poblacion_repository import PoblacionRepository
from app.services.nota_tecnica_service import NotaTecnicaService
from app.services.plantilla_nt_service import listar_plantillas, ruta_plantilla, tipo_mime
from app.schemas.nota_tecnica import GenerarIn, ActualizarIn, PreviewIn

router = APIRouter(prefix="/api/notas", tags=["Notas Técnicas"])


@router.get("", dependencies=[Depends(require_permiso("nt_cv", "ver"))])
def listar(codigo: str | None = None, estado: str | None = None,
           depto: str | None = None, mun: str | None = None,
           anio: int | None = None, db: Session = Depends(get_db)):
    # estado: valor real de la lista canónica (ciclo_nt.ESTADOS_FILTRO["notas"]); vacío = todos
    f = {"codigo": codigo, "estado": ciclo_nt.estado_filtro(estado, "notas"),
         "depto": depto, "mun": mun, "anio": anio}
    return ok(NotaTecnicaRepository(db).listar(f), "Listado de NT-RCCVM.")


@router.get("/prestadores", dependencies=[Depends(require_permiso("nt_cv", "ver"))])
def prestadores_con_conteo(db: Session = Depends(get_db)):
    """Tabla de todos los prestadores (todas sus columnas) + número de NT creadas
    por cada uno. Alimenta el nuevo flujo de creación de NT por prestador."""
    return ok(NotaTecnicaRepository(db).prestadores_con_conteo(), "Prestadores con conteo de NT.")


@router.get("/prestadores/{id_prestador}/notas", dependencies=[Depends(require_permiso("nt_cv", "ver"))])
def notas_de_prestador(id_prestador: int, anio: int | None = None, db: Session = Depends(get_db)):
    """NT de un prestador. Sin 'anio' → VIGENTES (cobertura activa: periodo_fin >= hoy
    y estado no terminal). Con 'anio' → histórico de ese año. Devuelve además los años
    disponibles para el filtro."""
    repo = NotaTecnicaRepository(db)
    data = {
        "vigencia": "vigentes" if not anio else f"anio:{anio}",
        "criterio_vigencia": "Vigente = período de cobertura activo (periodo_fin >= hoy) y estado no LIQUIDADA/ANULADA.",
        "anios": repo.anios_nt_prestador(id_prestador),
        "notas": repo.notas_de_prestador(id_prestador, anio),
    }
    return ok(data, "Notas técnicas del prestador.")


# Deben declararse ANTES de "/{id_nt}" para que "plantillas" no se tome como id.
@router.get("/plantillas", dependencies=[Depends(require_permiso("plantillas_nt", "ver"))])
def listar_plantillas_nt():
    """Plantillas Excel de NT disponibles, con su fecha de última modificación."""
    return ok(listar_plantillas(), "Plantillas de nota técnica.")


@router.get("/plantillas/{nombre}", dependencies=[Depends(require_permiso("plantillas_nt", "ver"))])
def descargar_plantilla_nt(nombre: str):
    """Descarga una plantilla Excel de NT por su nombre de archivo."""
    ruta = ruta_plantilla(nombre)
    return FileResponse(ruta, filename=ruta.name, media_type=tipo_mime(ruta))


# Ver una NT: también lo puede hacer quien tiene Concertación (botón "Revisar" de su bandeja)
@router.get("/{id_nt}", dependencies=[Depends(require_permiso("nt_cv", "ver", tambien=("concertacion",)))])
def detalle(id_nt: int, db: Session = Depends(get_db)):
    nt = NotaTecnicaRepository(db).por_id_detalle(id_nt)
    if not nt:
        return ok(None, "NT no encontrada.", 404)
    return ok(nt, "Detalle de NT.")


# Observaciones de las devoluciones hechas desde Concertación (solo lectura, para Notas Técnicas RCV)
@router.get("/{id_nt}/devoluciones", dependencies=[Depends(require_permiso("nt_cv", "ver"))])
def devoluciones(id_nt: int, db: Session = Depends(get_db)):
    """Historial de devoluciones de la NT: observaciones, usuario y fecha (la más reciente primero)."""
    return ok(NotaTecnicaRepository(db).devoluciones(id_nt), "Observaciones de devolución.")


@router.get("/prestador/{cod}", dependencies=[Depends(require_permiso("nt_cv", "ver"))])
def prestador_por_cod(cod: str, db: Session = Depends(get_db)):
    """Autocompletado del prestador desde la población (por código habilitación)."""
    return ok(PoblacionRepository(db).prestador_por_cod(cod))


@router.post("/preview", dependencies=[Depends(require_permiso("nt_cv", "crear"))])
def preview(body: PreviewIn, db: Session = Depends(get_db)):
    """Calcula los datos poblacionales del formulario SIN crear la NT (botón Generar NT)."""
    data = NotaTecnicaService(db).preview(body.filtros.model_dump(), body.periodo_meses)
    return ok(data, "Datos de población calculados.")


@router.post("/generar", dependencies=[Depends(require_permiso("nt_cv", "crear"))])
def generar(body: GenerarIn, claims: dict = Depends(get_current_claims), db: Session = Depends(get_db)):
    data = NotaTecnicaService(db).generar(
        body.filtros.model_dump(), body.periodo_meses, int(claims["sub"]),
        servicios_edit=[s.model_dump() for s in body.servicios],
        modalidad_pago=body.modalidad_pago)
    return ok(data, f"Nota técnica {data['codigo_nt']} generada.")


@router.post("/{id_nt}/actualizar", dependencies=[Depends(require_permiso("nt_cv", "editar"))])
def actualizar(id_nt: int, body: ActualizarIn,
               claims: dict = Depends(get_current_claims), db: Session = Depends(get_db)):
    data = NotaTecnicaService(db).actualizar(id_nt, int(claims["sub"]), body.confirmar)
    return ok(data, "Actualización de población procesada.")


@router.post("/{id_nt}/medicamentos/recalcular-poblacion", dependencies=[Depends(require_permiso("nt_cv", "editar"))])
def recalcular_poblacion_medicamentos(id_nt: int, claims: dict = Depends(get_current_claims),
                                      db: Session = Depends(get_db)):
    """Botón «Recalcular población y costo de medicamentos» (Editar NT, solo ① Proyección): vuelve a
    contar los registros de la Base de Medicamentos, toma el costo unitario del catálogo y recalcula
    costos y totales."""
    data = NotaTecnicaService(db).recalcular_poblacion_medicamentos(id_nt, int(claims["sub"]))
    return ok(data, "Población y costo de medicamentos recalculados.")


@router.post("/{id_nt}/servicios/actualizar-tarifas", dependencies=[Depends(require_permiso("nt_cv", "editar"))])
def actualizar_tarifas_catalogo(id_nt: int, claims: dict = Depends(get_current_claims),
                                db: Session = Depends(get_db)):
    """Botón «Actualizar valores unitarios del catálogo» (Editar NT, solo ① Proyección): el VALOR
    UNITARIO de cada servicio pasa a ser la tarifa actual del catálogo y se recalculan los totales."""
    data = NotaTecnicaService(db).actualizar_tarifas_catalogo(id_nt, int(claims["sub"]))
    return ok(data, f"Valores unitarios actualizados desde el catálogo ({data['filas_actualizadas']} fila(s)).")
