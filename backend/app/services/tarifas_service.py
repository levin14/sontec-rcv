"""Actualizar tarifas (Modificar Tecnologías → pestaña «Actualizar tarifas»).

Asigna desde un Excel el VALOR UNITARIO de los servicios (por CUPS → nt_cv_servicios_nt.tarifa) o el
COSTO UNITARIO de los medicamentos (por CUMS → nt_cv_medicamentos_nt.costo_unitario) de las NT YA
generadas de cada prestador, para el año elegido (año del Código NT).

Se valida en 3 PASOS, como la Carga de Bases (reutiliza sus reglas: CargaService):
  Paso 1 · Estructura: hoja y columnas EXACTAS del tipo elegido (TARIFAS_CUPS / TARIFAS_CUMS), sin
           columnas de más ni de menos, archivo con filas. Si el archivo es del OTRO tipo, se dice.
  Paso 2 · Datos por fila: obligatorios codigo_habilitacion, el código (CUPS / CUMS) y la tarifa; los
           tres como texto sin espacios en los extremos (los ceros a la izquierda se conservan); tarifa
           numérica ≥ 0 (CUPS: entera, porque la columna es INTEGER; CUMS: hasta 4 decimales,
           NUMERIC(14,4)); sin repetidos (mismo código de habilitación + código: con la misma tarifa es
           advertencia, con otra tarifa es error).
           departamento, municipio, nit y prestador son de REFERENCIA: vacíos o fuera del catálogo de
           departamentos y municipios son advertencia, nunca error.
  Paso 3 · Cruce con la base SOLO por código de habilitación + código: el código de habilitación debe
           existir en prestadores (si no, error); si departamento, municipio, NIT o razón social no
           coinciden con los del prestador registrado, es advertencia. El código fuera del catálogo es
           advertencia. Luego: NT del prestador en la VIGENCIA elegida (año del Código NT) y en estados
           permitidos, y el código dentro de cada NT.
El «Año de la tarifa» (por defecto 2026) es solo de referencia: se guarda en base_cargas.anio_tarifa
(script 49) y en auditoria_log; NO filtra las NT.
Al VALIDAR se arma el resumen (por NT, por ítem, filas sin NT, códigos que no están en la NT, NT no
actualizadas por su estado) y se calculan los totales nuevos aplicando los cambios dentro de un
SAVEPOINT que se revierte: no queda nada guardado.
Al APLICAR se repite todo y, si no hay errores, se actualiza tarifa / costo_unitario por lotes en UNA
transacción: los totales los recalcula la base (trigger del script 46); nunca se escriben columnas
generadas; no se tocan tarifa_enviada, el snapshot enviado ni el catálogo. Cada ítem cambiado queda en
auditoria_log y la carga en base_cargas (TARIFAS_CUPS / TARIFAS_CUMS, script 48).
"""
import io
import re
from decimal import Decimal, InvalidOperation

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core import ciclo_nt
from app.core.anio_nt import anio_valido, sql_anio_codigo
from app.core.responses import ErrorNegocio
from app.repositories.admin_repository import AdminRepository
from app.services import auditoria_service, geo_catalogo
from app.services.carga_service import CargaService, _cada, _estado_pasos, _fmt, _norm, NOMBRES_PASOS

# Estados de la NT en los que se pueden cambiar las tarifas: ① Proyección (en proyección y devuelta) y
# ② Concertación (sin contrato). Concertada, en evaluación, evaluada, anulada y liquidada: NO.
ESTADOS_PERMITIDOS = ("EN_CREACION", "DEVUELTA", "REVISION_PSS")
ANIO_INICIAL = 2027                 # primer año de SONTEC (como el filtro de año del frontend)
ANIO_TARIFA_DEFECTO = 2026          # año de las tarifas que se cargan (referencia; no filtra las NT)
LOTE = 500                          # ítems por sentencia UPDATE
MAX_TARIFA_CUPS = 2_147_483_647     # máximo de INTEGER (nt_cv_servicios_nt.tarifa)
MAX_COSTO_CUMS = Decimal("10000000000")   # NUMERIC(14,4): hasta 9.999.999.999,9999
CUATRO_DECIMALES = Decimal("0.0001")

TIPOS = {
    "cups": {
        "nombre": "Tarifas CUPS", "hoja": "TARIFAS_CUPS", "col_codigo": "codigo_cups", "otro": "cums",
        "tipo_base": "TARIFAS_CUPS", "archivo": "plantilla_tarifas_cups.xlsx", "valor": "VALOR UNITARIO",
        "tabla": "nt_cv_servicios_nt", "columna": "tarifa", "accion": "ACTUALIZAR_TARIFA",
        "catalogo": "catálogo de servicios",
    },
    "cums": {
        "nombre": "Tarifas CUMS", "hoja": "TARIFAS_CUMS", "col_codigo": "codigo_cums", "otro": "cups",
        "tipo_base": "TARIFAS_CUMS", "archivo": "plantilla_tarifas_cums.xlsx", "valor": "COSTO UNITARIO",
        "tabla": "nt_cv_medicamentos_nt", "columna": "costo_unitario", "accion": "ACTUALIZAR_COSTO_UNITARIO",
        "catalogo": "catálogo de medicamentos",
    },
}


def columnas(tipo: str) -> list[str]:
    """Columnas EXACTAS de la plantilla del tipo, en orden."""
    return ["departamento", "municipio", "nit", "codigo_habilitacion", "prestador",
            TIPOS[tipo]["col_codigo"], "tarifa"]


# Columnas de REFERENCIA: van en la plantilla, pero no son condición del cruce (solo advertencias)
COLS_REFERENCIA = ("departamento", "municipio", "nit", "prestador")
AVISO_REFERENCIA = " Es solo referencia: el cruce se hace por código de habilitación y código."


# Avance (barra del frontend): etapa → (paso, % inicial, % final). «aplicar» es el paso 4 (solo al aplicar).
ETAPAS = {
    "estructura": (1, 0, 10),
    "datos": (2, 10, 35),
    "cruce": (3, 35, 70),
    "resumen": (3, 70, 85),
    "aplicar": (4, 85, 100),
}

# Consultas de los ítems de las NT por código (una por tipo)
SQL_ITEMS = {
    "cups": """
        SELECT s.id, s.id_nota_tecnica AS id_nt, UPPER(TRIM(c.codigo_cups)) AS codigo, c.descripcion,
               CONCAT_WS(' · ', c.patologia, c.estadio) AS detalle, s.tarifa AS valor,
               s.excluido_concertacion AS excluido
        FROM nt_cv_servicios_nt s JOIN nt_cv_catalogo_servicios c ON c.id = s.id_catalogo
        WHERE s.id_nota_tecnica = ANY(:ids) AND UPPER(TRIM(c.codigo_cups)) = ANY(:codigos)
        ORDER BY s.id_nota_tecnica, c.codigo_cups, s.id""",
    "cums": """
        SELECT m.id, m.id_nota_tecnica AS id_nt, UPPER(TRIM(c.codigo_cum)) AS codigo, c.nombre AS descripcion,
               c.concentracion AS detalle, m.costo_unitario AS valor, m.excluido_concertacion AS excluido
        FROM nt_cv_medicamentos_nt m JOIN nt_cv_catalogo_medicamentos c ON c.id = m.id_catalogo
        WHERE m.id_nota_tecnica = ANY(:ids) AND UPPER(TRIM(c.codigo_cum)) = ANY(:codigos)
        ORDER BY m.id_nota_tecnica, c.codigo_cum, m.id""",
}
SQL_CATALOGO = {
    "cups": "SELECT DISTINCT UPPER(TRIM(codigo_cups)) FROM nt_cv_catalogo_servicios WHERE codigo_cups IS NOT NULL",
    "cums": "SELECT DISTINCT UPPER(TRIM(codigo_cum)) FROM nt_cv_catalogo_medicamentos WHERE codigo_cum IS NOT NULL",
}
# UPDATE por lotes: UNA sentencia por lote (los triggers de sentencia del script 46 recalculan cada NT
# una sola vez por lote). Solo la columna editable: nunca costo_total / costo_anual ni tarifa_enviada.
SQL_UPDATE = {
    "cups": """UPDATE nt_cv_servicios_nt s SET tarifa = v.valor
               FROM unnest(CAST(:ids AS INT[]), CAST(:vals AS INT[])) AS v(id, valor) WHERE s.id = v.id""",
    "cums": """UPDATE nt_cv_medicamentos_nt m SET costo_unitario = v.valor
               FROM unnest(CAST(:ids AS INT[]), CAST(:vals AS NUMERIC[])) AS v(id, valor) WHERE m.id = v.id""",
}


def _progreso(etapa: str, hechas: int, total: int, mensaje: str) -> dict:
    paso, ini, fin = ETAPAS[etapa]
    fraccion = min(1.0, hechas / total) if total else 1.0
    return {"tipo": "progreso", "etapa": etapa, "paso": paso,
            "porcentaje": round(ini + (fin - ini) * fraccion, 1), "mensaje": mensaje}


def _anotacion(fila, columna, valor, motivo) -> dict:
    """Error o advertencia con el formato del reporte de la Carga de Bases."""
    return {"fila": fila, "columna": columna, "valor": "" if valor is None else valor, "motivo": motivo}


def _num(v):
    """Valor para la respuesta JSON: entero si no tiene decimales; si no, float."""
    if v is None:
        return None
    d = Decimal(v)
    return int(d) if d == d.to_integral_value() else float(d)


def _fmt_valor(v) -> str:
    """Tarifa legible para los mensajes (separador de miles colombiano y coma decimal)."""
    d = Decimal(v)
    if d == d.to_integral_value():
        return _fmt(int(d))
    entero, dec = f"{d.normalize():f}".split(".")
    return f"{_fmt(int(entero))},{dec}"


class TarifasService:
    def __init__(self, db: Session):
        self.db = db
        self.repo = AdminRepository(db)

    # ─────────────── parámetros ───────────────
    @staticmethod
    def validar_tipo(tipo: str | None) -> str:
        t = (tipo or "").strip().lower()
        if t not in TIPOS:
            raise ErrorNegocio("Tipo de tarifa no válido: use cups (Tarifas CUPS) o cums (Tarifas CUMS).", 422)
        return t

    @staticmethod
    def validar_anio(anio) -> int:
        """Vigencia de la NT (año del Código NT): filtra las NT que se actualizan."""
        a = anio_valido(anio)
        if a is None or a < ANIO_INICIAL:
            raise ErrorNegocio(f"Vigencia NT no válida: elija un año desde {ANIO_INICIAL}.", 422)
        return a

    @staticmethod
    def validar_anio_tarifa(anio) -> int:
        """Año de la tarifa (referencia que se guarda en base_cargas y auditoria_log; no filtra las NT)."""
        a = anio_valido(anio)
        if a is None:
            raise ErrorNegocio("Año de la tarifa no válido.", 422)
        return a

    # ─────────────── plantilla ───────────────
    @staticmethod
    def plantilla_bytes(tipo: str) -> bytes:
        """plantilla_tarifas_cups.xlsx / plantilla_tarifas_cums.xlsx: hoja y encabezados exactos. Las
        columnas de NIT, código de habilitación y código van con formato Texto (conservan los ceros)."""
        from openpyxl import Workbook
        from openpyxl.styles import Font, PatternFill
        tipo = TarifasService.validar_tipo(tipo)
        wb = Workbook()
        ws = wb.active
        ws.title = TIPOS[tipo]["hoja"]
        encabezados = columnas(tipo)
        ws.append(encabezados)
        relleno = PatternFill("solid", fgColor="E6E6E6")
        anchos = {"prestador": 45, "departamento": 22, "municipio": 22}
        texto = {"nit", "codigo_habilitacion", TIPOS[tipo]["col_codigo"]}
        for i, nombre in enumerate(encabezados, start=1):
            celda = ws.cell(row=1, column=i)
            celda.font = Font(bold=True)
            celda.fill = relleno
            ws.column_dimensions[celda.column_letter].width = anchos.get(nombre, 20)
            if nombre in texto:
                ws.column_dimensions[celda.column_letter].number_format = "@"
                for fila in range(2, 501):
                    ws.cell(row=fila, column=i).number_format = "@"
        ws.freeze_panes = "A2"
        buf = io.BytesIO()
        wb.save(buf)
        return buf.getvalue()

    # ═══════════════════════ PROCESO ═══════════════════════
    def procesar(self, tipo: str, anio, nombre_archivo: str, contenido: bytes, actor: int,
                 aplicar: bool = False, anio_tarifa=ANIO_TARIFA_DEFECTO):
        """GENERADOR: eventos {tipo:'progreso', …} y, al final, UN evento {tipo:'resultado', …}.
        anio: vigencia de las NT (año del Código NT). anio_tarifa: año de las tarifas (solo referencia).
        aplicar=False → solo valida y arma el resumen (no guarda nada). aplicar=True → valida de nuevo
        y, sin errores, aplica los valores nuevos en una sola transacción."""
        tipo = self.validar_tipo(tipo)
        anio = self.validar_anio(anio)
        anio_tarifa = self.validar_anio_tarifa(anio_tarifa)
        resultado = yield from self._ejecutar(tipo, anio, nombre_archivo, contenido, actor, aplicar, anio_tarifa)
        resultado.update({"tipo_tarifa": tipo, "nombre_tipo": TIPOS[tipo]["nombre"], "anio": anio,
                          "anio_tarifa": anio_tarifa, "modo": "aplicar" if aplicar else "validar"})
        resultado.setdefault("advertencias", [])
        resultado["total_advertencias"] = len(resultado["advertencias"])
        yield {"tipo": "resultado", **resultado}

    @staticmethod
    def _rechazo(paso: int, errores: list, total: int = 0, advertencias: list | None = None) -> dict:
        """Proceso detenido en el paso indicado: no se aplicó ninguna tarifa."""
        return {"validado": False, "aplicado": False, "paso_fallido": paso,
                "pasos": _estado_pasos(paso, len(errores)), "total_filas": total,
                "total_errores": len(errores), "errores": errores, "advertencias": advertencias or [],
                "nts": [], "items": [], "sin_nt": [], "sin_codigo": [], "nts_bloqueadas": [], "resumen": None}

    @staticmethod
    def mensaje_resultado(d: dict) -> str:
        adv = d.get("total_advertencias") or 0
        aviso_adv = f" {_fmt(adv)} advertencia(s) (no bloquean)." if adv else ""
        if not d.get("validado"):
            paso = d.get("paso_fallido")
            return (f"Paso {paso} ({NOMBRES_PASOS.get(paso, '').lower()}): {_fmt(d.get('total_errores', 0))} "
                    "error(es). No se aplicó ninguna tarifa." + aviso_adv)
        r = d["resumen"]
        if d.get("aplicado"):
            return (f"Tarifas aplicadas: {_fmt(r['items'])} ítem(s) actualizado(s) en {_fmt(r['nts'])} NT "
                    f"(carga #{d['id_carga']})." + aviso_adv)
        if d.get("modo") == "aplicar":
            return "No se aplicó nada: ningún valor de las NT cambia con este archivo." + aviso_adv
        if not r["items"]:
            return "Validación correcta, pero ningún valor de las NT cambia con este archivo." + aviso_adv
        return (f"Validación correcta: {_fmt(r['items'])} ítem(s) cambiarían en {_fmt(r['nts'])} NT. "
                "Revise el resumen y pulse Aplicar." + aviso_adv)

    def _ejecutar(self, tipo, anio, nombre_archivo, contenido, actor, aplicar, anio_tarifa):
        cfg = TIPOS[tipo]
        # ── PASO 1 · ESTRUCTURA ──
        yield _progreso("estructura", 0, 1, "Paso 1 · Leyendo el archivo…")
        encabezados, datos, error = self._leer(tipo, contenido)
        if error:
            return self._rechazo(1, [_anotacion(1, "Archivo", "", error)])
        estructura = CargaService._estructura_exacta(encabezados, columnas(tipo))
        if estructura:
            return self._rechazo(1, estructura, len(datos))
        if not datos:
            return self._rechazo(1, [_anotacion(2, "Archivo", "",
                                                "El archivo no contiene filas de datos (solo encabezados).")])
        total = len(datos)
        yield _progreso("estructura", 1, 1, f"Paso 1 · Estructura válida: {_fmt(total)} fila(s) de datos.")

        # ── PASO 2 · DATOS POR FILA ──
        errores, advertencias, filas = yield from self._datos(tipo, datos)
        if errores:
            return self._rechazo(2, errores, total, advertencias)
        yield _progreso("datos", 1, 1, f"Paso 2 · Datos válidos en las {_fmt(total)} fila(s).")

        # ── PASO 3 · CRUCE CON LA BASE ──
        errores, adv3, plan = yield from self._cruce(tipo, anio, filas)
        advertencias += adv3
        if errores:
            return self._rechazo(3, errores, total, advertencias)
        cambios = plan["cambios"]
        ids_nt = sorted({c["id_nt"] for c in cambios})

        if not aplicar:
            # Totales nuevos: se aplican los cambios en un SAVEPOINT, la base recalcula y se revierte
            yield _progreso("resumen", 0, 1, "Paso 3 · Calculando los totales nuevos de las NT…")
            if cambios:
                sp = self.db.begin_nested()
                try:
                    yield from self._actualizar(tipo, cambios, "resumen")
                    self._recalcular(ids_nt)
                    nuevos = self._totales(ids_nt)
                finally:
                    sp.rollback()                      # validar NO guarda nada
                self._poner_totales_nuevos(plan, nuevos)
            yield _progreso("resumen", 1, 1, "Paso 3 · Resumen listo.")
            return self._resultado(plan, total, advertencias, aplicado=False)

        if not cambios:                                # nada que aplicar: no se registra la carga
            return self._resultado(plan, total, advertencias, aplicado=False)

        # ── APLICAR: una sola transacción (todo o nada) ──
        try:
            id_carga = self.repo.crear_carga(cfg["tipo_base"], nombre_archivo, actor, anio_tarifa=anio_tarifa)
            yield from self._actualizar(tipo, cambios, "aplicar")
            self._recalcular(ids_nt)
            self._poner_totales_nuevos(plan, self._totales(ids_nt))
            self._auditar(tipo, cambios, id_carga, nombre_archivo, actor, anio_tarifa)
            self.repo.cerrar_carga(id_carga, total, plan["filas_aplicadas"], 0)
            auditoria_service.registrar(self.db, actor, "base_cargas", id_carga, "CARGA_" + cfg["tipo_base"],
                                        despues={"archivo": nombre_archivo, "anio": anio,
                                                 "anio_tarifa": anio_tarifa, "filas": total,
                                                 "nts": len(ids_nt), "items": len(cambios)})
            self.db.commit()
        except Exception as ex:
            self.db.rollback()                         # no queda ningún valor cambiado ni la carga
            motivo = str(getattr(ex, "orig", ex)).splitlines()[0][:300]
            return self._rechazo(3, [_anotacion("-", "Base de datos", "",
                                                f"No se pudieron aplicar las tarifas; no se cambió nada. "
                                                f"Detalle: {motivo}")], total, advertencias)
        yield _progreso("aplicar", 1, 1, f"Tarifas aplicadas: {_fmt(len(cambios))} ítem(s).")
        resultado = self._resultado(plan, total, advertencias, aplicado=True)
        resultado["id_carga"] = id_carga
        return resultado

    # ─────────────── Paso 1 ───────────────
    def _leer(self, tipo: str, contenido: bytes):
        """Abre el Excel y devuelve (encabezados, [(nº de fila, valores)], error). Exige la hoja del tipo;
        si el archivo es del otro tipo (hoja o columna de código del otro), lo dice claramente."""
        from openpyxl import load_workbook
        cfg, otro = TIPOS[tipo], TIPOS[TIPOS[tipo]["otro"]]
        aviso_otro = (f"El archivo es de {otro['nombre']} (hoja {otro['hoja']}, columna {otro['col_codigo']}), "
                      f"pero el tipo de tarifa elegido es {cfg['nombre']}. Cambie «Tipo de tarifa» a "
                      f"{otro['nombre']} o use la plantilla {cfg['archivo']}.")
        try:
            wb = load_workbook(io.BytesIO(contenido), read_only=True, data_only=True)
        except Exception:
            return [], [], "No se pudo leer el archivo: debe ser un Excel .xlsx válido."
        try:
            hojas = {_norm(n): n for n in wb.sheetnames}
            if _norm(cfg["hoja"]) not in hojas:
                if _norm(otro["hoja"]) in hojas:
                    return [], [], aviso_otro
                return [], [], (f"No se encontró la hoja «{cfg['hoja']}». Hojas del archivo: "
                                + ", ".join(wb.sheetnames) + f". Use la plantilla {cfg['archivo']}.")
            filas = wb[hojas[_norm(cfg["hoja"])]].iter_rows(values_only=True)
            try:
                encabezados = list(next(filas))
            except StopIteration:
                encabezados = []
            if CargaService._fila_vacia(encabezados):
                return [], [], "El archivo está vacío (no tiene encabezados ni datos)."
            if _norm(otro["col_codigo"]) in {_norm(str(e or "")) for e in encabezados}:
                return [], [], aviso_otro
            datos = [(n, list(f)) for n, f in enumerate(filas, start=2) if not CargaService._fila_vacia(f)]
            return encabezados, datos, None
        finally:
            wb.close()

    # ─────────────── Paso 2 ───────────────
    @staticmethod
    def _tarifa(tipo: str, valor):
        """Tarifa → (valor | None, motivo | None). CUPS: entero (INTEGER). CUMS: hasta 4 decimales.
        Número de Excel tal cual; si viene como texto: «25.000» o «1.234,56» (punto de miles, coma decimal),
        «1234,56» o «1234.56»."""
        if isinstance(valor, bool):
            return None, "La tarifa debe ser un número."
        try:
            if isinstance(valor, (int, float)):
                d = Decimal(str(valor))
            else:
                s = CargaService._txt(valor).replace("$", "").replace(" ", "").replace(" ", "")
                if re.fullmatch(r"\d{1,3}(\.\d{3})+(,\d+)?", s) or ("," in s and "." in s):
                    s = s.replace(".", "").replace(",", ".")
                elif "," in s:
                    s = s.replace(",", ".")
                d = Decimal(s)
        except (InvalidOperation, ValueError):
            return None, "La tarifa debe ser un número."
        if not d.is_finite():
            return None, "La tarifa debe ser un número."
        if d < 0:
            return None, "La tarifa no puede ser negativa."
        decimales = max(0, -d.normalize().as_tuple().exponent)
        if tipo == "cups":
            if decimales:
                return None, ("La tarifa CUPS debe ser un valor entero en pesos (sin decimales): el VALOR "
                              "UNITARIO de la NT es entero.")
            if d > MAX_TARIFA_CUPS:
                return None, f"La tarifa supera el máximo permitido ({_fmt(MAX_TARIFA_CUPS)})."
            return int(d), None
        if decimales > 4:
            return None, "El costo unitario CUMS admite máximo 4 decimales."
        if d >= MAX_COSTO_CUMS:
            return None, "La tarifa supera el máximo permitido (9.999.999.999,9999)."
        return d.quantize(CUATRO_DECIMALES), None

    def _datos(self, tipo: str, datos: list):
        cfg = TIPOS[tipo]
        cols = columnas(tipo)
        idx = {c: i for i, c in enumerate(cols)}
        errores, advertencias, filas = [], [], []
        vistos: dict = {}                              # clave → (fila, tarifa)
        total, cada = len(datos), _cada(len(datos))
        for pos, (n, f) in enumerate(datos, start=1):
            if pos % cada == 0:
                yield _progreso("datos", pos, total, f"Paso 2 · Validando fila {_fmt(pos)} de {_fmt(total)}…")

            def raw(c, f=f):
                return f[idx[c]] if idx[c] < len(f) else None

            vacias = {c for c in cols if CargaService._vacio(raw(c))}
            # Obligatorios: código de habilitación, código y tarifa (las columnas del cruce)
            errs = [(c, "", "Campo obligatorio vacío.") for c in cols
                    if c in vacias and c not in COLS_REFERENCIA]
            # Referencia: vacías o fuera del catálogo de departamentos y municipios → advertencia
            advertencias.extend(_anotacion(n, c, "", "Campo vacío." + AVISO_REFERENCIA)
                                for c in COLS_REFERENCIA if c in vacias)
            dep, mun = CargaService._txt(raw("departamento")), CargaService._txt(raw("municipio"))
            if not vacias & {"departamento", "municipio"}:
                geo = CargaService._error_geo(dep, mun)
                if geo:
                    advertencias.append(_anotacion(n, geo[0], geo[1], geo[2] + AVISO_REFERENCIA))
            tarifa = None
            if "tarifa" not in vacias:
                tarifa, motivo = self._tarifa(tipo, raw("tarifa"))
                if motivo:
                    errs.append(("tarifa", CargaService._txt(raw("tarifa")), motivo))
            if errs:
                errores.extend(_anotacion(n, c, v, m) for c, v, m in errs)
                continue
            fila = {"fila": n, "departamento": dep, "municipio": mun,
                    "nit": CargaService._txt(raw("nit")),
                    "codigo_habilitacion": CargaService._txt(raw("codigo_habilitacion")),
                    "prestador": CargaService._txt(raw("prestador")),
                    "codigo": CargaService._txt(raw(cfg["col_codigo"])).upper(), "tarifa": tarifa}
            # Repetidos: mismo código de habilitación + mismo código (las columnas del cruce)
            clave = (fila["codigo_habilitacion"], fila["codigo"])
            if clave in vistos:
                f0, t0 = vistos[clave]
                if t0 != tarifa:
                    errores.append(_anotacion(n, "tarifa", _fmt_valor(tarifa),
                                              f"Registro repetido con otra tarifa: la fila {f0} trae el mismo "
                                              f"codigo_habilitacion y {cfg['col_codigo']} con tarifa "
                                              f"{_fmt_valor(t0)}."))
                else:
                    advertencias.append(_anotacion(n, cfg["col_codigo"], fila["codigo"],
                                                   f"Registro repetido (igual a la fila {f0}): se tiene en "
                                                   "cuenta una sola vez."))
                continue
            vistos[clave] = (n, tarifa)
            filas.append(fila)
        errores.sort(key=lambda e: e["fila"])
        return errores, advertencias, filas

    # ─────────────── Paso 3 ───────────────
    def _prestadores(self) -> dict:
        return {(r.codigo_habilitacion or "").strip(): r for r in self.db.execute(text(
            "SELECT id, codigo_habilitacion, nit, razon_social, departamento, municipio, activo "
            "FROM prestadores"))}

    def _cruce(self, tipo: str, anio: int, filas: list):
        cfg = TIPOS[tipo]
        errores, advertencias = [], []
        prestadores = self._prestadores()
        catalogo = {r[0] for r in self.db.execute(text(SQL_CATALOGO[tipo]))}
        total, cada = len(filas), _cada(len(filas))
        for pos, fila in enumerate(filas, start=1):
            if pos % cada == 0:
                yield _progreso("cruce", pos, total, f"Paso 3 · Cruzando fila {_fmt(pos)} de {_fmt(total)}…")
            n, cod = fila["fila"], fila["codigo_habilitacion"]
            p = prestadores.get(cod)
            if p is None and cod.isdigit() and len(cod) < 12:      # celda numérica: Excel quitó el cero
                p = prestadores.get(cod.zfill(12))
            if p is None:
                errores.append(_anotacion(n, "codigo_habilitacion", cod,
                                          "El código de habilitación no existe en la tabla prestadores."))
            else:
                # Referencia: si no coinciden con el prestador registrado, solo se advierte
                def aviso(col, valor, motivo, n=n):
                    advertencias.append(_anotacion(n, col, valor, motivo + AVISO_REFERENCIA))
                if not p.activo:
                    aviso("codigo_habilitacion", cod, "El prestador está inactivo en la tabla prestadores.")
                if fila["nit"] and CargaService._nit_base(fila["nit"]) != CargaService._nit_base(p.nit or ""):
                    aviso("nit", fila["nit"], f"El NIT no coincide con el del prestador registrado ({p.nit or '—'}).")
                if fila["departamento"] and geo_catalogo.norm(fila["departamento"]) != geo_catalogo.norm(p.departamento):
                    aviso("departamento", fila["departamento"],
                          f"El departamento no coincide con el del prestador registrado ({p.departamento or '—'}).")
                if fila["municipio"] and geo_catalogo.norm(fila["municipio"]) != geo_catalogo.norm(p.municipio):
                    aviso("municipio", fila["municipio"],
                          f"El municipio no coincide con el del prestador registrado ({p.municipio or '—'}).")
                if (fila["prestador"] and CargaService._razon_comparable(fila["prestador"])
                        != CargaService._razon_comparable(p.razon_social)):
                    aviso("prestador", fila["prestador"],
                          f"La razón social no coincide con la registrada ({p.razon_social}).")
                fila["id_prestador"], fila["razon_social"] = p.id, p.razon_social
                fila["codigo_habilitacion"] = p.codigo_habilitacion.strip()
            if fila["codigo"] not in catalogo:
                advertencias.append(_anotacion(n, cfg["col_codigo"], fila["codigo"],
                                               f"El código no está en el {cfg['catalogo']} (Modificar Tecnologías)."))
        if errores:
            errores.sort(key=lambda e: e["fila"])
            return errores, advertencias, None
        yield _progreso("cruce", total, total, "Paso 3 · Buscando las NT de los prestadores…")
        plan = self._plan(tipo, anio, filas)
        return plan.pop("errores"), advertencias, plan

    def _plan(self, tipo: str, anio: int, filas: list) -> dict:
        """NT del año de cada prestador, ítems de cada código y valores que cambian."""
        ids_prest = sorted({f["id_prestador"] for f in filas})
        nts = [dict(r._mapping) for r in self.db.execute(text(f"""
            SELECT nt.id, nt.codigo_nt, nt.id_prestador, nt.estado, db.regimen, db.modalidad_pago,
                   COALESCE(nt.valor_total_servicios, 0) AS svc, COALESCE(nt.valor_total_medicamentos, 0) AS med
            FROM notas_tecnicas nt LEFT JOIN nt_cv_datos_basicos db ON db.id_nota_tecnica = nt.id
            WHERE nt.id_prestador = ANY(:ids) AND {sql_anio_codigo('nt.codigo_nt')} = :anio
            ORDER BY nt.codigo_nt"""), {"ids": ids_prest, "anio": anio})]
        por_prestador: dict = {}
        for nt in nts:
            nt["estado_etiqueta"] = ciclo_nt.etiqueta(nt["estado"])
            nt["permitida"] = nt["estado"] in ESTADOS_PERMITIDOS
            por_prestador.setdefault(nt["id_prestador"], []).append(nt)
        ids_permitidas = [nt["id"] for nt in nts if nt["permitida"]]
        codigos = sorted({f["codigo"] for f in filas})
        items: dict = {}
        if ids_permitidas:
            for r in self.db.execute(text(SQL_ITEMS[tipo]), {"ids": ids_permitidas, "codigos": codigos}):
                items.setdefault((r.id_nt, r.codigo), []).append(r)

        cambios, sin_nt, sin_codigo, errores = [], [], [], []
        resumen_nt: dict = {}                          # id_nt → resumen de la NT
        asignado: dict = {}                            # id del ítem → (fila, valor) (dos filas, un ítem)
        sin_cambio = filas_aplicadas = 0
        for f in filas:
            base = {"fila": f["fila"], "codigo_habilitacion": f["codigo_habilitacion"],
                    "prestador": f["razon_social"], "codigo": f["codigo"], "tarifa": _num(f["tarifa"])}
            del_prestador = por_prestador.get(f["id_prestador"], [])
            permitidas = [nt for nt in del_prestador if nt["permitida"]]
            if not del_prestador:
                sin_nt.append({**base, "motivo": f"El prestador no tiene NT del año {anio}."})
                continue
            if not permitidas:
                sin_nt.append({**base, "motivo": "Sus NT del año no permiten cambiar tarifas por su estado: "
                               + ", ".join(f"{nt['codigo_nt']} ({nt['estado_etiqueta']})" for nt in del_prestador)
                               + "."})
                continue
            encontrados = [(nt, it) for nt in permitidas for it in items.get((nt["id"], f["codigo"]), [])]
            if not encontrados:
                sin_codigo.append({**base, "nts": ", ".join(nt["codigo_nt"] for nt in permitidas)})
                continue
            filas_aplicadas += 1
            for nt, it in encontrados:
                r = resumen_nt.setdefault(nt["id"], {
                    "id": nt["id"], "codigo_nt": nt["codigo_nt"], "prestador": f["razon_social"],
                    "codigo_habilitacion": f["codigo_habilitacion"], "estado": nt["estado"],
                    "estado_etiqueta": nt["estado_etiqueta"], "regimen": nt["regimen"],
                    "modalidad_pago": nt["modalidad_pago"], "items_cambian": 0,
                    "total_actual": int(nt["svc"]) + int(nt["med"]), "total_nuevo": int(nt["svc"]) + int(nt["med"])})
                previo = asignado.get(it.id)
                if previo and previo[1] != f["tarifa"]:
                    errores.append(_anotacion(f["fila"], TIPOS[tipo]["col_codigo"], f["codigo"],
                                              f"La fila {previo[0]} asigna otro valor al mismo ítem de la NT "
                                              f"{nt['codigo_nt']}."))
                    continue
                if previo:
                    continue
                asignado[it.id] = (f["fila"], f["tarifa"])
                if it.valor is not None and Decimal(it.valor) == Decimal(f["tarifa"]):
                    sin_cambio += 1
                    continue
                r["items_cambian"] += 1
                cambios.append({"id": it.id, "id_nt": nt["id"], "codigo_nt": nt["codigo_nt"], "codigo": it.codigo,
                                "descripcion": it.descripcion, "detalle": it.detalle, "excluido": bool(it.excluido),
                                "valor_anterior": _num(it.valor), "valor_nuevo": _num(f["tarifa"]),
                                "_valor": f["tarifa"], "fila": f["fila"]})
        # NT de los prestadores del archivo que no se actualizan por su estado
        bloqueadas = [{"codigo_nt": nt["codigo_nt"], "prestador": next(
                           (f["razon_social"] for f in filas if f["id_prestador"] == nt["id_prestador"]), ""),
                       "estado": nt["estado"], "estado_etiqueta": nt["estado_etiqueta"],
                       "regimen": nt["regimen"], "modalidad_pago": nt["modalidad_pago"]}
                      for nt in nts if not nt["permitida"]]
        return {"cambios": cambios, "resumen_nt": resumen_nt, "sin_nt": sin_nt, "sin_codigo": sin_codigo,
                "nts_bloqueadas": bloqueadas, "sin_cambio": sin_cambio, "filas_aplicadas": filas_aplicadas,
                "errores": errores}

    # ─────────────── actualización, totales y auditoría ───────────────
    def _actualizar(self, tipo: str, cambios: list, etapa: str):
        """UPDATE por lotes (una sentencia por lote) de la columna editable."""
        total = len(cambios)
        cada = _cada(-(-total // LOTE))
        for n, i in enumerate(range(0, total, LOTE), start=1):
            lote = cambios[i:i + LOTE]
            self.db.execute(text(SQL_UPDATE[tipo]), {"ids": [c["id"] for c in lote],
                                                     "vals": [c["_valor"] for c in lote]})
            if n % cada == 0 or i + LOTE >= total:
                hechas = min(i + LOTE, total)
                yield _progreso(etapa, hechas, total, f"Actualizando valores: {_fmt(hechas)} de {_fmt(total)}…")

    def _recalcular(self, ids_nt: list[int]) -> None:
        """Totales de las NT: los recalcula el trigger del script 46 en cada UPDATE; se llama además a su
        función para dejarlos al día aunque falte el trigger. Sin el script 46, se usa el cálculo de la app."""
        if not ids_nt:
            return
        if self.db.execute(text("SELECT to_regprocedure('fn_nt_recalcular_totales(integer[])')")).scalar():
            self.db.execute(text("SELECT fn_nt_recalcular_totales(CAST(:ids AS INT[]))"), {"ids": ids_nt})
        else:
            from app.repositories.nota_items_repository import NotaItemsRepository
            repo = NotaItemsRepository(self.db)
            for i in ids_nt:
                repo.recalcular_totales(i)

    def _totales(self, ids_nt: list[int]) -> dict:
        return {r.id: int(r.svc) + int(r.med) for r in self.db.execute(text(
            "SELECT id, COALESCE(valor_total_servicios, 0) AS svc, COALESCE(valor_total_medicamentos, 0) AS med "
            "FROM notas_tecnicas WHERE id = ANY(:ids)"), {"ids": ids_nt})}

    @staticmethod
    def _poner_totales_nuevos(plan: dict, nuevos: dict) -> None:
        for id_nt, r in plan["resumen_nt"].items():
            if id_nt in nuevos:
                r["total_nuevo"] = nuevos[id_nt]

    def _auditar(self, tipo: str, cambios: list, id_carga: int, archivo: str, actor: int,
                 anio_tarifa: int | None = None) -> None:
        """Un registro de auditoria_log por ítem cambiado: usuario, fecha, código NT, código, valores y
        año de la tarifa (referencia)."""
        cfg = TIPOS[tipo]
        col = cfg["col_codigo"]
        filas = [{"u": actor, "t": cfg["tabla"], "r": c["id"], "a": cfg["accion"],
                  "antes": auditoria_service._dumps({"codigo_nt": c["codigo_nt"], col: c["codigo"],
                                                     cfg["columna"]: c["valor_anterior"]}),
                  "despues": auditoria_service._dumps({"codigo_nt": c["codigo_nt"], col: c["codigo"],
                                                       cfg["columna"]: c["valor_nuevo"], "id_carga": id_carga,
                                                       "anio_tarifa": anio_tarifa, "archivo": archivo,
                                                       "origen": "Actualizar tarifas"})}
                 for c in cambios]
        for i in range(0, len(filas), LOTE):
            self.db.execute(text("""
                INSERT INTO auditoria_log (id_usuario, tabla, id_registro, accion, antes, despues, created_at)
                VALUES (:u, :t, :r, :a, CAST(:antes AS JSONB), CAST(:despues AS JSONB), NOW())"""),
                filas[i:i + LOTE])

    @staticmethod
    def _resultado(plan: dict, total: int, advertencias: list, aplicado: bool) -> dict:
        cambios = [{k: v for k, v in c.items() if not k.startswith("_")} for c in plan["cambios"]]
        nts = sorted(plan["resumen_nt"].values(), key=lambda r: r["codigo_nt"])
        for r in nts:
            r["diferencia"] = r["total_nuevo"] - r["total_actual"]
        return {
            "validado": True, "aplicado": aplicado, "paso_fallido": None, "pasos": _estado_pasos(None),
            "total_filas": total, "total_errores": 0, "errores": [], "advertencias": advertencias,
            "nts": nts, "items": cambios, "sin_nt": plan["sin_nt"], "sin_codigo": plan["sin_codigo"],
            "nts_bloqueadas": plan["nts_bloqueadas"],
            "resumen": {"filas": total, "filas_aplicadas": plan["filas_aplicadas"],
                        "nts": sum(1 for r in nts if r["items_cambian"]), "items": len(cambios),
                        "sin_cambio": plan["sin_cambio"], "sin_nt": len(plan["sin_nt"]),
                        "sin_codigo": len(plan["sin_codigo"]), "nts_bloqueadas": len(plan["nts_bloqueadas"])},
        }

    # ─────────────── «Descargar resultado (Excel)» ───────────────
    @staticmethod
    def resultado_excel_bytes(d: dict) -> bytes:
        """Excel con el resultado de la validación o de la aplicación: una hoja por sección."""
        from openpyxl import Workbook
        from openpyxl.styles import Font, PatternFill
        tipo = d.get("tipo_tarifa") if d.get("tipo_tarifa") in TIPOS else "cups"
        cod = TIPOS[tipo]["col_codigo"]
        secciones = [
            ("Resumen NT", d.get("nts"), [("codigo_nt", "Código NT"), ("prestador", "Prestador"),
                                           ("codigo_habilitacion", "Código habilitación"),
                                           ("estado_etiqueta", "Estado"), ("regimen", "Régimen"),
                                           ("modalidad_pago", "Modalidad"), ("items_cambian", "Ítems que cambian"),
                                           ("total_actual", "Total actual"), ("total_nuevo", "Total nuevo"),
                                           ("diferencia", "Diferencia")]),
            ("Detalle", d.get("items"), [("codigo_nt", "Código NT"), ("codigo", cod), ("descripcion", "Descripción"),
                                         ("detalle", "Detalle"), ("valor_anterior", "Valor anterior"),
                                         ("valor_nuevo", "Valor nuevo"), ("fila", "Fila del archivo")]),
            ("Sin NT", d.get("sin_nt"), [("fila", "Fila"), ("codigo_habilitacion", "Código habilitación"),
                                         ("prestador", "Prestador"), ("codigo", cod), ("tarifa", "Tarifa"),
                                         ("motivo", "Motivo")]),
            ("Código no está en la NT", d.get("sin_codigo"), [("fila", "Fila"),
                                                              ("codigo_habilitacion", "Código habilitación"),
                                                              ("prestador", "Prestador"), ("codigo", cod),
                                                              ("tarifa", "Tarifa"), ("nts", "NT del prestador")]),
            ("NT no actualizadas", d.get("nts_bloqueadas"), [("codigo_nt", "Código NT"), ("prestador", "Prestador"),
                                                             ("estado_etiqueta", "Estado"), ("regimen", "Régimen"),
                                                             ("modalidad_pago", "Modalidad")]),
            ("Errores", d.get("errores"), [("fila", "Fila"), ("columna", "Columna"), ("valor", "Valor"),
                                           ("motivo", "Motivo")]),
            ("Advertencias", d.get("advertencias"), [("fila", "Fila"), ("columna", "Columna"), ("valor", "Valor"),
                                                     ("motivo", "Motivo")]),
        ]
        wb = Workbook()
        wb.remove(wb.active)
        relleno = PatternFill("solid", fgColor="E6E6E6")
        anchos = {"prestador": 40, "descripcion": 50, "motivo": 70, "nts": 30}
        for titulo, filas, cols in secciones:
            ws = wb.create_sheet(titulo)
            ws.append([t for _, t in cols])
            for i, (clave, _) in enumerate(cols, start=1):
                celda = ws.cell(row=1, column=i)
                celda.font = Font(bold=True)
                celda.fill = relleno
                ws.column_dimensions[celda.column_letter].width = anchos.get(clave, 18)
            for f in filas or []:
                ws.append([f.get(clave) for clave, _ in cols])
            ws.freeze_panes = "A2"
        buf = io.BytesIO()
        wb.save(buf)
        return buf.getvalue()
