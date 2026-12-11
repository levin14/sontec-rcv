"""Bases de carga y población mapeadas a tablas EXISTENTES.

IDENTIFICACION es String (alfanumérica, ej. 91798I2932).
user_asignado marca la población ya asignada a una NT (código NT);
NULL/'' = pendiente por asignar.
"""
from sqlalchemy import Column, Integer, SmallInteger, String, Date, DateTime, Numeric, ForeignKey
from app.db.session import Base


class BaseCarga(Base):
    __tablename__ = "base_cargas"
    id = Column(Integer, primary_key=True)
    tipo_base = Column(String(20), nullable=False)
    nombre_archivo = Column(String(250))
    total_filas = Column(Integer, default=0)
    filas_ok = Column(Integer, default=0)
    filas_error = Column(Integer, default=0)
    estado = Column(String(10), default="OK")
    uploaded_by = Column(Integer)
    created_at = Column(DateTime)


class BasePobSusceptible(Base):
    # Nota: el nombre real de la tabla conserva la grafía original 'suceptible'.
    __tablename__ = "base_pob_suceptible"
    id = Column(Integer, primary_key=True)
    id_carga = Column(Integer, ForeignKey("base_cargas.id"), nullable=False)
    tipo_id = Column(String(5))
    identificacion = Column(String(25), nullable=False)   # VARCHAR alfanumérico
    nombre_completo = Column(String(250))
    fecha_nacimiento = Column(Date)
    edad = Column(SmallInteger)
    # Admite tanto el código corto ('60+') como la etiqueta larga del Ministerio
    # ('VEJEZ : 60 años y más'); el motor de la NT normaliza al agrupar.
    curso_vida = Column(String(60))
    genero = Column(String(1))
    estado = Column(String(30))
    # tipo_poblacion se conserva en la tabla, pero ya no va en la plantilla_susceptible (queda NULL)
    tipo_poblacion = Column(String(5))
    desc_tipo_poblacion = Column(String(250))   # «Indígena» o «No indígena»
    departamento = Column(String(100))
    municipio = Column(String(100))
    # Dirección de residencia (opcional). Las columnas y el orden de la plantilla de cargue
    # (plantilla_susceptible) están en carga_service.SUS_COLUMNAS.
    direccion = Column(String(250))
    zona = Column(String(5))
    telefono = Column(String(30))
    regimen = Column(String(30))
    nit_prestador = Column(String(20))
    cod_habilitacion = Column(String(25))
    razon_social = Column(String(250))
    patologia = Column(String(10))
    creatinina = Column(Numeric(8, 3))
    fecha_creatinina = Column(Date)
    tfg = Column(Numeric(8, 3))
    estadio_erc = Column(String(5))
    # Código SIRIS (numérico, máx. 15 caracteres). Columna real "codigoSiris".
    codigo_siris = Column("codigoSiris", String(15))
    # Modalidad de pago del registro: 'Cápita' o 'PGP'. Columna real "ModalidadPago".
    modalidad_pago = Column("ModalidadPago", String(20))
    # Atributo Python 'user_asignado' → columna real 'user_asignado'.
    # Si en tu BD la columna se llama "userAsignado" (camelCase), cambia
    # el primer argumento de Column por "userAsignado".
    user_asignado = Column("user_asignado", String(30))


class BasePobObjeto(Base):
    __tablename__ = "base_pob_objeto"
    id = Column(Integer, primary_key=True)
    id_carga = Column(Integer, ForeignKey("base_cargas.id"), nullable=False)
    tipo_id = Column(String(5))
    identificacion = Column(String(25), nullable=False)
    apellido1 = Column(String(80))
    apellido2 = Column(String(80))
    nombre1 = Column(String(80))
    nombre2 = Column(String(80))
    genero = Column(String(1))
    fecha_nacimiento = Column(Date)
    edad = Column(SmallInteger)
    zona = Column(String(5))
    tipo_poblacion = Column(String(120))
    telefono = Column(String(30))
    nit_prestador = Column(String(20))
    cod_habilitacion = Column(String(25))
    razon_social = Column(String(250))
    departamento = Column(String(100))
    municipio = Column(String(100))
    regimen = Column(String(30))
    estado = Column(String(30))
    user_asignado = Column("user_asignado", String(30))
    # Campos del archivo de carga de población objeto (migración 20_pob_objeto_carga.sql)
    codigoSiris = Column("codigoSiris", String(15))
    nombre_completo = Column(String(250))
    direccion = Column(String(250))
    # Modalidad de pago del registro: 'Cápita' o 'PGP' (script 44). Filtra la Población Objeto de la NT
    # como en la susceptible; los registros cargados antes del script quedan en NULL.
    modalidad_pago = Column("ModalidadPago", String(20))


class BaseMedicamento(Base):
    """Base de Medicamentos (script 42 / migración 0018): una fila por medicamento entregado a un
    usuario en una fecha de prestación. Las columnas y el orden del archivo de carga están en
    carga_service.MED_COLUMNAS."""
    __tablename__ = "base_medicamentos"
    id = Column(Integer, primary_key=True)
    id_carga = Column(Integer, ForeignKey("base_cargas.id"), nullable=False)
    tipo_id = Column(String(5))
    identificacion = Column(String(25), nullable=False)
    nombre_completo = Column(String(250))
    fecha_nacimiento = Column(Date)
    genero = Column(String(1))
    departamento = Column(String(100))
    municipio = Column(String(100))
    direccion = Column(String(250))
    zona = Column(String(5))
    telefono = Column(String(30))
    regimen = Column(String(30))
    fecha_prestacion = Column(Date, nullable=False)
    codigo_cum = Column(String(30), nullable=False)      # CODIGO CUMS: texto, sin formato obligatorio
    codigo_atc = Column(String(20), nullable=False)      # CODIGO ATC: en mayúsculas, sin formato obligatorio
    nombre_medicamento = Column(String(250))
    nit_prestador = Column(String(20))
    cod_habilitacion = Column(String(25))
    razon_social = Column(String(250))
    codigo_siris = Column("codigoSiris", String(15))
    modalidad_pago = Column("ModalidadPago", String(20))
