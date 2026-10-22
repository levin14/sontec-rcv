"""Endpoints de autenticación."""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.core.deps import get_current_claims
from app.core.responses import ok
from app.services.auth_service import AuthService
from app.schemas.auth import LoginIn

router = APIRouter(prefix="/api/auth", tags=["Autenticación"])


@router.post("/login", summary="Login por nombre_usuario y contraseña")
def login(body: LoginIn, db: Session = Depends(get_db)):
    data = AuthService(db).login(body.nombre_usuario.strip(), body.password)
    return ok(data, "Autenticación exitosa.")


@router.get("/me", summary="Usuario autenticado en sesión")
def me(claims: dict = Depends(get_current_claims), db: Session = Depends(get_db)):
    usuario = AuthService(db).usuario_en_sesion(int(claims["sub"]))
    return ok(usuario, "Sesión válida.")
