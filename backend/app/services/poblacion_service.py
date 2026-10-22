"""Lógica de negocio de selección de población (filtros y conteos)."""
from sqlalchemy.orm import Session
from app.repositories.poblacion_repository import PoblacionRepository


class PoblacionService:
    def __init__(self, db: Session):
        self.repo = PoblacionRepository(db)

    def metric_cards(self, f: dict) -> dict:
        """Tres conteos para las metric-cards del modal."""
        return self.repo.conteos_por_estado(f)

    def departamentos(self):
        return self.repo.departamentos()

    def municipios(self, depto):
        return self.repo.municipios(depto)

    def prestadores(self, depto, mun):
        return self.repo.prestadores(depto, mun)

    def cargas(self, cod):
        return self.repo.cargas(cod)
