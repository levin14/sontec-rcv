"""Esquemas Pydantic de entrada/salida para autenticación."""
from pydantic import BaseModel


class LoginIn(BaseModel):
    nombre_usuario: str
    password: str


class CambiarPasswordIn(BaseModel):
    """Cambio de contraseña del propio usuario (menú de usuario)."""
    actual: str
    nueva: str


class UsuarioOut(BaseModel):
    id: int
    nombre_usuario: str
    nombre: str
    apellido: str
    email: str
    id_rol: int
    rol_nombre: str | None = None
    tipo_usuario: str
    id_prestador: int | None = None
    cargo: str | None = None

    model_config = {"from_attributes": True}


class LoginOut(BaseModel):
    usuario: UsuarioOut
    token: str
    destino: str
