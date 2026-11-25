"""Endpoints de autenticación."""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.core.deps import get_current_claims
from app.core.responses import ok
from app.services.auth_service import AuthService
from app.schemas.auth import LoginIn, CambiarPasswordIn

router = APIRouter(prefix="/api/auth", tags=["Autenticación"])


@router.post("/login", summary="Login por nombre_usuario y contraseña")
def login(body: LoginIn, db: Session = Depends(get_db)):
    data = AuthService(db).login(body.nombre_usuario.strip(), body.password)
    return ok(data, "Autenticación exitosa.")


@router.post("/cambiar-password", summary="Cambiar la contraseña del usuario en sesión")
def cambiar_password(body: CambiarPasswordIn, claims: dict = Depends(get_current_claims),
                     db: Session = Depends(get_db)):
    # Solo el propio usuario (el id sale del token, no del cuerpo de la petición)
    AuthService(db).cambiar_password(int(claims["sub"]), body.actual, body.nueva)
    return ok(None, "Contraseña actualizada.")


@router.get("/me", summary="Usuario autenticado en sesión")
def me(claims: dict = Depends(get_current_claims), db: Session = Depends(get_db)):
    usuario = AuthService(db).usuario_en_sesion(int(claims["sub"]))
    return ok(usuario, "Sesión válida.")
