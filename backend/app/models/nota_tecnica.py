"""Modelos de la Nota Técnica NT-RCCVM y sus tablas hijas,
mapeados a las tablas EXISTENTES."""
from sqlalchemy import (
    Column, Integer, SmallInteger, BigInteger, String, Text, Date,
    DateTime, Numeric, ForeignKey, Boolean, Computed
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import relationship

from app.db.session import Base


class NotaTecnica(Base):
    __tablename__ = "notas_tecnicas"

    id = Column(Integer, primary_key=True)
    codigo_nt = Column(String(50), nullable=False, unique=True)
    id_prestador = Column(Integer, ForeignKey("prestadores.id"), nullable=False)
    version = Column(SmallInteger, default=1)
    periodo_inicio = Column(Date, nullable=False)
    periodo_fin = Column(Date, nullable=False)
    estado = Column(String(20), nullable=False, default="EN_CREACION")
    observaciones = Column(Text)
    valor_total_servicios = Column(BigInteger, default=0)
    valor_total_medicamentos = Column(BigInteger, default=0)
    created_by = Column(Integer)
    approved_by_pss = Column(Integer)
    fecha_concertacion = Column(DateTime)
    created_at = Column(DateTime)
    updated_at = Column(DateTime)
    # Copia (JSON) de la NT tal como se envió a concertación (versión enviada)
    snapshot_enviado = Column(JSONB)

    prestador = relationship("Prestador", back_populates="notas_tecnicas")
    datos_basicos = relationship("NtCvDatosBasicos", back_populates="nota", uselist=False)
    curso_vida = relationship("NtCvCursoVida", back_populates="nota")
    estadios = relationship("NtCvEstadios", back_populates="nota")
    servicios = relationship("NtCvServicioNt", back_populates="nota")
    medicamentos = relationship("NtCvMedicamentoNt", back_populates="nota")


class NtCvDatosBasicos(Base):
    __tablename__ = "nt_cv_datos_basicos"

    id = Column(Integer, primary_key=True)
    id_nota_tecnica = Column(Integer, ForeignKey("notas_tecnicas.id"), nullable=False)
    id_prestador = Column(Integer)
    regimen = Column(String(20), default="SUBSIDIADO")
    numero_contrato = Column(String(50))
    fecha_inicio = Column(Date)   # vigencia del contrato: inicio
    fecha_fin = Column(Date)      # vigencia del contrato: fin
    periodo_meses = Column(SmallInteger, default=12)
    periodo_meses_enviado = Column(SmallInteger)   # período al enviar a concertación (se restaura al devolver)
    modalidad_pago = Column(String(20), default="CAPITA")
    fase_atencion = Column(String(30))
    valor_nota_tecnica = Column(BigInteger, default=0)
    pob_total = Column(Integer, default=0)
    pob_susceptible = Column(Integer, default=0)
    pob_objeto = Column(Integer, default=0)
    pob_sin_estudio = Column(Integer, default=0)
    pob_estudiada = Column(Integer, default=0)
    pob_u1_cabecera = Column(Integer, default=0)
    pob_u2_centro = Column(Integer, default=0)
    pob_r1_rural = Column(Integer, default=0)
    pob_r2_disperso = Column(Integer, default=0)
    # Tipo de población: Indígena (antes «Comunidades indígenas») / No indígena (pob_otro_grupo cuenta
    # «No indígena», antes «Otro grupo poblacional»; se conserva el nombre de la columna)
    pob_indigena = Column(Integer, default=0)
    pob_otro_grupo = Column(Integer, default=0)

    nota = relationship("NotaTecnica", back_populates="datos_basicos")


class NtCvCursoVida(Base):
    __tablename__ = "nt_cv_curso_vida"

    id = Column(Integer, primary_key=True)
    id_nota_tecnica = Column(Integer, ForeignKey("notas_tecnicas.id"), nullable=False)
    grupo_etareo = Column(String(10), nullable=False)
    cantidad_total = Column(Integer, default=0)
    dm = Column(Integer, default=0)
    hta = Column(Integer, default=0)
    mixtos = Column(Integer, default=0)

    nota = relationship("NotaTecnica", back_populates="curso_vida")


class NtCvEstadios(Base):
    __tablename__ = "nt_cv_estadios"

    id = Column(Integer, primary_key=True)
    id_nota_tecnica = Column(Integer, ForeignKey("notas_tecnicas.id"), nullable=False)
    patologia = Column(String(10), nullable=False)
    estadio_i = Column(Integer, default=0)
    estadio_ii = Column(Integer, default=0)
    estadio_iiia = Column(Integer, default=0)
    estadio_iiib = Column(Integer, default=0)
    estadio_iv = Column(Integer, default=0)
    estadio_v = Column(Integer, default=0)
    sin_estadio = Column(Integer, default=0)

    nota = relationship("NotaTecnica", back_populates="estadios")


class NtCvServicioNt(Base):
    __tablename__ = "nt_cv_servicios_nt"

    id = Column(Integer, primary_key=True)
    id_nota_tecnica = Column(Integer, ForeignKey("notas_tecnicas.id"), nullable=False)
    id_catalogo = Column(Integer, ForeignKey("nt_cv_catalogo_servicios.id"), nullable=False)
    poblacion_esperada = Column(Integer, default=0)
    frec_anual_cache = Column(Numeric(8, 6), default=1.0)
    frec_mensual_cache = Column(Numeric(8, 6), default=0.083333)
    tarifa = Column(Integer, default=0)
    # Columna GENERADA en la BD (solo lectura): VALOR TOTAL O = N × L de la V2 (= calcular_servicio).
    # Computed hace que SQLAlchemy nunca la incluya en un INSERT o UPDATE.
    costo_total = Column(BigInteger, Computed(
        "ROUND(poblacion_esperada * frec_anual_cache * tarifa)", persisted=True))
    # Versión de Concertación (migración 0007): fila excluida SOLO en Concertación (no se borra; al
    # devolver se restaura) y la tarifa con que la NT se envió (se restaura al devolver)
    excluido_concertacion = Column(Boolean, nullable=False, default=False)
    excluido_por = Column(Integer, ForeignKey("usuarios.id"))
    excluido_en = Column(DateTime)
    tarifa_enviada = Column(Integer)

    nota = relationship("NotaTecnica", back_populates="servicios")


class NtCvMedicamentoNt(Base):
    __tablename__ = "nt_cv_medicamentos_nt"

    id = Column(Integer, primary_key=True)
    id_nota_tecnica = Column(Integer, ForeignKey("notas_tecnicas.id"), nullable=False)
    id_catalogo = Column(Integer, ForeignKey("nt_cv_catalogo_medicamentos.id"), nullable=False)
    poblacion = Column(Integer, default=0)
    frec_mensual_cache = Column(Numeric(10, 4), default=30)
    costo_unitario = Column(Numeric(14, 4), default=0)
    # Columna GENERADA en la BD (solo lectura): Computed evita que SQLAlchemy la escriba.
    # Referencia a 12 meses, calculada en NUMERIC (script 40 / migración 0017: sin desborde de enteros).
    # El costo del PERÍODO de la NT (columna N de la V2) lo calcula calcular_medicamento.
    costo_anual = Column(Numeric(20, 4), Computed(
        "poblacion::NUMERIC * frec_mensual_cache * 12 * costo_unitario", persisted=True))
    # Versión de Concertación (migración 0007): fila excluida SOLO en Concertación
    excluido_concertacion = Column(Boolean, nullable=False, default=False)
    excluido_por = Column(Integer, ForeignKey("usuarios.id"))
    excluido_en = Column(DateTime)

    nota = relationship("NotaTecnica", back_populates="medicamentos")


class NtCvBaseSusceptible(Base):
    """Snapshot individual de población susceptible asignada a cada NT."""
    __tablename__ = "nt_cv_base_susceptible"

    id = Column(Integer, primary_key=True)
    id_nota_tecnica = Column(Integer, ForeignKey("notas_tecnicas.id"), nullable=False)
    id_prestador = Column(Integer)
    tipo_documento = Column(String(10))
    identificacion = Column(String(25), nullable=False)  # alfanumérica
    apellido1 = Column(String(80))
    apellido2 = Column(String(80))
    nombre1 = Column(String(150))
    nombre2 = Column(String(80))
    sexo = Column(String(1))
    fecha_nacimiento = Column(Date)
    edad = Column(SmallInteger)
    curso_vida = Column(String(60))   # admite etiqueta larga del Ministerio
    area_residencia = Column(String(5))
    tipo_poblacion = Column(String(120))
    telefono = Column(String(20))
    nit = Column(String(15))
    codigo_habilitacion = Column(String(15))
    ips_primaria = Column(String(150))
    departamento = Column(String(80))
    municipio = Column(String(80))
    direccion = Column(String(120))
    regimen = Column(String(20))
    estado = Column(String(30))
    patologia = Column(String(20))
    resultado_creatinina = Column(Numeric(8, 2))
    fecha_creatinina = Column(Date)
    tasa_filtracion = Column(Numeric(8, 2))
    estadio = Column(String(20), default="SIN ESTADIO")
    created_at = Column(DateTime)


class NtConcertacion(Base):
    __tablename__ = "nt_concertacion"

    id = Column(Integer, primary_key=True)
    id_nota_tecnica = Column(Integer, ForeignKey("notas_tecnicas.id"), nullable=False)
    id_usuario = Column(Integer, nullable=False)
    tipo_accion = Column(String(30), nullable=False)
    comentario = Column(Text)
    fecha_accion = Column(DateTime)
    ip_usuario = Column(String(45))
