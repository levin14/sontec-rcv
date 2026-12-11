"""Submódulo «NT Evaluadas»: CONSULTA (solo lectura) de las notas técnicas ya evaluadas.

Lo maneja un rol diferente al que evalúa (Supervisión + Administrador; módulo nt_evaluadas).
Reutiliza la lógica y los criterios de Evaluación NT (EvaluacionService: cumplimiento,
semáforo y detalle por actividad); aquí no se calcula ni se modifica nada.

Resultado de una NT evaluada = cumplimiento de su evaluación trimestral CERRADA más reciente,
con el mismo semáforo de Evaluación NT (verde ≥ 90 %, amarillo ≥ 70 %, rojo < 70 %).
"""
from sqlalchemy.orm import Session

from app.core.responses import ErrorNegocio
from app.repositories.evaluacion_repository import EvaluacionRepository
from app.services.evaluacion_service import UMBRAL_AMARILLO, UMBRAL_VERDE, EvaluacionService, semaforo

# Filtro «Resultado» (equivale al filtro de estado en este submódulo: todas las NT están «Evaluadas»)
RESULTADOS = {"verde": "Cumple", "amarillo": "Parcial", "rojo": "No cumple"}


class NtEvaluadasService:
    def __init__(self, db: Session):
        self.db = db
        self.repo = EvaluacionRepository(db)
        self.evaluacion = EvaluacionService(db)

    def listar(self, anio: int | None = None, depto: str | None = None, mun: str | None = None,
               q: str | None = None, resultado: str | None = None) -> dict:
        """NT evaluadas con su resultado, fecha de evaluación, evaluador y evaluaciones cerradas."""
        resultado = (resultado or "").strip().lower() or None
        if resultado and resultado not in RESULTADOS:
            raise ErrorNegocio(f"Resultado «{resultado}» no válido. Use: "
                               f"{', '.join(f'{k} ({v})' for k, v in RESULTADOS.items())}.", 422)
        notas = self.repo.notas_evaluadas(anio, depto, mun, q)
        for n in notas:
            for e in n["evaluaciones"]:
                e["semaforo"] = semaforo(e["cumplimiento"])
            ultima = n["evaluaciones"][0] if n["evaluaciones"] else None
            n["cumplimiento"] = ultima["cumplimiento"] if ultima else None
            n["semaforo"] = semaforo(n["cumplimiento"])
            n["resultado"] = RESULTADOS.get(n["semaforo"]) if n["semaforo"] else None
            n["periodo_resultado"] = f"T{ultima['trimestre']} {ultima['anio']}" if ultima else None
        if resultado:
            notas = [n for n in notas if n["semaforo"] == resultado]
        return {"notas": notas, "resultados": RESULTADOS,
                "umbrales": {"verde": UMBRAL_VERDE, "amarillo": UMBRAL_AMARILLO}}

    def detalle(self, id_eval: int) -> dict:
        """Detalle de una evaluación de una NT «Evaluada» (solo lectura). Si la NT aún está
        «En evaluación», no pertenece a este submódulo (404)."""
        self.evaluacion.exigir_submodulo(id_eval, "evaluadas")
        return self.evaluacion.obtener(id_eval)

    def diagnostico(self, id_eval: int, id_detalle: int, mes: str) -> dict:
        self.evaluacion.exigir_submodulo(id_eval, "evaluadas")
        return self.evaluacion.diagnosticar(id_eval, id_detalle, mes)

    def excel(self, id_eval: int) -> tuple[bytes, str, bool]:
        self.evaluacion.exigir_submodulo(id_eval, "evaluadas")
        return self.evaluacion.exportar_excel(id_eval)
