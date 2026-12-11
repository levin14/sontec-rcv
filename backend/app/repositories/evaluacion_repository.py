"""Acceso a datos del módulo Evaluación de Nota Técnica (tablas nt_evaluacion*)."""
from sqlalchemy import bindparam, text
from sqlalchemy.orm import Session
from app.services.geo_catalogo import sql_norm

from app.core.anio_nt import anio_valido, sql_anio_codigo

# NT de la etapa ③ del ciclo de vida: llegan desde Concertación con «Enviar a evaluación».
# EN_EVALUACION se evalúa; EVALUADA queda en solo lectura (evaluación finalizada).
ESTADOS_EVALUABLES = ("EN_EVALUACION", "EVALUADA")


class EvaluacionRepository:
    def __init__(self, db: Session):
        self.db = db

    def _todos(self, sql: str, p: dict | None = None) -> list[dict]:
        return [dict(r._mapping) for r in self.db.execute(text(sql), p or {})]

    def _uno(self, sql: str, p: dict | None = None) -> dict | None:
        r = self.db.execute(text(sql), p or {}).first()
        return dict(r._mapping) if r else None

    # ── NT a evaluar ──
    def notas_evaluables(self, anio: int | None = None, estado: str | None = None,
                         depto: str | None = None, mun: str | None = None) -> list[dict]:
        """NT contratadas con datos del prestador y contrato, y el resumen de sus evaluaciones.
        anio (opcional): año de la NT según su código (NT-RCCVM-2027… → 2027); las evaluaciones
        trimestrales de cada NT conservan su propio año/trimestre.
        estado (opcional): un estado real ya validado (EN_EVALUACION o EVALUADA).
        depto / mun (opcionales): del prestador, comparados normalizados (catálogo único)."""
        params: dict = {"estados": [estado] if estado else list(ESTADOS_EVALUABLES)}
        filtros_extra = ""
        if anio_valido(anio):
            filtros_extra = f"AND {sql_anio_codigo()} = :anio"; params["anio"] = anio_valido(anio)
        if depto and depto.strip():
            filtros_extra += f" AND {sql_norm('p.departamento')} = {sql_norm(':depto')}"; params["depto"] = depto
        if mun and mun.strip():
            filtros_extra += f" AND {sql_norm('p.municipio')} = {sql_norm(':mun')}"; params["mun"] = mun
        sql = text(f"""
            SELECT nt.id, nt.codigo_nt, nt.estado, nt.periodo_inicio, nt.periodo_fin,
                   p.razon_social AS prestador, p.nit, p.codigo_habilitacion, p.departamento, p.municipio,
                   db.numero_contrato, db.fecha_inicio, db.fecha_fin, db.periodo_meses, db.modalidad_pago,
                   (SELECT COUNT(*) FROM nt_cv_servicios_nt s WHERE s.id_nota_tecnica = nt.id
                      AND NOT s.excluido_concertacion) AS actividades
            FROM notas_tecnicas nt
            JOIN prestadores p ON p.id = nt.id_prestador
            LEFT JOIN nt_cv_datos_basicos db ON db.id_nota_tecnica = nt.id
            WHERE nt.estado IN :estados {filtros_extra}
            ORDER BY nt.created_at DESC
        """).bindparams(bindparam("estados", expanding=True))
        notas = [dict(r._mapping) for r in self.db.execute(sql, params)]
        evals = self._todos("""
            SELECT id, id_nota_tecnica, anio, trimestre, estado, cumplimiento, updated_at, created_at
            FROM nt_evaluaciones ORDER BY anio DESC, trimestre DESC""")
        por_nt: dict[int, list] = {}
        for e in evals:
            por_nt.setdefault(e["id_nota_tecnica"], []).append(e)
        for n in notas:
            n["evaluaciones"] = por_nt.get(n["id"], [])
        return notas

    # ── NT Evaluadas (submódulo de consulta) ──
    def notas_evaluadas(self, anio: int | None = None, depto: str | None = None,
                        mun: str | None = None, q: str | None = None) -> list[dict]:
        """NT ya «Evaluadas» con datos del prestador y contrato, FECHA de la evaluación y
        EVALUADOR (quien finalizó: auditoria_log FINALIZAR_EVALUACION) y sus evaluaciones
        trimestrales CERRADAS (la más reciente primero).
        Filtros: año de la NT (código), departamento / municipio del prestador (sin tildes ni
        mayúsculas, como en la bandeja de Concertación) y búsqueda por código NT o prestador."""
        cond = ["nt.estado = 'EVALUADA'"]; params: dict = {}
        if anio_valido(anio):
            cond.append(f"{sql_anio_codigo()} = :anio"); params["anio"] = anio_valido(anio)

        # Departamento / municipio: comparación normalizada (catálogo único, geo_catalogo)
        if depto and depto.strip():
            cond.append(f"{sql_norm('p.departamento')} = {sql_norm(':depto')}"); params["depto"] = depto
        if mun and mun.strip():
            cond.append(f"{sql_norm('p.municipio')} = {sql_norm(':mun')}"); params["mun"] = mun
        if q and q.strip():
            cond.append("(nt.codigo_nt ILIKE :q OR p.razon_social ILIKE :q)"); params["q"] = f"%{q.strip()}%"
        notas = self._todos(f"""
            SELECT nt.id, nt.codigo_nt, nt.estado,
                   p.razon_social AS prestador, p.codigo_habilitacion, p.departamento, p.municipio,
                   db.numero_contrato, db.fecha_inicio, db.fecha_fin,
                   fin.fecha AS fecha_evaluacion, fin.usuario AS evaluador
            FROM notas_tecnicas nt
            JOIN prestadores p ON p.id = nt.id_prestador
            LEFT JOIN nt_cv_datos_basicos db ON db.id_nota_tecnica = nt.id
            LEFT JOIN LATERAL (
                SELECT a.created_at AS fecha,
                       COALESCE(NULLIF(TRIM(CONCAT_WS(' ', u.nombre, u.apellido)), ''), u.nombre_usuario) AS usuario
                FROM auditoria_log a LEFT JOIN usuarios u ON u.id = a.id_usuario
                WHERE a.tabla = 'notas_tecnicas' AND a.id_registro = nt.id AND a.accion = 'FINALIZAR_EVALUACION'
                ORDER BY a.created_at DESC LIMIT 1
            ) fin ON TRUE
            WHERE {' AND '.join(cond)}
            ORDER BY fin.fecha DESC NULLS LAST, nt.created_at DESC""", params)
        if notas:
            sql_ev = text("""
                SELECT e.id, e.id_nota_tecnica, e.anio, e.trimestre, e.estado, e.cumplimiento, e.cerrada_at
                FROM nt_evaluaciones e
                WHERE e.estado = 'CERRADA' AND e.id_nota_tecnica IN :ids
                ORDER BY e.anio DESC, e.trimestre DESC""").bindparams(bindparam("ids", expanding=True))
            evals = [dict(r._mapping) for r in self.db.execute(sql_ev, {"ids": [n["id"] for n in notas]})]
            por_nt: dict[int, list] = {}
            for e in evals:
                por_nt.setdefault(e["id_nota_tecnica"], []).append(e)
            for n in notas:
                n["evaluaciones"] = por_nt.get(n["id"], [])
        return notas

    def nota(self, id_nt: int) -> dict | None:
        return self._uno("""
            SELECT nt.id, nt.codigo_nt, nt.estado, p.razon_social AS prestador, p.nit,
                   p.departamento, p.municipio, db.numero_contrato
            FROM notas_tecnicas nt JOIN prestadores p ON p.id = nt.id_prestador
            LEFT JOIN nt_cv_datos_basicos db ON db.id_nota_tecnica = nt.id
            WHERE nt.id = :id""", {"id": id_nt})

    def actividades_nt(self, id_nt: int) -> list[dict]:
        """Actividades (servicios/tecnologías) de la NT con su PROGRAMADO mensual:
        población esperada × frecuencia mensual (= CUMPLIMIENTO MENSUAL ESPERADO)."""
        return self._todos("""
            SELECT s.id AS id_servicio_nt, c.patologia, c.estadio, c.codigo_cups, c.descripcion,
                   ROUND(s.poblacion_esperada * s.frec_mensual_cache, 4) AS programado_mes
            FROM nt_cv_servicios_nt s
            JOIN nt_cv_catalogo_servicios c ON c.id = s.id_catalogo
            WHERE s.id_nota_tecnica = :id AND NOT s.excluido_concertacion   -- versión contratada
            ORDER BY CASE c.patologia WHEN 'DM' THEN 1 WHEN 'HTA' THEN 2 ELSE 3 END, c.estadio, c.codigo_cups, s.id
        """, {"id": id_nt})

    # ── Evaluaciones ──
    def evaluacion(self, id_eval: int) -> dict | None:
        return self._uno("""
            SELECT e.*, nt.codigo_nt, nt.estado AS estado_nt,   -- estado de la NT en el ciclo de vida
                   p.razon_social AS prestador, p.departamento, p.municipio,
                   db.numero_contrato,
                   uc.nombre_usuario AS creada_por, uu.nombre_usuario AS actualizada_por, ux.nombre_usuario AS cerrada_por
            FROM nt_evaluaciones e
            JOIN notas_tecnicas nt ON nt.id = e.id_nota_tecnica
            JOIN prestadores p ON p.id = nt.id_prestador
            LEFT JOIN nt_cv_datos_basicos db ON db.id_nota_tecnica = nt.id
            LEFT JOIN usuarios uc ON uc.id = e.created_by
            LEFT JOIN usuarios uu ON uu.id = e.updated_by
            LEFT JOIN usuarios ux ON ux.id = e.cerrada_by
            WHERE e.id = :id""", {"id": id_eval})

    def evaluacion_periodo(self, id_nt: int, anio: int, trimestre: int) -> dict | None:
        return self._uno("SELECT * FROM nt_evaluaciones WHERE id_nota_tecnica=:n AND anio=:a AND trimestre=:t",
                         {"n": id_nt, "a": anio, "t": trimestre})

    def detalle(self, id_eval: int) -> list[dict]:
        return self._todos("SELECT * FROM nt_evaluacion_detalle WHERE id_evaluacion = :id ORDER BY id", {"id": id_eval})

    def sin_conciliar(self, id_eval: int) -> list[dict]:
        return self._todos("SELECT mes, patologia, estadio, codigo, registros FROM nt_evaluacion_sin_conciliar "
                           "WHERE id_evaluacion = :id ORDER BY registros DESC, mes", {"id": id_eval})

    def rips(self, id_eval: int) -> list[dict]:
        return self._todos("SELECT mes, patologia, estadio, codigo, fecha_prestacion AS fecha, departamento, municipio "
                           "FROM nt_evaluacion_rips WHERE id_evaluacion = :id", {"id": id_eval})

    def guardar_calculo(self, id_eval: int | None, cab: dict, detalle: list, sin_conc: list, rips: list) -> int:
        """Crea o reemplaza (borrador) el cálculo de una evaluación. Conserva las observaciones
        por actividad que ya existían (por id_servicio_nt)."""
        obs_previas = {}
        if id_eval:
            obs_previas = {r["id_servicio_nt"]: r["observacion"] for r in self._todos(
                "SELECT id_servicio_nt, observacion FROM nt_evaluacion_detalle WHERE id_evaluacion=:id AND observacion IS NOT NULL",
                {"id": id_eval})}
            self.db.execute(text("""
                UPDATE nt_evaluaciones SET meses=:meses, fecha_desde=:desde, fecha_hasta=:hasta,
                    criterio_cruce=:criterio, archivo_rips=:archivo, total_rips=:total_rips,
                    rips_conciliados=:conciliados, rips_sin_conciliar=:sin_conciliar,
                    programado_total=:programado, ejecutado_total=:ejecutado, cumplimiento=:cumplimiento,
                    updated_by=:usuario, updated_at=NOW()
                WHERE id=:id"""), {**cab, "id": id_eval})
            for t in ("nt_evaluacion_detalle", "nt_evaluacion_sin_conciliar", "nt_evaluacion_rips"):
                self.db.execute(text(f"DELETE FROM {t} WHERE id_evaluacion = :id"), {"id": id_eval})
        else:
            id_eval = int(self.db.execute(text("""
                INSERT INTO nt_evaluaciones (id_nota_tecnica, anio, trimestre, meses, fecha_desde, fecha_hasta,
                    criterio_cruce, archivo_rips, total_rips, rips_conciliados, rips_sin_conciliar,
                    programado_total, ejecutado_total, cumplimiento, created_by, created_at)
                VALUES (:id_nt, :anio, :trimestre, :meses, :desde, :hasta, :criterio, :archivo, :total_rips,
                    :conciliados, :sin_conciliar, :programado, :ejecutado, :cumplimiento, :usuario, NOW())
                RETURNING id"""), cab).scalar())

        if detalle:
            self.db.execute(text("""
                INSERT INTO nt_evaluacion_detalle (id_evaluacion, id_servicio_nt, patologia, estadio, codigo_cups,
                    descripcion, programado_mes, ejecutado_m1, ejecutado_m2, ejecutado_m3, ejecutado_total,
                    cumplimiento, observacion)
                VALUES (:ev, :id_servicio_nt, :patologia, :estadio, :codigo_cups, :descripcion, :programado_mes,
                    :m1, :m2, :m3, :ejecutado_total, :cumplimiento, :observacion)"""),
                [{**d, "ev": id_eval, "observacion": obs_previas.get(d["id_servicio_nt"])} for d in detalle])
        if sin_conc:
            self.db.execute(text("""INSERT INTO nt_evaluacion_sin_conciliar (id_evaluacion, mes, patologia, estadio, codigo, registros)
                                    VALUES (:ev, :mes, :patologia, :estadio, :codigo, :registros)"""),
                            [{**s, "ev": id_eval} for s in sin_conc])
        if rips:
            self.db.execute(text("""INSERT INTO nt_evaluacion_rips (id_evaluacion, mes, patologia, estadio, codigo,
                                        fecha_prestacion, departamento, municipio)
                                    VALUES (:ev, :mes, :patologia, :estadio, :codigo, :fecha, :departamento, :municipio)"""),
                            [{**r, "ev": id_eval} for r in rips])
        return id_eval

    def guardar_observaciones(self, id_eval: int, observaciones: str | None, por_detalle: dict, usuario: int) -> None:
        self.db.execute(text("UPDATE nt_evaluaciones SET observaciones=:o, updated_by=:u, updated_at=NOW() WHERE id=:id"),
                        {"o": observaciones, "u": usuario, "id": id_eval})
        for id_det, obs in por_detalle.items():
            self.db.execute(text("UPDATE nt_evaluacion_detalle SET observacion=:o WHERE id=:d AND id_evaluacion=:ev"),
                            {"o": (obs or "").strip() or None, "d": int(id_det), "ev": id_eval})

    def cerrar(self, id_eval: int, usuario: int) -> None:
        self.db.execute(text("""UPDATE nt_evaluaciones SET estado='CERRADA', cerrada_by=:u, cerrada_at=NOW(),
                                updated_by=:u, updated_at=NOW() WHERE id=:id"""), {"u": usuario, "id": id_eval})
