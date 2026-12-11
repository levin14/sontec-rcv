"""Acceso a datos de la Nota Técnica NT-RCCVM y sus tablas hijas."""
from sqlalchemy import text, select
from sqlalchemy.orm import Session
from app.services.geo_catalogo import sql_norm

from app.core import codigo_nt
from app.core.anio_nt import anio_valido, sql_anio_codigo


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
            # Departamento / municipio: comparación normalizada (catálogo único, geo_catalogo)
            cond.append(f"{sql_norm('p.departamento')} = {sql_norm(':dep')}"); params["dep"] = f["depto"]
        if f.get("mun"):
            cond.append(f"{sql_norm('p.municipio')} = {sql_norm(':mun')}"); params["mun"] = f["mun"]
        # Filtro por año: el del CÓDIGO de la NT (NT-RCCVM-2027… → 2027), no la fecha de creación
        if anio_valido(f.get("anio")):
            cond.append(f"{sql_anio_codigo()} = :anio"); params["anio"] = anio_valido(f["anio"])
        sql = text(f"""
            SELECT nt.id, nt.codigo_nt, nt.estado, nt.created_at,
                   p.razon_social AS prestador, p.departamento, p.municipio,
                   p.codigo_habilitacion,                  -- se muestra bajo el nombre del prestador
                   db.regimen, db.periodo_meses, db.modalidad_pago, db.numero_contrato,
                   db.fecha_inicio, db.fecha_fin,          -- vigencia del contrato
                   db.pob_susceptible,
                   (COALESCE(nt.valor_total_servicios,0) + COALESCE(nt.valor_total_medicamentos,0)) AS costo_total,
                   -- Usuario que creó la NT (notas_tecnicas.created_by → usuarios): login y nombre completo
                   uc.nombre_usuario AS creado_por,
                   NULLIF(TRIM(CONCAT_WS(' ', uc.nombre, uc.apellido)), '') AS creado_por_nombre,
                   -- Última devolución desde Concertación (bitácora nt_concertacion): texto, quién y cuándo,
                   -- y cuántas devoluciones tiene la NT en total (0 si nunca fue devuelta)
                   dev.comentario   AS devolucion_observacion,
                   dev.fecha_accion AS devolucion_fecha,
                   dev.usuario      AS devolucion_usuario,
                   COALESCE(dev.total, 0) AS devoluciones
            FROM notas_tecnicas nt
            JOIN prestadores p ON p.id = nt.id_prestador
            LEFT JOIN nt_cv_datos_basicos db ON db.id_nota_tecnica = nt.id
            LEFT JOIN usuarios uc ON uc.id = nt.created_by      -- creador (LEFT: NT sin creador → «—»)
            LEFT JOIN LATERAL (
                SELECT c.comentario, c.fecha_accion,
                       COALESCE(NULLIF(TRIM(CONCAT_WS(' ', u.nombre, u.apellido)), ''), u.nombre_usuario) AS usuario,
                       COUNT(*) OVER () AS total          -- se calcula antes del LIMIT → total de devoluciones
                FROM nt_concertacion c
                LEFT JOIN usuarios u ON u.id = c.id_usuario
                WHERE c.id_nota_tecnica = nt.id AND c.tipo_accion = 'DEVOLUCION'
                ORDER BY c.fecha_accion DESC
                LIMIT 1
            ) dev ON TRUE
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
            "SELECT * FROM nt_cv_servicios_nt WHERE id_nota_tecnica = :id AND NOT excluido_concertacion", id_nt)
        nt["medicamentos"] = self._fetch_all(
            "SELECT * FROM nt_cv_medicamentos_nt WHERE id_nota_tecnica = :id AND NOT excluido_concertacion", id_nt)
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
        """Genera NT-RCCVM-{año}{secuencia de 4 dígitos}, ej. NT-RCCVM-20270001.
        · Año: el FIJADO en «Fijar período NT» (parametros_sistema.anio_codigo_nt), ya no el
          año del servidor.
        · Consecutivo POR AÑO: toma el MAYOR consecutivo de ese año (no el conteo) para no
          repetir códigos si alguna NT fue eliminada; un año nuevo empieza en 0001.
          Cuenta también los códigos con el prefijo anterior NT-RCV- (ver app/core/codigo_nt.py).
        · Bloqueo de transacción: si dos usuarios generan NT al mismo tiempo, el segundo espera
          a que el primero termine, y así no se calculan dos códigos iguales."""
        from app.services.periodo_nt_service import obtener_anio
        anio = obtener_anio(self.db)
        # Bloqueo por año, se libera solo al terminar la transacción (commit o rollback)
        self.db.execute(text("SELECT pg_advisory_xact_lock(hashtext('codigo_nt'), :anio)"), {"anio": anio})
        sql = text("""
            SELECT COALESCE(MAX(CAST(SUBSTRING(codigo_nt FROM :patron) AS INTEGER)), 0)
            FROM notas_tecnicas WHERE codigo_nt ~ :patron""")
        n = int(self.db.execute(sql, {"patron": codigo_nt.patron_consecutivo(anio)}).scalar() or 0)
        return codigo_nt.codigo(anio, n + 1)

    def estado_actual(self, id_nt: int) -> dict | None:
        r = self.db.execute(text(
            "SELECT nt.id, nt.codigo_nt, nt.estado, nt.id_prestador, p.codigo_habilitacion "
            "FROM notas_tecnicas nt JOIN prestadores p ON p.id = nt.id_prestador "
            "WHERE nt.id = :id"), {"id": id_nt}).first()
        return dict(r._mapping) if r else None

    def numero_contrato(self, id_nt: int) -> str | None:
        """N.º de contrato de la NT (nt_cv_datos_basicos); None si está vacío o no tiene."""
        v = self.db.execute(text("SELECT NULLIF(TRIM(numero_contrato), '') FROM nt_cv_datos_basicos "
                                 "WHERE id_nota_tecnica = :id"), {"id": id_nt}).scalar()
        return v or None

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

    def set_datos_contrato(self, id_nt: int, numero: str | None, fecha_inicio, fecha_fin,
                           periodo_meses: int | None = None) -> None:
        """Guarda la vigencia del contrato (fecha_inicio / fecha_fin), el PERIODO que sale de ella
        (DATEDIF; si no se indica se conserva el actual) y, si se indica, el número de contrato.
        Crea la fila de datos básicos si no existiera."""
        existe = self.db.execute(text(
            "SELECT id FROM nt_cv_datos_basicos WHERE id_nota_tecnica = :id"), {"id": id_nt}).first()
        p = {"id": id_nt, "n": numero, "fi": fecha_inicio, "ff": fecha_fin, "pm": periodo_meses}
        if existe:
            # COALESCE: sin número nuevo se conserva el que ya tuviera
            self.db.execute(text(
                "UPDATE nt_cv_datos_basicos SET numero_contrato = COALESCE(:n, numero_contrato), "
                "fecha_inicio = :fi, fecha_fin = :ff, periodo_meses = COALESCE(:pm, periodo_meses) "
                "WHERE id_nota_tecnica = :id"), p)
        else:
            p["pss"] = self.db.execute(text(
                "SELECT id_prestador FROM notas_tecnicas WHERE id = :id"), {"id": id_nt}).scalar()
            self.db.execute(text(
                "INSERT INTO nt_cv_datos_basicos (id_nota_tecnica, id_prestador, numero_contrato, "
                "fecha_inicio, fecha_fin, periodo_meses) VALUES (:id, :pss, :n, :fi, :ff, COALESCE(:pm, 12))"), p)

    def datos_ajuste(self, id_nt: int) -> dict | None:
        """Valores actuales que se ajustan en Concertación (para auditoría)."""
        r = self.db.execute(text(
            "SELECT periodo_meses, fase_atencion, valor_nota_tecnica FROM nt_cv_datos_basicos "
            "WHERE id_nota_tecnica = :id"), {"id": id_nt}).first()
        return dict(r._mapping) if r else None

    def guardar_ajustes(self, id_nt: int, periodo_meses: int, fase_atencion: str | None) -> None:
        """Guarda período y fase de la NT (acotado a la NT indicada). El valor de la NT para el
        nuevo período lo recalcula después NotaItemsRepository.recalcular_totales (fórmulas de la
        plantilla: las actividades ANUALES no se prorratean)."""
        self.db.execute(text("""
            UPDATE nt_cv_datos_basicos
               SET periodo_meses = :pm, fase_atencion = COALESCE(:fase, fase_atencion)
             WHERE id_nota_tecnica = :id"""),
            {"id": id_nt, "pm": periodo_meses, "fase": fase_atencion})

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
                             hasta: str | None = None, codigo: str | None = None,
                             anio: int | None = None, depto: str | None = None,
                             mun: str | None = None) -> list[dict]:
        """Bandeja de concertación: NT en los estados indicados, con los datos
        relevantes para la lista tipo inbox. Filtros opcionales: rango de fecha de
        envío (updated_at), código de NT (coincidencia parcial, sin mayúsculas),
        año de la NT (el de su código: NT-RCCVM-2027… → 2027) y departamento /
        municipio del PRESTADOR de la NT."""
        cond = ["nt.estado = ANY(:estados)"]
        params: dict = {"estados": estados}
        if anio_valido(anio):
            cond.append(f"{sql_anio_codigo()} = :anio"); params["anio"] = anio_valido(anio)

        # Departamento y municipio: valores del catálogo único (p. ej. «NARIÑO», «PUERTO ASIS»);
        # se comparan normalizados (sin tildes, espacios ni mayúsculas) con lo guardado en prestadores.
        if depto and depto.strip():
            cond.append(f"{sql_norm('p.departamento')} = {sql_norm(':depto')}"); params["depto"] = depto
        if mun and mun.strip():
            cond.append(f"{sql_norm('p.municipio')} = {sql_norm(':mun')}"); params["mun"] = mun
        if desde:
            cond.append("nt.updated_at::date >= :desde"); params["desde"] = desde
        if hasta:
            cond.append("nt.updated_at::date <= :hasta"); params["hasta"] = hasta
        if codigo and codigo.strip():
            cond.append("nt.codigo_nt ILIKE :cod"); params["cod"] = f"%{codigo.strip()}%"
        sql = text(f"""
            SELECT nt.id, nt.codigo_nt, nt.estado, nt.created_at, nt.updated_at,
                   nt.fecha_concertacion,
                   p.razon_social AS prestador, p.codigo_habilitacion, p.departamento, p.municipio,
                   db.regimen, db.modalidad_pago, db.periodo_meses, db.numero_contrato,
                   db.fecha_inicio, db.fecha_fin,          -- vigencia del contrato
                   db.pob_susceptible,
                   (COALESCE(nt.valor_total_servicios,0)+COALESCE(nt.valor_total_medicamentos,0)) AS costo_total
            FROM notas_tecnicas nt
            JOIN prestadores p ON p.id = nt.id_prestador
            LEFT JOIN nt_cv_datos_basicos db ON db.id_nota_tecnica = nt.id
            WHERE {' AND '.join(cond)}
            ORDER BY nt.updated_at DESC
        """)
        return [dict(r._mapping) for r in self.db.execute(sql, params)]

    def devoluciones(self, id_nt: int) -> list[dict]:
        """Historial de devoluciones de la NT desde Concertación (la más reciente primero):
        observaciones, usuario que la registró y fecha. Fuente: bitácora nt_concertacion."""
        sql = text("""
            SELECT c.id, c.comentario AS observacion, c.fecha_accion AS fecha,
                   COALESCE(NULLIF(TRIM(CONCAT_WS(' ', u.nombre, u.apellido)), ''), u.nombre_usuario) AS usuario
            FROM nt_concertacion c
            LEFT JOIN usuarios u ON u.id = c.id_usuario
            WHERE c.id_nota_tecnica = :id AND c.tipo_accion = 'DEVOLUCION'
            ORDER BY c.fecha_accion DESC
        """)
        return [dict(r._mapping) for r in self.db.execute(sql, {"id": id_nt})]

    def bitacora(self, id_nt: int, id_usuario: int, tipo_accion: str, comentario: str | None = None) -> None:
        self.db.execute(text(
            "INSERT INTO nt_concertacion (id_nota_tecnica, id_usuario, tipo_accion, comentario, fecha_accion) "
            "VALUES (:id, :u, :t, :c, NOW())"),
            {"id": id_nt, "u": id_usuario, "t": tipo_accion, "c": comentario})

    def prestadores_con_conteo(self) -> list[dict]:
        """Todos los prestadores (todas sus columnas) + número de NT-RCCVM creadas
        para cada uno (relación notas_tecnicas.id_prestador) + modalidades de pago de su
        población susceptible (para el filtro «Modalidad Pago» de Nueva NT).
        modalidades: lista con 'Cápita' y/o 'PGP' según la columna "ModalidadPago" de
        base_pob_suceptible (comparación sin tildes ni mayúsculas); vacía si no tiene.
        poblacion: conteos de SU población susceptible por modalidad de pago, para el resumen
        «Población: N pendiente · N asignada · N registros» de Nueva NT. El frontend suma los
        prestadores que muestra la tabla (con sus filtros), así el resumen y «N prestador(es)»
        siempre hablan de los mismos prestadores:
            {"Cápita": {"total": 120, "asignada": 80}, "PGP": {...}}
        asignada = con Código NT (user_asignado con valor); pendiente = total − asignada."""
        capita = sql_norm('s."ModalidadPago"')
        sql = text(f"""
            WITH pob AS (
                SELECT TRIM(s.cod_habilitacion) AS cod,
                       CASE WHEN {capita} = 'CAPITA' THEN 'Cápita' WHEN {capita} = 'PGP' THEN 'PGP'
                            ELSE 'Sin modalidad' END AS modalidad,
                       COUNT(*) AS total,
                       COUNT(*) FILTER (WHERE s.user_asignado IS NOT NULL AND s.user_asignado <> '') AS asignada
                FROM base_pob_suceptible s
                GROUP BY 1, 2
            )
            SELECT p.*,
                   COALESCE((SELECT JSON_OBJECT_AGG(pob.modalidad,
                                    JSON_BUILD_OBJECT('total', pob.total, 'asignada', pob.asignada))
                             FROM pob WHERE pob.cod = TRIM(p.codigo_habilitacion)), '{{}}'::json) AS poblacion,
                   (SELECT COUNT(*) FROM notas_tecnicas nt WHERE nt.id_prestador = p.id) AS total_nt,
                   -- Plantilla asignada (Control plantillas); NULL = se usa la predeterminada
                   (SELECT pl.nombre FROM plantillas_nt pl WHERE pl.id = p.id_plantilla) AS plantilla_nombre,
                   -- Mismo resultado que antes, pero leído del resumen «pob» (una sola pasada por la población)
                   COALESCE((
                       SELECT ARRAY_AGG(pob.modalidad ORDER BY pob.modalidad) FROM pob
                       WHERE pob.cod = TRIM(p.codigo_habilitacion) AND pob.modalidad IN ('Cápita', 'PGP')
                   ), ARRAY[]::text[]) AS modalidades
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
                   db.fecha_inicio, db.fecha_fin, db.pob_susceptible,   -- vigencia del contrato y población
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
