"""Carga de bases (Excel .xlsx) a base_pob_suceptible / base_pob_objeto / base_medicamentos.

La carga se valida en 3 PASOS, en orden, y NO se inserta nada hasta que los 3 pasan:
  Paso 1 · Estructura: archivo legible, con encabezados y filas de datos, y EXACTAMENTE las
           columnas de la plantilla, en orden.
  Paso 2 · Datos por fila: obligatorios, valores permitidos, fechas, numéricos y longitudes
           (acumula TODOS los errores: fila, columna, valor, motivo).
  Paso 3 · Cruce con la base de datos: prestador (NIT, código, razón social), departamento y
           municipio contra el catálogo, duplicados y cambios de IPS. Si pasa, se acepta el cargue
           y se insertan los registros con un nuevo id_carga, en una sola transacción.
           Población objeto, además: ningún usuario (tipo de documento + identificación) puede estar
           ya en la Población Susceptible.
Las dos cargas validan las columnas que comparten con las MISMAS reglas y mensajes («Reglas por
columna COMPARTIDAS» en CargaService).
Base de Medicamentos: las columnas de usuario y prestador usan esas mismas reglas; CODIGO CUMS y CODIGO
ATC solo son obligatorios y con longitud máxima (sin formato). En su paso 3, los cruces de CUMS / ATC con
los catálogos son ADVERTENCIAS: se informan, pero NO bloquean la carga.
Si un paso falla, los siguientes no se ejecutan. El proceso es un GENERADOR que produce eventos de
avance reales (filas leídas/validadas, lotes insertados) para la barra de avance del frontend.
No recrea tablas.
"""
import io
import re
import unicodedata
from datetime import datetime, date

from sqlalchemy import insert, text, String
from sqlalchemy.orm import Session

from app.core.responses import ErrorNegocio
from app.repositories.admin_repository import AdminRepository
from app.services import auditoria_service, geo_catalogo


def _norm(h: str) -> str:
    """Normaliza un encabezado: minúsculas, sin acentos, espacios→_."""
    h = (h or "").strip().lower()
    h = "".join(c for c in unicodedata.normalize("NFD", h) if unicodedata.category(c) != "Mn")
    for ch in (" ", ".", "-", "/"):
        h = h.replace(ch, "_")
    while "__" in h:
        h = h.replace("__", "_")
    return h.strip("_")


# (Se quitaron los alias de encabezados, las «partes del nombre» y las columnas mínimas
#  requeridas: el paso 1 exige ahora EXACTAMENTE las columnas de la plantilla, en orden.)

NUM = {"edad", "tfg", "creatinina"}
FECHAS = {"fecha_nacimiento", "fecha_creatinina"}

# Valores "basura" que llegan en el Excel y deben tratarse como vacío (NULL).
# OJO: 'NA' NO entra aquí porque en estadio_erc significa "sin estadio" (se
# normaliza a 'SIN ESTADIO', no se anula).
SENTINELAS = {"", "NONE", "NULL", "N/A", "#N/A", "NAN", "-", "--", "S/D", "SD", "."}

# Valor canónico para "sin estadio" en estadio_erc. Antes era 'NA'; ahora el
# Excel trae 'SIN ESTADIO' y se usa ese texto en toda la aplicación.
SIN_ESTADIO = "SIN ESTADIO"
# Variantes de entrada que significan "sin estadio" y se normalizan a SIN_ESTADIO.
SIN_ESTADIO_ALIAS = {"NA", "N.A", "N/A", "SINESTADIO", "SIN_ESTADIO", "SIN ESTADIO", "S/E", "SE"}

# Longitud máxima de codigoSiris (columna VARCHAR(15) en base_pob_suceptible)
MAX_SIRIS = 15

# ─────────── Dominios de lista cerrada para la validación estricta ───────────
# Para texto se compara con TRIM y sin distinguir mayúsculas; luego se guarda la
# forma canónica. (desc_tipo_poblacion tampoco distingue tildes; ver _clave_tipo_pob.)
GENERO_VALIDOS = {"F", "M"}
ZONA_VALIDOS = {"R1", "R2", "U1", "U2"}
REGIMEN_CANON = {"subsidiado": "Subsidiado", "contributivo": "Contributivo"}
# Tipo de población: solo «Indígena» o «No indígena», en las dos bases (son los textos que cuenta la
# hoja NT_RCV de la Plantilla 2027 V2: CONTAR.SI(…; "indígena") y CONTAR.SI(…; "No indígena")).
# «Indígena» reemplaza al anterior «Comunidades indígenas» y «No indígena» a «Otro grupo poblacional».
TIPO_POB_INDIGENA = "Indígena"
TIPO_POB_NO_INDIGENA = "No indígena"
# (Población OBJETO —columna TIPO DE POBLACION— ya no usa coincidencia exacta: aplica la misma regla
#  de la población susceptible, ver CargaService._motivo_tipo_poblacion.)
# Población SUSCEPTIBLE (desc_tipo_poblacion, plantilla oficial de 25 columnas) y OBJETO (TIPO DE
# POBLACION): se compara con trim, sin distinguir mayúsculas ni tildes, y se guarda EXACTAMENTE la
# forma canónica (con su tilde).
SUS_DESC_INDIGENA = TIPO_POB_INDIGENA
SUS_DESC_NO_INDIGENA = TIPO_POB_NO_INDIGENA


def _clave_tipo_pob(valor: str) -> str:
    """Clave de comparación del tipo de población: sin espacios en los extremos, en minúsculas y
    sin tildes («  NO INDÍGENA » → «no indigena»). No corrige otras variantes (guiones, letras…)."""
    s = unicodedata.normalize("NFD", (valor or "").strip().lower())
    return "".join(c for c in s if unicodedata.category(c) != "Mn")


DESC_TIPO_POB_CANON = {
    _clave_tipo_pob(SUS_DESC_INDIGENA): SUS_DESC_INDIGENA,
    _clave_tipo_pob(SUS_DESC_NO_INDIGENA): SUS_DESC_NO_INDIGENA,
}
# PATOLOGIA: valores permitidos HTA, DM, MIXTO y ERC (se guarda 'MIXTO' / 'ERC').
PATOLOGIA_CANON = {"HTA": "HTA", "DM": "DM", "MIXTO": "MIXTO", "ERC": "ERC"}
# EstadiodeERC: 'NA' se acepta como heredado y se guarda como 'SIN ESTADIO'
ESTADIO_CANON = {"1": "1", "2": "2", "3A": "3A", "3B": "3B", "4": "4", "5": "5",
                 "SIN ESTADIO": "SIN ESTADIO", "NA": "SIN ESTADIO"}
# ModalidadPago: solo 'Cápita' o 'PGP' (se guarda con la forma canónica, con tilde).
# La clave es el texto en minúsculas y sin acentos para comparar de forma tolerante.
MODALIDAD_CANON = {"capita": "Cápita", "cápita": "Cápita", "pgp": "PGP"}

# Encabezados de la PLANTILLA de cargue: son EXACTAMENTE los nombres reales de
# las columnas de base_pob_suceptible / base_pob_objeto, en el mismo orden en que
# están definidas, EXCLUYENDO las columnas autogeneradas o de control:
#   id, id_carga (las genera PostgreSQL) y user_asignado (control interno).
# Se obtienen dinámicamente del modelo para mantenerse sincronizadas con la tabla.
from app.models.poblacion import BasePobSusceptible, BasePobObjeto, BaseMedicamento

# Columnas que NUNCA deben aparecer en la plantilla (el usuario no las diligencia)
COLS_EXCLUIR_PLANTILLA = {"id", "id_carga", "user_asignado"}


def _cols_tabla(modelo) -> list[str]:
    """Nombres reales de columnas del modelo (tal como están en la BD), sin las de control."""
    return [c.name for c in modelo.__table__.columns if c.name not in COLS_EXCLUIR_PLANTILLA]


# POBLACIÓN SUSCEPTIBLE: estructura OFICIAL de plantilla_susceptible.xlsx (hoja POB_SUSCEPTIBLE):
# EXACTAMENTE estas 25 columnas, en este orden. Son nombres reales de base_pob_suceptible; la columna
# tipo_poblacion sigue en la tabla pero ya NO va en la plantilla ni se exige al cargar (queda NULL).
SUS_HOJA = "POB_SUSCEPTIBLE"
SUS_COLUMNAS = [
    "tipo_id", "identificacion", "nombre_completo", "fecha_nacimiento", "edad", "curso_vida",
    "genero", "estado", "desc_tipo_poblacion", "departamento", "municipio", "direccion", "zona",
    "telefono", "regimen", "nit_prestador", "cod_habilitacion", "razon_social", "patologia",
    "creatinina", "fecha_creatinina", "tfg", "estadio_erc", "codigoSiris", "ModalidadPago",
]
# Toda columna de la plantilla debe existir en la tabla (si no, la inserción fallaría)
assert set(SUS_COLUMNAS) <= set(_cols_tabla(BasePobSusceptible)), "Columna de la plantilla susceptible fuera de la tabla"

PLANTILLA_HEADERS = {
    "susceptible": SUS_COLUMNAS,
    "objeto": _cols_tabla(BasePobObjeto),
}

TIPOS_BASE = ("susceptible", "objeto", "medicamentos")

# Posición de cada columna en el archivo (la estructura es fija, así que la posición identifica la columna)
SUS_IDX = {c: i for i, c in enumerate(SUS_COLUMNAS)}
# Longitud máxima de las columnas de texto de base_pob_suceptible (se lee del modelo). Se excluyen
# las de lista cerrada (su regla ya limita el valor) y codigoSiris (se recorta, como antes).
_SUS_SIN_LARGO = {"genero", "zona", "regimen", "patologia", "estadio_erc", "ModalidadPago",
                  "desc_tipo_poblacion", "codigoSiris"}
SUS_MAXLEN = {c.name: c.type.length for c in BasePobSusceptible.__table__.columns
              if isinstance(c.type, String) and c.type.length
              and c.name not in COLS_EXCLUIR_PLANTILLA | _SUS_SIN_LARGO}
# Máximo que admiten creatinina y TFG: NUMERIC(8,3) → hasta 99999,999
MAX_NUMERIC_8_3 = 100000

# ─────────── Avance del proceso (barra de avance del frontend) ───────────
# etapa → (paso que se muestra, % inicial, % final). «carga» es la inserción, al cierre del paso 3.
# Los porcentajes se reparten según el costo real de cada etapa (leer y validar fila a fila,
# cruzar con la base, insertar por lotes).
ETAPAS = {
    "estructura": (1, 0, 15),
    "datos": (2, 15, 45),
    "cruce": (3, 45, 65),          # prestador y departamento/municipio, fila a fila
    "duplicados": (3, 65, 70),     # duplicados y cambios de IPS (una consulta a la base)
    "carga": (4, 70, 100),
}
NOMBRES_PASOS = {1: "Estructura del archivo", 2: "Validación de datos", 3: "Cruce con la base de datos"}
# Eventos por etapa (aprox.): suficientes para una barra fluida sin saturar la respuesta
EVENTOS_POR_ETAPA = 50


def _fmt(n: int) -> str:
    """Número con separador de miles colombiano (12.345)."""
    return f"{n:,}".replace(",", ".")


def _cada(total: int) -> int:
    """Cada cuántas filas se informa el avance de una etapa."""
    return max(1, total // EVENTOS_POR_ETAPA)


def _progreso(etapa: str, hechas: int, total: int, mensaje: str) -> dict:
    """Evento de avance: paso, etapa, porcentaje global (0–100) y texto para el usuario."""
    paso, ini, fin = ETAPAS[etapa]
    fraccion = min(1.0, hechas / total) if total else 1.0
    return {"tipo": "progreso", "etapa": etapa, "paso": paso,
            "porcentaje": round(ini + (fin - ini) * fraccion, 1), "mensaje": mensaje}


def _estado_pasos(paso_fallido: int | None, total_errores: int = 0) -> list[dict]:
    """Estado de cada paso para el modal: validado (antes del que falló), con_errores (el que
    falló) o no_ejecutado (después). paso_fallido=None → los 3 validados."""
    pasos = []
    for p, nombre in NOMBRES_PASOS.items():
        if paso_fallido is None or p < paso_fallido:
            estado = "validado"
        elif p == paso_fallido:
            estado = "con_errores"
        else:
            estado = "no_ejecutado"
        pasos.append({"paso": p, "nombre": nombre, "estado": estado,
                      "errores": total_errores if p == paso_fallido else 0})
    return pasos

# Etiqueta visible (BASENT) para el reporte de errores, por columna canónica
ETIQUETA_BASENT = {
    "identificacion": "IDENTIFICACION", "fecha_nacimiento": "FNACIMIENTO",
    "fecha_creatinina": "FechaCreatinina", "genero": "GENERO",
    "desc_tipo_poblacion": "desc_tipo_poblacion", "zona": "ZONA", "regimen": "REGIMEN",
    "patologia": "PATOLOGIA", "estadio_erc": "EstadiodeERC", "nit_prestador": "NIT",
    "cod_habilitacion": "CODHABILITA", "razon_social": "RAZONSOCIAL",
    "departamento": "Departamento", "municipio": "Municipio", "direccion": "DIRECCION",
    "ModalidadPago": "ModalidadPago",
    "tipo_id": "TIPO", "nombre_completo": "NOMBRE COMPLETO", "estado": "ESTADO",
    "codigoSiris": "CODIGO SIRIS",
}

# Campos OBLIGATORIOS de población susceptible (en el orden del archivo). Si alguno viene vacío
# (celda vacía, nula, solo espacios o un valor "basura" de SENTINELAS como NULL, N/A o "-")
# se reporta «Campo obligatorio vacío.» y no se carga nada.
# Opcionales: telefono, direccion, creatinina, fecha_creatinina, tfg, edad y curso_vida (edad y curso de
# vida se calculan desde la fecha de nacimiento cuando vienen vacíos).
# desc_tipo_poblacion también es obligatoria, pero tiene su propia regla (vacío u otro valor →
# «Valor no permitido en desc_tipo_poblacion…»), así que no se lista aquí para no reportarla dos veces.
SUS_OBLIGATORIOS = [
    "tipo_id", "identificacion", "nombre_completo", "fecha_nacimiento", "genero", "estado",
    "departamento", "municipio", "zona", "regimen",
    "nit_prestador", "cod_habilitacion", "razon_social", "patologia", "estadio_erc",
    "codigoSiris", "ModalidadPago",
]
# Fórmulas de la plantilla_susceptible.xlsx (solo susceptible, en las 5 primeras filas de datos):
# EDAD = años cumplidos desde la fecha de nacimiento y CURSO DE VIDA según la EDAD. Se escriben en
# la sintaxis interna de Excel (inglés, separador «,»): Excel en español las muestra como
# =SIFECHA(D2;HOY();"y") y =SI(E2<>"";SI(E2<=5;…);""). {fnac} y {edad} son las celdas de la fila.
SUS_FILAS_FORMULA = 5
SUS_FORMULA_EDAD = '=DATEDIF({fnac},TODAY(),"y")'
SUS_FORMULA_CURSO_VIDA = (
    '=IF({edad}<>"",IF({edad}<=5,"Primera infancia: 0–5 años",IF({edad}<=11,"Infancia: 6–11 años",'
    'IF({edad}<=17,"Adolescencia: 12–17 años",IF({edad}<=28,"Juventud: 18–28 años",'
    'IF({edad}<=59,"Adultez: 29–59 años","Vejez: 60 años y más"))))),"")')
# Columnas que en la plantilla traen fórmula: una fila con valor SOLO en ellas (las fórmulas de
# una fila sin diligenciar: SIFECHA de una fecha vacía da 126 y «Vejez…») se trata como vacía.
SUS_CALCULADAS = {"edad", "curso_vida"}
# Caracteres invisibles que Excel puede dejar en una celda «vacía» (espacio de ancho cero, BOM…)
_INVISIBLES = dict.fromkeys(map(ord, "​‌‍⁠﻿"), None)


# ═══════════════════ POBLACIÓN OBJETO: estructura ESTRICTA de 19 columnas ═══════════════════
# Hoja esperada del Excel (se escribe tal cual la usa el archivo fuente, "POBLACÓN" sin I).
# También se acepta "BASE POBLACIÓN OBJETO" y, si el libro tiene una sola hoja, esa hoja.
OBJ_HOJA = "BASE POBLACÓN OBJETO"
# (encabezado EXACTO del archivo, columna REAL en base_pob_objeto), en el orden obligatorio
OBJ_COLUMNAS = [
    ("CODIGO SIRIS", "codigoSiris"),
    ("TIPO DOCUMENTO", "tipo_id"),
    ("IDENTIFICACION", "identificacion"),
    ("nombre_completo", "nombre_completo"),
    ("SEXO", "genero"),
    ("FECHA NACIMIENTO", "fecha_nacimiento"),
    ("EDAD", "edad"),
    ("AREA DE RESIDENCIA", "zona"),
    ("TIPO DE POBLACION", "tipo_poblacion"),
    ("TELEFONO", "telefono"),
    ("NIT", "nit_prestador"),
    ("CODIGO HABILITACION", "cod_habilitacion"),
    ("IPS PRIMARIA", "razon_social"),
    ("DEPARTAMENTO", "departamento"),
    ("MUNICIPIO", "municipio"),
    ("DIRECCION", "direccion"),
    ("REGIMEN", "regimen"),
    ("ESTADO", "estado"),
    # Modalidad de pago (script 44): mismo encabezado y valores que en la susceptible y la base de
    # medicamentos (Cápita o PGP); al final, para no mover las columnas anteriores
    ("ModalidadPago", "ModalidadPago"),
]
OBJ_ENCABEZADOS = [e for e, _ in OBJ_COLUMNAS]
OBJ_ETIQUETA = {c: e for e, c in OBJ_COLUMNAS}          # columna real → encabezado (para el reporte)
OBJ_OPCIONALES = {"telefono", "direccion"}             # las demás 17 son obligatorias (EDAD incluida)
# Longitud máxima de cada columna de texto en base_pob_objeto (evita errores al insertar)
OBJ_MAXLEN = {"codigoSiris": 15, "tipo_id": 5, "identificacion": 25, "nombre_completo": 250,
              "zona": 5, "tipo_poblacion": 120, "telefono": 30, "nit_prestador": 20,
              "cod_habilitacion": 25, "razon_social": 250, "departamento": 100, "municipio": 100,
              "direccion": 250, "estado": 30}
# (Las listas cerradas de objeto —SEXO, AREA, TIPO DE POBLACION— y su fecha solo dd/mm/aaaa se
#  reemplazaron por las reglas compartidas con la población susceptible: ver «Reglas por columna
#  COMPARTIDAS» en CargaService.)
OBJ_REGIMEN = {"S": "Subsidiado", "C": "Contributivo"}   # el archivo trae S/C; se guarda el nombre completo
# Paso 3 (población objeto): usuario que ya está en la Población Susceptible
MSG_EN_SUSCEPTIBLE = ("El usuario {tipo_id} {identificacion} (fila {fila}) ya se encuentra en la base de "
                      "Población Susceptible; no debe cargarse en Población Objeto.")
# Columnas del Excel «Descargar listado» de esos usuarios: (clave, encabezado)
LISTADO_EN_SUSCEPTIBLE = [
    ("fila", "Fila"), ("tipo_id", "Tipo documento"), ("identificacion", "Identificación"),
    ("nombre", "Nombre"), ("razon_social", "Prestador en Población Susceptible"),
    ("cod_habilitacion", "Código habilitación"),
]


# ═══════════════════ BASE DE MEDICAMENTOS: estructura de 20 columnas ═══════════════════
# Una fila por medicamento entregado a un usuario en una FECHA PRESTACION (tabla base_medicamentos,
# script 42). Hoja «BASE MEDICAMENTOS»; si el libro no la tiene, la hoja activa.
MED_HOJA = "BASE MEDICAMENTOS"
# (encabezado EXACTO del archivo, columna REAL en base_medicamentos), en el orden obligatorio
MED_COLUMNAS = [
    ("tipo_id", "tipo_id"),
    ("identificacion", "identificacion"),
    ("nombre_completo", "nombre_completo"),
    ("fecha_nacimiento", "fecha_nacimiento"),
    ("genero", "genero"),
    ("departamento", "departamento"),
    ("municipio", "municipio"),
    ("direccion", "direccion"),
    ("zona", "zona"),
    ("telefono", "telefono"),
    ("regimen", "regimen"),
    ("FECHA PRESTACION", "fecha_prestacion"),
    ("CODIGO CUMS", "codigo_cum"),
    ("CODIGO ATC", "codigo_atc"),
    ("NOMBRE MEDICAMENTO", "nombre_medicamento"),
    ("nit_prestador", "nit_prestador"),
    ("cod_habilitacion", "cod_habilitacion"),
    ("razon_social", "razon_social"),
    ("codigoSiris", "codigoSiris"),
    ("ModalidadPago", "ModalidadPago"),
]
MED_ENCABEZADOS = [e for e, _ in MED_COLUMNAS]
MED_ETIQUETA = {c: e for e, c in MED_COLUMNAS}          # columna real → encabezado (para el reporte)
MED_OPCIONALES = {"direccion", "telefono"}             # las demás 18 son obligatorias
# Toda columna del archivo debe existir en la tabla (si no, la inserción fallaría)
assert set(MED_ETIQUETA) <= set(_cols_tabla(BaseMedicamento)), "Columna de la base de medicamentos fuera de la tabla"
# Longitud máxima de las columnas de texto, leída de la tabla (CODIGO CUMS 30, CODIGO ATC 20…). Las de
# lista cerrada (genero, zona, regimen, ModalidadPago) ya quedan limitadas por su regla.
MED_MAXLEN = {c.name: c.type.length for c in BaseMedicamento.__table__.columns
              if isinstance(c.type, String) and c.type.length and c.name in MED_ETIQUETA
              and c.name not in {"genero", "zona", "regimen", "ModalidadPago"}}
PLANTILLA_HEADERS["medicamentos"] = MED_ENCABEZADOS
# Paso 3: cruces de CODIGO CUMS / CODIGO ATC con los catálogos → ADVERTENCIAS (no bloquean la carga)
MSG_CUMS_FUERA_CUM_IUM = "El CODIGO CUMS no está en el catálogo CUM/IUM (cum_ium_catalogo)."
MSG_FUERA_CATALOGO_NT = ("El medicamento no está en el catálogo de medicamentos de la NT: no coincide el "
                         "CODIGO CUMS ni el CODIGO ATC.")


class CargaService:
    def __init__(self, db: Session):
        self.db = db
        self.repo = AdminRepository(db)

    def plantilla_columnas(self, tipo: str) -> list[str]:
        """Devuelve los encabezados de la plantilla (estructura BASENT) para el tipo,
        sin las columnas autogeneradas/control (id, id_carga, etc.)."""
        if tipo not in PLANTILLA_HEADERS:
            raise ErrorNegocio("Tipo de base no válido (susceptible | objeto | medicamentos).", 422)
        # Población objeto: los 19 encabezados exactos del archivo (estructura estricta)
        if tipo == "objeto":
            return list(OBJ_ENCABEZADOS)
        # Base de medicamentos: los 20 encabezados exactos del archivo
        if tipo == "medicamentos":
            return list(MED_ENCABEZADOS)
        return list(PLANTILLA_HEADERS[tipo])

    def plantilla_bytes(self, tipo: str) -> bytes:
        """Genera un Excel (.xlsx) con la fila de encabezados de la plantilla del tipo.
        Los encabezados son los de la estructura BASENT (los que el usuario diligencia),
        sin id ni id_carga ni columnas de control."""
        if tipo not in TIPOS_BASE:
            raise ErrorNegocio("Tipo de base no válido (susceptible | objeto | medicamentos).", 422)
        from openpyxl import Workbook
        from openpyxl.styles import Font, PatternFill
        wb = Workbook()
        ws = wb.active
        # Población objeto: hoja y 19 encabezados exactos que exige la validación
        # Población susceptible: hoja POB_SUSCEPTIBLE con las 25 columnas oficiales (sin tipo_poblacion)
        # Base de medicamentos: hoja BASE MEDICAMENTOS con sus 20 columnas
        ws.title = {"susceptible": SUS_HOJA, "objeto": OBJ_HOJA, "medicamentos": MED_HOJA}[tipo]
        encabezados = {"susceptible": SUS_COLUMNAS, "objeto": OBJ_ENCABEZADOS, "medicamentos": MED_ENCABEZADOS}[tipo]
        ws.append(encabezados)
        # Estilo del encabezado (gris + negrita) y ancho de columnas
        relleno = PatternFill("solid", fgColor="E6E6E6")
        for i, _ in enumerate(encabezados, start=1):
            celda = ws.cell(row=1, column=i)
            celda.font = Font(bold=True)
            celda.fill = relleno
            ws.column_dimensions[celda.column_letter].width = 20
        # Solo susceptible: EDAD y CURSO DE VIDA con fórmula en las 5 primeras filas de datos
        # (se ubican por nombre de columna, no por letra fija)
        if tipo == "susceptible":
            from openpyxl.utils import get_column_letter
            col_fnac = get_column_letter(SUS_IDX["fecha_nacimiento"] + 1)
            col_edad = get_column_letter(SUS_IDX["edad"] + 1)
            col_cv = get_column_letter(SUS_IDX["curso_vida"] + 1)
            for fila in range(2, 2 + SUS_FILAS_FORMULA):
                ws[f"{col_edad}{fila}"] = SUS_FORMULA_EDAD.format(fnac=f"{col_fnac}{fila}")
                ws[f"{col_cv}{fila}"] = SUS_FORMULA_CURSO_VIDA.format(edad=f"{col_edad}{fila}")
            ws.column_dimensions[col_cv].width = 28
        ws.freeze_panes = "A2"
        buf = io.BytesIO()
        wb.save(buf)
        return buf.getvalue()

    @staticmethod
    def listado_en_susceptible_bytes(usuarios: list[dict]) -> bytes:
        """Excel (.xlsx) con los usuarios del archivo de población objeto que ya están en la Población
        Susceptible (los que lista el modal de resultado), para que el usuario depure su archivo.
        Mismo estilo de encabezado que la plantilla de cargue."""
        from openpyxl import Workbook
        from openpyxl.styles import Font, PatternFill
        wb = Workbook()
        ws = wb.active
        ws.title = "EN POBLACION SUSCEPTIBLE"
        ws.append([titulo for _, titulo in LISTADO_EN_SUSCEPTIBLE])
        relleno = PatternFill("solid", fgColor="E6E6E6")
        for i, (clave, _) in enumerate(LISTADO_EN_SUSCEPTIBLE, start=1):
            celda = ws.cell(row=1, column=i)
            celda.font = Font(bold=True)
            celda.fill = relleno
            ws.column_dimensions[celda.column_letter].width = 45 if clave in ("nombre", "razon_social") else 18
        for u in usuarios:
            ws.append([u.get(clave) for clave, _ in LISTADO_EN_SUSCEPTIBLE])
        ws.freeze_panes = "A2"
        buf = io.BytesIO()
        wb.save(buf)
        return buf.getvalue()

    @staticmethod
    def _validar_tipo(tipo: str) -> None:
        if tipo not in TIPOS_BASE:
            raise ErrorNegocio("Tipo de base no válido (susceptible | objeto | medicamentos).", 422)
        try:
            from openpyxl import load_workbook  # noqa: F401
        except ImportError:
            raise ErrorNegocio("Falta la librería openpyxl en el backend.", 500)

    @staticmethod
    def _esperados(tipo: str) -> list[str]:
        """Encabezados EXACTOS que debe traer el archivo, en orden (los de la plantilla)."""
        if tipo == "medicamentos":
            return list(MED_ENCABEZADOS)
        return list(SUS_COLUMNAS) if tipo == "susceptible" else list(OBJ_ENCABEZADOS)

    # (Se quitó «Validar estructura» —analizar_estructura y _escanear_datos—: «Cargar» valida
    #  todo en sus 3 pasos antes de insertar.)

    # ─────────────── Validación estricta por columna (BASENT) ───────────────
    @staticmethod
    def _parse_fecha(val):
        """Devuelve (date|None, valida, vacia). Acepta datetime de Excel y varios
        formatos de texto de fecha."""
        if val is None:
            return None, True, True
        if isinstance(val, (datetime, date)):
            return (val.date() if isinstance(val, datetime) else val), True, False
        s = str(val).strip()
        if s == "" or s.upper() in SENTINELAS:
            return None, True, True
        for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%Y/%m/%d"):
            try:
                return datetime.strptime(s[:10], fmt).date(), True, False
            except ValueError:
                continue
        return None, False, False

    def _prestadores_lookup(self) -> dict:
        """Mapa código de habilitación → {nit, razon_social} de prestadores activos."""
        rows = self.db.execute(text(
            "SELECT codigo_habilitacion, nit, razon_social FROM prestadores WHERE activo = TRUE"))
        lk = {}
        for r in rows:
            m = r._mapping
            cod = (m["codigo_habilitacion"] or "").strip()
            if cod:
                lk[cod] = {"nit": (str(m["nit"]) if m["nit"] is not None else "").strip(),
                           "razon": (m["razon_social"] or "").strip()}
        return lk

    @staticmethod
    def _txt(v) -> str:
        """Convierte un valor de celda a texto limpio (sin '.0' de floats enteros)."""
        if v is None:
            return ""
        if isinstance(v, float) and v.is_integer():
            return str(int(v))
        return str(v).strip()

    @staticmethod
    def _vacio(v) -> bool:
        """True si la celda debe tratarse como VACÍA: None, "", solo espacios (incluido el espacio
        duro), caracteres invisibles o un valor "basura" de SENTINELAS (NULL, N/A, #N/A, "-"…).
        Regla única para los obligatorios de población susceptible y objeto."""
        t = CargaService._txt(v).translate(_INVISIBLES).strip()
        return not t or t.upper() in SENTINELAS

    @staticmethod
    def _error_geo(dep: str, mun: str) -> tuple[str, str, str] | None:
        """Valida DEPARTAMENTO y MUNICIPIO contra el catálogo ÚNICO (geo_catalogo, el mismo de los
        selectores). Compara normalizado (sin tildes, sin espacios sobrantes, sin mayúsculas): si el
        archivo trae «Túquerres» o «TUQUERRES», coincide con «TUQUERRES» del catálogo.
        Devuelve (columna, valor, motivo) del primer problema, o None si es válido."""
        if not dep:
            return "departamento", dep, "El departamento es obligatorio."
        if not geo_catalogo.existe_departamento(dep):
            return "departamento", dep, "El departamento no existe en el catálogo de departamentos y municipios."
        if not mun:
            return "municipio", mun, "El municipio es obligatorio."
        if not geo_catalogo.municipio_valido(dep, mun):
            return "municipio", mun, (f"El municipio no existe en el catálogo o no pertenece al departamento «{dep}».")
        return None

    # ─────────── Reglas por columna COMPARTIDAS por población susceptible y objeto ───────────
    # Cada regla recibe el valor de la celda y devuelve el motivo del error (None si es válido), con el
    # MISMO mensaje en las dos cargas. La población objeto conserva, además, sus controles propios
    # (identificación alfanumérica, CODIGO SIRIS numérico, EDAD obligatoria, fecha no futura).
    @staticmethod
    def _motivo_genero(valor) -> str | None:
        """GENERO / SEXO ∈ {F, M} (sin espacios en los extremos y sin distinguir mayúsculas)."""
        return None if CargaService._txt(valor).upper() in GENERO_VALIDOS else "Valor no permitido (solo F o M)."

    @staticmethod
    def _motivo_zona(valor) -> str | None:
        """ZONA / AREA DE RESIDENCIA ∈ {R1, R2, U1, U2} (sin espacios en los extremos ni mayúsculas)."""
        return (None if CargaService._txt(valor).upper() in ZONA_VALIDOS
                else "Valor no permitido (solo R1, R2, U1, U2).")

    @staticmethod
    def _motivo_regimen(valor) -> str | None:
        """REGIMEN: únicamente S o C (exacto, en mayúscula; se quitan los espacios de los extremos)."""
        return None if CargaService._txt(valor) in OBJ_REGIMEN else "Valor no permitido (solo S o C)."

    @staticmethod
    def _motivo_tipo_poblacion(valor, columna: str, nfila: int) -> str | None:
        """Tipo de población: solo «Indígena» o «No indígena» (sin espacios en los extremos y sin distinguir
        mayúsculas ni tildes). Otro texto o una variante mal escrita → error con la columna, la fila y el
        valor hallado."""
        if _clave_tipo_pob(CargaService._txt(valor)) in DESC_TIPO_POB_CANON:
            return None
        txt = "" if valor is None else str(valor)
        return (f"Valor no permitido en {columna} (fila {nfila}): '{txt}'. "
                f"Solo se permite '{SUS_DESC_INDIGENA}' o '{SUS_DESC_NO_INDIGENA}'.")

    @staticmethod
    def _fecha_valida(valor):
        """Fecha de nacimiento → (date | None, motivo | None). Acepta fecha real de Excel o texto
        AAAA-MM-DD, DD/MM/AAAA, DD-MM-AAAA o AAAA/MM/DD."""
        fecha, valida, _ = CargaService._parse_fecha(valor)
        return (fecha, None) if valida else (None, "Fecha inválida (use AAAA-MM-DD o DD/MM/AAAA).")

    @staticmethod
    def _edad_valida(valor):
        """EDAD → (int | None, motivo | None): entero de 0 a 120 (admite 45, 45.0, '45' o '45,0')."""
        ed = CargaService._a_numero(CargaService._txt(valor))
        if ed is None or not float(ed).is_integer():
            return None, "Debe ser un número entero."
        if not 0 <= ed <= 120:
            return None, "Edad fuera de rango (0 a 120)."
        return int(ed), None

    def _errores_prestador(self, lk: dict, cod: str, nit: str, razon: str,
                           tolerante: bool = False) -> list[tuple]:
        """PASO 3 · Prestador registrado: el código de habilitación debe existir en 'prestadores' (activos)
        y su NIT y su razón social deben coincidir con los del archivo. Devuelve [(columna, valor, motivo)].
        tolerante (población objeto, como hasta ahora): el NIT se compara sin el dígito de verificación
        ('814006607-1' = '814006607') y la razón social sin espacios repetidos."""
        p = lk.get(cod)
        if not p:
            return [("cod_habilitacion", cod, "El prestador no está registrado en la tabla prestadores.")]
        errores = []
        nit_ok = (self._nit_base(nit) == self._nit_base(p["nit"])) if tolerante else nit == p["nit"]
        if not nit_ok:
            errores.append(("nit_prestador", nit,
                            f"El NIT no coincide con el prestador registrado (esperado: {p['nit']})."))
        razon_ok = (self._razon_comparable(razon) == self._razon_comparable(p["razon"]) if tolerante
                    else razon.casefold() == p["razon"].casefold())
        if not razon_ok:
            errores.append(("razon_social", razon, "La razón social no coincide con el prestador registrado."))
        return errores

    @staticmethod
    def _raw_sus(canon: str, fila):
        """Valor crudo de la columna `canon` en una fila de población susceptible (estructura fija)."""
        i = SUS_IDX[canon]
        return fila[i] if i < len(fila) else None

    def _datos_susceptible(self, datos: list):
        """PASO 2 (población susceptible): valida los DATOS de TODAS las filas, sin consultar la base,
        y acumula los errores (fila, columna, valor, motivo); no se detiene en el primero.
        Las filas de datos empiezan en la fila 2 del Excel. Generador: informa el avance y devuelve
        la lista de errores."""
        errores = []
        raw = self._raw_sus
        total, cada = len(datos), _cada(len(datos))

        def err(nfila, canon, valor, motivo):
            errores.append({"fila": nfila, "columna": ETIQUETA_BASENT.get(canon, canon),
                            "valor": "" if valor is None else str(valor), "motivo": motivo})

        for pos, fila in enumerate(datos):
            nfila = pos + 2  # +1 por encabezado, +1 por índice base 0
            if pos % cada == 0:
                yield _progreso("datos", pos, total, f"Validando datos: fila {_fmt(pos + 1)} de {_fmt(total)}…")

            # 1) OBLIGATORIOS: vacío, nulo, solo espacios o "basura" (NULL, N/A, "-"…) → error.
            #    Las demás reglas de esa columna no se aplican (evita reportar dos veces el mismo campo).
            vacios = set()
            for canon in SUS_OBLIGATORIOS:
                valor = raw(canon, fila)
                if self._vacio(valor):
                    vacios.add(canon)
                    err(nfila, canon, valor, "Campo obligatorio vacío.")

            # 2) Fechas: nacimiento (obligatoria) y creatinina (opcional) con formato válido
            if "fecha_nacimiento" not in vacios:
                _, motivo = self._fecha_valida(raw("fecha_nacimiento", fila))
                if motivo:
                    err(nfila, "fecha_nacimiento", raw("fecha_nacimiento", fila), motivo)
            fc, fc_ok, fc_vacia = self._parse_fecha(raw("fecha_creatinina", fila))
            if not fc_vacia and not fc_ok and not self._vacio(raw("fecha_creatinina", fila)):
                err(nfila, "fecha_creatinina", raw("fecha_creatinina", fila), "Fecha inválida (use AAAA-MM-DD o DD/MM/AAAA).")

            # GENERO ∈ {F, M} (regla compartida con población objeto)
            if "genero" not in vacios and (motivo := self._motivo_genero(raw("genero", fila))):
                err(nfila, "genero", raw("genero", fila), motivo)

            # desc_tipo_poblacion: solo «Indígena» o «No indígena» (regla compartida). Vacío, otro texto o
            # una variante mal escrita → error con la fila y el valor hallado.
            dp_raw = raw("desc_tipo_poblacion", fila)
            if motivo := self._motivo_tipo_poblacion(dp_raw, "desc_tipo_poblacion", nfila):
                err(nfila, "desc_tipo_poblacion", dp_raw, motivo)

            # ZONA ∈ {R1,R2,U1,U2} (regla compartida)
            if "zona" not in vacios and (motivo := self._motivo_zona(raw("zona", fila))):
                err(nfila, "zona", raw("zona", fila), motivo)

            # (DEPARTAMENTO y MUNICIPIO contra el catálogo se validan en el paso 3)

            # REGIMEN: únicamente S o C (regla compartida). Se guarda el nombre completo
            # (Subsidiado / Contributivo), igual que en población objeto.
            if "regimen" not in vacios and (motivo := self._motivo_regimen(raw("regimen", fila))):
                err(nfila, "regimen", raw("regimen", fila), motivo)

            # PATOLOGIA ∈ {HTA, DM, MIXTO, ERC}
            pa = self._txt(raw("patologia", fila)).upper()
            if "patologia" not in vacios and pa not in PATOLOGIA_CANON:
                err(nfila, "patologia", raw("patologia", fila), "Valor no permitido (solo HTA, DM, MIXTO o ERC).")

            # EstadiodeERC ∈ {1,2,3A,3B,4,5,SIN ESTADIO}
            es = self._txt(raw("estadio_erc", fila)).upper()
            if "estadio_erc" not in vacios and es not in ESTADIO_CANON:
                err(nfila, "estadio_erc", raw("estadio_erc", fila),
                    "Valor no permitido (solo 1, 2, 3A, 3B, 4, 5 o SIN ESTADIO).")

            # ModalidadPago ∈ {Cápita, PGP}
            mp = self._txt(raw("ModalidadPago", fila))
            if "ModalidadPago" not in vacios and mp.lower() not in MODALIDAD_CANON:
                err(nfila, "ModalidadPago", mp, "Valor no permitido (solo Cápita o PGP).")

            # Numéricos (opcionales): EDAD entero de 0 a 120; creatinina y TFG números (admite
            # coma decimal) que quepan en la columna NUMERIC(8,3)
            if not self._vacio(raw("edad", fila)):
                _, motivo = self._edad_valida(raw("edad", fila))     # regla compartida
                if motivo:
                    err(nfila, "edad", raw("edad", fila), motivo)
            for canon in ("creatinina", "tfg"):
                if self._vacio(raw(canon, fila)):
                    continue
                n = self._a_numero(self._txt(raw(canon, fila)))
                if n is None:
                    err(nfila, canon, raw(canon, fila), "Debe ser un valor numérico (ej. 1,25).")
                elif abs(n) >= MAX_NUMERIC_8_3:
                    err(nfila, canon, raw(canon, fila), "Valor fuera de rango (máximo 99999,999).")

            # Longitud máxima de las columnas de texto (evita que la base rechace la fila al insertar)
            for canon, mx in SUS_MAXLEN.items():
                if canon in vacios or canon not in SUS_IDX:
                    continue
                t = self._txt(raw(canon, fila))
                if len(t) > mx:
                    err(nfila, canon, t, f"Supera la longitud máxima de la columna ({mx} caracteres).")

            # (El prestador —NIT, código y razón social— se valida en el paso 3)
        return errores

    def _cruce_susceptible(self, datos: list):
        """PASO 3 (población susceptible): cruza cada fila con la base de datos.
          · Prestador: CODHABILITA debe existir en 'prestadores' (activos) y coincidir NIT y RAZONSOCIAL.
          · DEPARTAMENTO y MUNICIPIO: existen en el catálogo único y el municipio es del departamento.
        Solo se ejecuta si el paso 2 no tuvo errores (todos los obligatorios vienen diligenciados).
        Generador: informa el avance y devuelve la lista de errores."""
        errores = []
        raw = self._raw_sus
        lk = self._prestadores_lookup()
        total, cada = len(datos), _cada(len(datos))

        def err(nfila, canon, valor, motivo):
            errores.append({"fila": nfila, "columna": ETIQUETA_BASENT.get(canon, canon),
                            "valor": "" if valor is None else str(valor), "motivo": motivo})

        for pos, fila in enumerate(datos):
            nfila = pos + 2
            if pos % cada == 0:
                yield _progreso("cruce", pos, total,
                                f"Cruzando con la base de datos: fila {_fmt(pos + 1)} de {_fmt(total)}…")

            # Departamento y municipio contra el catálogo único (el mismo de los selectores)
            problema = self._error_geo(self._txt(raw("departamento", fila)), self._txt(raw("municipio", fila)))
            if problema:
                err(nfila, *problema)

            # Prestador registrado: código de habilitación + NIT + razón social (regla compartida)
            for problema in self._errores_prestador(lk, self._txt(raw("cod_habilitacion", fila)),
                                                    self._txt(raw("nit_prestador", fila)),
                                                    self._txt(raw("razon_social", fila))):
                err(nfila, *problema)
        return errores

    def _clasificar_existentes(self, datos: list, src_idx: dict, tabla: str = "base_pob_suceptible"):
        """Compara cada fila contra lo YA cargado en la tabla de población indicada
        (base_pob_suceptible por defecto; base_pob_objeto para la carga de población objeto).

        Reglas (en este orden):
          1) Duplicado EXACTO: coincide identificación + departamento + municipio +
             cod_habilitación → NO se carga (se omite) y se reporta como duplicado.
          2) Cambio de IPS: la identificación ya existe pero con cod_habilitación
             DIFERENTE → SÍ se carga, y se informa (prestador anterior vs nuevo).
        También se aplica el duplicado exacto DENTRO del mismo archivo.

        Devuelve (duplicados, cambios_ips, set_de_posiciones_a_omitir).
        """
        def raw(canon, fila):
            i = src_idx.get(canon)
            return fila[i] if (i is not None and i < len(fila)) else None

        # Identificaciones presentes en el archivo
        idents = sorted({self._txt(raw("identificacion", f)) for f in datos
                         if self._txt(raw("identificacion", f))})
        existentes: dict[str, list] = {}
        # Solo se permiten las dos tablas de población (el nombre va en el SQL)
        if tabla not in ("base_pob_suceptible", "base_pob_objeto"):
            raise ValueError(f"Tabla no permitida: {tabla}")
        if idents:
            # = ANY(arreglo): UN solo parámetro aunque el archivo traiga cientos de miles de
            # identificaciones (con IN se generaba un marcador por cada una)
            sql = text(f"""
                SELECT identificacion, departamento, municipio, cod_habilitacion, razon_social
                FROM {tabla} WHERE identificacion = ANY(:lst)
            """)
            for r in self.db.execute(sql, {"lst": idents}):
                m = r._mapping
                existentes.setdefault(self._txt(m["identificacion"]), []).append({
                    "dep": (m["departamento"] or "").strip(),
                    "mun": (m["municipio"] or "").strip(),
                    "cod": (m["cod_habilitacion"] or "").strip(),
                    "razon": (m["razon_social"] or "").strip(),
                })

        duplicados, cambios, omitir = [], [], set()
        vistos_archivo = set()   # key4 ya vistos dentro del propio archivo

        for pos, fila in enumerate(datos):
            nfila = pos + 2
            ident = self._txt(raw("identificacion", fila))
            dep = self._txt(raw("departamento", fila))
            mun = self._txt(raw("municipio", fila))
            cod = self._txt(raw("cod_habilitacion", fila))
            razon = self._txt(raw("razon_social", fila))
            key4 = (ident, dep.lower(), mun.lower(), cod)

            prev = existentes.get(ident, [])
            # 1) Duplicado exacto (contra BD o contra el propio archivo)
            exacto_bd = any(e["dep"].lower() == dep.lower() and e["mun"].lower() == mun.lower()
                            and e["cod"] == cod for e in prev)
            if exacto_bd or key4 in vistos_archivo:
                omitir.add(pos)
                duplicados.append({"fila": nfila, "identificacion": ident,
                                   "departamento": dep, "municipio": mun, "cod_habilitacion": cod})
                continue

            # 2) Cambio de IPS: misma identificación, distinto cod_habilitación en BD
            otro = next((e for e in prev if e["cod"] and e["cod"] != cod), None)
            if otro:
                cambios.append({
                    "fila": nfila, "identificacion": ident,
                    "cod_anterior": otro["cod"], "razon_anterior": otro["razon"],
                    "cod_nuevo": cod, "razon_nuevo": razon,
                    "mensaje": "Ahora lo manejará otra IPS.",
                })
            vistos_archivo.add(key4)

        return duplicados, cambios, omitir

    # ═══════════════════════ PROCESO DE CARGA EN 3 PASOS ═══════════════════════
    def procesar(self, tipo: str, nombre_archivo: str, contenido: bytes, actor: int):
        """Carga en 3 pasos (estructura → datos → cruce con la base y aceptación del cargue).
        GENERADOR: produce eventos {tipo: 'progreso', paso, etapa, porcentaje, mensaje} y, al final,
        UN evento {tipo: 'resultado', …} con el estado de cada paso y el resumen. No inserta nada
        hasta que los 3 pasos pasan; la inserción es todo o nada (una sola transacción)."""
        self._validar_tipo(tipo)
        resultado = yield from self._ejecutar_pasos(tipo, nombre_archivo, contenido, actor)
        if tipo == "medicamentos":
            # Base de medicamentos: el resultado siempre trae sus advertencias, separadas de los errores
            # (vacías si el proceso se detuvo antes del paso 3)
            resultado.setdefault("advertencias", [])
            resultado.setdefault("total_advertencias", len(resultado["advertencias"]))
        yield {"tipo": "resultado", **resultado}

    def cargar_excel(self, tipo: str, nombre_archivo: str, contenido: bytes, actor: int) -> dict:
        """Mismo proceso de 3 pasos, sin informar el avance (endpoint POST /cargas)."""
        resultado = None
        for evento in self.procesar(tipo, nombre_archivo, contenido, actor):
            if evento["tipo"] == "resultado":
                resultado = evento
        return resultado

    @staticmethod
    def mensaje_resultado(data: dict) -> str:
        """Mensaje para el usuario según el resultado del proceso."""
        # Base de medicamentos: advertencias del paso 3 (no bloquean la carga)
        adv = data.get("total_advertencias") or 0
        aviso_adv = f" {_fmt(adv)} advertencia(s) (no bloquean la carga)." if adv else ""
        if not data.get("cargado"):
            paso = data.get("paso_fallido")
            nombre = NOMBRES_PASOS.get(paso, "")
            # Población objeto: cuántos usuarios ya están en la Población Susceptible
            en_sus = (data.get("resumen_cruce") or {}).get("en_susceptible", 0)
            aviso = f"{_fmt(en_sus)} usuario(s) ya están en la Población Susceptible. " if en_sus else ""
            return (f"Paso {paso} ({nombre.lower()}): {data.get('total_errores', 0)} error(es). {aviso}"
                    "No se cargó ningún registro." + aviso_adv)
        return (f"Carga aceptada: {_fmt(data['filas_ok'])} registro(s) cargado(s), "
                f"{_fmt(data.get('omitidos_duplicado', 0))} duplicado(s) omitido(s), "
                f"{_fmt(data.get('total_cambios_ips', 0))} cambio(s) de IPS (id_carga {data['id_carga']})."
                + (f" {_fmt(data['modalidad_completada'])} registro(s) ya cargado(s) completado(s) con su "
                   "ModalidadPago." if data.get("modalidad_completada") else "")
                + aviso_adv)

    @staticmethod
    def _rechazo(paso: int, errores: list, total: int = 0, **extra) -> dict:
        """Resultado de un proceso detenido en el paso indicado: no se cargó ningún registro.
        extra: datos adicionales del paso (población objeto: en_susceptible y resumen_cruce)."""
        return {"cargado": False, "paso_fallido": paso, "pasos": _estado_pasos(paso, len(errores)),
                "total_filas": total, "total_errores": len(errores), "errores": errores,
                "duplicados": [], "cambios_ips": [], **extra}

    @staticmethod
    def _resumen_cruce(total: int, errores: list, en_susceptible: list) -> dict:
        """Resumen del paso 3 de población objeto: total de filas, filas válidas (sin ningún error de
        cruce), usuarios encontrados en la Población Susceptible y otros errores de cruce."""
        filas_con_error = {e["fila"] for e in errores}
        return {"total_filas": total, "filas_validas": total - len(filas_con_error),
                "en_susceptible": len(en_susceptible), "otros_errores": len(errores) - len(en_susceptible)}

    def _ejecutar_pasos(self, tipo: str, nombre_archivo: str, contenido: bytes, actor: int):
        """Ejecuta los 3 pasos en orden. Generador: informa el avance y devuelve el resultado."""
        # ── PASO 1 · ESTRUCTURA: archivo legible, no vacío, columnas exactas y con filas de datos ──
        yield _progreso("estructura", 0, 1, "Paso 1 · Leyendo el archivo…")
        encabezados, datos, error = yield from self._leer_archivo(tipo, contenido)
        if error:
            return self._rechazo(1, [{"fila": 1, "columna": "Archivo", "valor": "", "motivo": error}])
        estructura = self._estructura_exacta(encabezados, self._esperados(tipo))
        if estructura:
            return self._rechazo(1, estructura, len(datos))
        if not datos:
            return self._rechazo(1, [{"fila": 2, "columna": "Archivo", "valor": "",
                                      "motivo": "El archivo no contiene filas de datos (solo encabezados)."}])
        total = len(datos)
        yield _progreso("estructura", 1, 1, f"Paso 1 · Estructura válida: {_fmt(total)} fila(s) de datos.")

        # ── PASO 2 · DATOS POR FILA (sin consultar la base) ──
        if tipo == "susceptible":
            errores = yield from self._datos_susceptible(datos)
            normalizadas = None
        elif tipo == "objeto":
            errores, normalizadas = yield from self._datos_objeto(datos)
        else:
            errores, normalizadas = yield from self._datos_medicamentos(datos)
        if errores:
            return self._rechazo(2, errores, total)
        yield _progreso("datos", 1, 1, f"Paso 2 · Datos válidos en las {_fmt(total)} fila(s).")

        # ── PASO 3 · CRUCE CON LA BASE: prestador, departamento/municipio, duplicados, cambios de IPS ──
        #    (población objeto, además: usuarios que ya están en la Población Susceptible)
        extra = {}
        if tipo == "susceptible":
            errores = yield from self._cruce_susceptible(datos)
        elif tipo == "objeto":
            errores, en_susceptible = yield from self._cruce_objeto(normalizadas)
            extra = {"en_susceptible": en_susceptible,
                     "resumen_cruce": self._resumen_cruce(total, errores, en_susceptible)}
        else:
            # Base de medicamentos: los errores bloquean la carga; las advertencias (CUMS / ATC fuera de
            # los catálogos) solo se informan
            errores, advertencias = yield from self._cruce_medicamentos(normalizadas)
            extra = {"advertencias": advertencias, "total_advertencias": len(advertencias)}
        if errores:
            return self._rechazo(3, errores, total, **extra)
        yield _progreso("duplicados", 0, 1, "Paso 3 · Buscando duplicados y cambios de IPS…")
        if tipo == "susceptible":
            tabla, modelo, tipo_base = "base_pob_suceptible", BasePobSusceptible, "POB_SUCEPTIBLE"
            duplicados, cambios_ips, omitir = self._clasificar_existentes(datos, SUS_IDX, tabla)
            registros = [self._registro_susceptible(f) for pos, f in enumerate(datos) if pos not in omitir]
        elif tipo == "objeto":
            tabla, modelo, tipo_base = "base_pob_objeto", BasePobObjeto, "POB_OBJETO"
            src_idx = {col: i for i, (_, col) in enumerate(OBJ_COLUMNAS)}
            datos_txt = [[self._t(v) for v in f] for f in datos]
            duplicados, cambios_ips, omitir = self._clasificar_existentes(datos_txt, src_idx, tabla)
            registros = [self._registro_objeto(n) for pos, n in enumerate(normalizadas) if pos not in omitir]
        else:
            # Base de medicamentos: duplicado = mismo usuario + fecha de prestación + CUMS + prestador
            # (no aplica «cambio de IPS»: un usuario recibe medicamentos de varios prestadores)
            tabla, modelo, tipo_base = "base_medicamentos", BaseMedicamento, "MEDICAMENTOS"
            duplicados, omitir = self._duplicados_medicamentos(normalizadas)
            cambios_ips = []
            registros = [self._registro_medicamento(n) for pos, n in enumerate(normalizadas) if pos not in omitir]
        yield _progreso("duplicados", 1, 1, "Paso 3 · Cruce con la base de datos sin errores: se acepta el cargue.")

        # ── ACEPTACIÓN DEL CARGUE: nuevo id_carga + inserción por lotes, todo o nada ──
        try:
            id_carga = self.repo.crear_carga(tipo_base, nombre_archivo, actor)
            for r in registros:
                r["id_carga"] = id_carga
            cargados = yield from self._insertar(modelo, registros)
            # Población objeto: los duplicados exactos cargados antes del script 44 reciben su modalidad
            completados = self._completar_modalidad_objeto(normalizadas, omitir) if tipo == "objeto" else 0
            self.repo.cerrar_carga(id_carga, total, cargados, 0)
            auditoria_service.registrar(self.db, actor, tabla, id_carga, "CARGA_EXCEL",
                                        despues={"archivo": nombre_archivo, "total": total, "ok": cargados,
                                                 "error": 0, "duplicados": len(duplicados),
                                                 "cambios_ips": len(cambios_ips),
                                                 "modalidad_completada": completados})
            self.db.commit()
        except Exception as ex:
            self.db.rollback()                         # todo o nada: no queda ninguna fila ni la carga
            motivo = str(getattr(ex, "orig", ex)).splitlines()[0][:300]
            return self._rechazo(3, [{"fila": "-", "columna": "Base de datos", "valor": "",
                                      "motivo": f"No se pudo insertar; no se cargó ningún registro. Detalle: {motivo}"}],
                                 total)
        return {
            "cargado": True, "id_carga": id_carga, "paso_fallido": None, "pasos": _estado_pasos(None),
            "total_filas": total, "filas_ok": cargados, "filas_error": 0,
            "omitidos_duplicado": len(duplicados), "total_cambios_ips": len(cambios_ips),
            "modalidad_completada": completados,
            "total_errores": 0, "errores": [], "duplicados": duplicados, "cambios_ips": cambios_ips,
            "error_insercion_ejemplo": None,
            "resumen": {"total": total, "cargados": cargados, "omitidos_duplicado": len(duplicados),
                        "cambios_ips": len(cambios_ips), "con_error_insercion": 0},
            **extra,
        }

    def _registro_susceptible(self, fila) -> dict:
        """Fila de población susceptible ya validada → registro con los nombres REALES de las columnas."""
        registro = {col: self._convertir(col, fila[i] if i < len(fila) else None)
                    for col, i in SUS_IDX.items()}
        # Edad y curso de vida: se CONSERVAN tal cual vienen en el archivo; solo se calculan desde
        # la fecha de nacimiento cuando vienen vacíos. (El motor de la NT normaliza la etiqueta
        # de curso de vida al agrupar.)
        if registro.get("edad") in (None, ""):
            ed = self._edad_desde_fnac(registro.get("fecha_nacimiento"))
            if ed is not None:
                registro["edad"] = ed
        if not registro.get("curso_vida"):
            cvv = self._curso_vida_por_edad(registro.get("edad")
                                            or self._edad_desde_fnac(registro.get("fecha_nacimiento")))
            if cvv:
                registro["curso_vida"] = cvv
        return registro

    # ═══════════════════════ POBLACIÓN OBJETO (validación estricta) ═══════════════════════
    @staticmethod
    def _t(val) -> str:
        """Texto limpio de una celda (trim, sin '.0' de enteros) en forma Unicode NFC, para que
        «indígenas» escrito con tilde compuesta o combinada se compare igual."""
        return unicodedata.normalize("NFC", CargaService._txt(val))

    @staticmethod
    def _fila_vacia(f) -> bool:
        """True si la fila no trae ningún valor (todas sus celdas vacías o solo espacios)."""
        return f is None or all(v is None or (isinstance(v, str) and not v.strip()) for v in f)

    def _leer_archivo(self, tipo: str, contenido: bytes):
        """PASO 1 (lectura): abre el Excel y devuelve (encabezados_crudos, filas_de_datos, error).
        Susceptible: hoja «POB_SUSCEPTIBLE» si existe; si no, la hoja activa (como antes).
        Medicamentos: hoja «BASE MEDICAMENTOS» si existe; si no, la hoja activa.
        Objeto: hoja «BASE POBLACÓN OBJETO» (o «BASE POBLACIÓN OBJETO»);
        si el libro tiene una sola hoja, esa. Las filas totalmente vacías se descartan.
        Generador: informa el avance de lectura (filas leídas sobre el total de la hoja)."""
        from openpyxl import load_workbook
        try:
            wb = load_workbook(io.BytesIO(contenido), read_only=True, data_only=True)
        except Exception:
            return [], [], "No se pudo leer el archivo: debe ser un Excel .xlsx válido."
        if tipo == "objeto":
            objetivo = {_norm(OBJ_HOJA), _norm("BASE POBLACIÓN OBJETO")}
            hoja = next((n for n in wb.sheetnames if _norm(n) in objetivo), None)
            if hoja is None:
                if len(wb.sheetnames) == 1:
                    hoja = wb.sheetnames[0]
                else:
                    return [], [], (f'No se encontró la hoja "{OBJ_HOJA}". Hojas del archivo: '
                                    + ", ".join(wb.sheetnames) + ".")
            ws = wb[hoja]
        else:
            nombre_hoja = MED_HOJA if tipo == "medicamentos" else SUS_HOJA
            hoja = next((n for n in wb.sheetnames if _norm(n) == _norm(nombre_hoja)), None)
            ws = wb[hoja] if hoja else wb.active
        # Total de filas según la dimensión de la hoja (puede faltar en algunos archivos: entonces
        # la lectura se informa al terminar)
        total_hoja = ws.max_row or 0
        filas = ws.iter_rows(values_only=True)
        try:
            encabezados = list(next(filas))
        except StopIteration:
            encabezados = []
        if self._fila_vacia(encabezados):
            return [], [], "El archivo está vacío (no tiene encabezados ni datos)."
        datos, cada = [], _cada(total_hoja)
        # Susceptible: las columnas con fórmula de la plantilla (EDAD, CURSO DE VIDA) no cuentan para
        # decidir si la fila está vacía; así las filas con fórmula que no se diligenciaron se descartan
        ignorar = {SUS_IDX[c] for c in SUS_CALCULADAS} if tipo == "susceptible" else set()
        for n, f in enumerate(filas, start=2):
            if not self._fila_vacia([v for i, v in enumerate(f) if i not in ignorar]):
                datos.append(f)
            if total_hoja and n % cada == 0:
                yield _progreso("estructura", n, total_hoja,
                                f"Paso 1 · Leyendo el archivo: fila {_fmt(n)} de {_fmt(total_hoja)}…")
        return encabezados, datos, None

    @staticmethod
    def _estructura_exacta(encabezados: list, esperados: list[str]) -> list[dict]:
        """PASO 1 (columnas): verifica que el archivo tenga EXACTAMENTE las columnas esperadas, en
        orden y con los encabezados correctos (comparación sin distinguir mayúsculas, tildes ni
        espacios extra). Reporta cuál columna falta, está fuera de orden o sobra.
        Devuelve errores con el mismo formato del reporte (fila 1 = encabezados)."""
        enc = ["" if c is None else str(c).strip() for c in encabezados]
        while enc and not enc[-1]:          # celdas vacías al final de la fila no cuentan
            enc.pop()
        hallados = [_norm(e) for e in enc]
        errores = []

        def err(columna, valor, motivo):
            errores.append({"fila": 1, "columna": columna, "valor": valor, "motivo": motivo})

        for i, esperado in enumerate(esperados):
            pos = i + 1
            if i < len(enc) and hallados[i] == _norm(esperado):
                continue
            if _norm(esperado) in hallados:     # está, pero en otra posición
                j = hallados.index(_norm(esperado)) + 1
                err(esperado, enc[j - 1], f"Orden incorrecto: «{esperado}» está en la columna {j}; "
                                          f"debe ir en la columna {pos}.")
            else:
                err(esperado, enc[i] if i < len(enc) else "",
                    f"Falta la columna «{esperado}» (debe ir en la columna {pos}).")
        esperadas_norm = {_norm(e) for e in esperados}
        for j, (e, h) in enumerate(zip(enc, hallados), start=1):
            if e and h not in esperadas_norm:
                err(f"Columna {j}", e, f"Columna no permitida: el archivo debe tener exactamente "
                                       f"{len(esperados)} columnas.")
        return errores

    # (_fecha_objeto —solo dd/mm/aaaa— y _entero se reemplazaron por las reglas compartidas con la
    #  población susceptible: _fecha_valida y _edad_valida.)

    @staticmethod
    def _nit_base(nit: str) -> str:
        """NIT comparable: solo dígitos y sin dígito de verificación ('814006607-1' → '814006607')."""
        return re.sub(r"\D", "", (nit or "").split("-")[0])

    @staticmethod
    def _razon_comparable(r: str) -> str:
        """Razón social comparable: sin mayúsculas ni espacios repetidos (las tildes sí cuentan)."""
        return " ".join(unicodedata.normalize("NFC", r or "").casefold().split())

    def _datos_objeto(self, datos: list):
        """PASO 2 (población objeto): valida los DATOS de TODAS las filas, sin consultar la base
        (no se detiene en el primer error). Las filas de datos empiezan en la fila 2 del Excel.
        Las columnas que también tiene la población susceptible se validan con sus MISMAS reglas y
        mensajes (_motivo_genero, _motivo_zona, _motivo_regimen, _motivo_tipo_poblacion, _fecha_valida,
        _edad_valida); se conservan los controles propios de objeto: identificación alfanumérica,
        CODIGO SIRIS numérico, EDAD obligatoria y fecha de nacimiento no posterior a hoy.
        Generador: informa el avance y devuelve (errores, filas_normalizadas); cada fila normalizada
        es el texto limpio de sus columnas + '_fila', '_fnac' y '_edad' (ya convertidos)."""
        errores, normalizadas = [], []
        total, cada = len(datos), _cada(len(datos))

        for pos, fila in enumerate(datos):
            nfila = pos + 2
            if pos % cada == 0:
                yield _progreso("datos", pos, total, f"Validando datos: fila {_fmt(pos + 1)} de {_fmt(total)}…")
            crudo = {col: (fila[i] if i < len(fila) else None) for i, (_, col) in enumerate(OBJ_COLUMNAS)}
            t = {col: self._t(v) for col, v in crudo.items()}
            errores_fila = []

            def err(col, valor, motivo):
                errores_fila.append({"fila": nfila, "columna": OBJ_ETIQUETA.get(col, col),
                                     "valor": "" if valor is None else str(valor), "motivo": motivo})

            # 1) Obligatorios no vacíos (las 17 columnas que no son TELEFONO ni DIRECCION).
            #    Vacío = celda vacía, nula, solo espacios, invisibles o "basura" (NULL, N/A, "-"…).
            vacios = {col for _, col in OBJ_COLUMNAS if col not in OBJ_OPCIONALES and self._vacio(t[col])}
            for col in [c for _, c in OBJ_COLUMNAS if c in vacios]:
                err(col, t[col], "Campo obligatorio vacío.")
            # Lo que cuenta como vacío queda en blanco: las reglas siguientes no repiten el error
            # y los opcionales (TELEFONO, DIRECCION) con "NULL" o "-" se guardan como NULL
            for col in vacios | {c for c in OBJ_OPCIONALES if self._vacio(t[c])}:
                t[col] = ""

            # 2) Longitud máxima según la columna de la tabla
            for col, mx in OBJ_MAXLEN.items():
                if t[col] and len(t[col]) > mx:
                    err(col, t[col], f"Supera la longitud máxima de la columna ({mx} caracteres).")

            # 3) Numéricos: CODIGO SIRIS (solo dígitos; control propio de objeto) y EDAD (regla compartida:
            #    entero de 0 a 120)
            if t["codigoSiris"] and not t["codigoSiris"].isdigit():
                err("codigoSiris", t["codigoSiris"], "Debe ser numérico (solo dígitos).")
            edad = None
            if t["edad"]:
                edad, motivo = self._edad_valida(crudo["edad"])
                if motivo:
                    err("edad", t["edad"], motivo)

            # IDENTIFICACION: texto alfanumérico (letras y números, sin espacios ni símbolos; control propio)
            if t["identificacion"] and not t["identificacion"].isalnum():
                err("identificacion", t["identificacion"],
                    "Solo se permiten letras y números (sin espacios, puntos ni guiones).")

            # 4) Fecha de nacimiento: mismos formatos que la susceptible (regla compartida) y, además,
            #    no puede ser posterior a hoy (control propio de objeto)
            fnac = None
            if t["fecha_nacimiento"]:
                fnac, motivo = self._fecha_valida(crudo["fecha_nacimiento"])
                if not motivo and fnac > date.today():
                    fnac, motivo = None, "La fecha de nacimiento no puede ser posterior a hoy."
                if motivo:
                    err("fecha_nacimiento", t["fecha_nacimiento"], motivo)

            # 5) Listas cerradas: mismas reglas y mensajes de la población susceptible
            #    (sin espacios en los extremos; SEXO, AREA y TIPO DE POBLACION sin distinguir mayúsculas)
            if t["genero"] and (motivo := self._motivo_genero(t["genero"])):
                err("genero", t["genero"], motivo)
            if t["zona"] and (motivo := self._motivo_zona(t["zona"])):
                err("zona", t["zona"], motivo)
            if t["tipo_poblacion"] and (motivo := self._motivo_tipo_poblacion(
                    t["tipo_poblacion"], OBJ_ETIQUETA["tipo_poblacion"], nfila)):
                err("tipo_poblacion", t["tipo_poblacion"], motivo)
            if t["regimen"] and (motivo := self._motivo_regimen(t["regimen"])):
                err("regimen", t["regimen"], motivo)
            # ModalidadPago ∈ {Cápita, PGP}: misma regla y mensaje de la base de medicamentos
            if t["ModalidadPago"] and t["ModalidadPago"].lower() not in MODALIDAD_CANON:
                err("ModalidadPago", t["ModalidadPago"], "Valor no permitido (solo Cápita o PGP).")

            # (Prestador, departamento y municipio se cruzan con la base en el paso 3)
            errores.extend(errores_fila)
            if not errores_fila:
                normalizadas.append(dict(t, _fila=nfila, _fnac=fnac, _edad=edad))
        return errores, normalizadas

    def _cruce_objeto(self, normalizadas: list):
        """PASO 3 (población objeto): cruza cada fila (ya validada en el paso 2) con la base de datos.
          · Prestador registrado: el CODIGO HABILITACION debe existir en 'prestadores' (activos) y
            su NIT y su razón social deben coincidir con los del archivo (regla compartida con la
            susceptible; aquí el NIT se compara sin dígito de verificación, como hasta ahora).
          · Departamento y municipio según el catálogo ÚNICO (el mismo de los selectores).
          · Población Susceptible: el usuario (tipo de documento + identificación) NO puede estar ya en
            base_pob_suceptible (una sola consulta para todo el archivo; ver _en_susceptible).
        Generador: informa el avance y devuelve (errores, usuarios_en_susceptible)."""
        errores = []
        lk = self._prestadores_lookup()
        total, cada = len(normalizadas), _cada(len(normalizadas))

        for pos, t in enumerate(normalizadas):
            nfila = t["_fila"]
            if pos % cada == 0:
                yield _progreso("cruce", pos, total,
                                f"Cruzando con la base de datos: fila {_fmt(pos + 1)} de {_fmt(total)}…")

            def err(col, valor, motivo):
                errores.append({"fila": nfila, "columna": OBJ_ETIQUETA.get(col, col),
                                "valor": "" if valor is None else str(valor), "motivo": motivo})

            # Prestador registrado: código de habilitación + NIT + razón social (regla compartida)
            for problema in self._errores_prestador(lk, t["cod_habilitacion"], t["nit_prestador"],
                                                    t["razon_social"], tolerante=True):
                err(*problema)

            # Departamento y municipio: existen en el catálogo y el municipio es del departamento
            problema = self._error_geo(t["departamento"], t["municipio"])
            if problema:
                err(*problema)

        # Usuarios que ya están en la Población Susceptible: bloquean la carga como cualquier otro error
        yield _progreso("cruce", total, total, "Paso 3 · Comparando con la base de Población Susceptible…")
        en_susceptible = self._en_susceptible(normalizadas)
        for u in en_susceptible:
            errores.append({"fila": u["fila"], "columna": OBJ_ETIQUETA["identificacion"],
                            "valor": u["identificacion"], "motivo": MSG_EN_SUSCEPTIBLE.format(**u)})
        errores.sort(key=lambda e: e["fila"])        # los errores de cada fila quedan juntos
        return errores, en_susceptible

    @staticmethod
    def _clave_documento(tipo_id, identificacion) -> tuple[str, str]:
        """Clave de un usuario para cruzar las bases: tipo de documento + identificación, sin espacios
        en los extremos y en mayúsculas (« cc », « qa1 » → ('CC', 'QA1'))."""
        return CargaService._txt(tipo_id).upper(), CargaService._txt(identificacion).upper()

    def _en_susceptible(self, normalizadas: list) -> list[dict]:
        """Usuarios del archivo de población objeto que YA están en base_pob_suceptible: mismo tipo de
        documento + identificación, comparados sin espacios en los extremos y en mayúsculas.
        UNA sola consulta para todo el archivo (no una por fila): los pares del archivo van en dos
        arreglos (unnest) y se cruzan contra el índice ix_pobsus_documento (script 39).
        Devuelve, en el orden del archivo, [{fila, tipo_id, identificacion, nombre, razon_social,
        cod_habilitacion}]: tipo, identificación y nombre tal como vienen en el archivo; razón social y
        código, los del prestador con que figura en la Población Susceptible (el registro más reciente
        si figura varias veces)."""
        claves = sorted({self._clave_documento(t["tipo_id"], t["identificacion"]) for t in normalizadas})
        if not claves:
            return []
        sql = text("""
            SELECT DISTINCT ON (a.tipo, a.ident) a.tipo, a.ident, s.razon_social, s.cod_habilitacion
            FROM unnest(CAST(:tipos AS text[]), CAST(:idents AS text[])) AS a(tipo, ident)
            JOIN base_pob_suceptible s
              ON UPPER(TRIM(s.identificacion)) = a.ident AND UPPER(TRIM(s.tipo_id)) = a.tipo
            ORDER BY a.tipo, a.ident, s.id DESC
        """)
        filas = self.db.execute(sql, {"tipos": [c[0] for c in claves], "idents": [c[1] for c in claves]})
        hallados = {(r.tipo, r.ident): r for r in filas}
        usuarios = []
        for t in normalizadas:
            h = hallados.get(self._clave_documento(t["tipo_id"], t["identificacion"]))
            if h:
                usuarios.append({"fila": t["_fila"], "tipo_id": t["tipo_id"], "identificacion": t["identificacion"],
                                 "nombre": t["nombre_completo"], "razon_social": (h.razon_social or "").strip(),
                                 "cod_habilitacion": (h.cod_habilitacion or "").strip()})
        return usuarios

    @staticmethod
    def _registro_objeto(t: dict) -> dict:
        """Fila de población objeto ya validada → registro con los nombres REALES de base_pob_objeto.
        SEXO y AREA se guardan en mayúscula y TIPO DE POBLACION en su forma canónica («Indígena» /
        «No indígena»), porque la validación (compartida con la susceptible) no distingue mayúsculas."""
        return {
            "codigoSiris": t["codigoSiris"], "tipo_id": t["tipo_id"],
            "identificacion": t["identificacion"], "nombre_completo": t["nombre_completo"],
            "genero": t["genero"].upper(), "fecha_nacimiento": t["_fnac"], "edad": t["_edad"],
            "zona": t["zona"].upper(),
            "tipo_poblacion": DESC_TIPO_POB_CANON.get(_clave_tipo_pob(t["tipo_poblacion"]), t["tipo_poblacion"]),
            "telefono": t["telefono"] or None,
            "nit_prestador": t["nit_prestador"], "cod_habilitacion": t["cod_habilitacion"],
            "razon_social": t["razon_social"], "departamento": t["departamento"], "municipio": t["municipio"],
            "direccion": t["direccion"] or None,
            "regimen": OBJ_REGIMEN[t["regimen"]],      # S/C → Subsidiado/Contributivo
            "estado": t["estado"],
            "ModalidadPago": MODALIDAD_CANON[t["ModalidadPago"].lower()],   # 'Cápita' / 'PGP'
        }

    def _completar_modalidad_objeto(self, normalizadas: list, omitir: set) -> int:
        """Registros de Población Objeto cargados ANTES de la columna ModalidadPago (script 44) quedaron
        en NULL. Al volver a cargar el archivo, esas filas son «duplicado exacto» (no se insertan otra
        vez): aquí se les completa la modalidad del archivo, SOLO si la tenían vacía (nunca se cambia
        una ya cargada). Mismo criterio del duplicado exacto (_clasificar_existentes): identificación +
        departamento + municipio + código de habilitación. Una sola consulta; sin commit (va en la
        transacción de la carga: todo o nada). Devuelve cuántos registros se completaron."""
        filas = [normalizadas[pos] for pos in sorted(omitir)]
        if not filas:
            return 0
        r = self.db.execute(text("""
            UPDATE base_pob_objeto o SET "ModalidadPago" = v.modalidad
            FROM unnest(CAST(:idents AS text[]), CAST(:deps AS text[]), CAST(:muns AS text[]),
                        CAST(:cods AS text[]), CAST(:mods AS text[])) AS v(ident, dep, mun, cod, modalidad)
            WHERE o.identificacion = v.ident
              AND LOWER(TRIM(o.departamento)) = LOWER(v.dep)
              AND LOWER(TRIM(o.municipio)) = LOWER(v.mun)
              AND TRIM(o.cod_habilitacion) = v.cod
              AND (o."ModalidadPago" IS NULL OR TRIM(o."ModalidadPago") = '')
        """), {"idents": [t["identificacion"] for t in filas], "deps": [t["departamento"] for t in filas],
               "muns": [t["municipio"] for t in filas], "cods": [t["cod_habilitacion"] for t in filas],
               "mods": [MODALIDAD_CANON[t["ModalidadPago"].lower()] for t in filas]})
        return int(r.rowcount or 0)

    # ═══════════════════════ BASE DE MEDICAMENTOS ═══════════════════════
    def _datos_medicamentos(self, datos: list):
        """PASO 2 (base de medicamentos): valida los DATOS de TODAS las filas, sin consultar la base (no
        se detiene en el primer error). Las filas de datos empiezan en la fila 2 del Excel.
          · Obligatorias: todas menos direccion y telefono (mismo criterio de vacío de las otras bases).
          · Columnas de usuario y prestador: MISMAS reglas y mensajes de la población susceptible
            (genero F/M, zona R1/R2/U1/U2, regimen S/C, ModalidadPago Cápita/PGP, fecha de nacimiento).
          · FECHA PRESTACION: fecha válida, no posterior a hoy.
          · CODIGO CUMS: sin espacios en los extremos; se toma como texto aunque Excel lo traiga como
            número (19936296 → «19936296»). CODIGO ATC: sin espacios en los extremos y en mayúsculas.
            De los dos solo se valida la longitud máxima de su columna (30 y 20): NO se valida formato.
          · Longitud máxima de cada columna de texto según la tabla.
        Generador: informa el avance y devuelve (errores, filas_normalizadas); cada fila normalizada es
        el texto limpio de sus columnas + '_fila', '_fnac' y '_fpres' (fechas ya convertidas)."""
        errores, normalizadas = [], []
        total, cada = len(datos), _cada(len(datos))
        hoy = date.today()

        for pos, fila in enumerate(datos):
            nfila = pos + 2
            if pos % cada == 0:
                yield _progreso("datos", pos, total, f"Validando datos: fila {_fmt(pos + 1)} de {_fmt(total)}…")
            crudo = {col: (fila[i] if i < len(fila) else None) for i, (_, col) in enumerate(MED_COLUMNAS)}
            # Texto limpio: sin espacios en los extremos y sin el '.0' de un número entero de Excel
            t = {col: self._t(v) for col, v in crudo.items()}
            errores_fila = []

            def err(col, valor, motivo):
                errores_fila.append({"fila": nfila, "columna": MED_ETIQUETA.get(col, col),
                                     "valor": "" if valor is None else str(valor), "motivo": motivo})

            # 1) Obligatorios no vacíos (vacío = celda vacía, solo espacios, invisibles o NULL, N/A, "-"…)
            vacios = {col for _, col in MED_COLUMNAS if col not in MED_OPCIONALES and self._vacio(t[col])}
            for col in [c for _, c in MED_COLUMNAS if c in vacios]:
                err(col, t[col], "Campo obligatorio vacío.")
            for col in vacios | {c for c in MED_OPCIONALES if self._vacio(t[c])}:
                t[col] = ""

            # 2) CODIGO ATC en mayúsculas (CODIGO CUMS ya es texto sin espacios en los extremos)
            t["codigo_atc"] = t["codigo_atc"].upper()

            # 3) Longitud máxima según la columna de la tabla (CODIGO CUMS 30, CODIGO ATC 20…)
            for col, mx in MED_MAXLEN.items():
                if t[col] and len(t[col]) > mx:
                    err(col, t[col], f"Supera la longitud máxima de la columna ({mx} caracteres).")

            # 4) Fechas: nacimiento (regla compartida) y prestación (además, no posterior a hoy)
            fnac = fpres = None
            if t["fecha_nacimiento"]:
                fnac, motivo = self._fecha_valida(crudo["fecha_nacimiento"])
                if motivo:
                    err("fecha_nacimiento", t["fecha_nacimiento"], motivo)
            if t["fecha_prestacion"]:
                fpres, motivo = self._fecha_valida(crudo["fecha_prestacion"])
                if not motivo and fpres > hoy:
                    fpres, motivo = None, "La fecha de prestación no puede ser posterior a hoy."
                if motivo:
                    err("fecha_prestacion", t["fecha_prestacion"], motivo)

            # 5) Listas cerradas: mismas reglas y mensajes de la población susceptible
            if t["genero"] and (motivo := self._motivo_genero(t["genero"])):
                err("genero", t["genero"], motivo)
            if t["zona"] and (motivo := self._motivo_zona(t["zona"])):
                err("zona", t["zona"], motivo)
            if t["regimen"] and (motivo := self._motivo_regimen(t["regimen"])):
                err("regimen", t["regimen"], motivo)
            if t["ModalidadPago"] and t["ModalidadPago"].lower() not in MODALIDAD_CANON:
                err("ModalidadPago", t["ModalidadPago"], "Valor no permitido (solo Cápita o PGP).")

            # (Prestador, departamento y municipio se cruzan con la base en el paso 3)
            errores.extend(errores_fila)
            if not errores_fila:
                normalizadas.append(dict(t, _fila=nfila, _fnac=fnac, _fpres=fpres))
        return errores, normalizadas

    @staticmethod
    def _clave_codigo(valor) -> str:
        """CODIGO CUMS / ATC comparable: sin ningún espacio y en mayúsculas (« 19936296-11 » → '19936296-11')."""
        return "".join(str(valor or "").split()).upper()

    def _catalogos_medicamentos(self) -> tuple[set, set, set]:
        """Claves de los catálogos para las advertencias del paso 3 (una consulta por catálogo):
        (CUMS de cum_ium_catalogo, CUMS y ATC de nt_cv_catalogo_medicamentos), solo activos."""
        cum_ium = {self._clave_codigo(r[0]) for r in
                   self.db.execute(text("SELECT codigo FROM cum_ium_catalogo WHERE activo = TRUE"))}
        cat = self.db.execute(text(
            "SELECT codigo_cum, codigo_atc FROM nt_cv_catalogo_medicamentos WHERE activo = TRUE")).all()
        return (cum_ium, {self._clave_codigo(c) for c, _ in cat if c},
                {self._clave_codigo(a) for _, a in cat if a})

    def _cruce_medicamentos(self, normalizadas: list):
        """PASO 3 (base de medicamentos): cruza cada fila (ya validada en el paso 2) con la base de datos.
          ERRORES (bloquean la carga):
          · Prestador registrado: código de habilitación, NIT y razón social (regla compartida con la
            población susceptible).
          · Departamento y municipio según el catálogo ÚNICO.
          ADVERTENCIAS (NO bloquean la carga; se informan en el resultado y en el reporte):
          · CODIGO CUMS que no está en cum_ium_catalogo.
          · Medicamento que no está en el catálogo de medicamentos de la NT (nt_cv_catalogo_medicamentos):
            no coincide su CODIGO CUMS ni su CODIGO ATC.
          Los códigos se comparan sin espacios y sin distinguir mayúsculas.
        Generador: informa el avance y devuelve (errores, advertencias)."""
        errores, advertencias = [], []
        lk = self._prestadores_lookup()
        cum_ium, cat_cums, cat_atcs = self._catalogos_medicamentos()
        total, cada = len(normalizadas), _cada(len(normalizadas))

        for pos, t in enumerate(normalizadas):
            nfila = t["_fila"]
            if pos % cada == 0:
                yield _progreso("cruce", pos, total,
                                f"Cruzando con la base de datos: fila {_fmt(pos + 1)} de {_fmt(total)}…")

            def anotar(lista, col, valor, motivo):
                lista.append({"fila": nfila, "columna": MED_ETIQUETA.get(col, col),
                              "valor": "" if valor is None else str(valor), "motivo": motivo})

            # Errores: prestador registrado y departamento / municipio
            for problema in self._errores_prestador(lk, t["cod_habilitacion"], t["nit_prestador"],
                                                    t["razon_social"]):
                anotar(errores, *problema)
            problema = self._error_geo(t["departamento"], t["municipio"])
            if problema:
                anotar(errores, *problema)

            # Advertencias: CUMS / ATC fuera de los catálogos
            cum, atc = self._clave_codigo(t["codigo_cum"]), self._clave_codigo(t["codigo_atc"])
            if cum not in cum_ium:
                anotar(advertencias, "codigo_cum", t["codigo_cum"], MSG_CUMS_FUERA_CUM_IUM)
            if cum not in cat_cums and atc not in cat_atcs:
                advertencias.append({"fila": nfila, "columna": "CODIGO CUMS / CODIGO ATC",
                                     "valor": f"{t['codigo_cum']} / {t['codigo_atc']}",
                                     "motivo": MSG_FUERA_CATALOGO_NT})
        return errores, advertencias

    def _duplicados_medicamentos(self, normalizadas: list) -> tuple[list, set]:
        """Duplicados de la base de medicamentos: mismo usuario (tipo de documento + identificación) +
        FECHA PRESTACION + CODIGO CUMS + código de habilitación, ya cargado o repetido en el mismo
        archivo. No se cargan (se omiten) y se informan. Una sola consulta para todo el archivo.
        Devuelve (duplicados, posiciones_a_omitir)."""
        def clave(tipo_id, ident, fpres, cum, cod):
            return (self._txt(tipo_id).upper(), self._txt(ident).upper(), fpres,
                    self._clave_codigo(cum), self._txt(cod))

        idents = sorted({t["identificacion"] for t in normalizadas})
        existentes = set()
        if idents:
            sql = text("""
                SELECT tipo_id, identificacion, fecha_prestacion, codigo_cum, cod_habilitacion
                FROM base_medicamentos WHERE identificacion = ANY(:lst)
            """)
            existentes = {clave(*r) for r in self.db.execute(sql, {"lst": idents})}
        duplicados, omitir, vistos = [], set(), set()
        for pos, t in enumerate(normalizadas):
            k = clave(t["tipo_id"], t["identificacion"], t["_fpres"], t["codigo_cum"], t["cod_habilitacion"])
            if k in existentes or k in vistos:
                omitir.add(pos)
                duplicados.append({"fila": t["_fila"], "identificacion": t["identificacion"],
                                   "departamento": t["departamento"], "municipio": t["municipio"],
                                   "cod_habilitacion": t["cod_habilitacion"],
                                   "fecha_prestacion": t["_fpres"].isoformat(), "codigo_cum": t["codigo_cum"]})
                continue
            vistos.add(k)
        return duplicados, omitir

    @staticmethod
    def _registro_medicamento(t: dict) -> dict:
        """Fila de la base de medicamentos ya validada → registro con los nombres REALES de
        base_medicamentos. genero y zona en mayúscula, regimen S/C → Subsidiado/Contributivo y
        ModalidadPago en su forma canónica (como la población susceptible); CODIGO ATC en mayúsculas."""
        return {
            "tipo_id": t["tipo_id"], "identificacion": t["identificacion"],
            "nombre_completo": t["nombre_completo"], "fecha_nacimiento": t["_fnac"],
            "genero": t["genero"].upper(), "departamento": t["departamento"], "municipio": t["municipio"],
            "direccion": t["direccion"] or None, "zona": t["zona"].upper(), "telefono": t["telefono"] or None,
            "regimen": OBJ_REGIMEN[t["regimen"]],
            "fecha_prestacion": t["_fpres"], "codigo_cum": t["codigo_cum"], "codigo_atc": t["codigo_atc"],
            "nombre_medicamento": t["nombre_medicamento"],
            "nit_prestador": t["nit_prestador"], "cod_habilitacion": t["cod_habilitacion"],
            "razon_social": t["razon_social"], "codigoSiris": t["codigoSiris"],
            "ModalidadPago": MODALIDAD_CANON[t["ModalidadPago"].lower()],
        }

    # Filas por sentencia INSERT. SQLAlchemy las envía como un INSERT … VALUES (…), (…), …
    # en lugar de una sentencia por fila: es lo que permite cargar archivos de cientos de miles de filas.
    LOTE_INSERCION = 1000

    def _insertar(self, modelo, registros: list[dict]):
        """Inserta los registros en la tabla del modelo, de LOTE_INSERCION en LOTE_INSERCION, dentro
        de la transacción de la carga: TODO O NADA (el primer error se propaga y quien llama revierte).
        (Antes, en susceptible, un lote con error se reintentaba fila por fila y se cargaban las
        buenas; ya no: el paso 2 valida longitudes y numéricos para que la base no rechace filas.)
        Generador: informa el avance por lote insertado y devuelve cuántas filas insertó."""
        total = len(registros)
        if not total:
            yield _progreso("carga", 1, 1, "No hay registros nuevos que insertar (todos son duplicados).")
            return 0
        # Todas las filas con las mismas columnas (las que falten van en NULL), como exige el lote
        columnas = list(dict.fromkeys(k for r in registros for k in r))
        filas = [{c: r.get(c) for c in columnas} for r in registros]
        sentencia = insert(modelo.__table__)
        lotes = range(0, total, self.LOTE_INSERCION)
        cada = _cada(len(lotes))
        yield _progreso("carga", 0, total, f"Insertando registros: 0 de {_fmt(total)}…")
        for n, i in enumerate(lotes, start=1):
            self.db.execute(sentencia, filas[i:i + self.LOTE_INSERCION])
            if n % cada == 0 or n == len(lotes):
                hechas = min(i + self.LOTE_INSERCION, total)
                yield _progreso("carga", hechas, total, f"Insertando registros: {_fmt(hechas)} de {_fmt(total)}…")
        return total

    @staticmethod
    def _edad_desde_fnac(fnac) -> int | None:
        """Calcula la edad (años cumplidos) a partir de la fecha de nacimiento."""
        if not isinstance(fnac, (datetime, date)):
            return None
        f = fnac.date() if isinstance(fnac, datetime) else fnac
        hoy = date.today()
        edad = hoy.year - f.year - ((hoy.month, hoy.day) < (f.month, f.day))
        return edad if 0 <= edad <= 120 else None

    @staticmethod
    def _curso_vida_por_edad(edad) -> str | None:
        """Agrupa la edad en el curso de vida del Ministerio (grupos de la NT-RCCVM)."""
        if edad is None or edad == "":
            return None
        try:
            e = int(edad)
        except (TypeError, ValueError):
            return None
        if e <= 5:
            return "0-5"
        if e <= 11:
            return "6-11"
        if e <= 17:
            return "12-17"
        if e <= 26:
            return "18-26"
        if e <= 59:
            return "27-59"
        return "60+"

    @staticmethod
    def _a_numero(s: str):
        """Convierte un texto numérico a float tolerando separadores de miles y
        coma decimal (formato Colombia): '29,97'→29.97, '1.234,56'→1234.56,
        '0.8'→0.8, '999'→999."""
        t = s.strip()
        if "," in t and "." in t:
            t = t.replace(".", "").replace(",", ".")   # '.' miles, ',' decimal
        elif "," in t:
            t = t.replace(",", ".")                     # ',' decimal
        try:
            return float(t)
        except (TypeError, ValueError):
            return None

    @staticmethod
    def _convertir(col: str, val):
        if val is None:
            return None
        # Fechas: datetime de Excel o texto en los MISMOS formatos que acepta la validación
        # (AAAA-MM-DD, DD/MM/AAAA…). Antes solo se convertía AAAA-MM-DD y una fecha DD/MM/AAAA,
        # aunque pasaba la validación, se guardaba vacía.
        if col in FECHAS:
            fecha, _, _ = CargaService._parse_fecha(val)
            return fecha

        s = str(val).strip()
        up = s.upper()

        # estadio_erc: 'NA' y variantes se normalizan a 'SIN ESTADIO'
        if col == "estadio_erc":
            if up in SIN_ESTADIO_ALIAS:
                return SIN_ESTADIO
            if up in SENTINELAS:      # vacío real → también "sin estadio"
                return SIN_ESTADIO
            return up                 # '1', '2', '3A', '3B', '4', '5'

        # Valores basura → NULL
        if up in SENTINELAS:
            return None

        # Numéricos con coma decimal
        if col in NUM:
            return CargaService._a_numero(s)

        # Normalizaciones de dominio para que coincidan con los cálculos de la NT
        if col == "patologia":
            return PATOLOGIA_CANON.get(up, up)   # MIXTO → MIXTOS; DM / HTA
        if col == "regimen":
            # El archivo trae S / C (validado antes); se guarda el nombre completo
            return OBJ_REGIMEN.get(s.strip(), REGIMEN_CANON.get(s.strip().lower(), s))
        if col == "desc_tipo_poblacion":
            # Se guarda exactamente «Indígena» o «No indígena» (validado en el paso 2)
            return DESC_TIPO_POB_CANON.get(_clave_tipo_pob(s), s)
        if col == "ModalidadPago":
            return MODALIDAD_CANON.get(s.strip().lower(), s)   # 'Cápita' / 'PGP'
        if col == "genero":
            return up[:1]             # F / M
        if col == "codigoSiris":
            # Evita notación científica de Excel y recorta a la longitud de la columna
            if isinstance(val, float) and val.is_integer():
                s = str(int(val))
            return s[:MAX_SIRIS]
        if col == "identificacion":
            # Si Excel lo entregó como número, quitar el '.0' final
            if isinstance(val, float) and val.is_integer():
                return str(int(val))
            return s
        return s
