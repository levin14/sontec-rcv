"""Llenado de la PLANTILLA OFICIAL de Nota Técnica (Plantilla Nota Tecnica 2027 V1).

Genera el .xlsx de descarga "Descargar NT-RCV (Excel)" a partir del archivo
oficial guardado en app/data/plantilla_oficial/:

  · BASE POBLACION SUCEPTIBLE  → se llena desde la fila 2 con la población de la NT
  · BASE POBLACÓN OBJETO       → se llena desde la fila 2 con la población de la NT
  · NT_RCV OK                  → se conserva intacta; sus fórmulas (COUNTIF/COUNTIFS)
                                 leen las dos hojas BASE y Excel las recalcula al abrir
  · DEFINICION DE VARIABLES, GUIAS DE PRACTICAS CLINCIAS, ANEXO 1 INDICADORES DE
    RESULTAD y FICHA TECNICA DE INDICADORES → se conservan intactas
  · Hoja3, ANEXO 2 y Hoja1 → se quitan (ninguna hoja conservada las usa)

¿Por qué no openpyxl? Al guardar, openpyxl reconstruye el libro completo y pierde
o daña partes que la plantilla sí tiene (comentarios encadenados, imágenes,
configuración de impresión…), y Excel muestra «Encontramos un problema con
contenido». Aquí el archivo se edita "quirúrgicamente": solo se reescribe el XML
de las filas de datos de las dos hojas BASE y lo demás se copia byte a byte.

Las hojas que no se conservan se quitan del libro junto con todo lo que solo
ellas usaban (dibujos, imágenes, vínculos externos, nombres definidos…), las
cadenas compartidas se compactan a las que siguen en uso, se elimina calcChain
(Excel lo reconstruye) y se marca fullCalcOnLoad para recalcular al abrir.
"""
from __future__ import annotations

import io
import posixpath
import re
import zipfile
from datetime import date, datetime
from decimal import Decimal
from functools import lru_cache
from pathlib import Path
from xml.sax.saxutils import escape

RUTA_PLANTILLA = (Path(__file__).resolve().parent.parent / "data" / "plantilla_oficial"
                  / "Plantilla Nota Tecnica 2027 V1.xlsx")

HOJA_SUSCEPTIBLE = "BASE POBLACION SUCEPTIBLE"
HOJA_OBJETO = "BASE POBLACÓN OBJETO"          # así está escrito en la plantilla (Ó, sin I)
HOJA_RESUMEN = "NT_RCV OK"
# Hojas que quedan en el archivo descargado (en el orden original de la plantilla);
# las demás (Hoja3, ANEXO 2, Hoja1) se quitan.
HOJAS_CONSERVAR = ("DEFINICION DE VARIABLES", HOJA_SUSCEPTIBLE, HOJA_OBJETO, HOJA_RESUMEN,
                   "GUIAS DE PRACTICAS CLINCIAS", "ANEXO 1 INDICADORES DE RESULTAD",
                   "FICHA TECNICA DE INDICADORES")

# Número de columnas de cada hoja BASE (A..X y A..R)
COLUMNAS = {HOJA_SUSCEPTIBLE: 24, HOJA_OBJETO: 18}
# Estilos que se fuerzan (columna → índice de estilo de styles.xml) porque el de la
# fila 2 de la plantilla no sirve: en OBJETO la IDENTIFICACION (C) viene con formato
# numérico "0"; se usa el estilo 104 (texto "@", alineado a la izquierda).
ESTILOS_FORZADOS = {HOJA_OBJETO: {"C": "104"}}

_NS_REL_DOC = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
_EPOCH_EXCEL = date(1899, 12, 30)
# Caracteres de control que no son válidos en XML 1.0
_CTRL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")


# ───────────────────────── utilidades de XML/paquete ─────────────────────────
def _letra(n: int) -> str:
    """1 → A, 24 → X, 27 → AA."""
    s = ""
    while n:
        n, r = divmod(n - 1, 26)
        s = chr(65 + r) + s
    return s


def _attr(tag: str, nombre: str) -> str | None:
    m = re.search(rf'\b{re.escape(nombre)}="([^"]*)"', tag)
    return m.group(1) if m else None


def _ruta_rels(parte: str) -> str:
    """xl/workbook.xml → xl/_rels/workbook.xml.rels"""
    d, b = posixpath.split(parte)
    return posixpath.join(d, "_rels", b + ".rels")


def _relaciones(partes: dict, parte: str) -> list[tuple[str, str, str, bool]]:
    """(Id, Type, destino_absoluto, es_externo) de las relaciones de una parte."""
    rels = partes.get(_ruta_rels(parte))
    if rels is None:
        return []
    base = posixpath.dirname(parte)
    salida = []
    for tag in re.findall(r"<Relationship\b[^>]*/>", rels.decode("utf-8")):
        destino, externo = _attr(tag, "Target") or "", _attr(tag, "TargetMode") == "External"
        if not externo:
            destino = (destino.lstrip("/") if destino.startswith("/")
                       else posixpath.normpath(posixpath.join(base, destino)))
        salida.append((_attr(tag, "Id"), _attr(tag, "Type") or "", destino, externo))
    return salida


def _quitar_relaciones(partes: dict, parte: str, ids: set[str]) -> None:
    ruta = _ruta_rels(parte)
    xml = partes[ruta].decode("utf-8")
    xml = re.sub(r"<Relationship\b[^>]*/>",
                 lambda m: "" if _attr(m.group(0), "Id") in ids else m.group(0), xml)
    partes[ruta] = xml.encode("utf-8")


def _alcanzables(partes: dict) -> set[str]:
    """Partes del paquete alcanzables desde _rels/.rels siguiendo las relaciones."""
    # Relaciones del paquete (raíz): docProps/* y xl/workbook.xml
    pila = [(_attr(tag, "Target") or "").lstrip("/")
            for tag in re.findall(r"<Relationship\b[^>]*/>", partes["_rels/.rels"].decode("utf-8"))
            if _attr(tag, "TargetMode") != "External"]
    vistos = {p for p in pila if p in partes}
    while pila:
        for _, _, destino, externo in _relaciones(partes, pila.pop()):
            if not externo and destino in partes and destino not in vistos:
                vistos.add(destino)
                pila.append(destino)
    return vistos


# ───────────────────── preparación de la plantilla (una vez) ─────────────────────
def _hojas_del_libro(partes: dict) -> list[dict]:
    """Hojas del libro en orden: nombre, r:id, ruta de la parte y etiqueta XML."""
    wb = partes["xl/workbook.xml"].decode("utf-8")
    destinos = {i: d for i, _, d, _ in _relaciones(partes, "xl/workbook.xml")}
    hojas = []
    for tag in re.findall(r"<sheet\b[^>]*/>", wb):
        rid = _attr(tag, "r:id")
        hojas.append({"nombre": _attr(tag, "name").replace("&amp;", "&"), "rid": rid,
                      "ruta": destinos.get(rid), "tag": tag})
    return hojas


def _estilos_fila2(xml_hoja: str, hoja: str) -> dict[str, str]:
    """Estilo (s="…") de cada columna en la fila 2 de la plantilla; si la celda no
    tiene estilo se usa el estilo por defecto de la columna (<col style>)."""
    estilos = {}
    m = re.search(r'<row r="2"[^>]*>(.*?)</row>', xml_hoja, re.S)
    if m:
        for tag in re.findall(r"<c\b[^>]*>", m.group(1)):
            col = re.match(r"[A-Z]+", _attr(tag, "r") or "")
            if col and _attr(tag, "s"):
                estilos[col.group(0)] = _attr(tag, "s")
    for tag in re.findall(r"<col\b[^>]*/>", xml_hoja):
        if _attr(tag, "style"):
            for n in range(int(_attr(tag, "min")), int(_attr(tag, "max")) + 1):
                estilos.setdefault(_letra(n), _attr(tag, "style"))
    estilos.update(ESTILOS_FORZADOS.get(hoja, {}))
    return estilos


def _compactar_cadenas(partes: dict, hojas: list[str]) -> None:
    """Deja en sharedStrings.xml solo las cadenas que usan las hojas conservadas
    y renumera las referencias (la plantilla trae ~27.000 cadenas, casi todas de
    las hojas que se quitan)."""
    ruta = "xl/sharedStrings.xml"
    if ruta not in partes:
        return
    sst = partes[ruta].decode("utf-8")
    items = re.findall(r"<si>.*?</si>|<si/>", sst, re.S)
    patron = re.compile(r'(<c\b[^>]*\bt="s"[^>]*>)<v>(\d+)</v>')
    nuevos, mapa, total = [], {}, 0
    for h in hojas:
        def _renumerar(m):
            nonlocal total
            viejo = int(m.group(2))
            if viejo not in mapa:
                mapa[viejo] = len(nuevos)
                nuevos.append(items[viejo])
            total += 1
            return f"{m.group(1)}<v>{mapa[viejo]}</v>"
        partes[h] = patron.sub(_renumerar, partes[h].decode("utf-8")).encode("utf-8")
    # Misma declaración y etiqueta <sst>, con los totales nuevos
    apertura = re.sub(r'\s+(count|uniqueCount)="\d+"', "", re.search(r"<sst\b[^>]*>", sst).group(0))
    apertura = apertura[:-1] + f' count="{total}" uniqueCount="{len(nuevos)}">'
    prologo = sst[:sst.index("<sst")]
    partes[ruta] = (prologo + apertura + "".join(nuevos) + "</sst>").encode("utf-8")


@lru_cache(maxsize=2)
def _preparar(ruta: str, mtime: float) -> dict:
    """Lee la plantilla oficial y deja un paquete base con solo las 3 hojas.
    Se cachea (por ruta + fecha de modificación) para no repetir el trabajo."""
    with zipfile.ZipFile(ruta) as z:
        orden = [i.filename for i in z.infolist()]
        partes = {n: z.read(n) for n in orden}

    hojas = _hojas_del_libro(partes)
    nombres = [h["nombre"] for h in hojas]
    for n in HOJAS_CONSERVAR:
        if n not in nombres:
            raise ValueError(f"La plantilla oficial no tiene la hoja «{n}».")
    conservar = [h for h in hojas if h["nombre"] in HOJAS_CONSERVAR]
    quitar = [h for h in hojas if h["nombre"] not in HOJAS_CONSERVAR]
    idx_viejo = {h["nombre"]: i for i, h in enumerate(hojas)}
    idx_nuevo = {h["nombre"]: i for i, h in enumerate(conservar)}

    wb = partes["xl/workbook.xml"].decode("utf-8")
    # 1) Quitar las hojas que no se conservan
    for h in quitar:
        wb = wb.replace(h["tag"], "")
    # 2) Nombres definidos: se quitan los de hojas eliminadas y los que apuntan a
    #    libros externos ([1]…); los locales se renumeran (localSheetId).
    def _nombre(m):
        tag, cuerpo = m.group(1), m.group(2)
        local = _attr(tag, "localSheetId")
        if re.search(r"\[\d+\]", cuerpo):
            return ""
        if local is not None:
            hoja = nombres[int(local)]
            if hoja not in idx_nuevo:
                return ""
            tag = tag.replace(f'localSheetId="{local}"', f'localSheetId="{idx_nuevo[hoja]}"')
        return f"{tag}{cuerpo}</definedName>"
    wb = re.sub(r"(<definedName\b[^>]*>)(.*?)</definedName>", _nombre, wb, flags=re.S)
    wb = re.sub(r"<definedNames>\s*</definedNames>", "", wb)
    # 3) Vínculos a libros externos: ninguna hoja conservada los usa → se quitan
    ids_externos = set(re.findall(r'<externalReference r:id="([^"]+)"/>', wb))
    wb = re.sub(r"<externalReferences>.*?</externalReferences>", "", wb, flags=re.S)
    # 4) Pestaña activa = la hoja que viene seleccionada (o la primera)
    activa = next((idx_nuevo[h["nombre"]] for h in conservar
                   if 'tabSelected="1"' in partes[h["ruta"]].decode("utf-8")[:3000]), 0)
    wb = re.sub(r'activeTab="\d+"', f'activeTab="{activa}"', wb)
    wb = re.sub(r'\s+firstSheet="\d+"', "", wb)
    # 5) Recalcular todo al abrir (las fórmulas de NT_RCV OK leen las hojas BASE)
    wb = re.sub(r"<calcPr\b([^>]*?)\s*/>",
                lambda m: "<calcPr" + re.sub(r'\s+fullCalcOnLoad="\d"', "", m.group(1)) + ' fullCalcOnLoad="1"/>', wb)
    # 6) Ruta local de quien guardó la plantilla (x15ac:absPath): no se publica
    wb = re.sub(r"<mc:AlternateContent\b[^>]*>(?:(?!</mc:AlternateContent>).)*absPath.*?</mc:AlternateContent>",
                "", wb, flags=re.S)
    partes["xl/workbook.xml"] = wb.encode("utf-8")

    # 7) Relaciones del libro: fuera hojas quitadas, vínculos externos y calcChain
    ids_fuera = {h["rid"] for h in quitar} | ids_externos
    ids_fuera |= {i for i, t, _, _ in _relaciones(partes, "xl/workbook.xml") if t.endswith("/calcChain")}
    _quitar_relaciones(partes, "xl/workbook.xml", ids_fuera)

    # 8) Hojas BASE: se dejan solo con la fila de encabezados (las filas de ejemplo
    #    se borran); se guardan sus estilos por columna para llenar después.
    estilos, rutas = {}, {}
    for h in conservar:
        if h["nombre"] in COLUMNAS:
            xml = partes[h["ruta"]].decode("utf-8")
            estilos[h["nombre"]] = _estilos_fila2(xml, h["nombre"])
            def _solo_encabezado(m):
                fila1 = re.search(r'<row r="1"[^>]*>.*?</row>', m.group(2), re.S)
                return m.group(1) + (fila1.group(0) if fila1 else "") + "<!--FILAS-->" + m.group(3)
            xml = re.sub(r"(<sheetData>)(.*?)(</sheetData>)", _solo_encabezado, xml, count=1, flags=re.S)
            partes[h["ruta"]] = xml.encode("utf-8")
            rutas[h["nombre"]] = h["ruta"]

    # 9) Cadenas compartidas: solo las que siguen en uso
    _compactar_cadenas(partes, [h["ruta"] for h in conservar])

    # 10) Quitar del paquete todo lo que ya no es alcanzable (hojas eliminadas,
    #     sus dibujos/imágenes/impresión, vínculos externos, calcChain…)
    vivos = _alcanzables(partes)
    for p in list(partes):
        es_rels = "/_rels/" in "/" + p and p.endswith(".rels")
        if p == "[Content_Types].xml" or p == "_rels/.rels":
            continue
        if es_rels:
            dueno = posixpath.join(posixpath.dirname(posixpath.dirname(p)), posixpath.basename(p)[:-5])
            if dueno not in vivos:
                del partes[p]
        elif p not in vivos:
            del partes[p]
    ct = partes["[Content_Types].xml"].decode("utf-8")
    ct = re.sub(r"<Override\b[^>]*/>",
                lambda m: m.group(0) if (_attr(m.group(0), "PartName") or "").lstrip("/") in partes else "", ct)
    partes["[Content_Types].xml"] = ct.encode("utf-8")

    # 11) docProps/app.xml: lista de hojas (y de rangos con nombre, p. ej. el área de
    #     impresión de ANEXO 1) acorde al nuevo libro
    if "docProps/app.xml" in partes:
        app = partes["docProps/app.xml"].decode("utf-8")
        hp = re.search(r"<HeadingPairs>.*?</HeadingPairs>", app, re.S)
        tp = re.search(r"<TitlesOfParts>.*?</TitlesOfParts>", app, re.S)
        etiquetas = re.findall(r"<vt:variant><vt:lpstr>([^<]*)</vt:lpstr></vt:variant>", hp.group(0)) if hp else []
        titulos_orig = re.findall(r"<vt:lpstr>([^<]*)</vt:lpstr>", tp.group(0)) if tp else []
        # Los primeros títulos son las hojas; el resto, rangos con nombre "'Hoja'!Nombre"
        rangos = [t for t in titulos_orig[len(hojas):]
                  if any(t.startswith(f"'{escape(h['nombre'])}'!") or t.startswith(f"{escape(h['nombre'])}!")
                         for h in conservar)]
        grupos = [(etiquetas[0] if etiquetas else "Hojas de cálculo", len(conservar))]
        if rangos:
            grupos.append((etiquetas[1] if len(etiquetas) > 1 else "Rangos con nombre", len(rangos)))
        pares = (f'<HeadingPairs><vt:vector size="{2 * len(grupos)}" baseType="variant">'
                 + "".join(f"<vt:variant><vt:lpstr>{e}</vt:lpstr></vt:variant><vt:variant><vt:i4>{n}</vt:i4></vt:variant>"
                           for e, n in grupos)
                 + "</vt:vector></HeadingPairs>")
        lista = [escape(h["nombre"]) for h in conservar] + rangos
        titulos = (f'<TitlesOfParts><vt:vector size="{len(lista)}" baseType="lpstr">'
                   + "".join(f"<vt:lpstr>{t}</vt:lpstr>" for t in lista)
                   + "</vt:vector></TitlesOfParts>")
        app = re.sub(r"<HeadingPairs>.*?</HeadingPairs>", pares, app, flags=re.S)
        app = re.sub(r"<TitlesOfParts>.*?</TitlesOfParts>", titulos, app, flags=re.S)
        partes["docProps/app.xml"] = app.encode("utf-8")

    return {"orden": [n for n in orden if n in partes], "partes": partes,
            "estilos": estilos, "rutas": rutas, "idx_nuevo": idx_nuevo}


# ───────────────────────────── escritura de filas ─────────────────────────────
def _celda(ref: str, valor, estilo: str | None) -> str:
    """XML de una celda. Texto como cadena en línea (inlineStr), números como
    número y fechas como número de serie de Excel (con el estilo de fecha)."""
    s = f' s="{estilo}"' if estilo else ""
    if valor is None or valor == "":
        return ""
    if isinstance(valor, bool):
        valor = "SI" if valor else "NO"
    if isinstance(valor, datetime):
        valor = valor.date()
    if isinstance(valor, date):
        return f'<c r="{ref}"{s}><v>{(valor - _EPOCH_EXCEL).days}</v></c>'
    if isinstance(valor, (int, float, Decimal)):
        num = float(valor) if isinstance(valor, Decimal) else valor
        if isinstance(num, float) and num.is_integer():
            num = int(num)
        return f'<c r="{ref}"{s}><v>{num}</v></c>'
    texto = _CTRL.sub("", str(valor))
    esp = ' xml:space="preserve"' if texto != texto.strip() else ""
    return f'<c r="{ref}"{s} t="inlineStr"><is><t{esp}>{escape(texto)}</t></is></c>'


def _llenar_hoja(xml: str, filas: list[list], n_cols: int, estilos: dict) -> str:
    letras = [_letra(i) for i in range(1, n_cols + 1)]
    bloques = []
    for i, fila in enumerate(filas, start=2):
        celdas = "".join(_celda(f"{l}{i}", v, estilos.get(l)) for l, v in zip(letras, fila))
        bloques.append(f'<row r="{i}" spans="1:{n_cols}">{celdas}</row>')
    ultima = max(len(filas) + 1, 1)
    xml = xml.replace("<!--FILAS-->", "".join(bloques), 1)
    ult_col = letras[-1]
    # Rango usado, autofiltro y formato condicional (duplicados de IDENTIFICACION)
    xml = re.sub(r'<dimension ref="[^"]*"/>', f'<dimension ref="A1:{ult_col}{ultima}"/>', xml, count=1)
    xml = re.sub(r'(<autoFilter ref=")([A-Z]+)1:[A-Z]+\d+(")', rf"\g<1>\g<2>1:{ult_col}{ultima}\g<3>", xml, count=1)
    xml = re.sub(r'(<conditionalFormatting sqref=")([A-Z]+)2:([A-Z]+)\d+(")',
                 rf"\g<1>\g<2>2:\g<3>{max(ultima, 2)}\g<4>", xml)
    return xml


def generar(filas_susceptible: list[list], filas_objeto: list[list]) -> bytes:
    """Devuelve los bytes del .xlsx con las hojas BASE llenas desde la fila 2.

    Cada fila es una lista con los valores en el orden de las columnas de la
    plantilla (24 para susceptible A..X, 18 para objeto A..R)."""
    if not RUTA_PLANTILLA.exists():
        raise FileNotFoundError(f"No se encontró la plantilla oficial: {RUTA_PLANTILLA.name}")
    base = _preparar(str(RUTA_PLANTILLA), RUTA_PLANTILLA.stat().st_mtime)
    partes = dict(base["partes"])     # copia superficial: no se toca la caché

    datos = {HOJA_SUSCEPTIBLE: filas_susceptible, HOJA_OBJETO: filas_objeto}
    wb = partes["xl/workbook.xml"].decode("utf-8")
    for hoja, filas in datos.items():
        ruta = base["rutas"][hoja]
        partes[ruta] = _llenar_hoja(partes[ruta].decode("utf-8"), filas, COLUMNAS[hoja],
                                    base["estilos"][hoja]).encode("utf-8")
        # Rango del filtro de la hoja (nombre definido _xlnm._FilterDatabase)
        ultima = max(len(filas) + 1, 1)
        local = base["idx_nuevo"][hoja]
        wb = re.sub(rf'(<definedName name="_xlnm._FilterDatabase" localSheetId="{local}"[^>]*>[^<]*!\$[A-Z]+\$1:\$([A-Z]+)\$)\d+',
                    rf"\g<1>{ultima}", wb)
    partes["xl/workbook.xml"] = wb.encode("utf-8")

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for nombre in base["orden"]:
            z.writestr(nombre, partes[nombre])
    return buf.getvalue()
