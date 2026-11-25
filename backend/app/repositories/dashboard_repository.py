"""Consultas agregadas para el dashboard NT-RCV."""
from sqlalchemy import text
from sqlalchemy.orm import Session


class DashboardRepository:
    def __init__(self, db: Session):
        self.db = db

    def _scalar(self, sql: str, params: dict | None = None) -> int:
        return int(self.db.execute(text(sql), params or {}).scalar() or 0)

    def totales_nt(self) -> dict:
        total = self._scalar("SELECT COUNT(*) FROM notas_tecnicas")
        # NT que ya salieron de concertación con contrato (Contratada, En evaluación, Evaluada)
        # más los estados anteriores. Antes faltaba CONTRATO_ASIGNADO y el indicador daba 0.
        concertadas = self._scalar(
            "SELECT COUNT(*) FROM notas_tecnicas WHERE estado IN "
            "('CONTRATO_ASIGNADO','EN_EVALUACION','EVALUADA','CONCERTADA','ENVIADO_IPS','LIQUIDADA')")
        costo = self._scalar(
            "SELECT COALESCE(SUM(valor_total_servicios + valor_total_medicamentos),0) FROM notas_tecnicas")
        return {"total_nt": total, "nt_concertadas": concertadas, "costo_total": costo}

    def por_estado(self) -> list[dict]:
        rows = self.db.execute(text(
            "SELECT estado, COUNT(*) AS n FROM notas_tecnicas GROUP BY estado ORDER BY n DESC"))
        return [{"estado": r[0], "n": int(r[1])} for r in rows]

    def poblacion(self) -> dict:
        """Población susceptible: asignada (user_asignado con valor) vs pendiente."""
        total = self._scalar("SELECT COUNT(*) FROM base_pob_suceptible")
        asignada = self._scalar(
            "SELECT COUNT(*) FROM base_pob_suceptible WHERE user_asignado IS NOT NULL AND user_asignado <> ''")
        return {"total": total, "asignada": asignada, "pendiente": total - asignada}

    def por_regimen(self) -> list[dict]:
        rows = self.db.execute(text(
            "SELECT COALESCE(NULLIF(TRIM(regimen),''),'(sin dato)') AS reg, COUNT(*) n "
            "FROM base_pob_suceptible GROUP BY reg ORDER BY n DESC"))
        return [{"regimen": r[0], "n": int(r[1])} for r in rows]

    def nt_por_mes(self) -> list[dict]:
        """NT creadas por mes (últimos 6 meses)."""
        rows = self.db.execute(text("""
            SELECT TO_CHAR(DATE_TRUNC('month', created_at),'YYYY-MM') AS mes, COUNT(*) n
            FROM notas_tecnicas
            WHERE created_at >= (CURRENT_DATE - INTERVAL '6 months')
            GROUP BY mes ORDER BY mes
        """))
        return [{"mes": r[0], "n": int(r[1])} for r in rows]
