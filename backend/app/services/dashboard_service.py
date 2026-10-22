"""Arma el resumen del dashboard a partir del repositorio."""
from sqlalchemy.orm import Session
from app.repositories.dashboard_repository import DashboardRepository


class DashboardService:
    def __init__(self, db: Session):
        self.repo = DashboardRepository(db)

    def resumen(self) -> dict:
        tot = self.repo.totales_nt()
        return {
            **tot,
            "por_estado": self.repo.por_estado(),
            "poblacion": self.repo.poblacion(),
            "por_regimen": self.repo.por_regimen(),
            "top_prestadores": self.repo.top_prestadores(),
            "nt_por_mes": self.repo.nt_por_mes(),
        }
