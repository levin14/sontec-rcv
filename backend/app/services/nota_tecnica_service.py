"""Lógica de negocio de la Nota Técnica NT-RCCVM: generar y actualizar.

Son funciones SEPARADAS:
  - generar(): crea una NT nueva a partir de la población filtrada (pendiente).
  - actualizar(): agrega a una NT existente solo los registros NUEVOS que
    cumplan sus mismos filtros, sin duplicar, acotado a esa NT.
"""
import re
import unicodedata
from datetime import date
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core import ciclo_nt
from app.core.responses import ErrorNegocio
from app.repositories.poblacion_repository import PoblacionRepository, ESTADIO_MAP
from app.repositories.nota_tecnica_repository import NotaTecnicaRepository
from app.repositories.nota_items_repository import NotaItemsRepository
from app.services import auditoria_service, filtro_prestador, poblacion_medicamentos
from app.services.zona import zona_de_nt

GRUPOS = ["0-5", "6-11", "12-17", "18-26", "27-59", "60+"]
PATOLOGIAS = ["DM", "HTA", "MIXTOS"]


def _pat_norm(p) -> str:
    """Normaliza patología: 'MIXTO'/'MIXTOS' → 'MIXTOS' (clave interna del motor),
    para que los datos cargados como 'MIXTO' sigan contándose correctamente."""
    u = (p or "").strip().upper()
    return "MIXTOS" if u in ("MIXTO", "MIXTOS") else u


def poblacion_por_servicio(filas, svc) -> int:
    """Pob.Esp. de un servicio: pacientes de la población con su PATOLOGÍA y ESTADIO.
    Regla ÚNICA: la usan Nueva NT (al generar) y Editar NT («Agregar Servicio / Tecnología»).
    Columna SEXO de la V2: AMBOS (o vacío) cuenta a todos; FEMENINO / MASCULINO solo a los pacientes
    de ese sexo (F / M en la base).
    filas: [{patologia, estadio_erc, genero}] · svc: {patologia, estadio, sexo} del catálogo."""
    ests = [e.upper() for e in ESTADIO_MAP.get(str(svc["estadio"]).upper(), [str(svc["estadio"])])]
    pat = _pat_norm(svc["patologia"])
    sexo = (str(svc.get("sexo") or "AMBOS").strip().upper() or "AMBOS")[:1]   # A, F o M
    return sum(1 for r in filas
               if _pat_norm(r.get("patologia")) == pat
               and (r.get("estadio_erc") or "SIN ESTADIO").upper() in ests
               and (sexo == "A" or str(r.get("genero") or "").strip().upper()[:1] == sexo))


def _cv_norm(g) -> str:
    """Normaliza el curso de vida al grupo etáreo de la NT ('0-5','6-11','12-17',
    '18-26','27-59','60+'). Acepta el código corto o la etiqueta larga del
    Ministerio ('PRIMERA INFANCIA...', 'VEJEZ : 60 años y más', etc.)."""
    u = (g or "").strip().upper()
    if not u:
        return ""
    # Código corto ya normalizado
    if u in ("0-5", "6-11", "12-17", "18-26", "27-59", "60+"):
        return u
    # Etiquetas del Ministerio (por palabra clave)
    if "PRIMERA INFANCIA" in u:
        return "0-5"
    if "ADOLESCEN" in u:
        return "12-17"
    if "JUVENTUD" in u or "JOVEN" in u:
        return "18-26"
    if "ADULT" in u:
        return "27-59"
    if "VEJEZ" in u or "MAYOR" in u or "60" in u:
        return "60+"
    if "INFANCIA" in u:          # 'INFANCIA' sin 'PRIMERA' → 6-11
        return "6-11"
    return u


class NotaTecnicaService:
    def __init__(self, db: Session):
        self.db = db
        self.pob = PoblacionRepository(db)
        self.nts = NotaTecnicaRepository(db)

    # ───────────────────────── Cálculos de agregados ─────────────────────────
    def _agregados(self, filas: list[dict]) -> dict:
        """Calcula población, sexo, curso de vida, estadios, geo y tipo."""
        total = len(filas)
        fem = sum(1 for r in filas if (r.get("genero") or "").strip().upper() == "F")
        masc = sum(1 for r in filas if (r.get("genero") or "").strip().upper() == "M")

        cv = {g: {"total": 0, "dm": 0, "hta": 0, "mixtos": 0} for g in GRUPOS}
        est = {p: {"i": 0, "ii": 0, "3a": 0, "3b": 0, "iv": 0, "v": 0, "se": 0} for p in PATOLOGIAS}
        geo = {"u1": 0, "u2": 0, "r1": 0, "r2": 0}
        # Tipo de población: solo "Indígena" (indigena) o "No indígena" (otro_grupo); el anterior
        # "Comunidades indígenas" también cuenta como indígena
        tipo = {"indigena": 0, "otro_grupo": 0}
        estudiada = 0

        est_key = {"1": "i", "2": "ii", "3A": "3a", "3B": "3b", "4": "iv", "5": "v"}
        for r in filas:
            g = _cv_norm(r.get("curso_vida"))
            pat = _pat_norm(r.get("patologia"))
            if g in cv:
                cv[g]["total"] += 1
                if pat == "DM":
                    cv[g]["dm"] += 1
                elif pat == "HTA":
                    cv[g]["hta"] += 1
                elif pat == "MIXTOS":
                    cv[g]["mixtos"] += 1
            if pat in est:
                e = (r.get("estadio_erc") or "SIN ESTADIO").strip().upper()
                # 'SIN ESTADIO' (y el heredado 'NA') cuentan como "sin estadio"
                est[pat][est_key.get(e, "se")] += 1
                if e not in ("SIN ESTADIO", "NA", ""):
                    estudiada += 1
            z = (r.get("zona") or "").strip().upper()
            if z in ("U1", "U2", "R1", "R2"):
                geo[z.lower()] += 1
            # «No indígena» CONTIENE «indígena»: se descarta primero la negación (si no, toda la población
            # contaría como indígena). Sin tildes, para aceptar «indígena» e «indigena».
            d = "".join(c for c in unicodedata.normalize(
                "NFD", (r.get("desc_tipo_poblacion") or r.get("tipo_poblacion") or "").strip().lower())
                if unicodedata.category(c) != "Mn")
            if "indigena" in d and not re.match(r"no[\s_-]*indigena", d):
                tipo["indigena"] += 1
            else:
                tipo["otro_grupo"] += 1

        return {
            "total": total, "femenino": fem, "masculino": masc,
            "estudiada": estudiada, "sin_estudio": max(0, total - estudiada),
            "curso_vida": cv, "estadios": est, "geo": geo, "tipo": tipo,
        }

    def _regimen_predominante(self, filas: list[dict]) -> str:
        """Determina el régimen a mostrar en el campo bloqueado."""
        conteo: dict[str, int] = {}
        for r in filas:
            reg = (r.get("regimen") or "").strip()
            if reg:
                conteo[reg] = conteo.get(reg, 0) + 1
        if not conteo:
            return "Subsidiado"
        return max(conteo, key=conteo.get)

    # ───────────────────────── PREVIEW (botón "Generar NT" del formulario) ──────
    def preview(self, filtros: dict, periodo_meses: int) -> dict:
        """Calcula los datos poblacionales SIN persistir (igual que generar_nt.php).

        Replica las fórmulas COUNTIFS del Excel y devuelve, además, los catálogos
        de servicios/medicamentos y las filas de población para las pestañas.
        El guardado real ocurre luego en generar() al pulsar "Guardar".
        """
        cod = filtros.get("cod")
        if not cod and not filtros.get("id_carga"):
            raise ErrorNegocio("Debe indicar prestador, carga o código de habilitación.", 422)

        filas = self.pob.filas_pendientes(filtros)
        cod_efectivo = cod or (filas[0].get("cod_habilitacion") if filas else "") or ""

        # Datos del prestador (de 'prestadores' o derivados de la población)
        pss = self._datos_prestador(cod_efectivo)
        # Población Objeto y Base de Medicamentos: filtro ÚNICO (filtro_prestador) con lo elegido en
        # pantalla: código, razón social, departamento, municipio, régimen, zona y modalidad de pago
        f_np = filtro_prestador.desde_pantalla({**filtros, "cod": cod_efectivo}, pss)
        pob_objeto_cnt = self._contar_objeto(f_np)
        # POBLACION de medicamentos: registros de la Base de Medicamentos por CUMS con ese filtro
        pob_med = poblacion_medicamentos.calcular(self.db, f_np)
        extra_med = {"pob_por_medicamento": pob_med["por_catalogo"],
                     "medicamentos_fuera_catalogo": pob_med["fuera_catalogo"],
                     "advertencias_medicamentos": pob_med["advertencias"]}

        if not filas:
            # Sin población pendiente: estructura vacía como en el PHP
            vacio_cv = {g: {"total": 0, "dm": 0, "hta": 0, "mixtos": 0} for g in GRUPOS}
            vacio_est = {p: {"i": 0, "ii": 0, "3a": 0, "3b": 0, "iv": 0, "v": 0, "se": 0} for p in PATOLOGIAS}
            return {
                "sin_datos": True,
                "prestador": pss, "cod_habilitacion": cod_efectivo,
                "regimen": filtros.get("regimen") or "SUBSIDIADO",
                "totales": {"total": 0, "susceptible": 0, "objeto": pob_objeto_cnt,
                            "estudiada": 0, "sin_estudio": 0},
                "geo": {"u1": 0, "u2": 0, "r1": 0, "r2": 0},
                "tipo": {"indigena": 0, "otro_grupo": 0},
                "sexo": {"femenino": 0, "masculino": 0},
                "curso_vida": vacio_cv, "estadios": vacio_est,
                "servicios": self._catalogo_servicios_full(),
                "medicamentos": self._catalogo_medicamentos_full(),
                "pob_por_servicio": {}, "pob_susceptible": [], "pob_objeto": [],
                **extra_med,
            }

        agg = self._agregados(filas)
        regimen = self._regimen_predominante(filas)

        # Población esperada por servicio del catálogo (misma lógica COUNTIFS)
        servicios = self._catalogo_servicios_full()
        pob_por_servicio = {s["id"]: self._pob_por_servicio(filas, s) for s in servicios}

        return {
            "sin_datos": False,
            "prestador": pss, "cod_habilitacion": cod_efectivo, "regimen": regimen,
            "totales": {
                "total": max(agg["total"], pob_objeto_cnt),
                "susceptible": agg["total"], "objeto": pob_objeto_cnt,
                "estudiada": agg["estudiada"], "sin_estudio": agg["sin_estudio"],
            },
            "geo": agg["geo"], "tipo": agg["tipo"],
            "sexo": {"femenino": agg["femenino"], "masculino": agg["masculino"]},
            "curso_vida": agg["curso_vida"], "estadios": agg["estadios"],
            "servicios": servicios, "medicamentos": self._catalogo_medicamentos_full(),
            "pob_por_servicio": pob_por_servicio, **extra_med,
            "pob_susceptible": self._filas_vista(filas),
            "pob_objeto": self._filas_objeto(f_np),
        }

    def _datos_prestador(self, cod: str) -> dict:
        """Datos del prestador por código: tabla prestadores o derivados de la población."""
        r = self.db.execute(text(
            "SELECT id, razon_social, municipio, departamento, codigo_habilitacion, nit "
            "FROM prestadores WHERE codigo_habilitacion=:c AND activo = TRUE LIMIT 1"), {"c": cod}).first()
        if r:
            return dict(r._mapping)
        r2 = self.db.execute(text(
            "SELECT DISTINCT razon_social, nit_prestador AS nit, municipio, departamento, "
            "cod_habilitacion AS codigo_habilitacion FROM base_pob_suceptible "
            "WHERE TRIM(cod_habilitacion)=TRIM(:c) LIMIT 1"), {"c": cod}).first()
        if r2:
            d = dict(r2._mapping); d["id"] = None
            return d
        return {"id": None, "razon_social": "", "nit": "", "municipio": "",
                "departamento": "", "codigo_habilitacion": cod}

    def _catalogo_servicios_full(self) -> list[dict]:
        return [dict(r._mapping) for r in self.db.execute(text(
            "SELECT id, patologia, estadio, servicios_habilitados, sexo, agrupador, desc_agrupador, "
            "codigo_cups, descripcion, frec_gpc, frec_anual, frec_mensual, tarifa_referencia "
            "FROM nt_cv_catalogo_servicios WHERE activo = TRUE ORDER BY id"))]

    def _catalogo_medicamentos_full(self) -> list[dict]:
        return [dict(r._mapping) for r in self.db.execute(text(
            "SELECT id, codigo_cum, codigo_atc, nombre, principio_activo, forma_farmaceutica, concentracion, "
            "via_administracion, frec_diaria, frec_mensual, costo_unitario_referencia "
            "FROM nt_cv_catalogo_medicamentos WHERE activo = TRUE ORDER BY id"))]

    def _filas_vista(self, filas: list[dict]) -> list[dict]:
        """Normaliza las columnas de población susceptible para la pestaña."""
        return [{
            "tipo": r.get("tipo_id"), "identificacion": r.get("identificacion"),
            "sexo": r.get("genero"), "fecha_nacimiento": str(r.get("fecha_nacimiento") or ""),
            "codigo_habilitacion": r.get("cod_habilitacion"), "ips_primaria": r.get("razon_social"),
            "departamento": r.get("departamento"), "municipio": r.get("municipio"),
            "regimen": r.get("regimen"), "patologia": r.get("patologia"),
            "resultado_creatinina": r.get("creatinina"), "fecha_creatinina": str(r.get("fecha_creatinina") or ""),
            "tfg": r.get("tfg"), "estadio": r.get("estadio_erc"),
        } for r in filas]

    def _filas_objeto(self, f: dict) -> list[dict]:
        """Población Objeto de la NT con el filtro ÚNICO (filtro_prestador). Sin try/except: si falta
        la columna ModalidadPago (script 44 sin aplicar) se informa el error en vez de mostrar 0."""
        return filtro_prestador.filas_objeto(
            self.db, f, "tipo_id AS tipo, identificacion, genero AS sexo, fecha_nacimiento, "
                        "cod_habilitacion AS codigo_habilitacion, razon_social AS ips_primaria, "
                        "departamento, municipio, regimen, estado")

    # ───────────────────────── GENERAR (btnGenerar) ─────────────────────────
    def generar(self, filtros: dict, periodo_meses: int, id_usuario: int,
                servicios_edit: list[dict] | None = None,
                modalidad_pago: str | None = None) -> dict:
        cod = filtros.get("cod")
        if not cod and not filtros.get("id_carga"):
            raise ErrorNegocio("Debe seleccionar un prestador o una carga.", 422)

        # Solo población PENDIENTE (sin Código NT) y BLOQUEADA hasta el commit: un segundo guardado
        # simultáneo (doble clic, otra pestaña, otro usuario) espera aquí y, cuando este termina,
        # ya no encuentra esa población como pendiente.
        filas = self.pob.filas_pendientes(filtros, bloquear=True)
        if not filas:
            raise ErrorNegocio("No hay población pendiente por asignar para generar la NT: la población "
                               "que cumple los filtros ya tiene Código NT o no está cargada.", 422)

        # Resolver prestador (de la tabla prestadores por código de habilitación)
        cod_efectivo = cod or (filas[0].get("cod_habilitacion") or "")
        id_prestador = self.nts.prestador_id_por_cod(cod_efectivo)
        if id_prestador is None:
            raise ErrorNegocio(
                f"El prestador con código {cod_efectivo} no está registrado en 'prestadores'.", 422)

        agg = self._agregados(filas)
        regimen = self._regimen_predominante(filas)
        pm = max(1, min(12, int(periodo_meses or 12)))
        # Población Objeto y Base de Medicamentos con el MISMO filtro de «Generar NT» (lo elegido en
        # pantalla), para que la NT guardada tenga lo que se vio en la vista previa
        f_np = filtro_prestador.desde_pantalla({**filtros, "cod": cod_efectivo},
                                               self._datos_prestador(cod_efectivo))

        # ── Insertar NT ──
        codigo = self.nts.generar_codigo_nt()
        p_ini = date.today()
        p_fin = _sumar_meses(p_ini, pm)
        id_nt = self.db.execute(text("""
            INSERT INTO notas_tecnicas
                (codigo_nt, id_prestador, periodo_inicio, periodo_fin, estado, created_by, created_at, updated_at)
            VALUES (:cod, :pss, :ini, :fin, 'EN_CREACION', :u, NOW(), NOW())
            RETURNING id
        """), {"cod": codigo, "pss": id_prestador, "ini": p_ini, "fin": p_fin, "u": id_usuario}).scalar()

        self._insertar_datos_basicos(id_nt, id_prestador, regimen, pm, agg,
                                     pob_objeto=self._contar_objeto(f_np),
                                     modalidad=modalidad_pago)
        self._insertar_curso_vida(id_nt, agg["curso_vida"])
        self._insertar_estadios(id_nt, agg["estadios"])
        self._insertar_snapshot(id_nt, id_prestador, filas)
        # Mapa de valores editados en el formulario (población/tarifa de servicios por id de catálogo).
        # Medicamentos: no se reciben valores del navegador (población de la base, costo del catálogo)
        edit_svc = {int(e["id_catalogo"]): e for e in (servicios_edit or []) if e.get("id_catalogo")}
        self._poblar_servicios(id_nt, filas, edit_svc)
        pob_med = poblacion_medicamentos.calcular(self.db, f_np)
        self._poblar_medicamentos(id_nt, pob_med["por_catalogo"])
        self._recalcular_totales(id_nt)

        # «Guardar Nota Técnica»: la población usada queda ASIGNADA a esta NT (user_asignado =
        # código NT) en la misma transacción. Antes solo se marcaba al asignar el contrato en
        # Concertación, y la misma población podía entrar en varias NT.
        asignados = self._reservar_poblacion(codigo, filas)
        auditoria_service.registrar(self.db, id_usuario, "notas_tecnicas", id_nt, "CREATE",
                                    despues={"codigo_nt": codigo, "pob_susceptible": agg["total"],
                                             "poblacion_asignada": asignados})
        self.db.commit()
        return {"id": id_nt, "codigo_nt": codigo, "pob_susceptible": agg["total"],
                "poblacion_asignada": asignados,
                "advertencias_medicamentos": pob_med["advertencias"],
                "femenino": agg["femenino"], "masculino": agg["masculino"]}

    def _reservar_poblacion(self, codigo_nt: str, filas: list[dict]) -> int:
        """Marca user_asignado = codigo_nt en los registros de `filas` (los pendientes que se usaron).
        Si alguno ya no está pendiente (otra NT lo tomó mientras tanto), se rechaza: la excepción
        evita el commit y no se guarda nada de esta NT (todo o nada)."""
        ids = [r["id"] for r in filas]
        # UPDATE … WHERE pendiente: nunca sobrescribe una asignación existente
        asignados = self.pob.marcar_por_ids(codigo_nt, ids)
        if asignados != len(ids):
            # Segunda barrera (la primera es el bloqueo al leer): se informa a qué NT quedó asignada
            otras = self.pob.asignadas_a_otra_nt(ids, codigo_nt)
            detalle = ", ".join(f"{c} ({n})" for c, n in otras.items()) or "otra NT"
            raise ErrorNegocio(
                f"{len(ids) - asignados} registro(s) de la población ya fueron asignados a {detalle}. "
                "No se guardó la NT: vuelva a generarla para recalcular la población pendiente.", 409)
        return asignados

    # ─────────────────────── ACTUALIZAR (btnActualizar) ───────────────────────
    def actualizar(self, id_nt: int, id_usuario: int, confirmar: bool) -> dict:
        nt = self.nts.por_id_detalle(id_nt)
        if not nt:
            raise ErrorNegocio(f"Nota técnica #{id_nt} no encontrada.", 404)
        # Bloqueo por etapa: la población solo se actualiza en ① Proyección (ciclo de vida)
        ciclo_nt.exigir_etapa(nt, ciclo_nt.PROYECCION, "actualizar la población")

        # Mismos filtros con que se creó la NT: código de habilitación del prestador + régimen +
        # modalidad de pago (antes faltaba la modalidad: a una NT PGP se le podía agregar población Cápita)
        cod = nt.get("codigo_habilitacion")
        basicos = nt.get("datos_basicos") or {}
        # + zona: la NT no guarda el filtro, se deduce de sus conteos U1/U2/R1/R2 (solo rural → RURAL,
        # solo urbana → URBANA, mixta → sin filtro), para no agregar población de la otra zona.
        filtros = {"cod": cod, "regimen": basicos.get("regimen"),
                   "modalidad_pago": basicos.get("modalidad_pago"), "zona": zona_de_nt(basicos)}

        # Al confirmar se bloquean las filas (igual que al guardar la NT); la verificación solo cuenta
        filas = self.pob.filas_pendientes(filtros, bloquear=confirmar)
        existentes = self.nts.identificaciones_en_nt(id_nt)
        nuevos = [r for r in filas if r.get("identificacion") not in existentes]
        total_anterior = len(existentes)

        # Modo verificación: solo informar cuántos se agregarían
        if not confirmar:
            return {"nuevos": len(nuevos), "total_anterior": total_anterior,
                    "mensaje": f"Se agregarán {len(nuevos)} registros nuevos."
                               if nuevos else "No hay registros nuevos que cumplan los filtros."}

        if not nuevos:
            return {"nuevos": 0, "total_anterior": total_anterior, "total_nuevo": total_anterior,
                    "resumen": f"No hay registros nuevos. La NT permanece con {total_anterior}."}

        # Insertar solo los nuevos y recalcular TODO acotado a esta NT
        self._insertar_snapshot(id_nt, nt["id_prestador"], nuevos)
        filas_totales = self._snapshot_filas(id_nt)
        agg = self._agregados(filas_totales)
        # Borrar y reinsertar agregados de ESTA NT
        self.db.execute(text("DELETE FROM nt_cv_curso_vida WHERE id_nota_tecnica=:id"), {"id": id_nt})
        self.db.execute(text("DELETE FROM nt_cv_estadios   WHERE id_nota_tecnica=:id"), {"id": id_nt})
        self._insertar_curso_vida(id_nt, agg["curso_vida"])
        self._insertar_estadios(id_nt, agg["estadios"])
        self._actualizar_datos_basicos(id_nt, agg)
        self._repoblar_servicios(id_nt, filas_totales)
        # Población de medicamentos desde la Base de Medicamentos (la NT sigue en ① Proyección)
        pob_med = poblacion_medicamentos.calcular_para_nt(self.db, id_nt)
        res_med = poblacion_medicamentos.aplicar_a_nt(self.db, id_nt, pob_med)
        self._recalcular_totales(id_nt)

        # Los registros agregados también quedan asignados a esta NT (igual que al guardarla)
        asignados = self._reservar_poblacion(nt["codigo_nt"], nuevos)

        total_nuevo = total_anterior + len(nuevos)
        auditoria_service.registrar(self.db, id_usuario, "notas_tecnicas", id_nt, "ACTUALIZAR_POB",
                                    antes={"pob_susceptible": total_anterior},
                                    despues={"codigo_nt": nt["codigo_nt"], "registros_nuevos": len(nuevos),
                                             "total_nuevo": total_nuevo, "poblacion_asignada": asignados,
                                             "medicamentos": res_med})
        self.db.commit()
        return {"nuevos": len(nuevos), "total_anterior": total_anterior, "total_nuevo": total_nuevo,
                "medicamentos": res_med, "advertencias_medicamentos": pob_med["advertencias"],
                "resumen": f"La NT tenía {total_anterior} registros. Se agregaron {len(nuevos)} "
                           f"nuevos. Total actualizado: {total_nuevo}."}

    # ─────────── RECALCULAR POBLACIÓN DE MEDICAMENTOS (Editar NT, ① Proyección) ───────────
    def recalcular_poblacion_medicamentos(self, id_nt: int, id_usuario: int) -> dict:
        """Botón «Recalcular población y costo de medicamentos»: vuelve a contar los registros de la Base
        de Medicamentos para ESTA NT, guarda la POBLACION y el COSTO UNITARIO actual del catálogo y
        recalcula costos y totales (fórmulas V2).
        Solo en ① Proyección: enviada o concertada, la población queda congelada (la versión enviada
        se conserva en snapshot_enviado y la de Concertación no cambia con una carga nueva)."""
        nt = self.nts.por_id_detalle(id_nt)
        if not nt:
            raise ErrorNegocio(f"Nota técnica #{id_nt} no encontrada.", 404)
        ciclo_nt.exigir_etapa(nt, ciclo_nt.PROYECCION, "recalcular la población y el costo de medicamentos")
        pob_med = poblacion_medicamentos.calcular_para_nt(self.db, id_nt)
        res = poblacion_medicamentos.aplicar_a_nt(self.db, id_nt, pob_med)
        totales = NotaItemsRepository(self.db).recalcular_totales(id_nt)
        auditoria_service.registrar(self.db, id_usuario, "notas_tecnicas", id_nt, "RECALCULAR_POB_MED",
                                    despues={"codigo_nt": nt["codigo_nt"], **res,
                                             "registros_base": pob_med["registros"],
                                             "fuera_catalogo": len(pob_med["fuera_catalogo"])})
        self.db.commit()
        return {**res, **totales, "registros_base": pob_med["registros"],
                "medicamentos_con_poblacion": len(pob_med["por_catalogo"]),
                "fuera_catalogo": pob_med["fuera_catalogo"], "repetidos": pob_med["repetidos"],
                "advertencias": pob_med["advertencias"]}

    # ─────────── VALORES UNITARIOS DEL CATÁLOGO (Editar NT, ① Proyección) ───────────
    def actualizar_tarifas_catalogo(self, id_nt: int, id_usuario: int) -> dict:
        """Botón «Actualizar valores unitarios del catálogo»: el VALOR UNITARIO de cada servicio de la NT
        pasa a ser la tarifa ACTUAL del catálogo (tarifa_referencia) y se recalculan costos y totales.
        Solo en ① Proyección (en proyección o devuelta): enviada, concertada o evaluada la NT conserva
        sus valores (un cambio del catálogo nunca la afecta). Es la contraparte de «Recalcular población
        y costo de medicamentos», que hace lo mismo con el costo unitario de los medicamentos."""
        nt = self.nts.por_id_detalle(id_nt)
        if not nt:
            raise ErrorNegocio(f"Nota técnica #{id_nt} no encontrada.", 404)
        ciclo_nt.exigir_etapa(nt, ciclo_nt.PROYECCION, "actualizar los valores unitarios del catálogo")
        repo = NotaItemsRepository(self.db)
        antes = {"valor_total_servicios": int(nt.get("valor_total_servicios") or 0)}
        cambiadas = repo.tomar_tarifas_catalogo(id_nt)
        totales = repo.recalcular_totales(id_nt)
        auditoria_service.registrar(self.db, id_usuario, "notas_tecnicas", id_nt, "ACTUALIZAR_TARIFAS_CATALOGO",
                                    antes=antes,
                                    despues={"codigo_nt": nt["codigo_nt"], "filas_actualizadas": cambiadas,
                                             **totales})
        self.db.commit()
        return {"filas_actualizadas": cambiadas, **totales}

    # ───────────────────────── Helpers de persistencia ─────────────────────────
    def _contar_objeto(self, f: dict) -> int:
        """Población Objeto de la NT con el filtro ÚNICO (filtro_prestador): código, razón social,
        departamento, municipio, régimen, zona, modalidad de pago y sin user_asignado. Sin try/except:
        si falta la columna ModalidadPago (script 44 sin aplicar) se informa el error en vez de contar 0."""
        return filtro_prestador.contar_objeto(self.db, f)

    def _insertar_datos_basicos(self, id_nt, id_pss, regimen, pm, agg, pob_objeto, modalidad=None):
        mod = (modalidad or "CAPITA").upper()[:20]
        self.db.execute(text("""
            INSERT INTO nt_cv_datos_basicos
                (id_nota_tecnica, id_prestador, regimen, periodo_meses, modalidad_pago,
                 pob_total, pob_susceptible, pob_objeto, pob_sin_estudio, pob_estudiada,
                 pob_u1_cabecera, pob_u2_centro, pob_r1_rural, pob_r2_disperso,
                 pob_indigena, pob_otro_grupo)
            VALUES (:id,:pss,:reg,:pm,:mod,:tot,:sus,:obj,:sin,:est,
                    :u1,:u2,:r1,:r2,:ind,:otro)
        """), {"id": id_nt, "pss": id_pss, "reg": regimen.upper()[:20], "pm": pm, "mod": mod,
               "tot": max(agg["total"], pob_objeto), "sus": agg["total"], "obj": pob_objeto,
               "sin": agg["sin_estudio"], "est": agg["estudiada"],
               "u1": agg["geo"]["u1"], "u2": agg["geo"]["u2"], "r1": agg["geo"]["r1"], "r2": agg["geo"]["r2"],
               "ind": agg["tipo"]["indigena"], "otro": agg["tipo"]["otro_grupo"]})

    def _actualizar_datos_basicos(self, id_nt, agg):
        self.db.execute(text("""
            UPDATE nt_cv_datos_basicos SET
                pob_total=:tot, pob_susceptible=:sus, pob_sin_estudio=:sin, pob_estudiada=:est,
                pob_u1_cabecera=:u1, pob_u2_centro=:u2, pob_r1_rural=:r1, pob_r2_disperso=:r2,
                pob_indigena=:ind, pob_otro_grupo=:otro
            WHERE id_nota_tecnica=:id
        """), {"id": id_nt, "tot": agg["total"], "sus": agg["total"], "sin": agg["sin_estudio"],
               "est": agg["estudiada"], "u1": agg["geo"]["u1"], "u2": agg["geo"]["u2"],
               "r1": agg["geo"]["r1"], "r2": agg["geo"]["r2"], "ind": agg["tipo"]["indigena"],
               "otro": agg["tipo"]["otro_grupo"]})

    def _insertar_curso_vida(self, id_nt, cv):
        for g in GRUPOS:
            d = cv[g]
            self.db.execute(text("""
                INSERT INTO nt_cv_curso_vida (id_nota_tecnica, grupo_etareo, cantidad_total, dm, hta, mixtos)
                VALUES (:id,:g,:t,:dm,:hta,:mix)
            """), {"id": id_nt, "g": g, "t": d["total"], "dm": d["dm"], "hta": d["hta"], "mix": d["mixtos"]})

    def _insertar_estadios(self, id_nt, est):
        for p in PATOLOGIAS:
            e = est[p]
            self.db.execute(text("""
                INSERT INTO nt_cv_estadios (id_nota_tecnica, patologia, estadio_i, estadio_ii,
                    estadio_iiia, estadio_iiib, estadio_iv, estadio_v, sin_estadio)
                VALUES (:id,:p,:i,:ii,:a,:b,:iv,:v,:se)
            """), {"id": id_nt, "p": p, "i": e["i"], "ii": e["ii"], "a": e["3a"], "b": e["3b"],
                   "iv": e["iv"], "v": e["v"], "se": e["se"]})

    def _insertar_snapshot(self, id_nt, id_pss, filas):
        for r in filas:
            self.db.execute(text("""
                INSERT INTO nt_cv_base_susceptible
                    (id_nota_tecnica, id_prestador, tipo_documento, identificacion, nombre1,
                     sexo, fecha_nacimiento, edad, curso_vida, area_residencia, tipo_poblacion,
                     telefono, nit, codigo_habilitacion, ips_primaria, departamento, municipio,
                     direccion, regimen, estado, patologia, resultado_creatinina, fecha_creatinina,
                     tasa_filtracion, estadio, created_at)
                VALUES (:id,:pss,:tdoc,:ident,:nom,:sexo,:fnac,:edad,:cv,:zona,:tpob,:tel,:nit,
                        :cod,:ips,:dep,:mun,:dir,:reg,:est,:pat,:crea,:fcrea,:tfg,:estadio,NOW())
                ON CONFLICT (id_nota_tecnica, identificacion) DO NOTHING
            """), {"id": id_nt, "pss": id_pss, "tdoc": r.get("tipo_id"), "ident": r.get("identificacion"),
                   "nom": r.get("nombre_completo"), "sexo": r.get("genero"),
                   "fnac": r.get("fecha_nacimiento"), "edad": r.get("edad"), "cv": r.get("curso_vida"),
                   "zona": r.get("zona"), "tpob": r.get("desc_tipo_poblacion") or r.get("tipo_poblacion"),
                   "tel": r.get("telefono"), "nit": r.get("nit_prestador"), "cod": r.get("cod_habilitacion"),
                   "ips": r.get("razon_social"), "dep": r.get("departamento"), "mun": r.get("municipio"),
                   "dir": r.get("direccion"),
                   "reg": r.get("regimen"), "est": r.get("estado"), "pat": r.get("patologia"),
                   "crea": r.get("creatinina"), "fcrea": r.get("fecha_creatinina"),
                   "tfg": r.get("tfg"), "estadio": (r.get("estadio_erc") or "SIN ESTADIO")})

    def _snapshot_filas(self, id_nt) -> list[dict]:
        sql = text("""SELECT patologia, curso_vida, estadio AS estadio_erc, sexo AS genero,
                             area_residencia AS zona, tipo_poblacion AS desc_tipo_poblacion, regimen
                      FROM nt_cv_base_susceptible WHERE id_nota_tecnica=:id""")
        return [dict(r._mapping) for r in self.db.execute(sql, {"id": id_nt})]

    def _catalogo_servicios(self):
        return [dict(r._mapping) for r in self.db.execute(
            text("SELECT id, patologia, estadio, sexo, frec_anual, frec_mensual, tarifa_referencia "
                 "FROM nt_cv_catalogo_servicios WHERE activo = TRUE"))]

    def _pob_por_servicio(self, filas, svc) -> int:
        return poblacion_por_servicio(filas, svc)   # regla única (función del módulo)

    def _poblar_servicios(self, id_nt, filas, edits: dict | None = None):
        """Inserta las filas de servicios de la NT. Si el formulario envió valores
        editados (población/tarifa por id de catálogo) se guardan esos; si no, se usa
        la población calculada por COUNTIFS y la tarifa del catálogo por CUPS (VALOR UNITARIO)."""
        edits = edits or {}
        for svc in self._catalogo_servicios():
            ed = edits.get(int(svc["id"]), {})
            pob = int(ed["poblacion"]) if ed.get("poblacion") is not None else self._pob_por_servicio(filas, svc)
            tar = int(ed["tarifa"]) if ed.get("tarifa") is not None else svc["tarifa_referencia"]
            self.db.execute(text("""
                INSERT INTO nt_cv_servicios_nt
                    (id_nota_tecnica, id_catalogo, poblacion_esperada, frec_anual_cache,
                     frec_mensual_cache, tarifa)
                VALUES (:id,:cat,:pob,:fa,:fm,:tar)
                ON CONFLICT (id_nota_tecnica, id_catalogo)
                DO UPDATE SET poblacion_esperada = EXCLUDED.poblacion_esperada,
                              tarifa = EXCLUDED.tarifa
            """), {"id": id_nt, "cat": svc["id"], "pob": pob, "fa": svc["frec_anual"],
                   "fm": svc["frec_mensual"], "tar": tar})

    def _repoblar_servicios(self, id_nt, filas):
        # Recalcula poblacion_esperada de los servicios ya presentes en la NT
        for svc in self._catalogo_servicios():
            pob = self._pob_por_servicio(filas, svc)
            self.db.execute(text("""
                UPDATE nt_cv_servicios_nt SET poblacion_esperada=:pob
                WHERE id_nota_tecnica=:id AND id_catalogo=:cat
            """), {"pob": pob, "id": id_nt, "cat": svc["id"]})

    def _poblar_medicamentos(self, id_nt, pob_calc: dict | None = None):
        """Medicamentos activos del catálogo en la NT nueva. Ninguno de los dos valores se edita a mano:
          · POBLACION: la calculada desde la Base de Medicamentos (poblacion_medicamentos; 0 si el CUMS
            no tiene registros).
          · COSTO UNITARIO: el del catálogo (costo_unitario_referencia, con decimales como la plantilla)."""
        pob_calc = pob_calc or {}
        for med in self.db.execute(text(
                "SELECT id, frec_mensual, COALESCE(costo_unitario_referencia, 0) "
                "FROM nt_cv_catalogo_medicamentos WHERE activo = TRUE")):
            pob = int(pob_calc.get(int(med[0]), 0))
            cu = med[2]
            self.db.execute(text("""
                INSERT INTO nt_cv_medicamentos_nt
                    (id_nota_tecnica, id_catalogo, poblacion, frec_mensual_cache, costo_unitario)
                VALUES (:id,:cat,:pob,:fm,:cu)
                ON CONFLICT (id_nota_tecnica, id_catalogo)
                DO UPDATE SET poblacion = EXCLUDED.poblacion, costo_unitario = EXCLUDED.costo_unitario
            """), {"id": id_nt, "cat": med[0], "pob": pob, "fm": med[1], "cu": cu})

    def _recalcular_totales(self, id_nt):
        # Costos de servicios con las fórmulas de la plantilla (función única calculo_servicio)
        # y totales de la NT para su período: un solo lugar para el cálculo (repositorio de ítems)
        NotaItemsRepository(self.db).recalcular_totales(id_nt)


def _sumar_meses(d: date, meses: int) -> date:
    """Suma 'meses' a una fecha sin depender de librerías externas."""
    mes = d.month - 1 + meses
    anio = d.year + mes // 12
    mes = mes % 12 + 1
    import calendar
    dia = min(d.day, calendar.monthrange(anio, mes)[1])
    return date(anio, mes, dia)
