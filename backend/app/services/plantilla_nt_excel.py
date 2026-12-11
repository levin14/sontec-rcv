"""Llenado de la PLANTILLA de Nota Técnica ASIGNADA AL PRESTADOR (PLANTILLA 1, 2 o 3).

Genera el .xlsx de descarga "Descargar NT-RCCVM (Excel)" a partir del archivo de la
plantilla guardado en app/data/plantillas_nt/ (PLANTILLA N = archivo que empieza por «N.»):

  (Nombres de hojas: se aceptan los NUEVOS y los ANTERIORES, ver NOMBRES_HOJAS.)
  · POBLACION SUCEPTIBLE (antes BASE POBLACION SUCEPTIBLE) → se llena desde la fila 2 con la población
  · POBLACION OBJETO (antes BASE POBLACÓN OBJETO)          → se llena desde la fila 2 con la población
  · NT_RCCVM / NT_RCV / NT_RCV OK → datos básicos de la NT en la columna C (por etiqueta: sirve la
                                 disposición V1 y la de la Plantilla 2027 V2) y, desde la fila
                                 «PATOLOGIA», los servicios y medicamentos VIGENTES de la NT con las
                                 columnas A–O y las fórmulas de la V2 (K = MIN(P; ROUNDUP(P/divisor)),
                                 L = K×I, M = L/P, O = N×L, totales y VALOR = Σ O + Σ N). Los
                                 resúmenes de población (COUNTIFS) leen las dos hojas BASE; Excel
                                 recalcula todo al abrir
  · DEFINICION DE VARIABLES, GUIAS DE PRACTICAS CLINICA, ANEXO 1 IND. PYR y FICHA TECNICA IPR
    (o sus nombres anteriores) → se conservan intactas
  · FILTROS (opcional: la plantilla nueva ya no la trae) → si existe, se conserva con su tabla dinámica
    y segmentaciones (sin registros; se actualiza al abrir)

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
import os
import posixpath
import re
import tempfile
import zipfile
from datetime import date, datetime
from decimal import Decimal
from functools import lru_cache
from pathlib import Path
from xml.sax.saxutils import escape

# ── Plantillas de NT (carpeta app/data/plantillas_nt/, la del módulo «Plantillas de Nota Técnica») ──
# Cada prestador tiene asignada una plantilla (prestadores.plantilla). Al descargar el Excel de una
# NT se usa la del prestador de la NT: PLANTILLA N = el .xlsx cuyo nombre empieza por «N.»
# (regla única en plantilla_nt_service). Basta con copiar o reemplazar el archivo en la carpeta
# (el cambio se detecta por su fecha de modificación). Las tres deben tener las hojas de
# HOJAS_REQUERIDAS y las mismas columnas en las hojas BASE; pueden variar las filas de CÓDIGO CUPS.
# Sin plantilla asignada o sin archivo → «plantilla no disponible» (ya no hay plantilla por defecto).
from app.services.plantilla_nt_service import PLANTILLAS_NT as PLANTILLAS, archivo_de_plantilla
# Medicamentos: la función ÚNICA de la plantilla V2 (la misma de la pantalla y de los totales de la NT)
from app.services.calculo_servicio import calcular_medicamento, redondear


class PlantillaNoDisponible(Exception):
    """La plantilla no está asignada, no es válida o no tiene la estructura esperada."""


def ruta_plantilla(plantilla: str | None) -> Path:
    """Archivo base de la plantilla asignada al prestador.
    Sin asignar o no válida → PlantillaNoDisponible; archivo ausente → FileNotFoundError."""
    if not plantilla:
        raise PlantillaNoDisponible("el prestador no tiene plantilla asignada")
    if plantilla not in PLANTILLAS:
        raise PlantillaNoDisponible(f"la plantilla «{plantilla}» no es válida")
    ruta = archivo_de_plantilla(plantilla)
    if ruta is None:
        raise FileNotFoundError(f"un archivo .xlsx cuyo nombre empiece por «{PLANTILLAS[plantilla]}.»")
    return ruta


# ── DATOS BÁSICOS de la NT en la hoja de la NT (bloque «DATOS BÁSICOS…», columnas B:C) ──
# Se ubican POR ETIQUETA (columna B, normalizada) en las filas FILAS_BASICOS: así sirven la
# disposición V1 («PERIODO CONTRATACIÓN» en la fila 12…) y la V2 («Fecha de inicio» 12, «Fecha de
# terminación» 13, «Periodo contractual» 14, «Valor contratado» 15…). El valor va en la columna C.
# (prefijos aceptados de la etiqueta normalizada, clave del dato). «ID» debe coincidir exacto.
DATOS_BASICOS = [
    (("ID",), "codigo_nt"),                                  # el Código NT (nombre de la NT) va en «Id»
    (("DEPARTAMENTO",), "departamento"),
    (("MUNICIPIO",), "municipio"),
    (("NIT",), "nit"),
    (("CODIGODEHABILITACION", "CODDEHABILITACION"), "codigo_habilitacion"),
    (("RAZONSOCIAL",), "razon_social"),
    (("REGIMEN",), "regimen"),
    (("NDECONTRATO", "NUMERODECONTRATO"), "numero_contrato"),
    (("PERIODO",), "periodo_meses"),                         # V1 «PERIODO CONTRATACIÓN» · V2 «Periodo contractual»
    (("VALORNOTATECNICA", "VALORCONTRATADO"), "valor_nt"),
    (("MODALIDAD",), "modalidad_pago"),
    (("FECHAIN", "FECHADEINICIO"), "fecha_inicio"),          # V1 dice «FECHA INCIO CONTRATO»
    (("FECHAFINAL", "FECHADETERMINACION"), "fecha_fin"),
]
FILAS_BASICOS = range(3, 21)
# Si estos datos faltan se conserva el valor de la plantilla
CONSERVAR_SI_VACIO = {"periodo_meses"}


def _clave_basico(etiqueta: str | None) -> str | None:
    """Clave del dato básico que corresponde a la etiqueta normalizada de la columna B."""
    for prefijos, clave in DATOS_BASICOS:
        if clave == "codigo_nt":
            if etiqueta == "ID":
                return clave
        elif any((etiqueta or "").startswith(pre) for pre in prefijos):
            return clave
    return None


# ── Bloque de SERVICIOS y MEDICAMENTOS de la hoja de la NT con la disposición de la V2 ──
# Desde la fila del encabezado «PATOLOGIA» la hoja se regenera con los servicios y medicamentos
# VIGENTES de la NT (las filas fijas de la plantilla se quitan). Columnas A–O de servicios y A–N de
# medicamentos, con las fórmulas de la V2 (Excel las recalcula al abrir; se guarda también el
# resultado calculado por SONTEC con la función única para que se vea aunque no se recalcule).
COLUMNAS_SERVICIOS = [
    # (letra, encabezado V2, etiquetas de la plantilla de las que se toma el estilo (V2 y V1))
    ("A", "PATOLOGIA", ("PATOLOGIA",)),
    ("B", "ESTADIO", ("ESTADIO",)),
    ("C", "SERVICIOS HABILITADOS", ("SERVICIOSHABILITADOS",)),
    ("D", "SEXO", ("SEXO", "ESTADIO")),
    ("E", "AGRUPADOR", ("AGRUPADOR",)),
    ("F", "DESCRIPCIÓN DEL AGRUPADOR", ("DESCRIPCIONDELAGRUPADOR", "AGRUPADOR")),
    ("G", "CÓDIGO CUPS", ("CIDIGOCUPS", "CODIGOCUPS")),
    ("H", "DESCRIPCIÓN DEL SERVICIO", ("DESCRIPCIONDELSERVICIO", "SERVICIOSYTECNOLOGIAS")),
    ("I", "POBLACION SUSCEPTIBLE", ("POBLACION",)),
    ("J", "PERIODICIDAD", ("PERIODICIDAD", "FRECUENCIADELAACTIVIDAD")),
    ("K", "FRECUENCIA DE USO", ("FRECUENCIADEUSO", "FRECUENCIAANUAL")),
    ("L", "N° DE INTERVENCIONES A REALIZAR ANUAL", ("NDEINERVENCIONESAREALIZARANUAL", "NDEINTERVENCIONESAREALIZARANUAL",
                                                   "CUMPLIMIENTOANUAL")),
    ("M", "N° DE INTERVENCIONES A REALIZAR MENSUAL", ("NDEINERVENCIONESAREALIZARMENSUAL",
                                                     "NDEINTERVENCIONESAREALIZARMENSUAL", "CUMPLIMIENTOMENSUAL")),
    ("N", "VALOR UNITARIO", ("VALORUNITARIO", "TARIFA")),
    ("O", "VALOR TOTAL", ("VALORTOTAL", "COSTOTOTAL")),
]
COLUMNAS_MEDICAMENTOS = ["CODIGO CUMS", "CODIGO ATC", "PRINCIPIO ACTIVO", "FORMA FARMACEUTICA", "CONCENTRACION",
                         "VIAS DE ADMINISTRACION", "FRECUENCIA DIARIA", "FRECUENCIA MENSUAL", "POBLACION",
                         "TOTAL MEDICAMENTOS MENSUAL", "TOTAL MEDICAMENTOS ANUAL", "COSTO UNITARIO",
                         "COSTO MENSUAL", "COSTO ANUAL"]          # A–N (iguales en V1 y V2)


class Formula:
    """Celda con fórmula (sin «=») y su resultado ya calculado (se ve aunque Excel no recalcule)."""
    __slots__ = ("texto", "valor")

    def __init__(self, texto: str, valor=None):
        self.texto, self.valor = texto, valor


def formula_frecuencia_uso(fila: int, celda_periodo: str) -> str:
    """K de la V2 = MIN(P; REDONDEAR.MAS(P / divisor; 0)) con IF anidados en lugar de IFS (sirve en
    cualquier versión de Excel). Divisor según la periodicidad de la columna J; cualquier otra
    («ANUAL», «A LOS n MESES…», «UNICA VEZ») → 12, igual que la V2 y que calculo_servicio."""
    j = f"J{fila}"
    divisor = "12"
    for texto, meses in (("BIENAL", 24), ("SEMESTRAL", 6), ("CUATRIMESTRAL", 4), ("TRIMESTRAL", 3),
                         ("BIMESTRAL", 2), ("MENSUAL", 1)):
        divisor = f'IF({j}="{texto}",{meses},{divisor})'
    return f"MIN({celda_periodo},ROUNDUP({celda_periodo}/{divisor},0))"


# ── CURSO DE VIDA de la hoja de población susceptible (columna H) = fórmula sobre la EDAD (columna G):
#   =SI(G2<>"";SI(G2<=5;"Primera infancia: 0–5 años";…;"Vejez: 60 años y más");"")
# Las etiquetas son las mismas de la tabla «Cursos de vida» de la hoja de la NT (COUNTIFS sobre H).
TRAMOS_CURSO_VIDA = ((5, "Primera infancia: 0–5 años"), (11, "Infancia: 6–11 años"),
                     (17, "Adolescencia: 12–17 años"), (28, "Juventud: 18–28 años"),
                     (59, "Adultez: 29–59 años"))
CURSO_VIDA_MAYOR = "Vejez: 60 años y más"


def formula_curso_vida(fila: int, edad, col_edad: str = "G") -> "Formula":
    """Fórmula del CURSO DE VIDA de la fila (IF anidados, separador «,» del formato del archivo) y su
    resultado ya calculado con la misma regla, para que se vea aunque Excel no recalcule."""
    e = f"{col_edad}{fila}"
    cuerpo = f'"{CURSO_VIDA_MAYOR}"'
    for tope, etiqueta in reversed(TRAMOS_CURSO_VIDA):
        cuerpo = f'IF({e}<={tope},"{etiqueta}",{cuerpo})'
    try:
        n = float(edad) if edad not in (None, "") else None
    except (TypeError, ValueError):
        n = None
    valor = "" if n is None else next((et for tope, et in TRAMOS_CURSO_VIDA if n <= tope), CURSO_VIDA_MAYOR)
    return Formula(f'IF({e}<>"",{cuerpo},"")', valor)


def _etiqueta_norm(texto: str | None) -> str:
    """«N° DE CONTRATO» → «NDECONTRATO»: mayúsculas, sin tildes ni símbolos ni espacios."""
    import unicodedata
    t = unicodedata.normalize("NFD", (texto or "").upper())
    return re.sub(r"[^A-Z0-9]", "", "".join(c for c in t if unicodedata.category(c) != "Mn"))

HOJA_SUSCEPTIBLE = "BASE POBLACION SUCEPTIBLE"
HOJA_OBJETO = "BASE POBLACÓN OBJETO"          # así está escrito en la plantilla (Ó, sin I)
HOJA_RESUMEN = "NT_RCV OK"                     # clave interna de la hoja de la NT (servicios, datos básicos)
# Nombres aceptados para esa hoja: las plantillas 2–4 la traen como «NT_RCV OK» y la PLANTILLA 1
# (actualizada) como «NT_RCV». Se usa la primera que exista en el archivo.
NOMBRES_RESUMEN = ("NT_RCCVM", "NT_RCV OK", "NT_RCV")
# Hojas que la plantilla DEBE traer (si falta alguna → «plantilla no disponible»), además de la hoja
# de la NT. El archivo descargado CONSERVA TODAS las hojas de la plantilla, en su orden y con su
# visibilidad: también las auxiliares de la V2 (FILTROS con su tabla dinámica y segmentaciones).
# Antes solo quedaban estas 7 y se perdía, entre otras, la hoja FILTROS. La Plantilla 2027 V2
# vigente ya no trae TARI ni ANEXO 2, así que tampoco salen en el Excel descargado.
HOJAS_REQUERIDAS = ("DEFINICION DE VARIABLES", HOJA_SUSCEPTIBLE, HOJA_OBJETO, HOJA_RESUMEN,
                    "GUIAS DE PRACTICAS CLINCIAS", "ANEXO 1 INDICADORES DE RESULTAD",
                    "FICHA TECNICA DE INDICADORES")

# ── Nombres de las hojas: el NUEVO primero y luego el ANTERIOR (Plantilla 2027 V2) ──
# Clave interna (nombre en la V2) → nombres aceptados. Se comparan con _nombre_hoja_norm (sin
# mayúsculas, tildes, espacios de más ni punto final: «ANEXO 1 IND. PYR » = «ANEXO 1 IND. PYR.»).
# Al generar el Excel se usa el nombre REAL que tenga la hoja en la plantilla elegida.
# FILTROS ya no es obligatoria (la plantilla nueva no la trae); si existe, se conserva.
NOMBRES_HOJAS = {
    "DEFINICION DE VARIABLES": ("DEFINICION DE VARIABLES",),
    HOJA_SUSCEPTIBLE: ("POBLACION SUCEPTIBLE", HOJA_SUSCEPTIBLE),
    HOJA_OBJETO: ("POBLACION OBJETO", HOJA_OBJETO),
    "GUIAS DE PRACTICAS CLINCIAS": ("GUIAS DE PRACTICAS CLINICA", "GUIAS DE PRACTICAS CLINICAS",
                                    "GUIAS DE PRACTICAS CLINCIAS"),
    "ANEXO 1 INDICADORES DE RESULTAD": ("ANEXO 1 IND. PYR", "ANEXO 1 INDICADORES DE RESULTAD"),
    "FICHA TECNICA DE INDICADORES": ("FICHA TECNICA IPR", "FICHA TECNICA DE INDICADORES"),
}


def _nombre_hoja_norm(nombre: str | None) -> str:
    """«ANEXO 1 IND. PYR » → «ANEXO 1 IND. PYR»; «BASE POBLACÓN OBJETO» → «BASE POBLACON OBJETO»."""
    import unicodedata
    t = unicodedata.normalize("NFD", (nombre or "").upper())
    t = "".join(c for c in t if unicodedata.category(c) != "Mn")
    return re.sub(r"\s+", " ", t).strip().rstrip(".").strip()


def _resolver_hojas(nombres: list[str]) -> dict[str, str]:
    """{clave interna: nombre REAL en la plantilla} de las hojas de NOMBRES_HOJAS que existen."""
    reales = {}
    por_norma = {}
    for n in nombres:
        por_norma.setdefault(_nombre_hoja_norm(n), n)
    for clave, aceptados in NOMBRES_HOJAS.items():
        real = next((por_norma[_nombre_hoja_norm(a)] for a in aceptados if _nombre_hoja_norm(a) in por_norma), None)
        if real is not None:
            reales[clave] = real
    return reales


def _hoja_nt(nombres: list[str]) -> str | None:
    """Nombre REAL de la hoja de la NT (NT_RCCVM, NT_RCV OK o NT_RCV) o None."""
    por_norma = {_nombre_hoja_norm(n): n for n in nombres}
    return next((por_norma[_nombre_hoja_norm(a)] for a in NOMBRES_RESUMEN if _nombre_hoja_norm(a) in por_norma), None)


def _hoja_esperada(aceptados: tuple) -> str:
    """«POBLACION SUCEPTIBLE» (o «BASE POBLACION SUCEPTIBLE»): el nombre nuevo y los anteriores."""
    texto = f"«{aceptados[0]}»"
    return texto + (f" (o «{'» o «'.join(aceptados[1:])}»)" if len(aceptados) > 1 else "")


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


_PATRON_CAMPO_TD = re.compile(r"<pivotField\b[^>]*/>|<pivotField\b[^>]*>.*?</pivotField>", re.S)
_PATRON_CAMPO_CACHE = re.compile(r"<cacheField\b[^>]*/>|<cacheField\b[^>]*>.*?</cacheField>", re.S)
_PATRON_ITEMS_COMPARTIDOS = re.compile(r"<sharedItems\b[^>]*/>|<sharedItems\b[^>]*>.*?</sharedItems>", re.S)


def _vaciar_tablas_dinamicas(partes: dict, hojas: list[dict]) -> None:
    """Tablas dinámicas de las hojas conservadas (en la V2: «TablaDinámica2» de la hoja FILTROS, cuyo
    origen es la Tabla «filtroEstadi» de BASE POBLACION SUCEPTIBLE) → se CONSERVAN con su estructura
    (campos, filtros de página, segmentaciones PATOLOGIA / ESTADIO, formato y estilo), pero SIN los
    registros de ejemplo que la plantilla trae guardados (752 pacientes con nombre, identificación,
    teléfono…, que no deben viajar en el Excel de cada prestador):
      · Caché: sin registros (saveData=0) ni valores de los campos de filas, y «actualizar al abrir»
        (refreshOnLoad=1): Excel la vuelve a leer de la Tabla, que ya tiene la población de la NT.
      · Tabla dinámica: sin los ítems de los campos de filas, sin sus filas y sin los formatos que
        apuntan a esos ítems. Los campos de FILTRO (página) conservan sus ítems (DM / HTA / MIXTOS y
        los estadios, no son datos de pacientes): de ellos dependen las segmentaciones.
      · Hoja: se borran las filas de datos (desde la primera fila de datos de la dinámica) y la
        selección guardada; quedan los filtros, el encabezado, el contador y el dibujo.
    Si Excel abre el libro en Vista protegida, la dinámica se actualiza al habilitar la edición
    (o con «Actualizar»)."""
    for hoja in hojas:
        for _, tipo, ruta_td, externo in _relaciones(partes, hoja["ruta"]):
            if externo or not tipo.endswith("/pivotTable") or ruta_td not in partes:
                continue
            ruta_cache = next((d for _, t, d, e in _relaciones(partes, ruta_td)
                               if not e and t.endswith("/pivotCacheDefinition") and d in partes), None)
            td = partes[ruta_td].decode("utf-8")
            campos = _PATRON_CAMPO_TD.findall(td)
            # Campos de filtro (página): conservan sus ítems. Los demás quedan sin valores.
            vaciar = {i for i, c in enumerate(campos) if 'axis="axisPage"' not in c.split(">", 1)[0]}

            # ── Definición de la tabla dinámica ──
            idx = iter(range(len(campos)))
            def _campo(m):
                i = next(idx)
                if i not in vaciar:
                    return m.group(0)
                c = re.sub(r"<items\b[^>]*/>|<items\b[^>]*>.*?</items>", "", m.group(0), flags=re.S)
                return re.sub(r"^(<pivotField\b[^>]*?)\s*>\s*</pivotField>$", r"\1/>", c)
            td = _PATRON_CAMPO_TD.sub(_campo, td)
            td = re.sub(r"<rowItems\b[^>]*/>|<rowItems\b[^>]*>.*?</rowItems>", "", td, flags=re.S)
            # Formatos guardados por ítem (referencias a valores que ya no están): se quitan; quedan
            # los de la tabla completa y los de los botones / encabezados de cada campo
            def _usa_vaciados(f: str) -> bool:
                return any(int(n) in vaciar for n in re.findall(r'<reference\b[^>]*\bfield="(\d+)"', f))
            formatos = [f for f in re.findall(r"<format\b[^>]*>.*?</format>", td, re.S) if not _usa_vaciados(f)]
            td = re.sub(r"<formats\b[^>]*>.*?</formats>",
                        f'<formats count="{len(formatos)}">{"".join(formatos)}</formats>' if formatos else "",
                        td, count=1, flags=re.S)
            # Ubicación: encabezado + una fila (Excel la amplía al actualizar)
            loc = re.search(r"<location\b[^>]*/>", td).group(0)
            m = re.match(r"([A-Z]+)(\d+):([A-Z]+)\d+$", _attr(loc, "ref") or "")
            primera_datos = None
            if m:
                primera_datos = int(m.group(2)) + int(_attr(loc, "firstDataRow") or 1)
                td = td.replace(loc, loc.replace(f'ref="{_attr(loc, "ref")}"',
                                                 f'ref="{m.group(1)}{m.group(2)}:{m.group(3)}{primera_datos}"'), 1)
            partes[ruta_td] = td.encode("utf-8")

            # ── Caché: sin registros ni valores de los campos vaciados; se actualiza al abrir ──
            if ruta_cache:
                cache = partes[ruta_cache].decode("utf-8")
                ids_registros = {i for i, t, _, _ in _relaciones(partes, ruta_cache) if t.endswith("/pivotCacheRecords")}
                if ids_registros:
                    _quitar_relaciones(partes, ruta_cache, ids_registros)
                idx_c = iter(range(10 ** 6))
                def _campo_cache(m):
                    i = next(idx_c)
                    return _PATRON_ITEMS_COMPARTIDOS.sub("<sharedItems/>", m.group(0), count=1) if i in vaciar else m.group(0)
                cache = _PATRON_CAMPO_CACHE.sub(_campo_cache, cache)
                raiz = re.search(r"<pivotCacheDefinition\b[^>]*>", cache).group(0)
                nueva = re.sub(r'\s+(r:id|refreshOnLoad|saveData|recordCount|refreshedBy|refreshedDate)="[^"]*"', "", raiz)
                nueva = nueva[:-1] + ' refreshOnLoad="1" saveData="0" recordCount="0">'
                partes[ruta_cache] = cache.replace(raiz, nueva, 1).encode("utf-8")

            # ── Hoja de la tabla dinámica: sin las filas de datos ni la selección guardada ──
            xml = partes[hoja["ruta"]].decode("utf-8")
            if primera_datos:
                xml = re.sub(r'<row r="(\d+)"[^>]*/>|<row r="(\d+)"[^>]*>.*?</row>',
                             lambda r: "" if int(r.group(1) or r.group(2)) >= primera_datos else r.group(0),
                             xml, flags=re.S)
            xml = re.sub(r"<pivotSelection\b[^>]*/>|<pivotSelection\b[^>]*>.*?</pivotSelection>", "", xml, flags=re.S)
            # Resultado guardado de las fórmulas (p. ej. el contador «COUNTA(A4:…)-1» = 752): se recalcula al abrir
            xml = re.sub(r"(<c\b[^>]*>)(<f>[^<]*</f>)<v>[^<]*</v>", r"\1\2", xml)
            partes[hoja["ruta"]] = xml.encode("utf-8")


@lru_cache(maxsize=8)      # una entrada por plantilla (las de Control plantillas en uso)
def _preparar(ruta: str, mtime: float) -> dict:
    """Lee la plantilla oficial y deja un paquete base con TODAS sus hojas: las BASE sin filas de
    ejemplo, la hoja de la NT lista para llenar y las tablas dinámicas (FILTROS) sin los registros de
    ejemplo. Se cachea (por ruta + fecha de modificación) para no repetir el trabajo."""
    with zipfile.ZipFile(ruta) as z:
        orden = [i.filename for i in z.infolist()]
        partes = {n: z.read(n) for n in orden}

    hojas = _hojas_del_libro(partes)
    nombres = [h["nombre"] for h in hojas]
    # Hoja de la NT: «NT_RCCVM», «NT_RCV OK» o «NT_RCV» (la primera que exista)
    nombre_resumen = _hoja_nt(nombres)
    if nombre_resumen is None:
        raise PlantillaNoDisponible(f"La plantilla «{Path(ruta).name}» no tiene la hoja de la NT "
                                    f"({_hoja_esperada(NOMBRES_RESUMEN)}).")
    # Demás hojas obligatorias, con su nombre nuevo o el anterior (clave interna → nombre real)
    reales = _resolver_hojas(nombres)
    for clave, aceptados in NOMBRES_HOJAS.items():
        if clave not in reales:
            raise PlantillaNoDisponible(f"La plantilla «{Path(ruta).name}» no tiene la hoja {_hoja_esperada(aceptados)}.")
    clave_de = {real: clave for clave, real in reales.items()}
    # Se conservan TODAS las hojas de la plantilla (FILTROS…): no se quita ninguna
    conservar = list(hojas)
    quitar: list[dict] = []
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
        clave = clave_de.get(h["nombre"])
        if clave in COLUMNAS:
            xml = partes[h["ruta"]].decode("utf-8")
            estilos[clave] = _estilos_fila2(xml, clave)
            def _solo_encabezado(m):
                fila1 = re.search(r'<row r="1"[^>]*>.*?</row>', m.group(2), re.S)
                return m.group(1) + (fila1.group(0) if fila1 else "") + "<!--FILAS-->" + m.group(3)
            xml = re.sub(r"(<sheetData>)(.*?)(</sheetData>)", _solo_encabezado, xml, count=1, flags=re.S)
            partes[h["ruta"]] = xml.encode("utf-8")
            rutas[clave] = h["ruta"]
    # Tablas de Excel de las hojas BASE (p. ej. «filtroEstadi» en BASE POBLACION SUCEPTIBLE, ORIGEN de
    # la tabla dinámica de FILTROS): su rango se ajusta al llenar la hoja con la población de la NT
    tablas = {clave_de[h["nombre"]]: [d for _, t, d, e in _relaciones(partes, h["ruta"])
                                      if not e and t.endswith("/table") and d in partes]
              for h in conservar if clave_de.get(h["nombre"]) in COLUMNAS}

    # 8b) Tablas dinámicas (FILTROS): se conservan, sin los registros de ejemplo de la plantilla
    _vaciar_tablas_dinamicas(partes, conservar)

    # 9) Cadenas compartidas: solo las que siguen en uso
    _compactar_cadenas(partes, [h["ruta"] for h in conservar])

    # 9b) Hoja de la NT («NT_RCV OK» o «NT_RCV»): ruta y etiquetas de la columna B del bloque de
    #     datos básicos (para escribir el Código NT y los datos de la NT en la columna C) y bloque de
    #     servicios/medicamentos: se quitan sus filas fijas y se guardan sus estilos (se regenera
    #     con la disposición de la V2 al descargar cada NT)
    resumen = next(h for h in conservar if h["nombre"] == nombre_resumen)
    rutas[HOJA_RESUMEN] = resumen["ruta"]
    xml_res = partes[resumen["ruta"]].decode("utf-8")
    cadenas = re.findall(r"<si>.*?</si>|<si/>", partes.get("xl/sharedStrings.xml", b"").decode("utf-8"), re.S)
    etiquetas_basicos = {fila: _etiqueta_norm(_texto_celda(xml_res, f"B{fila}", cadenas)) for fila in FILAS_BASICOS}
    xml_res, bloque = _preparar_bloque(xml_res, cadenas)
    partes[resumen["ruta"]] = xml_res.encode("utf-8")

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

    # Índice de cada hoja por su nombre real y por su clave interna (generar usa la clave)
    idx_nuevo = {**idx_nuevo, **{clave: idx_nuevo[real] for clave, real in reales.items()}}
    return {"orden": [n for n in orden if n in partes], "partes": partes,
            "estilos": estilos, "rutas": rutas, "tablas": tablas, "idx_nuevo": idx_nuevo,
            "etiquetas": etiquetas_basicos,
            "bloque": bloque, "nombre_resumen": nombre_resumen}


# ───────────────────── celdas sueltas de «NT_RCV OK» (datos básicos) ─────────────────────
def _buscar_celda(xml: str, ref: str):
    """Coincidencia de la celda <c r="ref" …/> o <c r="ref" …>…</c> (None si no existe)."""
    return re.search(rf'<c r="{ref}"([^>]*?)(/>|>(.*?)</c>)', xml, re.S)


def _texto_celda(xml: str, ref: str, cadenas: list[str]) -> str | None:
    """Texto de una celda: cadena compartida (t="s"), en línea (inlineStr) o valor directo."""
    m = _buscar_celda(xml, ref)
    if not m or not m.group(3):
        return None
    cuerpo = m.group(3)
    if 't="s"' in m.group(1):
        v = re.search(r"<v>(\d+)</v>", cuerpo)
        si = cadenas[int(v.group(1))] if v and int(v.group(1)) < len(cadenas) else ""
        return "".join(re.findall(r"<t[^>]*>([^<]*)</t>", si))
    t = re.findall(r"<t[^>]*>([^<]*)</t>", cuerpo) or re.findall(r"<v>([^<]*)</v>", cuerpo)
    return "".join(t) or None


def _poner_celda(xml: str, ref: str, valor) -> str:
    """Escribe `valor` en la celda `ref` conservando su estilo. Si la celda no existe la crea en
    su fila (en orden de columna); si la fila no existe, la crea. Vacío → celda vacía con estilo."""
    m = _buscar_celda(xml, ref)
    estilo = _attr(f"<c{m.group(1)}>", "s") if m else None
    nueva = _celda(ref, valor, estilo) or f'<c r="{ref}"{f" s={chr(34)}{estilo}{chr(34)}" if estilo else ""}/>'
    if m:
        return xml[:m.start()] + nueva + xml[m.end():]
    col = re.match(r"[A-Z]+", ref).group(0)
    fila = int(ref[len(col):])
    mf = re.search(rf'<row r="{fila}"([^>]*?)(/>|>(.*?)</row>)', xml, re.S)
    if mf:
        celdas = mf.group(3) or ""
        # Primera celda de la fila con columna posterior → la nueva va antes
        pos = next((c.start() for c in re.finditer(r'<c r="([A-Z]+)\d+"', celdas)
                    if (len(c.group(1)), c.group(1)) > (len(col), col)), len(celdas))
        fila_xml = f'<row r="{fila}"{mf.group(1)}>{celdas[:pos]}{nueva}{celdas[pos:]}</row>'
        return xml[:mf.start()] + fila_xml + xml[mf.end():]
    # Fila inexistente: se inserta antes de la primera fila con número mayor
    sig = next((r for r in re.finditer(r'<row r="(\d+)"', xml) if int(r.group(1)) > fila), None)
    fila_xml = f'<row r="{fila}">{nueva}</row>'
    if sig:
        return xml[:sig.start()] + fila_xml + xml[sig.start():]
    return xml.replace("</sheetData>", fila_xml + "</sheetData>", 1)


def _filas_basicos(etiquetas: dict) -> dict[str, int]:
    """{clave del dato: fila} según las etiquetas de la columna B (la primera fila de cada clave)."""
    filas: dict[str, int] = {}
    for fila in sorted(etiquetas):
        clave = _clave_basico(etiquetas[fila])
        if clave and clave not in filas:
            filas[clave] = fila
    return filas


def _escribir_datos_basicos(xml: str, etiquetas: dict, datos: dict) -> str:
    """Código NT y datos de la NT en la columna C del bloque de datos básicos de la hoja de la NT.
    Solo en las filas cuya etiqueta (columna B) corresponde al dato (disposición V1 o V2)."""
    for clave, fila in _filas_basicos(etiquetas).items():
        valor = datos.get(clave)
        if valor in (None, "") and clave in CONSERVAR_SI_VACIO:
            continue
        xml = _poner_celda(xml, f"C{fila}", valor)
    return xml


# ───────────── bloque de servicios y medicamentos de la hoja de la NT (disposición V2) ─────────────
_PATRON_FILA = re.compile(r'<row r="(\d+)"([^>]*?)(?:/>|>(.*?)</row>)', re.S)


def _estilos_celdas(cuerpo: str) -> dict[str, str]:
    """{columna: estilo s} de las celdas de una fila."""
    estilos = {}
    for tag in re.findall(r"<c\b[^>]*>", cuerpo or ""):
        col = re.match(r"[A-Z]+", _attr(tag, "r") or "")
        if col and _attr(tag, "s"):
            estilos[col.group(0)] = _attr(tag, "s")
    return estilos


def _attrs_fila(attrs: str) -> str:
    """Atributos de una fila de la plantilla para reutilizarlos (alto, estilo…), sin «spans»."""
    return re.sub(r'\s+spans="[^"]*"', "", attrs or "")


def _en_bloque(sqref: str, desde: int) -> bool:
    """¿Algún rango de sqref toca filas desde `desde`?"""
    return any(int(n) >= desde for n in re.findall(r"[A-Z]+\$?(\d+)", sqref or ""))


def _quitar_rangos_del_bloque(xml: str, desde: int) -> str:
    """Quita celdas combinadas, formatos condicionales y validaciones que tocan las filas del
    bloque regenerado (no deben quedar sobre filas que ya no existen o cambiaron)."""
    def _merge(m):
        refs = [r for r in re.findall(r'<mergeCell ref="([^"]+)"/>', m.group(0)) if not _en_bloque(r, desde)]
        if not refs:
            return ""
        return f'<mergeCells count="{len(refs)}">' + "".join(f'<mergeCell ref="{r}"/>' for r in refs) + "</mergeCells>"
    xml = re.sub(r"<mergeCells\b[^>]*>.*?</mergeCells>", _merge, xml, flags=re.S)
    xml = re.sub(r'<conditionalFormatting sqref="([^"]*)">.*?</conditionalFormatting>',
                 lambda m: "" if _en_bloque(m.group(1), desde) else m.group(0), xml, flags=re.S)
    xml = re.sub(r"<x14:conditionalFormatting\b.*?</x14:conditionalFormatting>",
                 lambda m: "" if _en_bloque("".join(re.findall(r"<xm:sqref>([^<]*)</xm:sqref>", m.group(0))), desde)
                 else m.group(0), xml, flags=re.S)
    xml = re.sub(r'<dataValidation\b[^>]*sqref="([^"]*)"[^>]*(?:/>|>.*?</dataValidation>)',
                 lambda m: "" if _en_bloque(m.group(1), desde) else m.group(0), xml, flags=re.S)
    def _validaciones(m):
        # Recuenta las validaciones que quedan (sin ninguna se quita el contenedor)
        n = len(re.findall(r"<dataValidation\b", m.group(2)))
        if not n:
            return ""
        attrs = re.sub(r'\s+count="\d+"', "", m.group(1))
        return f'<dataValidations{attrs} count="{n}">{m.group(2)}</dataValidations>'
    return re.sub(r"<dataValidations\b([^>]*)>(.*?)</dataValidations>", _validaciones, xml, flags=re.S)


def _preparar_bloque(xml: str, cadenas: list[str]) -> tuple[str, dict | None]:
    """Ubica en la hoja de la NT el encabezado «PATOLOGIA» de servicios, guarda los estilos de la
    plantilla (encabezado, fila de datos, total, medicamentos y sus totales) y QUITA desde esa fila
    hasta el final (servicios fijos, medicamentos y totales de la plantilla): el bloque se escribe
    con los datos de cada NT en _escribir_bloque. Sin ese encabezado → None (la hoja no se toca)."""
    filas = [(int(m.group(1)), m.group(2), m.group(3) or "", m.start(), m.end()) for m in _PATRON_FILA.finditer(xml)]

    def texto(fila, col):
        return _etiqueta_norm(_texto_celda(fila[2], f"{col}{fila[0]}", cadenas))

    hdr = next((f for f in filas if f[0] >= 10 and texto(f, "A") == "PATOLOGIA"), None)
    if hdr is None:
        return xml, None
    n_hdr = hdr[0]
    por_num = {f[0]: f for f in filas}
    med = next((f for f in filas if f[0] > n_hdr and texto(f, "A").startswith("CODIGOCUM")), None)
    limite = med[0] if med else 10 ** 9
    tot = next((f for f in filas if n_hdr < f[0] < limite
                and any("TOTAL" in texto(f, c) for c in ("L", "M", "N", "O"))), None)
    dato = por_num.get(n_hdr + 1, ("", "", "", 0, 0))

    # Estilo de cada columna V2 = el de la columna de la plantilla con la etiqueta equivalente
    etiquetas = {c: texto(hdr, c) for c in re.findall(r'<c r="([A-Z]+)\d+"', hdr[2])}
    est_hdr, est_dato = _estilos_celdas(hdr[2]), _estilos_celdas(dato[2])

    def origen(candidatas):
        return next((c for cand in candidatas for c, e in etiquetas.items() if e.startswith(cand)), "A")
    svc_hdr, svc_dato = {}, {}
    for letra, _, candidatas in COLUMNAS_SERVICIOS:
        o = origen(candidatas)
        svc_hdr[letra] = est_hdr.get(o) or est_hdr.get("A")
        svc_dato[letra] = est_dato.get(o) or est_dato.get("A")

    total = {}
    if tot:
        et = _estilos_celdas(tot[2])
        col = next(c for c in ("L", "M", "N", "O") if "TOTAL" in texto(tot, c))
        total = {"etiqueta": et.get(col), "valor": et.get(_letra(_col_num(col) + 1))}

    med_hdr = med_dato = med_tot = {}
    atc, attrs_med_hdr, attrs_med_dato = {}, "", ""
    if med:
        med_hdr = _estilos_celdas(med[2])
        attrs_med_hdr = _attrs_fila(med[1])
        sig = por_num.get(med[0] + 1)
        if sig:
            med_dato, attrs_med_dato = _estilos_celdas(sig[2]), _attrs_fila(sig[1])
        for f in filas:
            if f[0] <= med[0]:
                continue
            if "TOTAL" in texto(f, "L"):
                et = _estilos_celdas(f[2])
                med_tot = {"etiqueta": et.get("L"), "valor": et.get("N")}
                break
            cum = (_texto_celda(f[2], f"A{f[0]}", cadenas) or "").strip()
            cod = (_texto_celda(f[2], f"B{f[0]}", cadenas) or "").strip()
            if cum and cod:
                atc[cum] = cod          # CODIGO ATC de la plantilla por CUM (si el catálogo no lo tiene)

    # Se quitan las filas desde el encabezado (contiguas al final de sheetData)
    ultima = next(f for f in reversed(filas) if f[0] >= n_hdr)
    xml = xml[:hdr[3]] + "<!--NT_RCV-->" + xml[ultima[4]:]
    xml = _quitar_rangos_del_bloque(xml, n_hdr)
    return xml, {"fila": n_hdr, "attrs_hdr": _attrs_fila(hdr[1]), "attrs_dato": _attrs_fila(dato[1]),
                 "svc_hdr": svc_hdr, "svc_dato": svc_dato, "total": total,
                 "med_hdr": med_hdr, "med_dato": med_dato, "med_tot": med_tot,
                 "attrs_med_hdr": attrs_med_hdr, "attrs_med_dato": attrs_med_dato, "atc": atc}


def _col_num(col: str) -> int:
    """A → 1, O → 15, AA → 27."""
    n = 0
    for ch in col:
        n = n * 26 + ord(ch) - 64
    return n


def _fila_xml(n: int, attrs: str, celdas: list[tuple[str, object, str | None]]) -> str:
    """<row> con sus celdas [(columna, valor, estilo)] (las vacías conservan el estilo)."""
    cuerpo = "".join(_celda(f"{c}{n}", v, e) or (f'<c r="{c}{n}" s="{e}"/>' if e else "") for c, v, e in celdas)
    return f'<row r="{n}"{attrs}>{cuerpo}</row>'


def _num(v) -> float:
    try:
        return float(v or 0)
    except (TypeError, ValueError):
        return 0.0


def _escribir_bloque(info: dict, servicios: list[dict], medicamentos: list[dict],
                     celda_periodo: str, periodo: int) -> tuple[str, dict]:
    """Filas XML del bloque de servicios y medicamentos con la disposición y fórmulas de la V2.
    Devuelve (xml, posiciones) con la fila del total de servicios, la del total del período de
    medicamentos, la última fila de servicios y la última fila escrita."""
    h = info["fila"]
    p = celda_periodo or str(periodo)
    filas = [_fila_xml(h, info["attrs_hdr"],
                       [(c, titulo, info["svc_hdr"].get(c)) for c, titulo, _ in COLUMNAS_SERVICIOS])]
    est = info["svc_dato"]
    total_o = 0
    for i, s in enumerate(servicios, start=h + 1):
        pob = _num(s.get("poblacion_esperada"))
        k = int(s.get("frecuencia_uso") or 0)
        l_, n = k * pob, _num(s.get("tarifa"))
        total_o += n * l_
        valores = {
            "A": s.get("patologia"), "B": s.get("estadio"), "C": s.get("servicios_habilitados"),
            "D": s.get("sexo") or "AMBOS", "E": s.get("agrupador"), "F": s.get("desc_agrupador"),
            "G": (str(s.get("codigo_cups")).strip() if s.get("codigo_cups") is not None else None),
            "H": s.get("descripcion"), "I": pob, "J": s.get("frec_gpc"),
            "K": Formula(formula_frecuencia_uso(i, p), k),                    # K = MIN(P; ROUNDUP(P/divisor))
            "L": Formula(f"K{i}*I{i}", l_),                                    # L = K × I
            "M": Formula(f"L{i}/{p}", l_ / max(1, periodo)),                   # M = L / P
            "N": n,                                                            # N valor unitario
            "O": Formula(f"N{i}*L{i}", n * l_),                                # O = N × L
        }
        filas.append(_fila_xml(i, info["attrs_dato"], [(c, valores[c], est.get(c)) for c, _, _ in COLUMNAS_SERVICIOS]))
    ult_svc = h + len(servicios)
    t = ult_svc + 1
    suma_o = Formula(f"SUM(O{h + 1}:O{ult_svc})", total_o) if servicios else 0
    filas.append(_fila_xml(t, "", [("N", "Costo total:", info["total"].get("etiqueta")),
                                   ("O", suma_o, info["total"].get("valor"))]))

    # Medicamentos (fila en blanco de por medio)
    mh = t + 2
    filas.append(_fila_xml(mh, info["attrs_med_hdr"],
                           [(_letra(j), titulo, info["med_hdr"].get(_letra(j)))
                            for j, titulo in enumerate(COLUMNAS_MEDICAMENTOS, start=1)]))
    est_m = info["med_dato"]
    total_m = total_n = 0.0
    for i, m in enumerate(medicamentos, start=mh + 1):
        hh, pob, cu = _num(m.get("frec_mensual")), _num(m.get("poblacion")), _num(m.get("costo_unitario"))
        # Resultados (visibles aunque Excel no recalcule) con la función ÚNICA: los mismos de la pantalla
        calc = calcular_medicamento(pob, hh, cu, periodo)
        total_m += calc["costo_mensual"]
        total_n += calc["costo_periodo"]
        cum = (str(m.get("codigo_cum") or "").strip()) or None
        # CODIGO ATC del catálogo; si el catálogo no lo tiene, el de la plantilla para ese CUM
        atc = (str(m.get("codigo_atc") or "").strip()) or info["atc"].get(cum or "")
        valores = [cum, atc or None, m.get("principio_activo") or m.get("nombre"),
                   m.get("forma_farmaceutica"), m.get("concentracion"), m.get("via_administracion"),
                   m.get("frec_diaria"), hh, pob,
                   Formula(f"H{i}*I{i}", calc["total_mensual"]),      # J total mensual = H × I
                   Formula(f"J{i}*{p}", calc["total_periodo"]),       # K total del período = J × $C$14
                   cu,                                             # L costo unitario (con decimales)
                   Formula(f"J{i}*L{i}", calc["costo_mensual"]),      # M costo mensual = J × L
                   Formula(f"K{i}*L{i}", calc["costo_periodo"])]      # N costo del período = K × L
        filas.append(_fila_xml(i, info["attrs_med_dato"],
                               [(_letra(c), v, est_m.get(_letra(c))) for c, v in enumerate(valores, start=1)]))
    ult_med = mh + len(medicamentos)
    mt1, mt2 = ult_med + 1, ult_med + 2
    et = info["med_tot"]
    filas.append(_fila_xml(mt1, "", [("L", "VALOR TOTAL PAQUETE MENSUAL", et.get("etiqueta")),
                                     ("N", Formula(f"SUM(M{mh + 1}:M{ult_med})", total_m) if medicamentos else 0,
                                      et.get("valor"))]))
    filas.append(_fila_xml(mt2, "", [("L", "VALOR TOTAL PAQUETE POR PERIODO CONTRATADO", et.get("etiqueta")),
                                     ("N", Formula(f"SUM(N{mh + 1}:N{ult_med})", total_n) if medicamentos else 0,
                                      et.get("valor"))]))
    return "".join(filas), {"total_servicios": t, "total_medicamentos": mt2, "ultima_servicio": ult_svc,
                            "ultima": mt2,
                            # = valor de la pantalla: servicios + medicamentos redondeados a pesos
                            # una sola vez (redondear, no el round() «al par» de Python)
                            "valor": int(total_o) + redondear(total_n)}


# ───────────────────────────── escritura de filas ─────────────────────────────
def _celda(ref: str, valor, estilo: str | None) -> str:
    """XML de una celda. Texto como cadena en línea (inlineStr), números como
    número y fechas como número de serie de Excel (con el estilo de fecha)."""
    s = f' s="{estilo}"' if estilo else ""
    if isinstance(valor, Formula):
        cache = ""
        if isinstance(valor.valor, str) and valor.valor:
            # Resultado de texto (p. ej. CURSO DE VIDA): t="str" con el texto calculado
            return f'<c r="{ref}"{s} t="str"><f>{escape(valor.texto)}</f><v>{escape(_CTRL.sub("", valor.valor))}</v></c>'
        if isinstance(valor.valor, (int, float, Decimal)) and not isinstance(valor.valor, bool):
            num = float(valor.valor)
            cache = f"<v>{int(num) if num.is_integer() else num}</v>"
        return f'<c r="{ref}"{s}><f>{escape(valor.texto)}</f>{cache}</c>'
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


def generar(filas_susceptible: list[list], filas_objeto: list[list], plantilla: str | Path | None,
            datos_basicos: dict | None = None, servicios: list[dict] | None = None,
            medicamentos: list[dict] | None = None) -> bytes:
    """Devuelve los bytes del .xlsx con las hojas BASE llenas desde la fila 2 y la hoja de la NT
    con sus datos básicos y el bloque de servicios y medicamentos de la Plantilla 2027 V2.

    Cada fila de población es una lista con los valores en el orden de las columnas de la
    plantilla (24 para susceptible A..X, 18 para objeto A..R).
    plantilla: RUTA del archivo de la plantilla (Control plantillas: la del prestador o la
    predeterminada) o, como antes, el nombre 'PLANTILLA 1'… de app/data/plantillas_nt.
    datos_basicos: Código NT y datos de la NT para el bloque de datos básicos (claves de
    DATOS_BASICOS, ubicadas por la etiqueta de la columna B).
    servicios / medicamentos: filas VIGENTES de la NT ya calculadas con la función única
    (claves de NotaItemsService._servicios_calculados / _medicamentos_calculados). El VALOR de la
    NT queda como fórmula = total de servicios (Σ O) + total del período de medicamentos (Σ N).
    Sin plantilla asignada o sin la estructura esperada → PlantillaNoDisponible;
    archivo ausente → FileNotFoundError."""
    ruta = plantilla if isinstance(plantilla, Path) else ruta_plantilla(plantilla)
    base = _preparar(str(ruta), ruta.stat().st_mtime)
    partes = dict(base["partes"])     # copia superficial: no se toca la caché
    r = base["rutas"][HOJA_RESUMEN]
    xml_nt = partes[r].decode("utf-8")
    datos_basicos = dict(datos_basicos or {})
    filas_basicas = _filas_basicos(base["etiquetas"])
    pos = None
    if base["bloque"]:
        periodo = max(1, int(datos_basicos.get("periodo_meses") or 12))
        fila_p = filas_basicas.get("periodo_meses")
        bloque_xml, pos = _escribir_bloque(base["bloque"], servicios or [], medicamentos or [],
                                           f"$C${fila_p}" if fila_p else "", periodo)
        xml_nt = xml_nt.replace("<!--NT_RCV-->", bloque_xml, 1)
        # VALOR de la NT (V1 «VALOR NOTA TECNICA» / V2 «Valor contratado» =O592+N687)
        datos_basicos["valor_nt"] = Formula(f"O{pos['total_servicios']}+N{pos['total_medicamentos']}", pos["valor"])
        # Rango usado y filtro del bloque de servicios (si la plantilla lo traía)
        xml_nt = re.sub(r'(<dimension ref="[A-Z]+\d+:[A-Z]+)\d+("/>)', rf"\g<1>{pos['ultima']}\g<2>", xml_nt, count=1)
        rango = f"A{base['bloque']['fila']}:O{max(pos['ultima_servicio'], base['bloque']['fila'])}"
        xml_nt = re.sub(r'<autoFilter ref="[^"]*"', f'<autoFilter ref="{rango}"', xml_nt, count=1)
    if datos_basicos:
        xml_nt = _escribir_datos_basicos(xml_nt, base["etiquetas"], datos_basicos)
    partes[r] = xml_nt.encode("utf-8")

    datos = {HOJA_SUSCEPTIBLE: filas_susceptible, HOJA_OBJETO: filas_objeto}
    wb = partes["xl/workbook.xml"].decode("utf-8")
    for hoja, filas in datos.items():
        ruta = base["rutas"][hoja]
        partes[ruta] = _llenar_hoja(partes[ruta].decode("utf-8"), filas, COLUMNAS[hoja],
                                    base["estilos"][hoja]).encode("utf-8")
        # Tablas de Excel de la hoja (p. ej. «filtroEstadi», origen de la tabla dinámica de FILTROS):
        # rango = encabezado + filas escritas (mínimo una fila de datos, como exige Excel). Así la
        # dinámica, al actualizarse, lee exactamente la población de la NT.
        ultima_tabla = max(len(filas) + 1, 2)
        for rt in base["tablas"].get(hoja, []):
            partes[rt] = re.sub(r'(\bref="[A-Z]+1:[A-Z]+)\d+(")', rf"\g<1>{ultima_tabla}\g<2>",
                                partes[rt].decode("utf-8")).encode("utf-8")
        # Rango del filtro de la hoja (nombre definido _xlnm._FilterDatabase)
        ultima = max(len(filas) + 1, 1)
        local = base["idx_nuevo"][hoja]
        wb = re.sub(rf'(<definedName name="_xlnm._FilterDatabase" localSheetId="{local}"[^>]*>[^<]*!\$[A-Z]+\$1:\$([A-Z]+)\$)\d+',
                    rf"\g<1>{ultima}", wb)
    if pos:
        # Filtro de la hoja de la NT (nombre definido) = rango del bloque de servicios
        local = base["idx_nuevo"][base["nombre_resumen"]]
        fila = base["bloque"]["fila"]
        wb = re.sub(rf'(<definedName name="_xlnm._FilterDatabase" localSheetId="{local}"[^>]*>[^<]*!)\$[A-Z]+\$\d+:\$[A-Z]+\$\d+',
                    rf"\g<1>$A${fila}:$O${max(pos['ultima_servicio'], fila)}", wb)
    partes["xl/workbook.xml"] = wb.encode("utf-8")

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for nombre in base["orden"]:
            z.writestr(nombre, partes[nombre])
    return buf.getvalue()


# ───────────────── validación de una plantilla CARGADA en «Control plantillas» ─────────────────
# Hojas que debe traer (además de la hoja de la NT): las de NOMBRES_HOJAS, con el nombre nuevo o el
# anterior. FILTROS ya no es obligatoria. Aquí, los nombres nuevos.
HOJAS_PLANTILLA_CARGADA = tuple(aceptados[0] for aceptados in NOMBRES_HOJAS.values())


def validar_plantilla(contenido: bytes) -> list[str]:
    """Revisa que un archivo .xlsx sirva como plantilla del Excel de la NT y devuelve los problemas
    encontrados (lista vacía = válida):
      · las hojas de NOMBRES_HOJAS (nombre nuevo o anterior) y la hoja de la NT (NT_RCCVM, NT_RCV
        o NT_RCV OK); FILTROS es opcional;
      · y, si están todas, que el generador pueda preparar la plantilla.
    Ya NO se revisan los encabezados de servicios de la fila 27 de la hoja de la NT (se validan
    solo las hojas del archivo)."""
    try:
        with zipfile.ZipFile(io.BytesIO(contenido)) as z:
            partes = {n: z.read(n) for n in z.namelist()}
        hojas = _hojas_del_libro(partes)
    except Exception:
        return ["el archivo no es un libro de Excel .xlsx válido"]
    nombres = [h["nombre"] for h in hojas]
    problemas = []
    reales = _resolver_hojas(nombres)
    faltan = ([] if _hoja_nt(nombres) else [_hoja_esperada(NOMBRES_RESUMEN)]) + \
             [_hoja_esperada(aceptados) for clave, aceptados in NOMBRES_HOJAS.items() if clave not in reales]
    if len(faltan) == 1:
        problemas.append(f"falta la hoja {faltan[0]}")
    elif faltan:
        problemas.append("faltan las hojas " + ", ".join(faltan))
    if problemas:
        return problemas
    # Prueba final: el generador prepara la plantilla igual que al descargar una NT (sin caché)
    descriptor, temporal = tempfile.mkstemp(suffix=".xlsx")
    try:
        with os.fdopen(descriptor, "wb") as f:
            f.write(contenido)
        _preparar.__wrapped__(temporal, 0.0)
    except PlantillaNoDisponible as e:
        problemas.append(str(e))
    except Exception as e:  # noqa: BLE001 — cualquier fallo del generador invalida la plantilla
        problemas.append(f"el generador no pudo leer la plantilla ({e})")
    finally:
        os.unlink(temporal)
    return problemas
