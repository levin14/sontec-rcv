"""Endpoints de la Nota Técnica NT-RCV (listado, detalle, generar, actualizar)."""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.core.deps import require_permiso, get_current_claims
from app.core.responses import ok
from app.repositories.nota_tecnica_repository import NotaTecnicaRepository
from app.repositories.poblacion_repository import PoblacionRepository
from app.services.nota_tecnica_service import NotaTecnicaService
from app.schemas.nota_tecnica import GenerarIn, ActualizarIn, PreviewIn

router = APIRouter(prefix="/api/notas", tags=["Notas Técnicas"])


@router.get("", dependencies=[Depends(require_permiso("nt_cv", "ver"))])
def listar(codigo: str | None = None, estado: str | None = None,
           depto: str | None = None, mun: str | None = None, db: Session = Depends(get_db)):
    f = {"codigo": codigo, "estado": estado, "depto": depto, "mun": mun}
    return ok(NotaTecnicaRepository(db).listar(f), "Listado de NT-RCV.")


@router.get("/{id_nt}", dependencies=[Depends(require_permiso("nt_cv", "ver"))])
def detalle(id_nt: int, db: Session = Depends(get_db)):
    nt = NotaTecnicaRepository(db).por_id_detalle(id_nt)
    if not nt:
        return ok(None, "NT no encontrada.", 404)
    return ok(nt, "Detalle de NT.")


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
        medicamentos_edit=[m.model_dump() for m in body.medicamentos],
        modalidad_pago=body.modalidad_pago)
    return ok(data, f"Nota técnica {data['codigo_nt']} generada.")


@router.post("/{id_nt}/actualizar", dependencies=[Depends(require_permiso("nt_cv", "editar"))])
def actualizar(id_nt: int, body: ActualizarIn,
               claims: dict = Depends(get_current_claims), db: Session = Depends(get_db)):
    data = NotaTecnicaService(db).actualizar(id_nt, int(claims["sub"]), body.confirmar)
    return ok(data, "Actualización de población procesada.")
