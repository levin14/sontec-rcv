"""Acceso a datos de usuarios, roles y permisos (RBAC)."""
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.seguridad import Usuario, Permiso, Modulo


class UsuarioRepository:
    def __init__(self, db: Session):
        self.db = db

    def por_nombre_usuario(self, nombre_usuario: str) -> Usuario | None:
        """Busca un usuario activo por nombre_usuario (insensible a mayúsculas)."""
        stmt = select(Usuario).where(
            func.lower(Usuario.nombre_usuario) == nombre_usuario.lower(),
            Usuario.activo.is_(True),
        )
        return self.db.execute(stmt).scalar_one_or_none()

    def por_id(self, id_usuario: int) -> Usuario | None:
        stmt = select(Usuario).where(Usuario.id == id_usuario, Usuario.activo.is_(True))
        return self.db.execute(stmt).scalar_one_or_none()

    def marcar_acceso(self, usuario: Usuario) -> None:
        """Actualiza último acceso y resetea intentos fallidos."""
        usuario.ultimo_acceso = func.now()
        usuario.intentos_fallidos = 0
        usuario.bloqueado_hasta = None
        self.db.commit()

    def puede(self, id_rol: int, modulo_codigo: str, accion: str = "ver") -> bool:
        """Replica puede(): el rol 1 (Administrador) puede todo; el resto
        según la fila de permisos para (rol, módulo)."""
        if id_rol == 1:
            return True
        if accion not in ("ver", "crear", "editar", "eliminar"):
            return False
        stmt = (
            select(getattr(Permiso, accion))
            .join(Modulo, Modulo.id == Permiso.id_modulo)
            .where(Permiso.id_rol == id_rol, Modulo.codigo == modulo_codigo)
        )
        valor = self.db.execute(stmt).scalar_one_or_none()
        return bool(valor)
