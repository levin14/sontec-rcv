"""Acceso a datos de población (base_pob_suceptible).

Contiene la construcción ÚNICA del WHERE de filtros, reutilizada por:
los conteos (metric-cards), la generación y la actualización de la NT.
Así la lógica de filtrado vive en un solo lugar.
"""
from sqlalchemy import text
from sqlalchemy.orm import Session
from app.services import geo_catalogo
from app.services.geo_catalogo import sql_norm
from app.services.zona import codigos_zona_poblacion

from app.core.anio_nt import anio_valido, sql_anio_codigo


# Mapeo estadio de catálogo -> estadios reales en base_pob_suceptible.estadio_erc.
# 'SIN ESTADIO' admite tanto el nuevo valor 'SIN ESTADIO' como el heredado 'NA'.
ESTADIO_MAP = {
    "1Y2": ["1", "2"], "1y2": ["1", "2"],
    "2": ["2"], "3A": ["3A"], "3B": ["3B"],
    "4": ["4"], "5": ["5"], "SIN ESTADIO": ["SIN ESTADIO", "NA"],
}


class PoblacionRepository:
    TABLA = "base_pob_suceptible"

    def __init__(self, db: Session):
        self.db = db

    def _where(self, f: dict, estado: str = "pendiente") -> tuple[str, dict]:
        """Arma el WHERE combinando los filtros presentes.

        f admite: cod, depto, mun, regimen, zona (RURAL/URBANA), modalidad_pago, id_carga,
        identificacion, anio.
        estado: pendiente | asignada | concertada.
        Devuelve (sql_where, params).
        """
        cond = []
        params: dict = {}

        # Estado de asignación (userAsignado)
        if estado == "asignada":
            cond.append("(user_asignado IS NOT NULL AND user_asignado <> '')")
        elif estado == "concertada":
            cond.append(
                "(user_asignado IS NOT NULL AND user_asignado <> '' "
                "AND user_asignado IN (SELECT codigo_nt FROM notas_tecnicas "
                # NT con contrato (ciclo de vida: Concertada, En evaluación, Evaluada) + flujo anterior.
                # «Contratada» (CONTRATO_ASIGNADO) se unificó con CONCERTADA (migración 26).
                "WHERE estado IN ('CONCERTADA','EN_EVALUACION','EVALUADA',"
                "'ENVIADO_IPS','LIQUIDADA')))"
            )
        else:  # pendiente (por defecto)
            cond.append("(user_asignado IS NULL OR user_asignado = '')")

        # Comparaciones de texto con TRIM/LOWER para tolerar mayúsculas y espacios
        if f.get("cod"):
            cond.append("TRIM(cod_habilitacion) = TRIM(:cod)"); params["cod"] = f["cod"]
        if f.get("depto"):
            # Departamento / municipio: comparación normalizada (catálogo único, geo_catalogo)
            cond.append(f"{sql_norm('departamento')} = {sql_norm(':depto')}"); params["depto"] = f["depto"]
        if f.get("mun"):
            cond.append(f"{sql_norm('municipio')} = {sql_norm(':mun')}"); params["mun"] = f["mun"]
        if f.get("id_carga"):
            cond.append("id_carga = :id_carga"); params["id_carga"] = int(f["id_carga"])
        if f.get("regimen"):
            cond.append("LOWER(TRIM(regimen)) = LOWER(TRIM(:regimen))"); params["regimen"] = f["regimen"]
        # Filtro por ZONA (Nueva NT RCV): RURAL → R1, R2 · URBANA → U1, U2 (mapeo único en services/zona).
        # Vacío / TODAS → sin filtro. (Sin " AND " en la condición: consultar() parte el WHERE por ahí.)
        zonas = codigos_zona_poblacion(f.get("zona"))
        if zonas:
            cond.append("UPPER(TRIM(zona)) = ANY(:zonas)"); params["zonas"] = list(zonas)
        # Filtro por modalidad de pago (columna "ModalidadPago", con mayúsculas → comillas dobles)
        if f.get("modalidad_pago"):
            # Sin distinguir mayúsculas NI tildes: la NT guarda 'CÁPITA' o 'CAPITA' y la población 'Cápita'
            cond.append(f'{sql_norm(chr(34) + "ModalidadPago" + chr(34))} = {sql_norm(":modp")}')
            params["modp"] = f["modalidad_pago"]
        if f.get("identificacion"):
            cond.append("identificacion ILIKE :ident"); params["ident"] = f"%{f['identificacion']}%"
        # Filtro por AÑO (solo Consulta Población lo envía): año de la NT a la que está asignado
        # el registro (user_asignado guarda el código NT-RCCVM-AAAA…). La población SIN asignar
        # (pendiente) no pertenece a ningún año: se muestra siempre, porque puede asignarse a
        # una NT de cualquier año. (Sin " AND " en esta condición: consultar() parte el WHERE por ahí.)
        if anio_valido(f.get("anio")):
            cond.append(f"(user_asignado IS NULL OR user_asignado = '' "
                        f"OR {sql_anio_codigo('user_asignado')} = :anio)")
            params["anio"] = anio_valido(f["anio"])

        return " AND ".join(cond), params

    def contar(self, f: dict, estado: str = "pendiente") -> int:
        where, params = self._where(f, estado)
        sql = text(f"SELECT COUNT(*) FROM {self.TABLA} WHERE {where}")
        return int(self.db.execute(sql, params).scalar() or 0)

    def conteos_por_estado(self, f: dict) -> dict:
        """Devuelve los 3 conteos de las metric-cards con los mismos filtros."""
        pendiente = self.contar(f, "pendiente")
        asignada = self.contar(f, "asignada")
        # total general: mismos filtros, sin condición de estado
        where_estado, params = self._where(f, "pendiente")
        # quitar la primera condición (estado) para el total general
        cond_sin_estado = where_estado.split(" AND ", 1)
        resto = cond_sin_estado[1] if len(cond_sin_estado) > 1 else "1=1"
        total = int(self.db.execute(
            text(f"SELECT COUNT(*) FROM {self.TABLA} WHERE {resto}"), params).scalar() or 0)
        return {"pendiente": pendiente, "asignada": asignada, "total": total}

    def filas_pendientes(self, f: dict, bloquear: bool = False) -> list[dict]:
        """Trae las filas de población PENDIENTE (user_asignado NULL o vacío) que cumplen los filtros.
        bloquear=True (al GUARDAR la NT): las reserva con FOR UPDATE hasta el commit. Si otro guardado
        simultáneo ya las tiene, esta consulta ESPERA; cuando el otro termina, PostgreSQL vuelve a
        evaluar «pendiente» y ya no las devuelve (así dos NT no pueden quedarse con la misma población)."""
        where, params = self._where(f, "pendiente")
        sql = text(f"SELECT * FROM {self.TABLA} WHERE {where}" + (" FOR UPDATE" if bloquear else ""))
        return [dict(r._mapping) for r in self.db.execute(sql, params)]

    def asignadas_a_otra_nt(self, ids: list[int], codigo_nt: str) -> dict[str, int]:
        """De los registros dados, cuántos ya tienen OTRO Código NT, agrupados por código
        (para informar al usuario a qué NT quedó asignada esa población)."""
        if not ids:
            return {}
        rows = self.db.execute(text(f"""
            SELECT user_asignado, COUNT(*) FROM {self.TABLA}
            WHERE id = ANY(:ids) AND user_asignado IS NOT NULL AND user_asignado <> '' AND user_asignado <> :cod
            GROUP BY 1 ORDER BY 1"""), {"ids": list(ids), "cod": codigo_nt})
        return {r[0]: int(r[1]) for r in rows}

    def consultar(self, f: dict, estado: str, pagina: int, por_pagina: int) -> dict:
        """Consulta paginada de población con filtros + estado de asignación.
        estado: pendiente | asignada | concertada | todos."""
        if estado in ("pendiente", "asignada", "concertada"):
            where, params = self._where(f, estado)
        else:
            # 'todos': usar solo los filtros, sin condición de estado de asignación
            w, params = self._where(f, "pendiente")
            partes = w.split(" AND ", 1)
            where = partes[1] if len(partes) > 1 else "1=1"

        total = int(self.db.execute(
            text(f"SELECT COUNT(*) FROM {self.TABLA} WHERE {where}"), params).scalar() or 0)
        # Indicadores de asignación con los MISMOS filtros (incluido el año) pero sin el de estado:
        # pendiente = user_asignado NULL o vacío; asignada = con Código NT. Siempre suman el total.
        conteos = self.conteos_asignacion(f)
        off = (max(1, pagina) - 1) * por_pagina
        p2 = dict(params, lim=por_pagina, off=off)
        # Se quita codigoSiris y se agregan creatinina, fecha_creatinina, tfg
        # (nombres reales en base_pob_suceptible, en minúsculas) y user_asignado.
        # El prestador se muestra con cod_habilitacion + razon_social.
        filas = [dict(r._mapping) for r in self.db.execute(text(f"""
            SELECT id, tipo_id, identificacion,
                   nombre_completo, genero, edad, curso_vida, departamento, municipio,
                   zona, regimen, cod_habilitacion, razon_social, patologia, estadio_erc,
                   creatinina, fecha_creatinina, tfg, user_asignado,
                   -- Número de contrato de la NT a la que fue asignado el registro
                   -- (user_asignado guarda el código de la NT)
                   (SELECT d.numero_contrato
                      FROM notas_tecnicas n
                      JOIN nt_cv_datos_basicos d ON d.id_nota_tecnica = n.id
                     WHERE n.codigo_nt = {self.TABLA}.user_asignado LIMIT 1) AS numero_contrato
            FROM {self.TABLA} WHERE {where}
            ORDER BY id LIMIT :lim OFFSET :off"""), p2)]
        return {"total": total, "pagina": pagina,
                "paginas": max(1, -(-total // por_pagina)), "data": filas, "conteos": conteos}

    def conteos_asignacion(self, f: dict) -> dict:
        """{total, asignada, pendiente} con los filtros dados y SIN condición de estado, en una
        sola consulta: pendiente = (user_asignado IS NULL OR user_asignado = ''), asignada = el resto,
        así pendiente + asignada = total siempre."""
        w, params = self._where(f, "pendiente")
        partes = w.split(" AND ", 1)          # quitar la condición de estado (la primera)
        where = partes[1] if len(partes) > 1 else "1=1"
        r = self.db.execute(text(f"""
            SELECT COUNT(*) AS total,
                   COUNT(*) FILTER (WHERE user_asignado IS NULL OR user_asignado = '') AS pendiente
            FROM {self.TABLA} WHERE {where}"""), params).mappings().first()
        total, pendiente = int(r["total"] or 0), int(r["pendiente"] or 0)
        return {"total": total, "pendiente": pendiente, "asignada": total - pendiente}

    # ── Gráficas de población susceptible (módulo Gráficas de población) ──
    def graficas(self, f: dict) -> dict:
        """Agregados de la población susceptible con los filtros dados (sin
        condición de estado): totales y distribuciones para las gráficas."""
        w, params = self._where(f, "pendiente")
        partes = w.split(" AND ", 1)          # quitar la condición de estado
        where = partes[1] if len(partes) > 1 else "1=1"
        asig = "(user_asignado IS NOT NULL AND user_asignado <> '')"
        T = self.TABLA

        def _q(sql: str) -> list[dict]:
            return [dict(r._mapping) for r in self.db.execute(text(sql), params)]

        def _dist(col: str, orden: str = "n DESC, k") -> list[dict]:
            return _q(f"""SELECT COALESCE(NULLIF(TRIM({col}), ''), 'Sin dato') AS k, COUNT(*) AS n
                          FROM {T} WHERE {where} GROUP BY 1 ORDER BY {orden}""")

        tot = _q(f"""SELECT COUNT(*) AS total,
                            COUNT(*) FILTER (WHERE {asig}) AS asignada
                     FROM {T} WHERE {where}""")[0]
        total, asignada = int(tot["total"] or 0), int(tot["asignada"] or 0)

        # Patología: asignada vs pendiente (barra apilada)
        por_pat = _q(f"""SELECT COALESCE(NULLIF(TRIM(patologia), ''), 'Sin dato') AS k,
                                COUNT(*) FILTER (WHERE {asig})     AS asignada,
                                COUNT(*) FILTER (WHERE NOT {asig}) AS pendiente
                         FROM {T} WHERE {where} GROUP BY 1 ORDER BY COUNT(*) DESC, 1""")

        # Estadio ERC en orden clínico (1, 2, 3A, 3B, 4, 5, SIN ESTADIO)
        por_est = _q(f"""SELECT k, n FROM (
              SELECT COALESCE(NULLIF(TRIM(estadio_erc), ''), 'Sin dato') AS k, COUNT(*) AS n
              FROM {T} WHERE {where} GROUP BY 1) x
            ORDER BY CASE UPPER(k) WHEN '1' THEN 1 WHEN '2' THEN 2 WHEN '3A' THEN 3
                     WHEN '3B' THEN 4 WHEN '4' THEN 5 WHEN '5' THEN 6 ELSE 7 END, k""")

        # Curso de vida ordenado por edad (de menor a mayor)
        por_cv = _q(f"""SELECT COALESCE(NULLIF(TRIM(curso_vida), ''), 'Sin dato') AS k, COUNT(*) AS n
                        FROM {T} WHERE {where} GROUP BY 1 ORDER BY MIN(edad) NULLS LAST, 1""")

        sexo = _dist("genero")
        for s in sexo:
            s["k"] = {"F": "Femenino", "M": "Masculino"}.get(s["k"].upper(), s["k"])

        # (Se quitó «por_municipio» — top 10: los municipios salen de graficas_geo(), drill-down
        #  departamento → municipio)

        # Prestadores (IPS) con MÁS población pendiente por asignar a una NT (top 10)
        por_pss = _q(f"""SELECT COALESCE(NULLIF(MAX(TRIM(razon_social)), ''), TRIM(cod_habilitacion)) AS k,
                                TRIM(cod_habilitacion) AS cod, COUNT(*) AS n,
                                COUNT(*) FILTER (WHERE {asig})     AS asignada,
                                COUNT(*) FILTER (WHERE NOT {asig}) AS pendiente
                         FROM {T} WHERE {where} GROUP BY TRIM(cod_habilitacion)
                         HAVING COUNT(*) FILTER (WHERE NOT {asig}) > 0
                         ORDER BY pendiente DESC, k LIMIT 10""")

        return {
            # pendiente = user_asignado NULL o vacío; asignada = con Código NT (suman el total)
            "totales": {"total": total, "asignada": asignada, "pendiente": total - asignada},
            "por_patologia": por_pat,
            "por_estadio": por_est,
            "por_curso_vida": por_cv,
            "por_sexo": sexo,
            "por_regimen": _dist("regimen"),
            "por_prestador_pendiente": por_pss,        # top 10 por pendiente
        }

    # ── Gráfica geográfica con drill-down (departamento → municipio) ──
    def graficas_geo(self, f: dict) -> dict:
        """Población susceptible agrupada por nivel geográfico, con asignada / pendiente:
          · sin f['depto'] → un valor por DEPARTAMENTO;
          · con f['depto'] → un valor por cada MUNICIPIO de ese departamento (todos, no un top).
        Agrupa con la normalización del sistema (sin tildes ni mayúsculas: 'Nariño' = 'NARIÑO') y
        muestra el nombre del catálogo único. Respeta año, prestador y régimen; el filtro de municipio
        NO se aplica aquí (si no, la gráfica tendría una sola barra: el frontend lo resalta)."""
        depto = f.get("depto") or None
        base = {k: v for k, v in f.items() if k != "mun"}
        w, params = self._where(base, "pendiente")
        partes = w.split(" AND ", 1)          # quitar la condición de estado (la primera)
        where = partes[1] if len(partes) > 1 else "1=1"
        asig = "(user_asignado IS NOT NULL AND user_asignado <> '')"
        col = "municipio" if depto else "departamento"
        filas = self.db.execute(text(f"""
            SELECT {sql_norm(col)} AS clave, MAX(TRIM({col})) AS nombre, COUNT(*) AS n,
                   COUNT(*) FILTER (WHERE {asig})     AS asignada,
                   COUNT(*) FILTER (WHERE NOT {asig}) AS pendiente
            FROM {self.TABLA} WHERE {where} GROUP BY 1 ORDER BY n DESC, 1"""), params).mappings().all()
        # Nombre del catálogo único (el mismo de los selectores); si no está, el valor tal cual
        dep_cat = geo_catalogo.nombre_departamento(depto) if depto else None
        datos = []
        for r in filas:
            if not r["clave"]:
                k = "Sin dato"
            elif depto:
                k = geo_catalogo.nombre_municipio(dep_cat or depto, r["nombre"]) or r["nombre"]
            else:
                k = geo_catalogo.nombre_departamento(r["nombre"]) or r["nombre"]
            datos.append({"k": k, "n": int(r["n"]), "asignada": int(r["asignada"]), "pendiente": int(r["pendiente"])})
        return {"nivel": "municipio" if depto else "departamento",
                "departamento": (dep_cat or depto) if depto else None,
                "total": sum(d["n"] for d in datos), "data": datos}

    # ── Catálogos de filtros (distintos valores presentes en la población) ──
    def departamentos(self) -> list[str]:
        sql = text(f"SELECT DISTINCT departamento FROM {self.TABLA} "
                   f"WHERE departamento IS NOT NULL AND departamento <> '' ORDER BY departamento")
        return [r[0] for r in self.db.execute(sql)]

    def municipios(self, depto: str | None) -> list[str]:
        if depto:
            sql = text(f"SELECT DISTINCT municipio FROM {self.TABLA} "
                       f"WHERE {sql_norm('departamento')} = {sql_norm(':d')} "
                       f"AND municipio IS NOT NULL ORDER BY municipio")
            return [r[0] for r in self.db.execute(sql, {"d": depto})]
        sql = text(f"SELECT DISTINCT municipio FROM {self.TABLA} WHERE municipio IS NOT NULL ORDER BY municipio")
        return [r[0] for r in self.db.execute(sql)]

    def prestadores(self, depto: str | None, mun: str | None) -> list[dict]:
        cond = ["cod_habilitacion IS NOT NULL", "cod_habilitacion <> ''"]
        params: dict = {}
        if depto:
            cond.append(f"{sql_norm('departamento')} = {sql_norm(':d')}"); params["d"] = depto
        if mun:
            cond.append(f"{sql_norm('municipio')} = {sql_norm(':m')}"); params["m"] = mun
        sql = text(
            f"SELECT cod_habilitacion, MAX(razon_social) AS razon_social, "
            f"MAX(nit_prestador) AS nit, MAX(departamento) AS departamento, "
            f"MAX(municipio) AS municipio, COUNT(*) AS total, "
            # n_municipios: en cuántos municipios tiene población (Consulta Población solo
            # completa Departamento/Municipio al elegir el prestador si es uno solo)
            f"COUNT(DISTINCT {sql_norm('municipio')}) AS n_municipios "
            f"FROM {self.TABLA} WHERE {' AND '.join(cond)} "
            f"GROUP BY cod_habilitacion ORDER BY razon_social"
        )
        return [dict(r._mapping) for r in self.db.execute(sql, params)]

    def cargas(self, cod: str | None) -> list[dict]:
        cond = ["1=1"]; params: dict = {}
        if cod:
            cond.append("TRIM(cod_habilitacion) = TRIM(:c)"); params["c"] = cod
        sql = text(
            f"SELECT id_carga, COUNT(*) AS total FROM {self.TABLA} "
            f"WHERE {' AND '.join(cond)} GROUP BY id_carga ORDER BY id_carga DESC"
        )
        return [dict(r._mapping) for r in self.db.execute(sql, params)]

    def marcar_por_ids(self, codigo_nt: str, ids: list[int]) -> int:
        """Reserva para la NT (user_asignado = codigo_nt) EXACTAMENTE los registros usados en ella,
        por su id, y solo si siguen pendientes. Devuelve cuántos marcó: si es menor que len(ids),
        otra NT tomó parte de esa población (quien llama debe rechazar el guardado).
        Si otra transacción está marcando las mismas filas, PostgreSQL espera a que termine y
        vuelve a evaluar la condición de «pendiente»: dos NT nunca se quedan con el mismo registro."""
        if not ids:
            return 0
        res = self.db.execute(text(f"""
            UPDATE {self.TABLA} SET user_asignado = :cod
            WHERE id = ANY(:ids) AND (user_asignado IS NULL OR user_asignado = '')
        """), {"cod": codigo_nt, "ids": list(ids)})
        return res.rowcount or 0

    def contar_asignados(self, codigo_nt: str) -> int:
        """Registros de la población susceptible reservados para la NT (user_asignado = código)."""
        return int(self.db.execute(text(f"SELECT COUNT(*) FROM {self.TABLA} WHERE user_asignado = :c"),
                                   {"c": codigo_nt}).scalar() or 0)

    def marcar_asignados(self, codigo_nt: str, id_nt: int) -> int:
        """Marca en base_pob_suceptible (user_asignado = codigo_nt) la población
        que forma parte de esta NT (según el snapshot nt_cv_base_susceptible),
        solo si está pendiente. Devuelve cuántos registros se marcaron."""
        sql = text(f"""
            UPDATE {self.TABLA} bps
            SET user_asignado = :cod
            FROM nt_cv_base_susceptible nb
            WHERE nb.id_nota_tecnica = :id
              AND nb.identificacion = bps.identificacion
              AND (nb.codigo_habilitacion = bps.cod_habilitacion OR nb.codigo_habilitacion IS NULL)
              AND (bps.user_asignado IS NULL OR bps.user_asignado = '')
        """)
        res = self.db.execute(sql, {"cod": codigo_nt, "id": id_nt})
        return res.rowcount or 0

    def prestador_por_cod(self, cod: str) -> dict | None:
        """Datos del prestador derivados de la población (para autocompletar)."""
        sql = text(
            f"SELECT cod_habilitacion, MAX(razon_social) razon_social, "
            f"MAX(nit_prestador) nit, MAX(departamento) departamento, "
            f"MAX(municipio) municipio, MAX(regimen) regimen "
            f"FROM {self.TABLA} WHERE TRIM(cod_habilitacion)=TRIM(:c) GROUP BY cod_habilitacion"
        )
        r = self.db.execute(sql, {"c": cod}).first()
        return dict(r._mapping) if r else None
