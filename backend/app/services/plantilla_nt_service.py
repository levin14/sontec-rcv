"""Plantillas Excel de Nota Técnica NT-RCV.

Las plantillas son archivos Excel (.xlsx, .xlsm o .xls) guardados en app/data/plantillas_nt/.
Para publicar una nueva plantilla (o actualizar una existente) basta con
copiar el archivo en esa carpeta: el listado muestra la fecha de última
modificación real del archivo.

Si la carpeta no tiene la plantilla base, se genera automáticamente
(plantilla_NT-RCV.xlsx, solo encabezados):
  - SERVICIOS_TECNOLOGIAS: columnas de la tabla de servicios de la NT.
  - MEDICAMENTOS: columnas de la tabla de medicamentos de la NT.
Las columnas PATOLOGIA y ESTADIO traen lista desplegable con los valores válidos.
"""
import io
import re
from datetime import datetime
from pathlib import Path

from app.core.responses import ErrorNegocio

CARPETA = Path(__file__).resolve().parent.parent / "data" / "plantillas_nt"
PLANTILLA_BASE = "plantilla_NT-RCV.xlsx"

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


def plantilla_de_archivo(nombre: str) -> str | None:
    """«1. NT RCV 2027….xlsx» → «PLANTILLA 1» (None si el nombre no corresponde a ninguna)."""
    m = _PREFIJO.match(nombre)
    if not m or Path(nombre).suffix.lower() != ".xlsx" or nombre.startswith("~$"):
        return None
    return next((p for p, n in PLANTILLAS_NT.items() if n == m.group(1)), None)


def archivo_de_plantilla(plantilla: str) -> Path | None:
    """Archivo base de la plantilla asignada (el más reciente si hubiera varios con el mismo
    número). None si aún no está en la carpeta."""
    if not CARPETA.is_dir():
        return None
    candidatos = [f for f in CARPETA.iterdir() if f.is_file() and plantilla_de_archivo(f.name) == plantilla]
    return max(candidatos, key=lambda f: f.stat().st_mtime) if candidatos else None


def tipo_mime(ruta: Path) -> str:
    return TIPOS_EXCEL.get(ruta.suffix.lower(), "application/octet-stream")

PATOLOGIAS = ["DM", "HTA", "MIXTOS"]
ESTADIOS = ["1y2", "2", "3A", "3B", "4", "5", "SIN ESTADIO"]

HEADERS_SERVICIOS = [
    "PATOLOGIA", "ESTADIO", "CODIGO_CUPS", "DESCRIPCION", "DESC_AGRUPADOR",
    "FREC_GPC", "FREC_ANUAL", "FREC_MENSUAL", "POBLACION_ESPERADA", "TARIFA",
]
HEADERS_MEDICAMENTOS = [
    "CODIGO_CUM", "NOMBRE", "PRINCIPIO_ACTIVO", "CONCENTRACION", "VIA_ADMINISTRACION",
    "FREC_DIARIA", "FREC_MENSUAL", "POBLACION", "COSTO_UNITARIO",
]

FILAS_VALIDACION = 2000  # filas con lista desplegable en PATOLOGIA / ESTADIO


def plantilla_nt_bytes() -> bytes:
    try:
        from openpyxl import Workbook
        from openpyxl.styles import Font, PatternFill
        from openpyxl.worksheet.datavalidation import DataValidation
    except ImportError:
        raise ErrorNegocio("Falta la librería openpyxl en el backend.", 500)

    relleno = PatternFill("solid", fgColor="E6E6E6")

    def _encabezados(ws, cols):
        ws.append(cols)
        for i, nombre in enumerate(cols, start=1):
            c = ws.cell(row=1, column=i)
            c.font = Font(bold=True); c.fill = relleno
            ws.column_dimensions[c.column_letter].width = max(14, len(nombre) + 4)
        ws.freeze_panes = "A2"

    def _lista(ws, col_letra, valores):
        dv = DataValidation(type="list", formula1='"' + ",".join(valores) + '"', allow_blank=True)
        dv.error = "Valor no válido. Seleccione uno de la lista."
        dv.errorTitle = "Valor no válido"
        ws.add_data_validation(dv)
        dv.add(f"{col_letra}2:{col_letra}{FILAS_VALIDACION + 1}")

    wb = Workbook()
    ws1 = wb.active
    ws1.title = "SERVICIOS_TECNOLOGIAS"
    _encabezados(ws1, HEADERS_SERVICIOS)
    ws1.column_dimensions["D"].width = 50
    _lista(ws1, "A", PATOLOGIAS)
    _lista(ws1, "B", ESTADIOS)

    ws2 = wb.create_sheet("MEDICAMENTOS")
    _encabezados(ws2, HEADERS_MEDICAMENTOS)
    ws2.column_dimensions["B"].width = 40

    buf = io.BytesIO(); wb.save(buf)
    return buf.getvalue()


def _asegurar_base() -> None:
    CARPETA.mkdir(parents=True, exist_ok=True)
    base = CARPETA / PLANTILLA_BASE
    if not base.exists():
        base.write_bytes(plantilla_nt_bytes())


def listar_plantillas() -> list[dict]:
    """Archivos Excel (.xlsx/.xlsm/.xls) de la carpeta de plantillas con su fecha
    de última modificación."""
    _asegurar_base()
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
    _asegurar_base()
    if Path(nombre).name != nombre or Path(nombre).suffix.lower() not in TIPOS_EXCEL:
        raise ErrorNegocio("Nombre de plantilla no válido.", 400)
    ruta = CARPETA / nombre
    if not ruta.is_file():
        raise ErrorNegocio("La plantilla no existe.", 404)
    return ruta
