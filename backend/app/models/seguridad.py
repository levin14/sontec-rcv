"""Modelos de seguridad/RBAC mapeados a tablas EXISTENTES:
roles, modulos, permisos, usuarios."""
from sqlalchemy import (
    Column, Integer, SmallInteger, String, Boolean, DateTime, ForeignKey
)
from sqlalchemy.orm import relationship

from app.db.session import Base


class Rol(Base):
    __tablename__ = "roles"

    id = Column(Integer, primary_key=True)
    nombre = Column(String(60), nullable=False)
    descripcion = Column(String(250))
    activo = Column(Boolean, default=True)

    permisos = relationship("Permiso", back_populates="rol")
    usuarios = relationship("Usuario", back_populates="rol")


class Modulo(Base):
    __tablename__ = "modulos"

    id = Column(Integer, primary_key=True)
    codigo = Column(String(40), nullable=False, unique=True)
    nombre = Column(String(120), nullable=False)
    icono = Column(String(40))
    activo = Column(Boolean, default=True)


class Permiso(Base):
    __tablename__ = "permisos"

    id = Column(Integer, primary_key=True)
    id_rol = Column(Integer, ForeignKey("roles.id"), nullable=False)
    id_modulo = Column(Integer, ForeignKey("modulos.id"), nullable=False)
    ver = Column(Boolean, default=False)
    crear = Column(Boolean, default=False)
    editar = Column(Boolean, default=False)
    eliminar = Column(Boolean, default=False)

    rol = relationship("Rol", back_populates="permisos")
    modulo = relationship("Modulo")


class Usuario(Base):
    __tablename__ = "usuarios"

    id = Column(Integer, primary_key=True)
    id_rol = Column(Integer, ForeignKey("roles.id"), nullable=False)
    tipo_usuario = Column(String(3), nullable=False, default="EPS")  # EPS | IPS
    id_prestador = Column(Integer, ForeignKey("prestadores.id"))
    nombre_usuario = Column(String(50), nullable=False, unique=True)
    nombre = Column(String(100), nullable=False)
    apellido = Column(String(100), nullable=False)
    email = Column(String(150), nullable=False)
    password_hash = Column(String(255), nullable=False)  # bcrypt
    cargo = Column(String(120))
    telefono = Column(String(40))
    activo = Column(Boolean, default=True)
    intentos_fallidos = Column(SmallInteger, default=0)
    bloqueado_hasta = Column(DateTime)
    ultimo_acceso = Column(DateTime)

    rol = relationship("Rol", back_populates="usuarios")
    prestador = relationship("Prestador", back_populates="usuarios")
