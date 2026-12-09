"""Catálogos de referencia mapeados a tablas EXISTENTES."""
from sqlalchemy import Column, Integer, SmallInteger, String, Boolean, Numeric
from app.db.session import Base


class CupsCatalogo(Base):
    __tablename__ = "cups_catalogo"
    id = Column(Integer, primary_key=True)
    codigo = Column(String(10), nullable=False)
    descripcion = Column(String(500), nullable=False)
    grupo = Column(String(100))
    activo = Column(Boolean, default=True)


class CumIumCatalogo(Base):
    __tablename__ = "cum_ium_catalogo"
    id = Column(Integer, primary_key=True)
    codigo = Column(String(20), nullable=False)
    tipo = Column(String(3), default="CUM")
    nombre_generico = Column(String(500), nullable=False)
    concentracion = Column(String(100))
    forma_farmaceutica = Column(String(100))
    via_administracion = Column(String(100))
    activo = Column(Boolean, default=True)


class NtCvCatalogoServicio(Base):
    __tablename__ = "nt_cv_catalogo_servicios"
    id = Column(Integer, primary_key=True)
    patologia = Column(String(10), nullable=False)
    estadio = Column(String(20), nullable=False)
    servicios_habilitados = Column(SmallInteger, default=1)
    codigo_cups = Column(String(12), nullable=False)
    descripcion = Column(String(400), nullable=False)
    agrupador = Column(String(10))
    desc_agrupador = Column(String(250))
    frec_gpc = Column(String(50))
    frec_anual = Column(Numeric(8, 6), default=1.0)
    frec_mensual = Column(Numeric(8, 6), default=0.083333)
    tarifa_referencia = Column(Integer, default=0)
    activo = Column(Boolean, default=True)


class NtCvCatalogoMedicamento(Base):
    __tablename__ = "nt_cv_catalogo_medicamentos"
    id = Column(Integer, primary_key=True)
    codigo_cum = Column(String(30), nullable=False)
    codigo_atc = Column(String(10))                     # CODIGO ATC (columna B de la Plantilla 2027 V2)
    nombre = Column(String(250), nullable=False)
    forma_farmaceutica = Column(String(100))
    principio_activo = Column(String(250))
    concentracion = Column(String(60))
    via_administracion = Column(String(60))
    # Frecuencias y costo unitario con decimales, como en la plantilla (script 40 / migración 0017)
    frec_diaria = Column(Numeric(10, 4), default=1)
    frec_mensual = Column(Numeric(10, 4), default=30)
    costo_unitario_referencia = Column(Numeric(14, 4), default=0)
    activo = Column(Boolean, default=True)
