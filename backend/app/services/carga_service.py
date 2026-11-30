"""Carga de bases de población (Excel .xlsx) a base_pob_suceptible / base_pob_objeto.

Lee el Excel con openpyxl, mapea los encabezados a las columnas reales y
inserta las filas creando un registro en base_cargas. No recrea tablas.
"""
import io
import re
import unicodedata
from datetime import datetime, date

from sqlalchemy import insert, text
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


# Alias de encabezado → columna real en base_pob_suceptible.
# Incluye los encabezados REALES que exporta SONTEC (ej. TIPO, CODHABILITA,
# RAZONSOCIAL, DRESCPOBLAC, FNACIMIENTO, FechaCreatinina, EstadiodeERC), ya
# normalizados (minúsculas, sin acentos ni separadores).
ALIAS_SUS = {
    "tipo_id": "tipo_id", "tipo_documento": "tipo_id", "tipo_doc": "tipo_id", "tipo": "tipo_id",
    "identificacion": "identificacion", "documento": "identificacion", "id": "identificacion",
    "nombre_completo": "nombre_completo", "nombres": "nombre_completo", "nombre": "nombre_completo",
    "fecha_nacimiento": "fecha_nacimiento", "fec_nacimiento": "fecha_nacimiento", "fnacimiento": "fecha_nacimiento",
    "edad": "edad", "curso_vida": "curso_vida", "cursovida": "curso_vida",
    "genero": "genero", "sexo": "genero",
    "estado": "estado", "tipo_poblacion": "tipo_poblacion",
    "desc_tipo_poblacion": "desc_tipo_poblacion", "descripcion_tipo_poblacion": "desc_tipo_poblacion",
    "drescpoblac": "desc_tipo_poblacion", "descpoblac": "desc_tipo_poblacion", "desc_poblacion": "desc_tipo_poblacion",
    "departamento": "departamento", "municipio": "municipio", "zona": "zona",
    # Nota: base_pob_suceptible NO tiene columna "direccion" (el PHP usa '' AS direccion),
    # por eso no se mapea; si llega en el Excel, se ignora sin romper el INSERT.
    "telefono": "telefono", "regimen": "regimen",
    "nit_prestador": "nit_prestador", "nit": "nit_prestador",
    "cod_habilitacion": "cod_habilitacion", "codigo_habilitacion": "cod_habilitacion", "codhabilita": "cod_habilitacion",
    "razon_social": "razon_social", "ips_primaria": "razon_social", "razonsocial": "razon_social",
    "patologia": "patologia",
    "creatinina": "creatinina", "resultado_creatinina": "creatinina",
    "fecha_creatinina": "fecha_creatinina", "fechacreatinina": "fecha_creatinina",
    "tfg": "tfg", "tasa_filtracion": "tfg",
    "estadio_erc": "estadio_erc", "estadio": "estadio_erc", "estadiodeerc": "estadio_erc", "estadio_de_erc": "estadio_erc",
    "codigosiris": "codigoSiris", "codigo_siris": "codigoSiris", "siris": "codigoSiris",
    "modalidadpago": "ModalidadPago", "modalidad_pago": "ModalidadPago", "modalidad": "ModalidadPago",
}
# Para objeto reutilizamos lo común (identificación + geo + prestador + régimen)
ALIAS_OBJ = {
    "tipo_id": "tipo_id", "tipo_documento": "tipo_id", "tipo": "tipo_id",
    "identificacion": "identificacion", "documento": "identificacion",
    "apellido1": "apellido1", "primer_apellido": "apellido1",
    "apellido2": "apellido2", "segundo_apellido": "apellido2",
    "nombre1": "nombre1", "primer_nombre": "nombre1",
    "nombre2": "nombre2", "segundo_nombre": "nombre2",
    "genero": "genero", "sexo": "genero",
    "fecha_nacimiento": "fecha_nacimiento", "fnacimiento": "fecha_nacimiento",
    "edad": "edad", "zona": "zona",
    "tipo_poblacion": "tipo_poblacion", "drescpoblac": "tipo_poblacion", "descpoblac": "tipo_poblacion",
    "telefono": "telefono",
    "nit_prestador": "nit_prestador", "nit": "nit_prestador",
    "cod_habilitacion": "cod_habilitacion", "codigo_habilitacion": "cod_habilitacion", "codhabilita": "cod_habilitacion",
    "razon_social": "razon_social", "razonsocial": "razon_social",
    "departamento": "departamento",
    "municipio": "municipio", "regimen": "regimen", "estado": "estado",
}

# Partes del nombre (encabezados separados) que se combinan en nombre_completo
PARTES_NOMBRE = ["nombre1", "nombre2", "apellido1", "apellido2",
                 "primer_nombre", "segundo_nombre", "primer_apellido", "segundo_apellido"]

# Columnas objetivo esperadas y requeridas por tipo (para validar estructura)
ESPERADAS = {
    "susceptible": ["tipo_id", "identificacion", "nombre_completo", "fecha_nacimiento", "edad",
                    "curso_vida", "genero", "estado", "tipo_poblacion", "departamento", "municipio",
                    "zona", "telefono", "regimen", "nit_prestador", "cod_habilitacion",
                    "razon_social", "patologia", "creatinina", "fecha_creatinina", "tfg", "estadio_erc", "codigoSiris"],
    "objeto": ["tipo_id", "identificacion", "apellido1", "apellido2", "nombre1", "nombre2",
               "genero", "fecha_nacimiento", "edad", "zona", "tipo_poblacion", "telefono",
               "nit_prestador", "cod_habilitacion", "razon_social", "departamento", "municipio",
               "regimen", "estado"],
}
# Mínimas obligatorias (si faltan, la carga se rechaza)
REQUERIDAS = {
    "susceptible": ["identificacion", "cod_habilitacion"],
    "objeto": ["identificacion", "cod_habilitacion"],
}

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
# forma canónica. Los acentos SÍ importan (DRESCPOBLAC).
GENERO_VALIDOS = {"F", "M"}
ZONA_VALIDOS = {"R1", "R2", "U1", "U2"}
REGIMEN_CANON = {"subsidiado": "Subsidiado", "contributivo": "Contributivo"}
DRESCPOBLAC_CANON = {
    "comunidades indígenas": "Comunidades indígenas",
    "otro grupo poblacional": "Otro grupo poblacional",
}
# PATOLOGIA: valores permitidos HTA, DM, MIXTO (se guarda 'MIXTO').
PATOLOGIA_CANON = {"HTA": "HTA", "DM": "DM", "MIXTO": "MIXTO"}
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
from app.models.poblacion import BasePobSusceptible, BasePobObjeto

# Columnas que NUNCA deben aparecer en la plantilla (el usuario no las diligencia)
COLS_EXCLUIR_PLANTILLA = {"id", "id_carga", "user_asignado"}


def _cols_tabla(modelo) -> list[str]:
    """Nombres reales de columnas del modelo (tal como están en la BD), sin las de control."""
    return [c.name for c in modelo.__table__.columns if c.name not in COLS_EXCLUIR_PLANTILLA]


PLANTILLA_HEADERS = {
    "susceptible": _cols_tabla(BasePobSusceptible),
    "objeto": _cols_tabla(BasePobObjeto),
}

# Etiqueta visible (BASENT) para el reporte de errores, por columna canónica
ETIQUETA_BASENT = {
    "identificacion": "IDENTIFICACION", "fecha_nacimiento": "FNACIMIENTO",
    "fecha_creatinina": "FechaCreatinina", "genero": "GENERO",
    "desc_tipo_poblacion": "DRESCPOBLAC", "zona": "ZONA", "regimen": "REGIMEN",
    "patologia": "PATOLOGIA", "estadio_erc": "EstadiodeERC", "nit_prestador": "NIT",
    "cod_habilitacion": "CODHABILITA", "razon_social": "RAZONSOCIAL",
    "departamento": "Departamento", "municipio": "Municipio",
    "ModalidadPago": "ModalidadPago",
    "tipo_id": "TIPO", "nombre_completo": "NOMBRE COMPLETO", "estado": "ESTADO",
    "tipo_poblacion": "TIPO POBLACION", "codigoSiris": "CODIGO SIRIS",
}

# Campos OBLIGATORIOS de población susceptible (en el orden del archivo). Si alguno viene vacío
# (celda vacía, nula, solo espacios o un valor "basura" de SENTINELAS como NULL, N/A o "-")
# se reporta «Campo obligatorio vacío.» y no se carga nada.
# Opcionales: telefono, creatinina, fecha_creatinina, tfg, edad y curso_vida (edad y curso de
# vida se calculan desde la fecha de nacimiento cuando vienen vacíos).
SUS_OBLIGATORIOS = [
    "tipo_id", "identificacion", "nombre_completo", "fecha_nacimiento", "genero", "estado",
    "tipo_poblacion", "desc_tipo_poblacion", "departamento", "municipio", "zona", "regimen",
    "nit_prestador", "cod_habilitacion", "razon_social", "patologia", "estadio_erc",
    "codigoSiris", "ModalidadPago",
]
# Caracteres invisibles que Excel puede dejar en una celda «vacía» (espacio de ancho cero, BOM…)
_INVISIBLES = dict.fromkeys(map(ord, "​‌‍⁠﻿"), None)


# ═══════════════════ POBLACIÓN OBJETO: estructura ESTRICTA de 18 columnas ═══════════════════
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
]
OBJ_ENCABEZADOS = [e for e, _ in OBJ_COLUMNAS]
OBJ_ETIQUETA = {c: e for e, c in OBJ_COLUMNAS}          # columna real → encabezado (para el reporte)
OBJ_OPCIONALES = {"telefono", "direccion"}             # las demás 16 son obligatorias
# Longitud máxima de cada columna de texto en base_pob_objeto (evita errores al insertar)
OBJ_MAXLEN = {"codigoSiris": 15, "tipo_id": 5, "identificacion": 25, "nombre_completo": 250,
              "zona": 5, "tipo_poblacion": 120, "telefono": 30, "nit_prestador": 20,
              "cod_habilitacion": 25, "razon_social": 250, "departamento": 100, "municipio": 100,
              "direccion": 250, "estado": 30}
# Listas cerradas: coincidencia EXACTA (con trim; respeta mayúsculas y tildes)
OBJ_SEXO = {"F", "M"}
OBJ_AREA = {"R1", "R2", "U1", "U2"}
OBJ_TIPO_POBLACION = {"Comunidades indígenas", "Otro grupo poblacional"}
OBJ_REGIMEN = {"S": "Subsidiado", "C": "Contributivo"}   # el archivo trae S/C; se guarda el nombre completo
OBJ_FECHA_RE = re.compile(r"(\d{2})/(\d{2})/(\d{4})")    # dd/mm/aaaa


class CargaService:
    def __init__(self, db: Session):
        self.db = db
        self.repo = AdminRepository(db)

    def plantilla_columnas(self, tipo: str) -> list[str]:
        """Devuelve los encabezados de la plantilla (estructura BASENT) para el tipo,
        sin las columnas autogeneradas/control (id, id_carga, etc.)."""
        if tipo not in PLANTILLA_HEADERS:
            raise ErrorNegocio("Tipo de base no válido (susceptible | objeto).", 422)
        # Población objeto: los 18 encabezados exactos del archivo (estructura estricta)
        if tipo == "objeto":
            return list(OBJ_ENCABEZADOS)
        return list(PLANTILLA_HEADERS[tipo])

    def plantilla_bytes(self, tipo: str) -> bytes:
        """Genera un Excel (.xlsx) con la fila de encabezados de la plantilla del tipo.
        Los encabezados son los de la estructura BASENT (los que el usuario diligencia),
        sin id ni id_carga ni columnas de control."""
        if tipo not in ("susceptible", "objeto"):
            raise ErrorNegocio("Tipo de base no válido (susceptible | objeto).", 422)
        from openpyxl import Workbook
        from openpyxl.styles import Font, PatternFill
        wb = Workbook()
        ws = wb.active
        # Población objeto: hoja y 18 encabezados exactos que exige la validación
        ws.title = "POB_SUSCEPTIBLE" if tipo == "susceptible" else OBJ_HOJA
        encabezados = PLANTILLA_HEADERS[tipo] if tipo == "susceptible" else OBJ_ENCABEZADOS
        ws.append(encabezados)
        # Estilo del encabezado (gris + negrita) y ancho de columnas
        relleno = PatternFill("solid", fgColor="E6E6E6")
        for i, _ in enumerate(encabezados, start=1):
            celda = ws.cell(row=1, column=i)
            celda.font = Font(bold=True)
            celda.fill = relleno
            ws.column_dimensions[celda.column_letter].width = 20
        ws.freeze_panes = "A2"
        buf = io.BytesIO()
        wb.save(buf)
        return buf.getvalue()

    def _leer_encabezados(self, contenido: bytes) -> list[str]:
        from openpyxl import load_workbook
        wb = load_workbook(io.BytesIO(contenido), read_only=True, data_only=True)
        ws = wb.active
        try:
            fila = next(ws.iter_rows(values_only=True))
        except StopIteration:
            raise ErrorNegocio("El archivo está vacío.", 422)
        return [_norm(str(c)) if c is not None else "" for c in fila]

    def analizar_estructura(self, tipo: str, contenido: bytes) -> dict:
        """Valida la estructura del Excel SIN insertar datos.
        Devuelve columnas reconocidas, faltantes (esperadas no halladas),
        no_reconocidas y si la estructura es válida."""
        if tipo not in ("susceptible", "objeto"):
            raise ErrorNegocio("Tipo de base no válido (susceptible | objeto).", 422)
        try:
            from openpyxl import load_workbook  # noqa: F401
        except ImportError:
            raise ErrorNegocio("Falta la librería openpyxl en el backend.", 500)
        # Población objeto: estructura estricta (18 columnas en orden) + validación de datos completa
        if tipo == "objeto":
            return self._analizar_objeto(contenido)

        alias = ALIAS_SUS if tipo == "susceptible" else ALIAS_OBJ
        encabezados = self._leer_encabezados(contenido)
        detectadas = [h for h in encabezados if h]
        # columnas destino que logramos mapear
        mapeadas = {alias[h] for h in encabezados if h in alias}
        # Las partes del nombre (nombre1/apellido1…) componen nombre_completo
        hay_partes_nombre = any(h in PARTES_NOMBRE for h in encabezados)
        if tipo == "susceptible" and hay_partes_nombre:
            mapeadas.add("nombre_completo")
        # edad y curso de vida se derivan de la fecha de nacimiento si no vienen
        if tipo == "susceptible" and "fecha_nacimiento" in mapeadas:
            mapeadas.update({"edad", "curso_vida"})
        reconocidas = sorted(mapeadas)
        # No consideramos "no reconocidas" a las partes del nombre (sí se usan)
        no_reconocidas = sorted(h for h in detectadas if h not in alias and h not in PARTES_NOMBRE)
        faltantes = [c for c in ESPERADAS[tipo] if c not in mapeadas]
        requeridas_faltantes = [c for c in REQUERIDAS[tipo] if c not in mapeadas]
        valido = len(requeridas_faltantes) == 0

        # ── Validación de calidad de datos (muestra de filas) ──
        advertencias = self._escanear_datos(tipo, contenido, alias) if valido else []

        return {
            "valido": valido,
            "columnas_detectadas": detectadas,
            "columnas_reconocidas": reconocidas,
            "columnas_no_reconocidas": no_reconocidas,
            "columnas_faltantes": faltantes,
            "requeridas_faltantes": requeridas_faltantes,
            "advertencias": advertencias,
            "mensaje": ("Estructura válida." if valido
                        else "Faltan columnas obligatorias: " + ", ".join(requeridas_faltantes)),
        }

    # Dominios válidos para las validaciones de datos de la NT-RCV
    PATOLOGIAS_VALIDAS = {"DM", "HTA", "MIXTO"}
    # 'SIN ESTADIO' es el nuevo valor para "sin estadio" (antes 'NA', que se acepta por compatibilidad)
    ESTADIOS_VALIDOS = {"1", "2", "3A", "3B", "4", "5", "SIN ESTADIO", "NA"}

    def _escanear_datos(self, tipo: str, contenido: bytes, alias: dict) -> list[str]:
        """Revisa TODAS las filas y devuelve advertencias legibles sobre calidad de los datos
        (sin bloquear la carga). Solo aplica a susceptible los chequeos de patología/estadio;
        para ambos revisa id y prestador. Antes se limitaba a 5000 filas: ya no hay tope
        (el modo read_only de openpyxl recorre el archivo sin cargarlo entero en memoria)."""
        from openpyxl import load_workbook
        wb = load_workbook(io.BytesIO(contenido), read_only=True, data_only=True)
        ws = wb.active
        it = ws.iter_rows(values_only=True)
        try:
            enc = [_norm(str(c)) if c is not None else "" for c in next(it)]
        except StopIteration:
            return ["El archivo no tiene filas de datos."]
        col_idx = {i: alias[h] for i, h in enumerate(enc) if h in alias}

        total = 0
        sin_id = sin_cod = pat_mal = est_mal = 0
        pat_ejemplos, est_ejemplos = set(), set()
        vistos, duplicados = set(), 0

        for fila in it:
            if fila is None or all(v is None for v in fila):
                continue
            total += 1
            reg = {col: fila[i] for i, col in col_idx.items() if i < len(fila)}

            ident = reg.get("identificacion")
            ident = str(ident).strip() if ident is not None else ""
            if not ident or ident.upper() in SENTINELAS:
                sin_id += 1
            else:
                if ident in vistos:
                    duplicados += 1
                vistos.add(ident)

            cod = reg.get("cod_habilitacion")
            if not (str(cod).strip() if cod is not None else ""):
                sin_cod += 1

            if tipo == "susceptible":
                pat = str(reg.get("patologia") or "").strip().upper()
                if pat and pat not in self.PATOLOGIAS_VALIDAS:
                    pat_mal += 1
                    if len(pat_ejemplos) < 5:
                        pat_ejemplos.add(pat)
                # _txt: un 3.0 numérico de Excel se lee como «3» (no como «3.0»)
                est = self._txt(reg.get("estadio_erc")).upper()
                if est and est.upper() not in SENTINELAS and est not in self.ESTADIOS_VALIDOS:
                    est_mal += 1
                    if len(est_ejemplos) < 5:
                        est_ejemplos.add(est)

        adv = []
        if sin_id:
            adv.append(f"{sin_id} fila(s) sin identificación: no se cargarán.")
        if duplicados:
            adv.append(f"{duplicados} identificación(es) duplicada(s) dentro del archivo.")
        if sin_cod:
            adv.append(f"{sin_cod} fila(s) sin código de habilitación: no aparecerán al filtrar por prestador.")
        if pat_mal:
            adv.append(f"{pat_mal} fila(s) con patología fuera de DM/HTA/MIXTO "
                       f"(ej.: {', '.join(sorted(pat_ejemplos))}).")
        if est_mal:
            # La validación estricta de «Cargar» rechaza estos valores: se avisa desde aquí
            adv.append(f"{est_mal} fila(s) con estadio fuera de 1/2/3A/3B/4/5/SIN ESTADIO "
                       f"(ej.: {', '.join(sorted(est_ejemplos))}): corríjalas, o la carga se rechazará.")
        if adv:   # deja claro que los conteos son sobre el archivo completo (ya no hay muestra)
            adv.append(f"Se revisaron las {total:,} fila(s) del archivo.".replace(",", "."))
        return adv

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

    def _validar_susceptible(self, datos: list, src_idx: dict, idx_nombre: list | None = None) -> list[dict]:
        """Valida TODAS las filas y acumula los errores (fila, columna, valor, motivo).
        No se detiene en el primero. Las filas de datos empiezan en la fila 2 del Excel.
        idx_nombre: índices de las partes del nombre (nombre1, apellido1…) por si el archivo no
        trae «nombre_completo» sino sus partes (así se arma al insertar)."""
        errores = []
        lk = self._prestadores_lookup()

        def raw(canon, fila):
            i = src_idx.get(canon)
            return fila[i] if (i is not None and i < len(fila)) else None

        def err(nfila, canon, valor, motivo):
            errores.append({"fila": nfila, "columna": ETIQUETA_BASENT.get(canon, canon),
                            "valor": "" if valor is None else str(valor), "motivo": motivo})

        def nombre(fila):
            """Nombre completo de la fila: la columna nombre_completo o, si viene vacía, sus partes."""
            v = raw("nombre_completo", fila)
            if not self._vacio(v) or not idx_nombre:
                return v
            partes = [self._txt(fila[i]) for i in idx_nombre if i < len(fila) and not self._vacio(fila[i])]
            return " ".join(partes) or v

        for pos, fila in enumerate(datos):
            nfila = pos + 2  # +1 por encabezado, +1 por índice base 0

            # 1) OBLIGATORIOS: vacío, nulo, solo espacios o "basura" (NULL, N/A, "-"…) → error.
            #    Las demás reglas de esa columna no se aplican (evita reportar dos veces el mismo campo).
            vacios = set()
            for canon in SUS_OBLIGATORIOS:
                valor = nombre(fila) if canon == "nombre_completo" else raw(canon, fila)
                if self._vacio(valor):
                    vacios.add(canon)
                    err(nfila, canon, valor, "Campo obligatorio vacío.")

            # 2) Fechas: nacimiento (obligatoria) y creatinina (opcional) con formato válido
            if "fecha_nacimiento" not in vacios:
                fn, fn_ok, _ = self._parse_fecha(raw("fecha_nacimiento", fila))
                if not fn_ok:
                    err(nfila, "fecha_nacimiento", raw("fecha_nacimiento", fila), "Fecha inválida (use AAAA-MM-DD o DD/MM/AAAA).")
            fc, fc_ok, fc_vacia = self._parse_fecha(raw("fecha_creatinina", fila))
            if not fc_vacia and not fc_ok and not self._vacio(raw("fecha_creatinina", fila)):
                err(nfila, "fecha_creatinina", raw("fecha_creatinina", fila), "Fecha inválida (use AAAA-MM-DD o DD/MM/AAAA).")

            # GENERO ∈ {F, M}
            g = self._txt(raw("genero", fila)).upper()
            if "genero" not in vacios and g not in GENERO_VALIDOS:
                err(nfila, "genero", raw("genero", fila), "Valor no permitido (solo F o M).")

            # DRESCPOBLAC
            dp = self._txt(raw("desc_tipo_poblacion", fila)).lower()
            if "desc_tipo_poblacion" not in vacios and dp not in DRESCPOBLAC_CANON:
                err(nfila, "desc_tipo_poblacion", raw("desc_tipo_poblacion", fila),
                    'Valor no permitido (solo "Comunidades indígenas" u "Otro grupo poblacional").')

            # ZONA ∈ {R1,R2,U1,U2}
            z = self._txt(raw("zona", fila)).upper()
            if "zona" not in vacios and z not in ZONA_VALIDOS:
                err(nfila, "zona", raw("zona", fila), "Valor no permitido (solo R1, R2, U1, U2).")

            # DEPARTAMENTO y MUNICIPIO: existen en el catálogo único y el municipio pertenece al
            # departamento (los vacíos ya se reportaron en el paso 1: no se repiten)
            if "departamento" not in vacios:
                problema = self._error_geo(self._txt(raw("departamento", fila)), self._txt(raw("municipio", fila)))
                if problema and problema[0] not in vacios:
                    err(nfila, *problema)

            # REGIMEN: únicamente S o C (exacto, en mayúscula; se quitan los espacios de los extremos).
            # Se guarda el nombre completo (Subsidiado / Contributivo), igual que en población objeto.
            rg = self._txt(raw("regimen", fila))
            if "regimen" not in vacios and rg not in OBJ_REGIMEN:
                err(nfila, "regimen", raw("regimen", fila), "Valor no permitido (solo S o C).")

            # PATOLOGIA ∈ {HTA, DM, MIXTO}
            pa = self._txt(raw("patologia", fila)).upper()
            if "patologia" not in vacios and pa not in PATOLOGIA_CANON:
                err(nfila, "patologia", raw("patologia", fila), "Valor no permitido (solo HTA, DM o MIXTO).")

            # EstadiodeERC ∈ {1,2,3A,3B,4,5,SIN ESTADIO}
            es = self._txt(raw("estadio_erc", fila)).upper()
            if "estadio_erc" not in vacios and es not in ESTADIO_CANON:
                err(nfila, "estadio_erc", raw("estadio_erc", fila),
                    "Valor no permitido (solo 1, 2, 3A, 3B, 4, 5 o SIN ESTADIO).")

            # ModalidadPago ∈ {Cápita, PGP}
            mp = self._txt(raw("ModalidadPago", fila))
            if "ModalidadPago" not in vacios and mp.lower() not in MODALIDAD_CANON:
                err(nfila, "ModalidadPago", mp, "Valor no permitido (solo Cápita o PGP).")

            # Prestador: CODHABILITA debe existir en 'prestadores' y coincidir NIT + RAZONSOCIAL
            cod = self._txt(raw("cod_habilitacion", fila))
            if "cod_habilitacion" in vacios:
                pass                                   # ya reportado como obligatorio vacío
            elif cod not in lk:
                err(nfila, "cod_habilitacion", cod, "El prestador no está registrado en la tabla prestadores.")
            else:
                p = lk[cod]
                nit = self._txt(raw("nit_prestador", fila))
                if "nit_prestador" not in vacios and nit != p["nit"]:
                    err(nfila, "nit_prestador", nit,
                        f"El NIT no coincide con el prestador registrado (esperado: {p['nit']}).")
                rz = self._txt(raw("razon_social", fila))
                if "razon_social" not in vacios and rz.casefold() != p["razon"].casefold():
                    err(nfila, "razon_social", rz,
                        "La razón social no coincide con el prestador registrado.")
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

    def cargar_excel(self, tipo: str, nombre_archivo: str, contenido: bytes, actor: int) -> dict:
        if tipo not in ("susceptible", "objeto"):
            raise ErrorNegocio("Tipo de base no válido (susceptible | objeto).", 422)
        try:
            from openpyxl import load_workbook
        except ImportError:
            raise ErrorNegocio("Falta la librería openpyxl en el backend.", 500)
        # Población objeto: flujo propio con validación estricta (la de susceptible no cambia)
        if tipo == "objeto":
            return self._cargar_objeto(nombre_archivo, contenido, actor)

        wb = load_workbook(io.BytesIO(contenido), read_only=True, data_only=True)
        ws = wb.active
        filas = ws.iter_rows(values_only=True)
        try:
            encabezados = [_norm(str(c)) if c is not None else "" for c in next(filas)]
        except StopIteration:
            raise ErrorNegocio("El archivo está vacío.", 422)

        alias = ALIAS_SUS if tipo == "susceptible" else ALIAS_OBJ
        tabla = "base_pob_suceptible" if tipo == "susceptible" else "base_pob_objeto"
        # Mapa índice-columna → columna real
        col_idx = {}
        for i, h in enumerate(encabezados):
            if h in alias:
                col_idx[i] = alias[h]
        # Mapa canónico → índice (para la validación por columna; último gana)
        src_idx = {}
        for i, h in enumerate(encabezados):
            if h in alias:
                src_idx[alias[h]] = i
        # Índices de las partes del nombre (para componer nombre_completo en susceptible)
        idx_nombre = [i for i, h in enumerate(encabezados) if h in PARTES_NOMBRE]
        # Validar columnas obligatorias según el tipo
        mapeadas = set(col_idx.values())
        req_faltan = [c for c in REQUERIDAS[tipo] if c not in mapeadas]
        if req_faltan:
            raise ErrorNegocio("El Excel no cumple la estructura. Faltan columnas obligatorias: "
                               + ", ".join(req_faltan), 422)

        # Materializar las filas de datos (descartando filas totalmente vacías)
        datos = [f for f in filas if not (f is None or all(v is None for v in f))]
        # El archivo debe traer al menos una fila de datos (no solo los encabezados)
        if not datos:
            raise ErrorNegocio(
                "El archivo no contiene filas de datos (solo encabezados). "
                "Diligencia la plantilla y vuelve a cargarla.", 422)

        # ── Validación estricta por columna + duplicados/cambios de IPS (susceptible) ──
        duplicados, cambios_ips, omitir = [], [], set()
        if tipo == "susceptible":
            errores = self._validar_susceptible(datos, src_idx, idx_nombre)
            if errores:
                # NO se inserta nada; se devuelve el reporte detallado para el frontend
                return {"cargado": False, "total_filas": len(datos),
                        "total_errores": len(errores), "errores": errores,
                        "duplicados": [], "cambios_ips": []}
            # Sin errores: clasificar duplicados exactos (omitir) y cambios de IPS (cargar)
            duplicados, cambios_ips, omitir = self._clasificar_existentes(datos, src_idx)

        tipo_base = "POB_SUCEPTIBLE" if tipo == "susceptible" else "POB_OBJETO"
        id_carga = self.repo.crear_carga(tipo_base, nombre_archivo, actor)

        err, total = 0, 0
        registros = []       # filas ya convertidas; se insertan al final, por lotes
        for pos, fila in enumerate(datos):
            total += 1
            if pos in omitir:          # duplicado exacto → no se inserta
                continue
            registro = {"id_carga": id_carga}
            for i, col in col_idx.items():
                val = fila[i] if i < len(fila) else None
                registro[col] = self._convertir(col, val)

            if tipo == "susceptible":
                # 1) Nombre completo a partir de las partes (ignorando basura como 'NONE')
                if not registro.get("nombre_completo") and idx_nombre:
                    partes = []
                    for i in idx_nombre:
                        v = fila[i] if i < len(fila) else None
                        if v is None:
                            continue
                        t = str(v).strip()
                        if t and t.upper() not in SENTINELAS:
                            partes.append(t)
                    if partes:
                        registro["nombre_completo"] = " ".join(partes)
                # 2) Edad y curso de vida: se CONSERVAN tal cual vienen en el archivo;
                #    solo se calculan desde la fecha de nacimiento cuando vienen vacíos.
                #    (El motor de la NT normaliza la etiqueta de curso de vida al agrupar.)
                if registro.get("edad") in (None, ""):
                    ed = self._edad_desde_fnac(registro.get("fecha_nacimiento"))
                    if ed is not None:
                        registro["edad"] = ed
                if not registro.get("curso_vida"):
                    cvv = self._curso_vida_por_edad(registro.get("edad")
                                                    or self._edad_desde_fnac(registro.get("fecha_nacimiento")))
                    if cvv:
                        registro["curso_vida"] = cvv

            if not registro.get("identificacion"):
                err += 1
                continue
            registros.append(registro)

        # Inserción por lotes (antes era una fila por sentencia, con un SAVEPOINT cada una)
        modelo = BasePobSusceptible if tipo == "susceptible" else BasePobObjeto
        ok_, err_lote, err_ejemplo = self._insertar_por_lotes(modelo, registros, tolerante=True)
        err += err_lote

        self.repo.cerrar_carga(id_carga, total, ok_, err)
        auditoria_service.registrar(self.db, actor, tabla, id_carga, "CARGA_EXCEL",
                                    despues={"archivo": nombre_archivo, "total": total, "ok": ok_,
                                             "error": err, "duplicados": len(duplicados),
                                             "cambios_ips": len(cambios_ips)})
        self.db.commit()
        return {
            "cargado": True, "id_carga": id_carga,
            "total_filas": total, "filas_ok": ok_, "filas_error": err,
            "omitidos_duplicado": len(duplicados), "total_cambios_ips": len(cambios_ips),
            "errores": [], "duplicados": duplicados, "cambios_ips": cambios_ips,
            "error_insercion_ejemplo": err_ejemplo,
            "resumen": {
                "total": total, "cargados": ok_,
                "omitidos_duplicado": len(duplicados), "cambios_ips": len(cambios_ips),
                "con_error_insercion": err,
            },
        }

    # ═══════════════════════ POBLACIÓN OBJETO (validación estricta) ═══════════════════════
    @staticmethod
    def _t(val) -> str:
        """Texto limpio de una celda (trim, sin '.0' de enteros) en forma Unicode NFC, para que
        «indígenas» escrito con tilde compuesta o combinada se compare igual."""
        return unicodedata.normalize("NFC", CargaService._txt(val))

    def _leer_hoja_objeto(self, contenido: bytes) -> tuple:
        """Abre la hoja de población objeto. Devuelve (encabezados_crudos, filas_de_datos, error).
        Busca la hoja «BASE POBLACÓN OBJETO» (o «BASE POBLACIÓN OBJETO»); si el libro tiene una
        sola hoja, usa esa. Las filas totalmente vacías se descartan."""
        from openpyxl import load_workbook
        try:
            wb = load_workbook(io.BytesIO(contenido), read_only=True, data_only=True)
        except Exception:
            raise ErrorNegocio("No se pudo leer el archivo: debe ser un Excel .xlsx válido.", 422)
        objetivo = {_norm(OBJ_HOJA), _norm("BASE POBLACIÓN OBJETO")}
        hoja = next((n for n in wb.sheetnames if _norm(n) in objetivo), None)
        if hoja is None:
            if len(wb.sheetnames) == 1:
                hoja = wb.sheetnames[0]
            else:
                return [], [], (f'No se encontró la hoja "{OBJ_HOJA}". Hojas del archivo: '
                                + ", ".join(wb.sheetnames) + ".")
        filas = wb[hoja].iter_rows(values_only=True)
        try:
            encabezados = list(next(filas))
        except StopIteration:
            return [], [], "El archivo está vacío (no tiene encabezados ni datos)."
        datos = [f for f in filas if not (f is None or all(v is None or str(v).strip() == "" for v in f))]
        return encabezados, datos, None

    @staticmethod
    def _estructura_objeto(encabezados: list) -> list[dict]:
        """Verifica que el archivo tenga EXACTAMENTE las 18 columnas, en orden y con los
        encabezados correctos (comparación sin distinguir mayúsculas, tildes ni espacios extra).
        Devuelve errores con el mismo formato del reporte (fila 1 = encabezados)."""
        enc = ["" if c is None else str(c).strip() for c in encabezados]
        while enc and not enc[-1]:          # celdas vacías al final de la fila no cuentan
            enc.pop()
        hallados = [_norm(e) for e in enc]
        errores = []

        def err(columna, valor, motivo):
            errores.append({"fila": 1, "columna": columna, "valor": valor, "motivo": motivo})

        for i, esperado in enumerate(OBJ_ENCABEZADOS):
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
        esperadas_norm = {_norm(e) for e in OBJ_ENCABEZADOS}
        for j, (e, h) in enumerate(zip(enc, hallados), start=1):
            if e and h not in esperadas_norm:
                err(f"Columna {j}", e, f"Columna no permitida: el archivo debe tener exactamente "
                                       f"{len(OBJ_ENCABEZADOS)} columnas.")
        return errores

    @staticmethod
    def _fecha_objeto(val):
        """FECHA NACIMIENTO → (date | None, motivo_error | None).
        Formato dd/mm/aaaa (texto). Si Excel la entrega como fecha real, también se acepta."""
        if isinstance(val, datetime):
            return val.date(), None
        if isinstance(val, date):
            return val, None
        s = str(val).strip()
        m = OBJ_FECHA_RE.fullmatch(s)
        if not m:
            return None, "Formato de fecha inválido (use dd/mm/aaaa, ej. 05/09/1980)."
        try:
            f = date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
        except ValueError:
            return None, "La fecha no existe en el calendario (revise día y mes)."
        if f > date.today():
            return None, "La fecha de nacimiento no puede ser posterior a hoy."
        return f, None

    @staticmethod
    def _entero(val):
        """EDAD / números enteros: acepta 45, 45.0 o '45'. Devuelve int o None si no es entero."""
        if isinstance(val, bool):
            return None
        if isinstance(val, int):
            return val
        if isinstance(val, float):
            return int(val) if val.is_integer() else None
        s = str(val).strip()
        return int(s) if re.fullmatch(r"\d+", s) else None

    @staticmethod
    def _nit_base(nit: str) -> str:
        """NIT comparable: solo dígitos y sin dígito de verificación ('814006607-1' → '814006607')."""
        return re.sub(r"\D", "", (nit or "").split("-")[0])

    @staticmethod
    def _razon_comparable(r: str) -> str:
        """Razón social comparable: sin mayúsculas ni espacios repetidos (las tildes sí cuentan)."""
        return " ".join(unicodedata.normalize("NFC", r or "").casefold().split())

    def _validar_objeto(self, datos: list) -> tuple[list[dict], list[dict]]:
        """Valida TODAS las filas (no se detiene en el primer error). Devuelve
        (errores, registros_convertidos). Las filas de datos empiezan en la fila 2 del Excel.
        Criterio de prestador: el CODIGO HABILITACION debe existir en 'prestadores' (activos) y
        su NIT y su razón social deben coincidir con los del archivo."""
        errores, registros = [], []
        lk = self._prestadores_lookup()

        for pos, fila in enumerate(datos):
            nfila = pos + 2
            crudo = {col: (fila[i] if i < len(fila) else None) for i, (_, col) in enumerate(OBJ_COLUMNAS)}
            t = {col: self._t(v) for col, v in crudo.items()}
            errores_fila = []

            def err(col, valor, motivo):
                errores_fila.append({"fila": nfila, "columna": OBJ_ETIQUETA.get(col, col),
                                     "valor": "" if valor is None else str(valor), "motivo": motivo})

            # 1) Obligatorios no vacíos (las 16 columnas que no son TELEFONO ni DIRECCION).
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

            # 3) Numéricos: CODIGO SIRIS (solo dígitos) y EDAD (entero 0–120)
            if t["codigoSiris"] and not t["codigoSiris"].isdigit():
                err("codigoSiris", t["codigoSiris"], "Debe ser numérico (solo dígitos).")
            edad = None
            if t["edad"]:
                edad = self._entero(crudo["edad"])
                if edad is None:
                    err("edad", t["edad"], "Debe ser un número entero.")
                elif not 0 <= edad <= 120:
                    err("edad", t["edad"], "Edad fuera de rango (0 a 120).")
                    edad = None

            # IDENTIFICACION: texto alfanumérico (letras y números, sin espacios ni símbolos)
            if t["identificacion"] and not t["identificacion"].isalnum():
                err("identificacion", t["identificacion"],
                    "Solo se permiten letras y números (sin espacios, puntos ni guiones).")

            # 4) Fecha de nacimiento dd/mm/aaaa, fecha real
            fnac = None
            if t["fecha_nacimiento"]:
                fnac, motivo = self._fecha_objeto(crudo["fecha_nacimiento"])
                if motivo:
                    err("fecha_nacimiento", t["fecha_nacimiento"], motivo)

            # 5) Listas cerradas (coincidencia exacta con trim; respeta mayúsculas y tildes)
            if t["genero"] and t["genero"] not in OBJ_SEXO:
                err("genero", t["genero"], "Valor no permitido (solo F o M).")
            if t["zona"] and t["zona"] not in OBJ_AREA:
                err("zona", t["zona"], "Valor no permitido (solo R1, R2, U1 o U2).")
            if t["tipo_poblacion"] and t["tipo_poblacion"] not in OBJ_TIPO_POBLACION:
                err("tipo_poblacion", t["tipo_poblacion"],
                    'Valor no permitido (solo "Comunidades indígenas" u "Otro grupo poblacional").')
            if t["regimen"] and t["regimen"] not in OBJ_REGIMEN:
                err("regimen", t["regimen"], "Valor no permitido (solo S o C).")

            # 6) Prestador registrado: código de habilitación + NIT + razón social
            cod = t["cod_habilitacion"]
            if cod:
                p = lk.get(cod)
                if not p:
                    err("cod_habilitacion", cod,
                        "Prestador no registrado: el código de habilitación no existe en la tabla de prestadores.")
                else:
                    if t["nit_prestador"] and self._nit_base(t["nit_prestador"]) != self._nit_base(p["nit"]):
                        err("nit_prestador", t["nit_prestador"],
                            f"Prestador no registrado: el NIT no corresponde al código {cod} (registrado: {p['nit']}).")
                    if t["razon_social"] and self._razon_comparable(t["razon_social"]) != self._razon_comparable(p["razon"]):
                        err("razon_social", t["razon_social"],
                            f"Prestador no registrado: la IPS no corresponde al código {cod} (registrada: {p['razon']}).")

            # 7) Departamento y municipio según el catálogo ÚNICO (el mismo de los selectores)
            # (los vacíos ya se reportaron en el paso 1 como «Campo obligatorio vacío»: no se repiten)
            dep, mun = t["departamento"], t["municipio"]
            problema = self._error_geo(dep, mun) if dep else None
            if problema and problema[1]:
                err(*problema)

            errores.extend(errores_fila)
            if not errores_fila:
                # Registro listo para insertar (nombres REALES de las columnas de base_pob_objeto)
                registros.append({
                    "codigoSiris": t["codigoSiris"], "tipo_id": t["tipo_id"],
                    "identificacion": t["identificacion"], "nombre_completo": t["nombre_completo"],
                    "genero": t["genero"], "fecha_nacimiento": fnac, "edad": edad,
                    "zona": t["zona"], "tipo_poblacion": t["tipo_poblacion"],
                    "telefono": t["telefono"] or None,
                    "nit_prestador": t["nit_prestador"], "cod_habilitacion": cod,
                    "razon_social": t["razon_social"], "departamento": dep, "municipio": mun,
                    "direccion": t["direccion"] or None,
                    "regimen": OBJ_REGIMEN[t["regimen"]],      # S/C → Subsidiado/Contributivo
                    "estado": t["estado"],
                })
        return errores, registros

    def _analizar_objeto(self, contenido: bytes) -> dict:
        """«Validar estructura» de población objeto: revisa la estructura y TODAS las filas
        SIN insertar. Devuelve el mismo formato que usa el frontend para susceptible."""
        encabezados, datos, error_hoja = self._leer_hoja_objeto(contenido)
        if error_hoja:
            return {"valido": False, "columnas_detectadas": [], "columnas_reconocidas": [],
                    "columnas_no_reconocidas": [], "columnas_faltantes": [], "requeridas_faltantes": [],
                    "errores_estructura": [{"fila": 1, "columna": "Hoja", "valor": "", "motivo": error_hoja}],
                    "advertencias": [], "mensaje": error_hoja}
        estructura = self._estructura_objeto(encabezados)
        enc_norm = {_norm(str(c)) for c in encabezados if c is not None}
        reconocidas = [e for e in OBJ_ENCABEZADOS if _norm(e) in enc_norm]
        faltantes = [e for e in OBJ_ENCABEZADOS if _norm(e) not in enc_norm]
        advertencias = []
        if not estructura:
            if not datos:
                advertencias.append("El archivo no tiene filas de datos (solo encabezados).")
            else:
                errores, _ = self._validar_objeto(datos)
                if errores:
                    filas_mal = len({e["fila"] for e in errores})
                    advertencias.append(f"{len(errores)} error(es) de datos en {filas_mal} de {len(datos)} fila(s). "
                                        "Al pulsar «Cargar» verá el detalle (fila, columna, valor y motivo) "
                                        "y no se cargará nada hasta corregirlos.")
                else:
                    advertencias.append(f"Las {len(datos)} fila(s) cumplen todas las validaciones.")
        valido = not estructura
        return {
            "valido": valido,
            "columnas_detectadas": [str(c).strip() for c in encabezados if c is not None and str(c).strip()],
            "columnas_reconocidas": reconocidas,
            "columnas_no_reconocidas": [],
            "columnas_faltantes": [],                    # en objeto no hay opcionales de estructura
            "requeridas_faltantes": faltantes,
            "errores_estructura": estructura,
            "advertencias": advertencias,
            "mensaje": ("Estructura válida." if valido
                        else f"La estructura no coincide con las {len(OBJ_ENCABEZADOS)} columnas esperadas."),
        }

    def _cargar_objeto(self, nombre_archivo: str, contenido: bytes, actor: int) -> dict:
        """Carga de POBLACIÓN OBJETO, todo o nada:
          1) Estructura exacta (18 columnas en orden) y archivo con datos.
          2) Validación de TODAS las filas; si hay al menos un error, no se inserta nada.
          3) Duplicados exactos (identificación + depto + municipio + cód. habilitación, contra la
             base y dentro del archivo) → se omiten; misma identificación con otro código de
             habilitación → se carga e informa como cambio de IPS (misma regla que susceptible).
          4) Inserción en una sola transacción con un nuevo id_carga; si algo falla, se revierte todo."""
        def rechazo(errores, total=0):
            return {"cargado": False, "total_filas": total, "total_errores": len(errores),
                    "errores": errores, "duplicados": [], "cambios_ips": []}

        encabezados, datos, error_hoja = self._leer_hoja_objeto(contenido)
        if error_hoja:
            return rechazo([{"fila": 1, "columna": "Hoja", "valor": "", "motivo": error_hoja}])
        estructura = self._estructura_objeto(encabezados)
        if estructura:
            return rechazo(estructura)
        if not datos:
            return rechazo([{"fila": 2, "columna": "Archivo", "valor": "",
                             "motivo": "El archivo no contiene filas de datos (solo encabezados)."}])

        errores, registros = self._validar_objeto(datos)
        if errores:
            return rechazo(errores, len(datos))

        # Duplicados / cambios de IPS contra base_pob_objeto (reutiliza la regla de susceptible)
        src_idx = {col: i for i, (_, col) in enumerate(OBJ_COLUMNAS)}
        datos_txt = [[self._t(v) for v in f] for f in datos]
        duplicados, cambios_ips, omitir = self._clasificar_existentes(datos_txt, src_idx, "base_pob_objeto")

        id_carga = self.repo.crear_carga("POB_OBJETO", nombre_archivo, actor)
        a_insertar = [dict(r, id_carga=id_carga) for pos, r in enumerate(registros) if pos not in omitir]
        if a_insertar:
            try:
                # Por lotes y sin tolerancia: el primer error revierte todo (todo o nada)
                self._insertar_por_lotes(BasePobObjeto, a_insertar, tolerante=False)
            except Exception as ex:
                self.db.rollback()                         # todo o nada: no queda ninguna fila ni la carga
                motivo = str(getattr(ex, "orig", ex)).splitlines()[0][:300]
                return rechazo([{"fila": "-", "columna": "Base de datos", "valor": "",
                                 "motivo": f"No se pudo insertar; no se cargó ningún registro. Detalle: {motivo}"}],
                               len(datos))

        total, cargados = len(datos), len(a_insertar)
        self.repo.cerrar_carga(id_carga, total, cargados, 0)
        auditoria_service.registrar(self.db, actor, "base_pob_objeto", id_carga, "CARGA_EXCEL",
                                    despues={"archivo": nombre_archivo, "total": total, "ok": cargados,
                                             "error": 0, "duplicados": len(duplicados),
                                             "cambios_ips": len(cambios_ips)})
        self.db.commit()
        return {
            "cargado": True, "id_carga": id_carga,
            "total_filas": total, "filas_ok": cargados, "filas_error": 0,
            "omitidos_duplicado": len(duplicados), "total_cambios_ips": len(cambios_ips),
            "errores": [], "duplicados": duplicados, "cambios_ips": cambios_ips,
            "error_insercion_ejemplo": None,
            "resumen": {"total": total, "cargados": cargados, "omitidos_duplicado": len(duplicados),
                        "cambios_ips": len(cambios_ips), "con_error_insercion": 0},
        }

    # Filas por sentencia INSERT. SQLAlchemy las envía como un INSERT … VALUES (…), (…), …
    # en lugar de una sentencia por fila: es lo que permite cargar archivos de cientos de miles de filas.
    LOTE_INSERCION = 1000

    def _insertar_por_lotes(self, modelo, registros: list[dict], tolerante: bool) -> tuple[int, int, str | None]:
        """Inserta los registros en la tabla del modelo, de LOTE_INSERCION en LOTE_INSERCION.
        Devuelve (insertadas, con_error, ejemplo_de_error).
          tolerante=True  (susceptible): si un lote falla, se reintenta ese lote fila por fila
                          (SAVEPOINT por fila) para insertar las buenas y contar las malas;
                          es el mismo resultado que antes, pero solo se paga el costo si hay errores.
          tolerante=False (objeto, todo o nada): el primer error se propaga y quien llama revierte."""
        if not registros:
            return 0, 0, None
        # Todas las filas con las mismas columnas (las que falten van en NULL), como exige el lote
        columnas = list(dict.fromkeys(k for r in registros for k in r))
        filas = [{c: r.get(c) for c in columnas} for r in registros]
        sentencia = insert(modelo.__table__)
        ok_, err, ejemplo = 0, 0, None
        for i in range(0, len(filas), self.LOTE_INSERCION):
            lote = filas[i:i + self.LOTE_INSERCION]
            if not tolerante:
                self.db.execute(sentencia, lote)
                ok_ += len(lote)
                continue
            try:
                with self.db.begin_nested():
                    self.db.execute(sentencia, lote)
                ok_ += len(lote)
            except Exception:
                # Algún registro del lote falló: se separan las filas buenas de las malas
                for fila in lote:
                    try:
                        with self.db.begin_nested():
                            self.db.execute(sentencia, [fila])
                        ok_ += 1
                    except Exception as ex:
                        err += 1
                        if ejemplo is None:   # solo el mensaje raíz, para diagnóstico
                            ejemplo = str(getattr(ex, "orig", ex)).splitlines()[0][:300]
        return ok_, err, ejemplo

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
        """Agrupa la edad en el curso de vida del Ministerio (grupos de la NT-RCV)."""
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
        # Fechas (datetime de Excel o texto ISO)
        if col in FECHAS:
            if isinstance(val, (datetime, date)):
                return val.date() if isinstance(val, datetime) else val
            try:
                return datetime.strptime(str(val)[:10], "%Y-%m-%d").date()
            except Exception:
                return None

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
            return DRESCPOBLAC_CANON.get(s.strip().lower(), s)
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
