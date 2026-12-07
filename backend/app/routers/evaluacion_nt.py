"""Endpoints del submódulo «Evaluación NT»: REALIZAR la evaluación (programado de la NT vs
ejecutado según RIPS) de las NT «En evaluación». Rol: Evaluación (+ Administrador).
Las NT ya «Evaluadas» se consultan en el submódulo «NT Evaluadas» (routers/nt_evaluadas.py).

Permisos (módulo evaluacion_nt):
  ver    → listar NT pendientes, ver una evaluación, diagnóstico y exportar a Excel
  crear  → calcular (cargar RIPS y generar/recalcular el borrador)
  editar → guardar observaciones, cerrar la evaluación y finalizar (NT → «Evaluada», auditado)
"""
import io
from datetime import date

from fastapi import APIRouter, Depends, File, Form, UploadFile
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.deps import get_current_claims, require_permiso
from app.core.responses import ErrorNegocio, ok
from app.db.session import get_db
from app.services.evaluacion_service import EvaluacionService

router = APIRouter(prefix="/api/evaluacion-nt", tags=["Evaluación de Nota Técnica"])
MOD = "evaluacion_nt"


class GuardarIn(BaseModel):
    observaciones: str | None = None
    # {id_detalle: observación} — observaciones por actividad
    observaciones_actividad: dict[int, str | None] = {}


def _fecha(s: str | None) -> date | None:
    if not s:
        return None
    try:
        return date.fromisoformat(s)
    except ValueError:
        raise ErrorNegocio(f"Fecha inválida: {s} (use AAAA-MM-DD).", 422)


@router.get("/notas", dependencies=[Depends(require_permiso(MOD, "ver"))])
def notas(anio: int | None = None, estado: str | None = None, depto: str | None = None,
          mun: str | None = None, db: Session = Depends(get_db)):
    """NT contratadas que se pueden evaluar, con el resumen de sus evaluaciones.
    anio (opcional): año de la NT según su código; sin anio = todos los años.
    estado (opcional): EN_EVALUACION | EVALUADA (lista canónica); sin estado = ambos."""
    # depto / mun: departamento y municipio del prestador (catálogo único, comparación normalizada)
    return ok(EvaluacionService(db).notas(anio, estado, depto, mun), "Notas técnicas a evaluar.")


@router.post("/notas/{id_nt}/finalizar", dependencies=[Depends(require_permiso(MOD, "editar"))])
def finalizar(id_nt: int, claims: dict = Depends(get_current_claims), db: Session = Depends(get_db)):
    """Ciclo ③: la NT pasa de «En evaluación» a «Evaluada» (requiere evaluaciones cerradas)."""
    data = EvaluacionService(db).finalizar_nt(id_nt, int(claims["sub"]))
    return ok(data, f"NT {data['codigo_nt']} evaluada: el ciclo de la nota técnica quedó completo.")


@router.post("/calcular", dependencies=[Depends(require_permiso(MOD, "crear"))])
async def calcular(id_nt: int = Form(...), anio: int = Form(...), trimestre: int = Form(...),
                   meses: str = Form(...), desde: str | None = Form(None), hasta: str | None = Form(None),
                   archivo: UploadFile = File(...),
                   claims: dict = Depends(get_current_claims), db: Session = Depends(get_db)):
    """Carga el Excel de RIPS, calcula EJECUTADO y deja la evaluación del periodo en BORRADOR.
    `meses`: nombres separados por coma (ej. 'ABRIL,MAYO,JUNIO')."""
    contenido = await archivo.read()
    data = EvaluacionService(db).calcular(
        id_nt, anio, trimestre, [m.strip() for m in meses.split(",") if m.strip()],
        _fecha(desde), _fecha(hasta), archivo.filename, contenido, int(claims["sub"]))
    return ok(data, f"Evaluación calculada: {data['total_rips']} registro(s) RIPS, "
                    f"cumplimiento {data['cumplimiento'] if data['cumplimiento'] is not None else '—'} %.")


@router.get("/{id_eval}", dependencies=[Depends(require_permiso(MOD, "ver"))])
def obtener(id_eval: int, db: Session = Depends(get_db)):
    # Solo evaluaciones de NT «En evaluación»; las de NT «Evaluadas» → submódulo NT Evaluadas (403)
    svc = EvaluacionService(db); svc.exigir_submodulo(id_eval, "evaluar")
    return ok(svc.obtener(id_eval), "Evaluación.")


@router.put("/{id_eval}", dependencies=[Depends(require_permiso(MOD, "editar"))])
def guardar(id_eval: int, body: GuardarIn, claims: dict = Depends(get_current_claims), db: Session = Depends(get_db)):
    data = EvaluacionService(db).guardar(id_eval, body.observaciones, body.observaciones_actividad, int(claims["sub"]))
    return ok(data, "Evaluación guardada.")


@router.post("/{id_eval}/cerrar", dependencies=[Depends(require_permiso(MOD, "editar"))])
def cerrar(id_eval: int, claims: dict = Depends(get_current_claims), db: Session = Depends(get_db)):
    return ok(EvaluacionService(db).cerrar(id_eval, int(claims["sub"])), "Evaluación cerrada.")


@router.get("/{id_eval}/diagnostico", dependencies=[Depends(require_permiso(MOD, "ver"))])
def diagnostico(id_eval: int, id_detalle: int, mes: str, db: Session = Depends(get_db)):
    """En qué filtro se pierden los registros RIPS de una actividad (pestaña Diagnóstico)."""
    svc = EvaluacionService(db); svc.exigir_submodulo(id_eval, "evaluar")
    return ok(svc.diagnosticar(id_eval, id_detalle, mes), "Diagnóstico.")


@router.get("/{id_eval}/excel", dependencies=[Depends(require_permiso(MOD, "ver"))])
def excel(id_eval: int, db: Session = Depends(get_db)):
    svc = EvaluacionService(db); svc.exigir_submodulo(id_eval, "evaluar")
    data, nombre = svc.exportar_excel(id_eval)
    return StreamingResponse(io.BytesIO(data),
                             media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                             headers={"Content-Disposition": f'attachment; filename="{nombre}"'})
