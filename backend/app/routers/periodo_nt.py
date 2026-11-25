"""Endpoints de «Fijar período NT» (año con el que se genera el Código NT).

  GET /api/periodo-nt  → año fijado, rango, próximo código. Lo puede consultar quien administra
                         el período (periodo_nt) o quien genera NT (nt_cv), para el aviso en Generar NT.
  PUT /api/periodo-nt  → fija el año (2026–2035). Solo con permiso «editar» en periodo_nt.
"""
from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.deps import get_current_claims, require_permiso
from app.core.responses import ok
from app.db.session import get_db
from app.services.periodo_nt_service import PeriodoNTService

router = APIRouter(prefix="/api/periodo-nt", tags=["Fijar período NT"])


class PeriodoIn(BaseModel):
    anio: int


@router.get("", dependencies=[Depends(require_permiso("periodo_nt", "ver", tambien=("nt_cv",)))])
def obtener(db: Session = Depends(get_db)):
    data = PeriodoNTService(db).estado()
    return ok(data, f"Período NT fijado: {data['anio']}.")


@router.put("", dependencies=[Depends(require_permiso("periodo_nt", "editar"))])
def fijar(body: PeriodoIn, claims: dict = Depends(get_current_claims), db: Session = Depends(get_db)):
    data = PeriodoNTService(db).fijar(body.anio, int(claims["sub"]))
    return ok(data, f"Período NT fijado en {data['anio']}: los nuevos códigos serán {data['proximo_codigo'][:11]}xxxx.")
