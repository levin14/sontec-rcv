"""Lógica de negocio de autenticación."""
import re

from sqlalchemy.orm import Session

from app.core.security import verificar_password, crear_token, pwd_context
from app.core.responses import ErrorNegocio
from app.services import auditoria_service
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
        # El destino lo resuelve el frontend según los permisos del usuario
        destino = "/prestador" if u.tipo_usuario == "IPS" else "/"
        return {"usuario": self._publico(u), "token": token, "destino": destino}

    def cambiar_password(self, id_usuario: int, actual: str, nueva: str) -> None:
        """Cambia la contraseña del PROPIO usuario: exige la contraseña actual y aplica
        las mismas reglas que al crear usuarios (8+ caracteres, una mayúscula y un número)."""
        u = self.usuarios.por_id(id_usuario)
        if u is None:
            raise ErrorNegocio("Usuario no encontrado.", 404)
        if not verificar_password(actual or "", u.password_hash):
            raise ErrorNegocio("La contraseña actual no es correcta.", 400)
        nueva = nueva or ""
        errores = []
        if len(nueva) < 8: errores.append("al menos 8 caracteres")
        if not re.search(r"[A-Z]", nueva): errores.append("una mayúscula")
        if not re.search(r"[0-9]", nueva): errores.append("un número")
        if errores:
            lista = ", ".join(errores[:-1]) + " y " + errores[-1] if len(errores) > 1 else errores[0]
            raise ErrorNegocio(f"La nueva contraseña debe tener {lista}.", 422)
        if verificar_password(nueva, u.password_hash):
            raise ErrorNegocio("La nueva contraseña debe ser distinta de la actual.", 422)
        u.password_hash = pwd_context.hash(nueva)
        # Auditoría sin guardar ninguna contraseña (ni el hash)
        auditoria_service.registrar(self.db, id_usuario, "usuarios", id_usuario, "CAMBIO_PASSWORD",
                                    despues={"nombre_usuario": u.nombre_usuario})
        self.db.commit()

    def usuario_en_sesion(self, id_usuario: int) -> dict:
        u = self.usuarios.por_id(id_usuario)
        if u is None:
            raise ErrorNegocio("Usuario no encontrado.", 404)
        return self._publico(u)

    def _publico(self, u: Usuario) -> dict:
        """Proyección pública del usuario (sin password_hash) + sus permisos
        efectivos por módulo, para que el frontend muestre solo lo permitido."""
        return {
            "permisos": self.usuarios.permisos_de(u.id_rol),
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
