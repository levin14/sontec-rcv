"""Bitácora de auditoría mapeada a la tabla existente."""
from sqlalchemy import Column, BigInteger, Integer, String, DateTime
from sqlalchemy.dialects.postgresql import JSONB
from app.db.session import Base


class AuditoriaLog(Base):
    __tablename__ = "auditoria_log"
    id = Column(BigInteger, primary_key=True)
    id_usuario = Column(Integer)
    tabla = Column(String(64), nullable=False)
    id_registro = Column(BigInteger)
    accion = Column(String(40), nullable=False)
    antes = Column(JSONB)
    despues = Column(JSONB)
    ip_usuario = Column(String(45))
    created_at = Column(DateTime)
