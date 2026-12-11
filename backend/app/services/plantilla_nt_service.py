"""Plantillas Excel de Nota Técnica NT-RCCVM.

Las plantillas son archivos Excel (.xlsx, .xlsm o .xls) guardados en app/data/plantillas_nt/.
Para publicar una nueva plantilla (o actualizar una existente) basta con
copiar el archivo en esa carpeta: el listado muestra la fecha de última
modificación real del archivo.

La plantilla vigente es la Plantilla Nota Tecnica 2027 V2 (PLANTILLA 1). Ya no se genera ni se usa la
antigua plantilla base «plantilla_NT-RCV.xlsx» (solo encabezados): si la carpeta no tiene un archivo,
el listado simplemente no lo muestra y la descarga de la NT responde «Plantilla no disponible».
"""
import re
from datetime import datetime
from pathlib import Path

from app.core.responses import ErrorNegocio

CARPETA = Path(__file__).resolve().parent.parent / "data" / "plantillas_nt"

# Formatos de Excel admitidos como plantilla → tipo MIME para la descarga
TIPOS_EXCEL = {
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    ".xlsm": "application/vnd.ms-excel.sheet.macroEnabled.12",
    ".xls": "application/vnd.ms-excel",
}


# ── Plantillas asignables a un prestador (prestadores.plantilla) ──
# CONVENCIÓN: la PLANTILLA N es el archivo .xlsx de esta carpeta cuyo nombre EMPIEZA por «N.»
#   PLANTILLA 1 → «1. NT RCV 2027 Nariño y Putumayo.xlsx»
#   PLANTILLA 2 → «2. …xlsx»      PLANTILLA 3 → «3. …xlsx»
# Basta con copiar (o reemplazar) el archivo aquí para que la descarga de las NT lo use.
# Solo .xlsx: el Excel de la NT se arma editando el paquete del archivo (ver plantilla_nt_excel).
PLANTILLAS_NT = {"PLANTILLA 1": "1", "PLANTILLA 2": "2", "PLANTILLA 3": "3"}
_PREFIJO = re.compile(r"^(\d+)\.")
# Archivos OFICIALES que se reconocen por su nombre exacto (sin el prefijo «N.»):
# la Plantilla_Nota_Tecnica_2027_V2 es la PLANTILLA 1. Sin esto, el archivo tal como se publica
# («Plantilla Nota Tecnica 2027 V2.xlsx») no se encontraba y la descarga respondía «Plantilla no disponible».
ARCHIVOS_OFICIALES = {"PLANTILLA NOTA TECNICA 2027 V2.XLSX": "PLANTILLA 1"}


def plantilla_de_archivo(nombre: str) -> str | None:
    """«1. NT RCV 2027….xlsx» o «Plantilla Nota Tecnica 2027 V2.xlsx» → «PLANTILLA 1»
    (None si el nombre no corresponde a ninguna)."""
    if nombre.startswith("~$") or Path(nombre).suffix.lower() != ".xlsx":
        return None                       # temporales de Excel abierto y formatos que no se editan
    oficial = ARCHIVOS_OFICIALES.get(re.sub(r"\s+", " ", nombre.strip()).upper())
    if oficial:
        return oficial
    m = _PREFIJO.match(nombre)
    return next((p for p, n in PLANTILLAS_NT.items() if n == m.group(1)), None) if m else None


def archivo_de_plantilla(plantilla: str) -> Path | None:
    """Archivo base de la plantilla asignada (el más reciente si hubiera varios con el mismo
    número). None si aún no está en la carpeta."""
    if not CARPETA.is_dir():
        return None
    candidatos = [f for f in CARPETA.iterdir() if f.is_file() and plantilla_de_archivo(f.name) == plantilla]
    return max(candidatos, key=lambda f: f.stat().st_mtime) if candidatos else None


def tipo_mime(ruta: Path) -> str:
    return TIPOS_EXCEL.get(ruta.suffix.lower(), "application/octet-stream")

def listar_plantillas() -> list[dict]:
    """Archivos Excel (.xlsx/.xlsm/.xls) de la carpeta de plantillas con su fecha
    de última modificación."""
    if not CARPETA.is_dir():
        return []
    filas = []
    for f in sorted(CARPETA.iterdir(), key=lambda p: p.name.lower()):
        if not f.is_file() or f.suffix.lower() not in TIPOS_EXCEL:
            continue
        if f.name.startswith("~$"):  # archivos temporales de Excel abiertos
            continue
        st = f.stat()
        filas.append({
            "nombre": f.name,
            # Plantilla que representa este archivo (PLANTILLA 1/2/3) o None si es otro formato
            "plantilla": plantilla_de_archivo(f.name),
            "fecha_modificacion": datetime.fromtimestamp(st.st_mtime).isoformat(timespec="seconds"),
            "tamano_kb": round(st.st_size / 1024, 1),
        })
    return filas


def ruta_plantilla(nombre: str) -> Path:
    """Ruta segura de una plantilla: solo nombres de archivo Excel dentro de la carpeta."""
    if Path(nombre).name != nombre or Path(nombre).suffix.lower() not in TIPOS_EXCEL:
        raise ErrorNegocio("Nombre de plantilla no válido.", 400)
    ruta = CARPETA / nombre
    if not ruta.is_file():
        raise ErrorNegocio("La plantilla no existe.", 404)
    return ruta
