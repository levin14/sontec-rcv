"""Seguridad: verificación de contraseñas bcrypt y manejo de JWT."""
from datetime import datetime, timedelta, timezone

from jose import JWTError, jwt
from passlib.context import CryptContext

from app.core.config import settings

# bcrypt: compatible con los hashes $2a$/$2b$/$2y$ ya existentes en la BD.
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


def verificar_password(plano: str, hashed: str) -> bool:
    """Compara una contraseña en texto plano contra su hash bcrypt."""
    try:
        return pwd_context.verify(plano, hashed)
    except Exception:
        return False


def crear_token(datos: dict) -> str:
    """Emite un JWT firmado con expiración configurable."""
    to_encode = datos.copy()
    exp = datetime.now(timezone.utc) + timedelta(hours=settings.JWT_EXPIRA_HORAS)
    to_encode.update({"exp": exp})
    return jwt.encode(to_encode, settings.JWT_SECRET, algorithm=settings.JWT_ALG)


def decodificar_token(token: str) -> dict | None:
    """Valida y decodifica un JWT; devuelve los claims o None si es inválido."""
    try:
        return jwt.decode(token, settings.JWT_SECRET, algorithms=[settings.JWT_ALG])
    except JWTError:
        return None
