"""Endpoints del submódulo «NT Evaluadas»: CONSULTA (solo lectura) de las NT ya evaluadas.

Permiso: módulo nt_evaluadas, acción «ver» (rol Supervisión + Administrador). Ningún endpoint
modifica datos; la evaluación se REALIZA en el submódulo «Evaluación NT» (/api/evaluacion-nt).
"""
import io

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.core.deps import require_permiso
from app.core.responses import ok
from app.db.session import get_db
from app.services.nt_evaluadas_service import NtEvaluadasService

router = APIRouter(prefix="/api/nt-evaluadas", tags=["NT Evaluadas"])
MOD = "nt_evaluadas"


@router.get("/notas", dependencies=[Depends(require_permiso(MOD, "ver"))])
def listar(anio: int | None = None, depto: str | None = None, mun: str | None = None,
           q: str | None = None, resultado: str | None = None, db: Session = Depends(get_db)):
    """NT «Evaluadas» con resultado, fecha de evaluación y evaluador.
    anio: año de la NT (código NT) · depto/mun: del prestador · q: código NT o prestador ·
    resultado: verde (Cumple) | amarillo (Parcial) | rojo (No cumple)."""
    return ok(NtEvaluadasService(db).listar(anio, depto, mun, q, resultado), "Notas técnicas evaluadas.")


@router.get("/evaluaciones/{id_eval}", dependencies=[Depends(require_permiso(MOD, "ver"))])
def detalle(id_eval: int, db: Session = Depends(get_db)):
    """Detalle de una evaluación (solo lectura) de una NT «Evaluada»."""
    return ok(NtEvaluadasService(db).detalle(id_eval), "Evaluación (solo lectura).")


@router.get("/evaluaciones/{id_eval}/diagnostico", dependencies=[Depends(require_permiso(MOD, "ver"))])
def diagnostico(id_eval: int, id_detalle: int, mes: str, db: Session = Depends(get_db)):
    """Diagnóstico (solo lectura) de una actividad: en qué filtro se pierden sus registros RIPS."""
    return ok(NtEvaluadasService(db).diagnostico(id_eval, id_detalle, mes), "Diagnóstico.")


@router.get("/evaluaciones/{id_eval}/excel", dependencies=[Depends(require_permiso(MOD, "ver"))])
def excel(id_eval: int, db: Session = Depends(get_db)):
    data, nombre = NtEvaluadasService(db).excel(id_eval)
    return StreamingResponse(io.BytesIO(data),
                             media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                             headers={"Content-Disposition": f'attachment; filename="{nombre}"'})
