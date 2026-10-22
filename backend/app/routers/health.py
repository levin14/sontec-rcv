"""Healthcheck y verificación de lectura de datos reales de la BD existente."""
from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.core.responses import ok, fail
from app.models.seguridad import Rol

router = APIRouter(prefix="/api", tags=["Sistema"])


@router.get("/health", summary="Estado de la API")
def health():
    return ok({"status": "up"}, "API operativa.")


@router.get("/health/db", summary="Verifica conexión a la BD y lee roles reales")
def health_db(db: Session = Depends(get_db)):
    """Confirma que la conexión a la BD EXISTENTE funciona leyendo los roles."""
    try:
        roles = db.execute(select(Rol)).scalars().all()
        data = [{"id": r.id, "nombre": r.nombre} for r in roles]
        return ok({"total_roles": len(data), "roles": data},
                  "Conexión a la BD existente verificada.")
    except Exception as e:  # noqa: BLE001
        return fail(f"No se pudo leer de la BD: {e}", 500)
