"""Lógica de negocio de autenticación."""
from sqlalchemy.orm import Session

from app.core.security import verificar_password, crear_token
from app.core.responses import ErrorNegocio
from app.repositories.usuario_repository import UsuarioRepository
from app.models.seguridad import Usuario


class AuthService:
    def __init__(self, db: Session):
        self.db = db
        self.usuarios = UsuarioRepository(db)

    def login(self, nombre_usuario: str, password: str) -> dict:
        """Valida credenciales contra los hashes bcrypt existentes y emite JWT."""
        u = self.usuarios.por_nombre_usuario(nombre_usuario)
        if u is None or not verificar_password(password, u.password_hash):
            raise ErrorNegocio("Usuario o contraseña incorrectos.", 401)

        self.usuarios.marcar_acceso(u)
        token = crear_token({"sub": str(u.id), "rol": u.id_rol, "tipo": u.tipo_usuario})
        destino = "/prestador" if u.tipo_usuario == "IPS" else "/dashboard"
        return {"usuario": self._publico(u), "token": token, "destino": destino}

    def usuario_en_sesion(self, id_usuario: int) -> dict:
        u = self.usuarios.por_id(id_usuario)
        if u is None:
            raise ErrorNegocio("Usuario no encontrado.", 404)
        return self._publico(u)

    @staticmethod
    def _publico(u: Usuario) -> dict:
        """Proyección pública del usuario (sin password_hash)."""
        return {
            "id": u.id,
            "nombre_usuario": u.nombre_usuario,
            "nombre": u.nombre,
            "apellido": u.apellido,
            "email": u.email,
            "id_rol": u.id_rol,
            "rol_nombre": u.rol.nombre if u.rol else None,
            "tipo_usuario": u.tipo_usuario,
            "id_prestador": u.id_prestador,
            "cargo": u.cargo,
        }
