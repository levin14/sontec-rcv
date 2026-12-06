"""Limpia una plantilla Excel de Nota Técnica (p. ej. «Plantilla Nota Tecnica 2027 V2.xlsx») ANTES de
copiarla a app/data/plantillas_nt y versionarla: le quita los registros de pacientes de ejemplo.

Las plantillas que publica la entidad traen datos reales de pacientes (identificación, nombre,
teléfono…) en las hojas de población y en la tabla dinámica de FILTROS. El Excel que descarga cada NT
no los usa (el generador los quita), pero el archivo de la plantilla sí los contiene: por eso se
versiona la copia LIMPIA y la original se guarda fuera del repositorio.

Qué hace (todo lo demás de la plantilla queda igual: hojas, fórmulas, NT_RCV, TARI, ANEXO 2, estilos…):
  · BASE POBLACION SUCEPTIBLE / BASE POBLACÓN OBJETO: quedan el encabezado y la fila 2 VACÍA con el
    formato de cada columna (el generador toma de la fila 2 el formato de los datos). Las Tablas de
    Excel de esas hojas (p. ej. «filtroEstadi», origen de la dinámica de FILTROS) quedan en A1:…2.
  · FILTROS: la tabla dinámica se conserva (campos, filtros, segmentaciones, dibujo) sin registros y
    marcada para actualizarse al abrir (la misma función que usa el generador).
  · calcChain.xml se quita (Excel la rehace) y las cadenas compartidas quedan solo con las que se usan.

Uso (desde la carpeta backend):
    .venv\\Scripts\\python scripts/limpiar_plantilla_nt.py "C:\\Descargas\\Plantilla Nota Tecnica 2027 V2.xlsx"
        → escribe la copia limpia en app/data/plantillas_nt/ con el mismo nombre.
    .venv\\Scripts\\python scripts/limpiar_plantilla_nt.py ORIGEN DESTINO
        → escribe la copia limpia en DESTINO.
    --reemplazar: permite que DESTINO sea el mismo ORIGEN (lo sobrescribe: respalde antes la original).

Al terminar verifica que no quede ninguna fila con datos en las hojas de población ni en FILTROS;
si quedara alguna, termina con código 1.
"""
import argparse
import io
import posixpath
import re
import sys
import zipfile
from pathlib import Path

# Permite ejecutarlo como «python scripts/limpiar_plantilla_nt.py» desde la carpeta backend
BACKEND = Path(__file__).resolve().parent.parent
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from app.services import plantilla_nt_excel as pe              # noqa: E402
from app.services.plantilla_nt_service import CARPETA         # noqa: E402

HOJA_FILTROS = "FILTROS"
PRIMERA_FILA_DATOS_FILTROS = 5      # FILTROS: filtros en A1:B2, encabezado de la dinámica en la fila 4


def limpiar(contenido: bytes) -> bytes:
    """Devuelve los bytes de la plantilla SIN registros de pacientes (ver el docstring del módulo)."""
    with zipfile.ZipFile(io.BytesIO(contenido)) as z:
        infos = z.infolist()
        partes = {i.filename: z.read(i.filename) for i in infos}

    hojas = pe._hojas_del_libro(partes)
    wb = partes["xl/workbook.xml"].decode("utf-8")
    for idx, h in enumerate(hojas):
        if h["nombre"] not in pe.COLUMNAS:          # solo las hojas de población
            continue
        ult = pe._letra(pe.COLUMNAS[h["nombre"]])
        xml = partes[h["ruta"]].decode("utf-8")

        def _filas(m):
            cuerpo = m.group(2)
            f1 = re.search(r'<row r="1"[^>]*>.*?</row>', cuerpo, re.S)
            f2 = re.search(r'(<row r="2"[^>]*>)(.*?)</row>', cuerpo, re.S)
            vacia = ""
            if f2:   # fila 2 sin valores ni fórmulas: solo la referencia y el estilo de cada celda
                celdas = "".join(f'<c r="{pe._attr(t, "r")}"'
                                 + (f' s="{pe._attr(t, "s")}"' if pe._attr(t, "s") else "") + "/>"
                                 for t in re.findall(r"<c\b[^>]*>", f2.group(2)))
                vacia = f2.group(1) + celdas + "</row>"
            return m.group(1) + (f1.group(0) if f1 else "") + vacia + m.group(3)

        xml = re.sub(r"(<sheetData>)(.*?)(</sheetData>)", _filas, xml, count=1, flags=re.S)
        xml = re.sub(r'<dimension ref="[^"]*"/>', f'<dimension ref="A1:{ult}2"/>', xml, count=1)
        xml = re.sub(r'(<autoFilter ref="[A-Z]+1:[A-Z]+)\d+(")', r"\g<1>2\g<2>", xml)
        partes[h["ruta"]] = xml.encode("utf-8")
        # Tablas de Excel de la hoja (p. ej. «filtroEstadi»): encabezado + fila 2
        for _, tipo, destino, externo in pe._relaciones(partes, h["ruta"]):
            if not externo and tipo.endswith("/table") and destino in partes:
                partes[destino] = re.sub(r'(\bref="[A-Z]+1:[A-Z]+)\d+(")', r"\g<1>2\g<2>",
                                         partes[destino].decode("utf-8")).encode("utf-8")
        # Filtro de la hoja (nombre definido _xlnm._FilterDatabase) hasta la fila 2
        wb = re.sub(rf'(<definedName name="_xlnm._FilterDatabase" localSheetId="{idx}"[^>]*>[^<]*!\$[A-Z]+\$1:\$[A-Z]+\$)\d+',
                    r"\g<1>2", wb)
    partes["xl/workbook.xml"] = wb.encode("utf-8")

    # Tablas dinámicas (FILTROS): sin registros, se actualizan al abrir
    pe._vaciar_tablas_dinamicas(partes, hojas)
    # calcChain apunta a celdas con fórmula que ya no existen: se quita (Excel la rehace al calcular)
    calc = {i for i, t, _, _ in pe._relaciones(partes, "xl/workbook.xml") if t.endswith("/calcChain")}
    if calc:
        pe._quitar_relaciones(partes, "xl/workbook.xml", calc)
    # Cadenas compartidas: solo las que siguen en uso (quita los nombres, teléfonos… de los pacientes)
    pe._compactar_cadenas(partes, [h["ruta"] for h in hojas])

    # Partes que ya no se alcanzan (registros de la caché de la dinámica, calcChain) y su tipo de contenido
    vivos = pe._alcanzables(partes)
    for p in list(partes):
        if p in ("[Content_Types].xml", "_rels/.rels"):
            continue
        if p.endswith(".rels") and "/_rels/" in "/" + p:
            dueno = posixpath.join(posixpath.dirname(posixpath.dirname(p)), posixpath.basename(p)[:-5])
            if dueno not in vivos:
                del partes[p]
        elif p not in vivos:
            del partes[p]
    ct = partes["[Content_Types].xml"].decode("utf-8")
    ct = re.sub(r"<Override\b[^>]*/>",
                lambda m: m.group(0) if (pe._attr(m.group(0), "PartName") or "").lstrip("/") in partes else "", ct)
    partes["[Content_Types].xml"] = ct.encode("utf-8")

    salida = io.BytesIO()
    with zipfile.ZipFile(salida, "w", zipfile.ZIP_DEFLATED) as z:
        for i in infos:                                # mismo orden de partes que la original
            if i.filename in partes:
                z.writestr(i, partes[i.filename], compress_type=zipfile.ZIP_DEFLATED)
    return salida.getvalue()


def filas_con_datos(contenido: bytes) -> dict[str, int]:
    """Filas con algún valor en las hojas de población (desde la fila 2) y en FILTROS (desde la fila 5),
    y registros guardados en las cachés de tablas dinámicas. En una plantilla limpia, todo en 0."""
    from openpyxl import load_workbook

    wb = load_workbook(io.BytesIO(contenido), read_only=True)
    conteo = {}
    for hoja, desde in ((pe.HOJA_SUSCEPTIBLE, 2), (pe.HOJA_OBJETO, 2), (HOJA_FILTROS, PRIMERA_FILA_DATOS_FILTROS)):
        if hoja in wb.sheetnames:
            conteo[hoja] = sum(1 for r in wb[hoja].iter_rows(min_row=desde, values_only=True)
                               if any(v not in (None, "") for v in r))
    with zipfile.ZipFile(io.BytesIO(contenido)) as z:
        conteo["registros de tablas dinámicas"] = sum(1 for n in z.namelist() if "pivotCacheRecords" in n)
    return conteo


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Quita los registros de pacientes de una plantilla de Nota Técnica.")
    ap.add_argument("origen", type=Path, help="Plantilla original (.xlsx) publicada por la entidad")
    ap.add_argument("destino", type=Path, nargs="?",
                    help=f"Archivo limpio (por omisión: {CARPETA} con el mismo nombre)")
    ap.add_argument("--reemplazar", action="store_true", help="Permite sobrescribir el ORIGEN")
    args = ap.parse_args(argv)

    origen = args.origen.resolve()
    destino = (args.destino or CARPETA / origen.name).resolve()
    if origen.suffix.lower() != ".xlsx" or not origen.is_file():
        print(f"ERROR: No es un archivo .xlsx existente: {origen}")
        return 2
    if destino == origen and not args.reemplazar:
        print("ERROR: El destino es el mismo archivo de origen. Respalde la original y use --reemplazar, "
              "o indique otro destino.")
        return 2

    contenido = origen.read_bytes()
    antes = filas_con_datos(contenido)
    limpio = limpiar(contenido)
    despues = filas_con_datos(limpio)
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_bytes(limpio)

    print(f"Origen : {origen} ({len(contenido) / 1_048_576:.1f} MB)")
    print(f"Destino: {destino} ({len(limpio) / 1_048_576:.1f} MB)")
    for clave in antes:
        print(f"  · {clave}: {antes[clave]} -> {despues.get(clave, 0)}")
    if any(despues.values()):
        print("ERROR: La copia aún tiene datos: revise la plantilla (¿cambió la estructura de sus hojas?).")
        return 1
    print("OK: Plantilla limpia: sin registros de pacientes. Ábrala en Excel para revisarla antes de versionarla.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
