"""Endpoint de indicadores del dashboard NT-RCCVM."""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.core.deps import require_permiso
from app.core.responses import ok
from app.services.dashboard_service import DashboardService

router = APIRouter(prefix="/api/dashboard", tags=["Dashboard"])


@router.get("", dependencies=[Depends(require_permiso("dashboard", "ver"))])
def resumen(db: Session = Depends(get_db)):
    return ok(DashboardService(db).resumen(), "Indicadores del dashboard.")
