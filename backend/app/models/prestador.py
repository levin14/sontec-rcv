"""Modelo de prestadores (IPS) mapeado a la tabla existente."""
from sqlalchemy import Column, Integer, String, Boolean
from sqlalchemy.orm import relationship

from app.db.session import Base


class Prestador(Base):
    __tablename__ = "prestadores"

    id = Column(Integer, primary_key=True)
    codigo_habilitacion = Column(String(25), nullable=False)
    nit = Column(String(20))
    razon_social = Column(String(250), nullable=False)
    nivel_atencion = Column(String(5))
    tipo = Column(String(40))
    departamento = Column(String(100))
    municipio = Column(String(100))
    # Código DANE del municipio: 5 dígitos como texto (conserva el cero). Nombre de los Excel de la NT (script 47)
    codigo_dane = Column(String(5))
    direccion = Column(String(200))
    telefono = Column(String(40))
    email = Column(String(120))
    representante_legal = Column(String(150))
    zona = Column(String(20))   # 'TODAS' | 'RURAL' | 'URBANA' (services/zona.py)
    # OBSOLETA (script 38): antes 'PLANTILLA 1/2/3'. Ya no se lee ni se escribe; se eliminará después.
    plantilla = Column(String(20))
    # Plantilla Excel de NT asignada (plantillas_nt.id, Control plantillas). NULL = la predeterminada
    id_plantilla = Column(Integer)
    id_usuario = Column(Integer)
    activo = Column(Boolean, default=True)

    usuarios = relationship("Usuario", back_populates="prestador")
    notas_tecnicas = relationship("NotaTecnica", back_populates="prestador")
