"""Dependencias de FastAPI: usuario autenticado y autorización RBAC."""
from fastapi import Depends, Header
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.core.security import decodificar_token
from app.core.responses import ErrorNegocio
from app.repositories.usuario_repository import UsuarioRepository


def get_current_claims(authorization: str = Header(default="")) -> dict:
    """Extrae y valida el JWT del header Authorization: Bearer <token>."""
    if not authorization.lower().startswith("bearer "):
        raise ErrorNegocio("Token no proporcionado.", 401)
    token = authorization.split(" ", 1)[1].strip()
    claims = decodificar_token(token)
    if claims is None:
        raise ErrorNegocio("Token inválido o expirado.", 401)
    return claims


def require_permiso(modulo: str, accion: str = "ver"):
    """Fábrica de dependencia RBAC: verifica permiso del rol sobre el módulo.

    Uso en una ruta de fases siguientes:
        @router.get("/nt", dependencies=[Depends(require_permiso("nt_cv", "ver"))])
    """
    def _dep(claims: dict = Depends(get_current_claims), db: Session = Depends(get_db)):
        id_rol = int(claims.get("rol", 0))
        if not UsuarioRepository(db).puede(id_rol, modulo, accion):
            raise ErrorNegocio(
                f"No tiene permiso para '{accion}' en el módulo '{modulo}'.", 403
            )
        return claims
    return _dep
