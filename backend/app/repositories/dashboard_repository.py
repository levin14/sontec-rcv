"""Consultas agregadas para el dashboard NT-RCCVM."""
from sqlalchemy import text
from sqlalchemy.orm import Session


class DashboardRepository:
    def __init__(self, db: Session):
        self.db = db

    def _scalar(self, sql: str, params: dict | None = None) -> int:
        return int(self.db.execute(text(sql), params or {}).scalar() or 0)

    # NT con contrato: ya salieron de concertación (Concertada, En evaluación, Evaluada) más los
    # estados del flujo anterior. «Contratada» (CONTRATO_ASIGNADO) se unificó con CONCERTADA.
    ESTADOS_CON_CONTRATO = ("CONCERTADA", "EN_EVALUACION", "EVALUADA", "ENVIADO_IPS", "LIQUIDADA")

    def totales_nt(self) -> dict:
        """Conteo de NT y su valor (servicios + medicamentos del período de cada NT), en UNA consulta:
          · costo_total: todas las NT (incluye las que aún están en proyección o concertación);
          · costo_contrato: solo las NT con contrato (lo efectivamente contratado)."""
        r = self.db.execute(text("""
            SELECT COUNT(*) AS total,
                   COUNT(*) FILTER (WHERE estado = ANY(:con)) AS con_contrato,
                   COALESCE(SUM(COALESCE(valor_total_servicios, 0) + COALESCE(valor_total_medicamentos, 0)), 0) AS costo,
                   COALESCE(SUM(COALESCE(valor_total_servicios, 0) + COALESCE(valor_total_medicamentos, 0))
                            FILTER (WHERE estado = ANY(:con)), 0) AS costo_contrato
            FROM notas_tecnicas"""), {"con": list(self.ESTADOS_CON_CONTRATO)}).mappings().one()
        return {"total_nt": int(r["total"]), "nt_concertadas": int(r["con_contrato"]),
                "costo_total": int(r["costo"]), "costo_contrato": int(r["costo_contrato"])}

    def por_estado(self) -> list[dict]:
        rows = self.db.execute(text(
            "SELECT estado, COUNT(*) AS n FROM notas_tecnicas GROUP BY estado ORDER BY n DESC"))
        return [{"estado": r[0], "n": int(r[1])} for r in rows]

    def poblacion(self) -> dict:
        """Población susceptible en tres grupos que suman el total:
          · asignada: con Código NT (user_asignado; se marca al «Guardar Nota Técnica»);
          · en_nt:    sin Código NT pero incluida en una NT vigente (no anulada) — solo puede pasar
                      con NT guardadas antes de que el guardado marcara la población;
          · pendiente: no está en ninguna NT."""
        r = self.db.execute(text("""
            SELECT COUNT(*) AS total,
                   COUNT(*) FILTER (WHERE con_contrato) AS asignada,
                   COUNT(*) FILTER (WHERE NOT con_contrato AND en_nt) AS en_nt
            FROM (
                SELECT (b.user_asignado IS NOT NULL AND b.user_asignado <> '') AS con_contrato,
                       (e.identificacion IS NOT NULL) AS en_nt
                FROM base_pob_suceptible b
                -- Pacientes (identificación + prestador) de las NT vigentes: un JOIN por hash,
                -- en vez de una subconsulta por cada fila de la población
                LEFT JOIN (SELECT DISTINCT s.identificacion, TRIM(s.codigo_habilitacion) AS cod
                           FROM nt_cv_base_susceptible s
                           JOIN notas_tecnicas n ON n.id = s.id_nota_tecnica AND n.estado <> 'ANULADA') e
                       ON e.identificacion = b.identificacion AND e.cod = TRIM(b.cod_habilitacion)
            ) x""")).mappings().first()
        total, asignada, en_nt = int(r["total"]), int(r["asignada"]), int(r["en_nt"])
        return {"total": total, "asignada": asignada, "en_nt": en_nt,
                "pendiente": total - asignada - en_nt}

    def por_regimen(self) -> list[dict]:
        rows = self.db.execute(text(
            "SELECT COALESCE(NULLIF(TRIM(regimen),''),'(sin dato)') AS reg, COUNT(*) n "
            "FROM base_pob_suceptible GROUP BY reg ORDER BY n DESC"))
        return [{"regimen": r[0], "n": int(r[1])} for r in rows]

    def nt_por_mes(self) -> list[dict]:
        """NT creadas por mes: SIEMPRE los últimos 6 meses (el actual y los 5 anteriores), con 0
        en los meses sin NT. Antes solo salían los meses con datos (la gráfica saltaba meses o
        mostraba una sola barra) y el primer mes podía venir incompleto."""
        rows = self.db.execute(text("""
            SELECT TO_CHAR(m.mes, 'YYYY-MM') AS mes, COUNT(n.id) AS n
            FROM generate_series(DATE_TRUNC('month', CURRENT_DATE) - INTERVAL '5 months',
                                 DATE_TRUNC('month', CURRENT_DATE), INTERVAL '1 month') AS m(mes)
            LEFT JOIN notas_tecnicas n ON DATE_TRUNC('month', n.created_at) = m.mes
            GROUP BY m.mes ORDER BY m.mes
        """))
        return [{"mes": r[0], "n": int(r[1])} for r in rows]
