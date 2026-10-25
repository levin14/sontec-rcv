"""Acceso a datos de la Nota Técnica NT-RCV y sus tablas hijas."""
from sqlalchemy import text, select
from sqlalchemy.orm import Session


class NotaTecnicaRepository:
    def __init__(self, db: Session):
        self.db = db

    # ── Listado con filtros ──
    def listar(self, f: dict) -> list[dict]:
        cond = ["1=1"]; params: dict = {}
        if f.get("codigo"):
            cond.append("nt.codigo_nt ILIKE :cod"); params["cod"] = f"%{f['codigo']}%"
        if f.get("estado"):
            cond.append("nt.estado = :est"); params["est"] = f["estado"]
        if f.get("depto"):
            cond.append("LOWER(TRIM(p.departamento)) = LOWER(TRIM(:dep))"); params["dep"] = f["depto"]
        if f.get("mun"):
            cond.append("LOWER(TRIM(p.municipio)) = LOWER(TRIM(:mun))"); params["mun"] = f["mun"]
        # Filtro por año (según la fecha de creación de la NT)
        if f.get("anio"):
            cond.append("EXTRACT(YEAR FROM nt.created_at)::int = :anio"); params["anio"] = int(f["anio"])
        sql = text(f"""
            SELECT nt.id, nt.codigo_nt, nt.estado, nt.created_at,
                   p.razon_social AS prestador, p.departamento, p.municipio,
                   db.regimen, db.periodo_meses, db.modalidad_pago, db.numero_contrato,
                   db.pob_susceptible,
                   (COALESCE(nt.valor_total_servicios,0) + COALESCE(nt.valor_total_medicamentos,0)) AS costo_total
            FROM notas_tecnicas nt
            JOIN prestadores p ON p.id = nt.id_prestador
            LEFT JOIN nt_cv_datos_basicos db ON db.id_nota_tecnica = nt.id
            WHERE {' AND '.join(cond)}
            ORDER BY nt.created_at DESC
        """)
        return [dict(r._mapping) for r in self.db.execute(sql, params)]

    def por_id_detalle(self, id_nt: int) -> dict | None:
        sql = text("""
            SELECT nt.*, p.razon_social, p.codigo_habilitacion, p.nit,
                   p.departamento AS pss_departamento, p.municipio AS pss_municipio
            FROM notas_tecnicas nt
            JOIN prestadores p ON p.id = nt.id_prestador
            WHERE nt.id = :id LIMIT 1
        """)
        r = self.db.execute(sql, {"id": id_nt}).first()
        if not r:
            return None
        nt = dict(r._mapping)
        nt["datos_basicos"] = self._fetch_one(
            "SELECT * FROM nt_cv_datos_basicos WHERE id_nota_tecnica = :id", id_nt)
        nt["curso_vida"] = self._fetch_all(
            "SELECT * FROM nt_cv_curso_vida WHERE id_nota_tecnica = :id ORDER BY id", id_nt)
        nt["estadios"] = self._fetch_all(
            "SELECT * FROM nt_cv_estadios WHERE id_nota_tecnica = :id ORDER BY patologia", id_nt)
        nt["servicios"] = self._fetch_all(
            "SELECT * FROM nt_cv_servicios_nt WHERE id_nota_tecnica = :id", id_nt)
        nt["medicamentos"] = self._fetch_all(
            "SELECT * FROM nt_cv_medicamentos_nt WHERE id_nota_tecnica = :id", id_nt)
        return nt

    def _fetch_one(self, sql: str, id_nt: int):
        r = self.db.execute(text(sql), {"id": id_nt}).first()
        return dict(r._mapping) if r else None

    def _fetch_all(self, sql: str, id_nt: int):
        return [dict(r._mapping) for r in self.db.execute(text(sql), {"id": id_nt})]

    def identificaciones_en_nt(self, id_nt: int) -> set[str]:
        sql = text("SELECT identificacion FROM nt_cv_base_susceptible WHERE id_nota_tecnica = :id")
        return {r[0] for r in self.db.execute(sql, {"id": id_nt})}

    def generar_codigo_nt(self) -> str:
        """Genera NT-CV-{año}-{secuencia de 4 dígitos}."""
        from datetime import date
        anio = date.today().year
        sql = text("SELECT COUNT(*) FROM notas_tecnicas WHERE codigo_nt LIKE :p")
        n = int(self.db.execute(sql, {"p": f"NT-CV-{anio}-%"}).scalar() or 0)
        return f"NT-CV-{anio}-{n + 1:04d}"

    def estado_actual(self, id_nt: int) -> dict | None:
        r = self.db.execute(text(
            "SELECT nt.id, nt.codigo_nt, nt.estado, nt.id_prestador, p.codigo_habilitacion "
            "FROM notas_tecnicas nt JOIN prestadores p ON p.id = nt.id_prestador "
            "WHERE nt.id = :id"), {"id": id_nt}).first()
        return dict(r._mapping) if r else None

    def cambiar_estado(self, id_nt: int, nuevo: str, fecha_concertacion: bool = False) -> None:
        extra = ", fecha_concertacion = NOW()" if fecha_concertacion else ""
        self.db.execute(text(
            f"UPDATE notas_tecnicas SET estado = :e, updated_at = NOW(){extra} WHERE id = :id"),
            {"e": nuevo, "id": id_nt})

    def set_numero_contrato(self, id_nt: int, numero: str) -> None:
        existe = self.db.execute(text(
            "SELECT id FROM nt_cv_datos_basicos WHERE id_nota_tecnica = :id"), {"id": id_nt}).first()
        if existe:
            self.db.execute(text(
                "UPDATE nt_cv_datos_basicos SET numero_contrato = :n WHERE id_nota_tecnica = :id"),
                {"n": numero, "id": id_nt})
        else:
            pss = self.db.execute(text(
                "SELECT id_prestador FROM notas_tecnicas WHERE id = :id"), {"id": id_nt}).scalar()
            self.db.execute(text(
                "INSERT INTO nt_cv_datos_basicos (id_nota_tecnica, id_prestador, numero_contrato) "
                "VALUES (:id, :pss, :n)"), {"id": id_nt, "pss": pss, "n": numero})

    def listar_por_estados_y_prestador(self, estados: list[str], cod_hab: str | None = None) -> list[dict]:
        cond = ["nt.estado = ANY(:estados)"]
        params = {"estados": estados}
        if cod_hab:
            cond.append("TRIM(p.codigo_habilitacion) = TRIM(:cod)"); params["cod"] = cod_hab
        sql = text(f"""
            SELECT nt.id, nt.codigo_nt, nt.estado, nt.created_at,
                   p.razon_social AS prestador, p.departamento, p.municipio,
                   db.regimen, db.periodo_meses, db.numero_contrato, db.pob_susceptible,
                   (COALESCE(nt.valor_total_servicios,0)+COALESCE(nt.valor_total_medicamentos,0)) AS costo_total
            FROM notas_tecnicas nt
            JOIN prestadores p ON p.id = nt.id_prestador
            LEFT JOIN nt_cv_datos_basicos db ON db.id_nota_tecnica = nt.id
            WHERE {' AND '.join(cond)}
            ORDER BY nt.updated_at DESC
        """)
        return [dict(r._mapping) for r in self.db.execute(sql, params)]

    def bandeja_concertacion(self, estados: list[str], desde: str | None = None,
                             hasta: str | None = None) -> list[dict]:
        """Bandeja de concertación: NT en los estados indicados, con los datos
        relevantes para la lista tipo inbox. Filtra por rango de fecha de envío
        (updated_at) opcional."""
        cond = ["nt.estado = ANY(:estados)"]
        params: dict = {"estados": estados}
        if desde:
            cond.append("nt.updated_at::date >= :desde"); params["desde"] = desde
        if hasta:
            cond.append("nt.updated_at::date <= :hasta"); params["hasta"] = hasta
        sql = text(f"""
            SELECT nt.id, nt.codigo_nt, nt.estado, nt.created_at, nt.updated_at,
                   nt.fecha_concertacion,
                   p.razon_social AS prestador, p.codigo_habilitacion, p.departamento, p.municipio,
                   db.regimen, db.modalidad_pago, db.periodo_meses, db.numero_contrato,
                   db.pob_susceptible,
                   (COALESCE(nt.valor_total_servicios,0)+COALESCE(nt.valor_total_medicamentos,0)) AS costo_total
            FROM notas_tecnicas nt
            JOIN prestadores p ON p.id = nt.id_prestador
            LEFT JOIN nt_cv_datos_basicos db ON db.id_nota_tecnica = nt.id
            WHERE {' AND '.join(cond)}
            ORDER BY nt.updated_at DESC
        """)
        return [dict(r._mapping) for r in self.db.execute(sql, params)]

    def bitacora(self, id_nt: int, id_usuario: int, tipo_accion: str, comentario: str | None = None) -> None:
        self.db.execute(text(
            "INSERT INTO nt_concertacion (id_nota_tecnica, id_usuario, tipo_accion, comentario, fecha_accion) "
            "VALUES (:id, :u, :t, :c, NOW())"),
            {"id": id_nt, "u": id_usuario, "t": tipo_accion, "c": comentario})

    def prestadores_con_conteo(self) -> list[dict]:
        """Todos los prestadores (todas sus columnas) + número de NT-RCV creadas
        para cada uno (relación notas_tecnicas.id_prestador)."""
        sql = text("""
            SELECT p.*,
                   (SELECT COUNT(*) FROM notas_tecnicas nt WHERE nt.id_prestador = p.id) AS total_nt
            FROM prestadores p
            ORDER BY p.razon_social
        """)
        return [dict(r._mapping) for r in self.db.execute(sql)]

    def anios_nt_prestador(self, id_prestador: int) -> list[int]:
        """Años (de la fecha de creación) con NT para el prestador, desc."""
        sql = text("""
            SELECT DISTINCT EXTRACT(YEAR FROM created_at)::int AS anio
            FROM notas_tecnicas WHERE id_prestador = :id AND created_at IS NOT NULL
            ORDER BY anio DESC
        """)
        return [int(r[0]) for r in self.db.execute(sql, {"id": id_prestador})]

    def notas_de_prestador(self, id_prestador: int, anio: int | None = None) -> list[dict]:
        """NT de un prestador con sus datos relevantes.

        CRITERIO DE VIGENCIA: una NT está VIGENTE si su período de cobertura sigue
        activo respecto a hoy, es decir periodo_fin >= CURRENT_DATE (y no está
        LIQUIDADA/ANULADA). Si se indica 'anio' se devuelve el HISTÓRICO de ese
        año (por fecha de creación) sin aplicar el filtro de vigencia.
        """
        cond = ["nt.id_prestador = :id"]
        params: dict = {"id": id_prestador}
        if anio:
            cond.append("EXTRACT(YEAR FROM nt.created_at)::int = :anio"); params["anio"] = anio
        else:
            # Vigentes: cobertura aún activa y estado no terminal
            cond.append("nt.periodo_fin >= CURRENT_DATE")
            cond.append("UPPER(COALESCE(nt.estado,'')) NOT IN ('LIQUIDADA','ANULADA')")
        sql = text(f"""
            SELECT nt.id, nt.codigo_nt, nt.estado, nt.created_at,
                   nt.periodo_inicio, nt.periodo_fin,
                   db.periodo_meses, db.modalidad_pago, db.regimen, db.numero_contrato,
                   (COALESCE(nt.valor_total_servicios,0) + COALESCE(nt.valor_total_medicamentos,0)) AS costo_total,
                   (nt.periodo_fin >= CURRENT_DATE) AS vigente
            FROM notas_tecnicas nt
            LEFT JOIN nt_cv_datos_basicos db ON db.id_nota_tecnica = nt.id
            WHERE {' AND '.join(cond)}
            ORDER BY nt.created_at DESC
        """)
        return [dict(r._mapping) for r in self.db.execute(sql, params)]

    def prestador_id_por_cod(self, cod: str) -> int | None:
        r = self.db.execute(
            text("SELECT id FROM prestadores WHERE TRIM(codigo_habilitacion)=TRIM(:c) AND activo=TRUE LIMIT 1"),
            {"c": cod}).first()
        return int(r[0]) if r else None
