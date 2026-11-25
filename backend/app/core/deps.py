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


def require_permiso(modulo: str, accion: str = "ver", tambien: tuple[str, ...] = ()):
    """Fábrica de dependencia RBAC: verifica permiso del rol sobre el módulo.

    `tambien`: otros módulos que también habilitan la acción (basta con uno).
    Ej.: ver el detalle de una NT se permite con nt_cv o con concertacion.

    Uso:
        @router.get("/nt", dependencies=[Depends(require_permiso("nt_cv", "ver"))])
    """
    def _dep(claims: dict = Depends(get_current_claims), db: Session = Depends(get_db)):
        repo = UsuarioRepository(db)
        # Se usa el rol y el estado ACTUALES del usuario (no los del token): así,
        # desactivar a un usuario o cambiarle el rol aplica de inmediato, sin
        # esperar a que su sesión expire.
        u = repo.por_id(int(claims.get("sub", 0) or 0))
        if u is None:
            raise ErrorNegocio("Usuario inactivo o inexistente. Inicie sesión nuevamente.", 401)
        id_rol = int(u.id_rol)
        if not any(repo.puede(id_rol, m, accion) for m in (modulo, *tambien)):
            raise ErrorNegocio(
                f"No tiene permiso para '{accion}' en el módulo '{modulo}'.", 403
            )
        return claims
    return _dep
