"""Acceso a datos de población (base_pob_suceptible).

Contiene la construcción ÚNICA del WHERE de filtros, reutilizada por:
los conteos (metric-cards), la generación y la actualización de la NT.
Así la lógica de filtrado vive en un solo lugar.
"""
from sqlalchemy import text
from sqlalchemy.orm import Session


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

        f admite: cod, depto, mun, regimen, id_carga, identificacion.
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
                "WHERE estado IN ('CONCERTADA','ENVIADO_IPS','EN_EVALUACION','LIQUIDADA')))"
            )
        else:  # pendiente (por defecto)
            cond.append("(user_asignado IS NULL OR user_asignado = '')")

        # Comparaciones de texto con TRIM/LOWER para tolerar mayúsculas y espacios
        if f.get("cod"):
            cond.append("TRIM(cod_habilitacion) = TRIM(:cod)"); params["cod"] = f["cod"]
        if f.get("depto"):
            cond.append("LOWER(TRIM(departamento)) = LOWER(TRIM(:depto))"); params["depto"] = f["depto"]
        if f.get("mun"):
            cond.append("LOWER(TRIM(municipio)) = LOWER(TRIM(:mun))"); params["mun"] = f["mun"]
        if f.get("id_carga"):
            cond.append("id_carga = :id_carga"); params["id_carga"] = int(f["id_carga"])
        if f.get("regimen"):
            cond.append("LOWER(TRIM(regimen)) = LOWER(TRIM(:regimen))"); params["regimen"] = f["regimen"]
        # Filtro por modalidad de pago (columna "ModalidadPago", con mayúsculas → comillas dobles)
        if f.get("modalidad_pago"):
            cond.append('LOWER(TRIM("ModalidadPago")) = LOWER(TRIM(:modp))'); params["modp"] = f["modalidad_pago"]
        if f.get("identificacion"):
            cond.append("identificacion ILIKE :ident"); params["ident"] = f"%{f['identificacion']}%"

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

    def filas_pendientes(self, f: dict) -> list[dict]:
        """Trae las filas de población PENDIENTE que cumplen los filtros."""
        where, params = self._where(f, "pendiente")
        sql = text(f"SELECT * FROM {self.TABLA} WHERE {where}")
        return [dict(r._mapping) for r in self.db.execute(sql, params)]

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
        off = (max(1, pagina) - 1) * por_pagina
        p2 = dict(params, lim=por_pagina, off=off)
        # Se quita codigoSiris y se agregan telefono, creatinina, fecha_creatinina,
        # tfg (nombres reales en base_pob_suceptible, en minúsculas) y user_asignado.
        filas = [dict(r._mapping) for r in self.db.execute(text(f"""
            SELECT id, tipo_id, identificacion,
                   nombre_completo, genero, edad, curso_vida, departamento, municipio,
                   zona, regimen, cod_habilitacion, razon_social, patologia, estadio_erc,
                   telefono, creatinina, fecha_creatinina, tfg, user_asignado,
                   -- Número de contrato de la NT a la que fue asignado el registro
                   -- (user_asignado guarda el código de la NT)
                   (SELECT d.numero_contrato
                      FROM notas_tecnicas n
                      JOIN nt_cv_datos_basicos d ON d.id_nota_tecnica = n.id
                     WHERE n.codigo_nt = {self.TABLA}.user_asignado LIMIT 1) AS numero_contrato
            FROM {self.TABLA} WHERE {where}
            ORDER BY id LIMIT :lim OFFSET :off"""), p2)]
        return {"total": total, "pagina": pagina,
                "paginas": max(1, -(-total // por_pagina)), "data": filas}

    # ── Catálogos de filtros (distintos valores presentes en la población) ──
    def departamentos(self) -> list[str]:
        sql = text(f"SELECT DISTINCT departamento FROM {self.TABLA} "
                   f"WHERE departamento IS NOT NULL AND departamento <> '' ORDER BY departamento")
        return [r[0] for r in self.db.execute(sql)]

    def municipios(self, depto: str | None) -> list[str]:
        if depto:
            sql = text(f"SELECT DISTINCT municipio FROM {self.TABLA} "
                       f"WHERE LOWER(TRIM(departamento)) = LOWER(TRIM(:d)) "
                       f"AND municipio IS NOT NULL ORDER BY municipio")
            return [r[0] for r in self.db.execute(sql, {"d": depto})]
        sql = text(f"SELECT DISTINCT municipio FROM {self.TABLA} WHERE municipio IS NOT NULL ORDER BY municipio")
        return [r[0] for r in self.db.execute(sql)]

    def prestadores(self, depto: str | None, mun: str | None) -> list[dict]:
        cond = ["cod_habilitacion IS NOT NULL", "cod_habilitacion <> ''"]
        params: dict = {}
        if depto:
            cond.append("LOWER(TRIM(departamento)) = LOWER(TRIM(:d))"); params["d"] = depto
        if mun:
            cond.append("LOWER(TRIM(municipio)) = LOWER(TRIM(:m))"); params["m"] = mun
        sql = text(
            f"SELECT cod_habilitacion, MAX(razon_social) AS razon_social, "
            f"MAX(nit_prestador) AS nit, MAX(departamento) AS departamento, "
            f"MAX(municipio) AS municipio, COUNT(*) AS total "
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
