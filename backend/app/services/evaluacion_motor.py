"""Motor de Evaluación de Nota Técnica (programado vs ejecutado).

Réplica de la lógica de `motor.py` del aplicativo de escritorio EvaluarNT (PyQt):
  · Lee la base RIPS (Excel, hoja «RIPS CUPS») y normaliza sus columnas de cruce.
  · Cuenta los registros por (patología, estadio, CUPS, mes) — un solo agrupamiento.
  · Para cada actividad de la NT, EJECUTADO del mes = registros que coinciden en
    patología + estadio (con equivalencias) + CUPS + mes.
  · Informa los registros que no caen en ninguna actividad («sin conciliar») y, para
    una actividad en 0, en qué filtro se pierden los registros («diagnóstico»).

Lógica pura: no depende de la base de datos ni de FastAPI (como el motor original).
Se reescribió sin pandas (SONTEC no lo usa); el resultado es el mismo.
"""
import io
import unicodedata
from collections import Counter
from datetime import date, datetime

from app.core.responses import ErrorNegocio

# ─────────────────────────── Configuración del negocio ───────────────────────────
HOJA_BD_DEFECTO = "RIPS CUPS"

# Columnas lógicas de la base RIPS (mismos nombres que EvaluarNT)
BD_COL_DIAGNOSTICO = "diagnóstico"
BD_COL_ESTADIO = "EstadiodeERC"
BD_COL_CUPS = "codigo_tecnologia"
BD_COL_MES = "mes"
BD_COL_DPTO = "NomDpto"
BD_COL_MPIO = "NomMpio"
BD_COL_FECHA = "fecha_prestacion"          # opcional
BD_COL_CONTRATO = "numero_contrato"        # opcional (criterio de cruce de SONTEC)
BD_COL_NIT = "nit_prestador"               # opcional (criterio de cruce de SONTEC)

# La base real puede traer encabezados distintos: se buscan por alias y,
# como último recurso, por posición (igual que EvaluarNT).
ALIAS_COLUMNAS = {
    BD_COL_DIAGNOSTICO: ["diagnostico", "diagnósticos", "patologia", "dx", "tipopatologia", "tipodepatologia"],
    BD_COL_ESTADIO: ["estadiodeerc", "estadio", "estadioerc", "estadiunid", "estadiodelaerc", "estadificacion"],
    BD_COL_CUPS: ["codigotecnologia", "codigocups", "cups", "codigo", "codtecnologia", "codigodetecnologia"],
    BD_COL_MES: ["mes", "mesrips", "mesatencion", "periodo"],
    BD_COL_DPTO: ["nomdpto", "departamento", "nombredepartamento", "nomdepartamento", "dpto"],
    BD_COL_MPIO: ["nommpio", "municipio", "nombremunicipio", "nommunicipio", "mpio"],
}
POSICION_COLUMNAS = {BD_COL_CUPS: 14, BD_COL_DPTO: 16, BD_COL_MPIO: 17,
                     BD_COL_DIAGNOSTICO: 19, BD_COL_ESTADIO: 20, BD_COL_MES: 21}
# Columnas opcionales: solo por nombre/alias (sin posición)
ALIAS_OPCIONALES = {
    BD_COL_FECHA: ["fechaprestacion", "fecha", "fecharips", "fechaatencion", "fechadeatencion", "fechamgrips"],
    BD_COL_CONTRATO: ["numerocontrato", "contrato", "nocontrato", "numcontrato"],
    BD_COL_NIT: ["nitprestador", "nit", "nitips"],
}

TRIMESTRES = {
    1: ["ENERO", "FEBRERO", "MARZO"],
    2: ["ABRIL", "MAYO", "JUNIO"],
    3: ["JULIO", "AGOSTO", "SEPTIEMBRE"],
    4: ["OCTUBRE", "NOVIEMBRE", "DICIEMBRE"],
}
MESES_ANIO = [m for t in sorted(TRIMESTRES) for m in TRIMESTRES[t]]

# Equivalencias de estadio NT → RIPS. El valor literal SIEMPRE se acepta además
# de sus equivalentes (la base suele traer el texto '1y2').
MAPA_ESTADIO = {
    "1Y2": {"1", "2"}, "1": {"1"}, "2": {"2"}, "3A": {"3A"}, "3B": {"3B"},
    "3": {"3", "3A", "3B"}, "4": {"4"}, "5": {"5"},
    "SINESTADIO": {"SINESTADIO"},   # cruza con la palabra, no con la celda vacía
}
# «Sin estadio» se cruza CON LA PALABRA: un 'NA' o una celda vacía NO cuentan
# (aparecen en «sin conciliar»), igual que en EvaluarNT.
LITERALES_SIN_ESTADIO = {"SIN ESTADIO"}
CLAVE_SIN_ESTADIO = "SINESTADIO"

# Ajuste de SONTEC: el catálogo usa 'MIXTOS' y la población susceptible 'MIXTO';
# ambos se tratan como la misma patología al cruzar.
EQUIV_PATOLOGIA = {"MIXTO": "MIXTOS"}

MESES_NUMERO = {
    "1": "ENERO", "01": "ENERO", "2": "FEBRERO", "02": "FEBRERO", "3": "MARZO", "03": "MARZO",
    "4": "ABRIL", "04": "ABRIL", "5": "MAYO", "05": "MAYO", "6": "JUNIO", "06": "JUNIO",
    "7": "JULIO", "07": "JULIO", "8": "AGOSTO", "08": "AGOSTO", "9": "SEPTIEMBRE", "09": "SEPTIEMBRE",
    "10": "OCTUBRE", "11": "NOVIEMBRE", "12": "DICIEMBRE",
}


# ───────────────────────────────── Normalización ─────────────────────────────────
def _quitar_tildes(texto: str) -> str:
    return "".join(ch for ch in unicodedata.normalize("NFD", texto) if unicodedata.category(ch) != "Mn")


def normalizar(valor) -> str:
    """Llave de cruce estable: mayúsculas, sin tildes, sin '.0' de Excel.
    Quitar las tildes resuelve también la Ñ (NARIÑO = NARINO)."""
    if valor is None:
        return ""
    if isinstance(valor, float) and valor.is_integer():
        valor = int(valor)
    texto = str(valor).strip().upper()
    # 'NA', 'N/A', 'NONE'… NO se convierten en vacío: son valores reales de la celda.
    if texto.endswith(".0"):
        texto = texto[:-2]
    return _quitar_tildes(texto)


def normalizar_patologia(valor) -> str:
    p = normalizar(valor)
    return EQUIV_PATOLOGIA.get(p, p)


def normalizar_estadio(valor) -> str:
    """'1 y 2', '1y2' y '1Y2' → '1Y2'. 'SIN ESTADIO' → 'SINESTADIO'. Otro texto, igual."""
    clave = normalizar(valor).replace(" ", "")
    if clave in {normalizar(x).replace(" ", "") for x in LITERALES_SIN_ESTADIO}:
        return CLAVE_SIN_ESTADIO
    return clave


def normalizar_mes(valor) -> str:
    """Acepta nombre ('ABRIL', 'abril'), número (4, '04') o fecha."""
    if isinstance(valor, (datetime, date)):
        return MESES_ANIO[valor.month - 1]
    texto = normalizar(valor)
    return MESES_NUMERO.get(texto, texto)


def estadios_equivalentes(estadio_nt) -> set:
    """Expande el estadio de la NT a los valores que pueden aparecer en los RIPS,
    incluyendo siempre el literal."""
    literal = normalizar_estadio(estadio_nt)
    return set(MAPA_ESTADIO.get(literal, set())) | {literal}


def _nit_base(nit) -> str:
    """NIT comparable: solo dígitos y sin dígito de verificación."""
    return "".join(ch for ch in str(nit or "").split("-")[0] if ch.isdigit())


def _llave_encabezado(nombre) -> str:
    texto = _quitar_tildes(str(nombre)).lower()
    return "".join(ch for ch in texto if ch.isalnum())


def _a_fecha(v):
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    s = str(v or "").strip()[:10]
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%Y/%m/%d"):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    return None


# ─────────────────────────────── Lectura de la base RIPS ───────────────────────────────
def leer_rips(contenido: bytes) -> dict:
    """Lee el Excel de RIPS y devuelve {'registros': [...normalizados], 'columnas': {...},
    'hoja': nombre}. Detecta las columnas por nombre, alias y, si falla, por posición."""
    from openpyxl import load_workbook
    try:
        wb = load_workbook(io.BytesIO(contenido), read_only=True, data_only=True)
    except Exception:
        raise ErrorNegocio("No se pudo leer el archivo RIPS: debe ser un Excel .xlsx válido.", 422)
    hoja = HOJA_BD_DEFECTO if HOJA_BD_DEFECTO in wb.sheetnames else wb.sheetnames[0]
    filas = wb[hoja].iter_rows(values_only=True)
    try:
        encabezados = [str(c).strip() if c is not None else "" for c in next(filas)]
    except StopIteration:
        raise ErrorNegocio("El archivo RIPS está vacío.", 422)

    mapa_real = {_llave_encabezado(c): i for i, c in enumerate(encabezados) if c}
    idx, faltantes = {}, []
    for logica, alias in ALIAS_COLUMNAS.items():
        i = next((mapa_real[_llave_encabezado(c)] for c in [logica] + alias if _llave_encabezado(c) in mapa_real), None)
        if i is None:
            pos = POSICION_COLUMNAS.get(logica)
            if pos and len(encabezados) >= pos:
                i = pos - 1
            else:
                faltantes.append(logica)
        idx[logica] = i
    if faltantes:
        raise ErrorNegocio("No se pudieron identificar estas columnas en el archivo RIPS: "
                           f"{', '.join(faltantes)}. Columnas disponibles: {', '.join(c for c in encabezados if c)}", 422)
    for logica, alias in ALIAS_OPCIONALES.items():
        idx[logica] = next((mapa_real[_llave_encabezado(c)] for c in [logica] + alias
                            if _llave_encabezado(c) in mapa_real), None)

    def celda(fila, logica):
        i = idx.get(logica)
        return fila[i] if (i is not None and i < len(fila)) else None

    registros = []
    for fila in filas:
        if fila is None or all(v is None or str(v).strip() == "" for v in fila):
            continue
        registros.append({
            "patologia": normalizar_patologia(celda(fila, BD_COL_DIAGNOSTICO)),
            "estadio": normalizar_estadio(celda(fila, BD_COL_ESTADIO)),
            "codigo": normalizar(celda(fila, BD_COL_CUPS)),
            "mes": normalizar_mes(celda(fila, BD_COL_MES)),
            "departamento": normalizar(celda(fila, BD_COL_DPTO)),
            "municipio": normalizar(celda(fila, BD_COL_MPIO)),
            "fecha": _a_fecha(celda(fila, BD_COL_FECHA)) if idx.get(BD_COL_FECHA) is not None else None,
            "contrato": normalizar(celda(fila, BD_COL_CONTRATO)) if idx.get(BD_COL_CONTRATO) is not None else "",
            "nit": _nit_base(celda(fila, BD_COL_NIT)) if idx.get(BD_COL_NIT) is not None else "",
        })
    if not registros:
        raise ErrorNegocio("El archivo RIPS no tiene registros (solo encabezados).", 422)
    return {"registros": registros, "hoja": hoja,
            "columnas": {k: (encabezados[v] if v is not None else None) for k, v in idx.items()}}


# ─────────────────────────────── Filtros y criterio de cruce ───────────────────────────────
def seleccionar_prestador(registros: list, contrato: str, nit: str, departamento: str, municipio: str):
    """Deja solo los RIPS que corresponden a la NT. Criterio (en este orden):
      1) CONTRATO: si el archivo trae número de contrato y hay registros con el de la NT.
      2) NIT_MUNICIPIO: si el archivo trae NIT, registros con el NIT del prestador en su municipio.
      3) MUNICIPIO: departamento + municipio del prestador (criterio original de EvaluarNT).
    Devuelve (registros, criterio)."""
    c = normalizar(contrato)
    if c and any(r["contrato"] for r in registros):
        sel = [r for r in registros if r["contrato"] == c]
        if sel:
            return sel, "CONTRATO"
    dep, mun, n = normalizar(departamento), normalizar(municipio), _nit_base(nit)
    geo = [r for r in registros if (not dep or r["departamento"] == dep) and (not mun or r["municipio"] == mun)]
    if n and any(r["nit"] for r in registros):
        return [r for r in geo if r["nit"] == n], "NIT_MUNICIPIO"
    return geo, "MUNICIPIO"


def filtrar_por_fecha(registros: list, desde=None, hasta=None) -> list:
    """Registros cuya fecha de prestación está en el rango (extremos incluidos).
    Si el archivo no trae fecha, no filtra (igual que EvaluarNT)."""
    if (desde is None and hasta is None) or not any(r["fecha"] for r in registros):
        return registros
    return [r for r in registros if r["fecha"] and (desde is None or r["fecha"] >= desde)
            and (hasta is None or r["fecha"] <= hasta)]


# ─────────────────────────────────── Evaluación ───────────────────────────────────
def tabla_conteos(registros: list) -> Counter:
    """UN solo agrupamiento: {(patología, estadio, cups, mes): registros}."""
    return Counter((r["patologia"], r["estadio"], r["codigo"], r["mes"]) for r in registros)


def evaluar(actividades: list, registros: list, meses: list) -> tuple[list, set]:
    """Calcula EJECUTADO por actividad y mes. `actividades`: dicts con patologia, estadio,
    codigo_cups y programado_mes. `meses`: hasta 3 nombres de mes (None = mes no evaluado).
    Devuelve (detalle, combinaciones cubiertas por la NT)."""
    conteos = tabla_conteos(registros)
    meses_n = [normalizar_mes(m) if m else None for m in meses]
    detalle, combos = [], set()
    for a in actividades:
        pat, cups = normalizar_patologia(a["patologia"]), normalizar(a["codigo_cups"])
        ests = estadios_equivalentes(a["estadio"])
        ejec = [sum(conteos.get((pat, e, cups, m), 0) for e in ests) if m else None for m in meses_n]
        n_meses = sum(1 for m in meses_n if m)
        total = sum(x for x in ejec if x is not None)
        prog = float(a.get("programado_mes") or 0)
        prog_periodo = prog * n_meses
        detalle.append({**a, "ejecutado": ejec, "ejecutado_total": total,
                        "cumplimiento": round(total / prog_periodo * 100, 2) if prog_periodo > 0 else None})
        for e in ests:
            combos.add((pat, e, cups))
    return detalle, combos


def no_conciliados(registros: list, combos: set, meses: list) -> list:
    """Registros de los meses evaluados que no caen en ninguna actividad de la NT,
    agrupados por (mes, patología, estadio, código) y ordenados de mayor a menor."""
    meses_n = {normalizar_mes(m) for m in meses if m}
    fuera = Counter((r["mes"], r["patologia"], r["estadio"], r["codigo"]) for r in registros
                    if r["mes"] in meses_n and (r["patologia"], r["estadio"], r["codigo"]) not in combos)
    return [{"mes": k[0], "patologia": k[1], "estadio": k[2] or "(vacío)", "codigo": k[3], "registros": n}
            for k, n in fuera.most_common()]


def diagnosticar(registros: list, patologia: str, estadio: str, cups: str, mes: str) -> dict:
    """Aplica los filtros uno a uno y reporta en cuál cae el conteo a cero (igual que EvaluarNT).
    `registros` ya viene acotado al prestador de la NT y al rango de fechas."""
    pasos, sub = [{"filtro": "Registros RIPS del prestador", "restantes": len(registros)}], registros
    sub = [r for r in sub if r["patologia"] == normalizar_patologia(patologia)]
    pasos.append({"filtro": f"diagnóstico = {normalizar_patologia(patologia)}", "restantes": len(sub)})
    ests = estadios_equivalentes(estadio)
    sub = [r for r in sub if r["estadio"] in ests]
    pasos.append({"filtro": f"estadio ∈ {sorted(ests)}", "restantes": len(sub)})
    sub = [r for r in sub if r["codigo"] == normalizar(cups)]
    pasos.append({"filtro": f"código = {normalizar(cups)}", "restantes": len(sub)})
    sub = [r for r in sub if r["mes"] == normalizar_mes(mes)]
    pasos.append({"filtro": f"mes = {normalizar_mes(mes)}", "restantes": len(sub)})

    culpable = next((p["filtro"] for i, p in enumerate(pasos)
                     if p["restantes"] == 0 and (i == 0 or pasos[i - 1]["restantes"] > 0)), None)
    return {
        "pasos": pasos, "total": pasos[-1]["restantes"], "culpable": culpable,
        "valores_bd": {
            "diagnostico": sorted({r["patologia"] for r in registros if r["patologia"]}),
            "estadio": sorted({r["estadio"] for r in registros if r["estadio"]}),
            "codigo": sorted({r["codigo"] for r in registros if r["codigo"]})[:60],
            "mes": sorted({r["mes"] for r in registros if r["mes"]}),
        },
    }
