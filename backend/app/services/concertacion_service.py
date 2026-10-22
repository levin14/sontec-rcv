"""Lógica de negocio del flujo de concertación de la NT-RCV.

Flujo de estados:
  EN_CREACION → (enviar_a_concertacion) → REVISION_PSS
             → (concertar)            → CONCERTADA
             → (guardar_contrato)     → marca user_asignado en la población
             → (enviar_a_ips)         → ENVIADO_IPS

Cada acción valida el estado actual, registra bitácora (nt_concertacion)
y auditoría (auditoria_log), y está acotada a la NT indicada por su id.
"""
from sqlalchemy.orm import Session

from app.core.responses import ErrorNegocio
from app.repositories.nota_tecnica_repository import NotaTecnicaRepository
from app.repositories.poblacion_repository import PoblacionRepository
from app.services import auditoria_service


class ConcertacionService:
    def __init__(self, db: Session):
        self.db = db
        self.nts = NotaTecnicaRepository(db)
        self.pob = PoblacionRepository(db)

    def _nt(self, id_nt: int) -> dict:
        nt = self.nts.estado_actual(id_nt)
        if not nt:
            raise ErrorNegocio(f"Nota técnica #{id_nt} no encontrada.", 404)
        return nt

    def enviar_a_concertacion(self, id_nt: int, usuario: int) -> dict:
        nt = self._nt(id_nt)
        if nt["estado"] != "EN_CREACION":
            raise ErrorNegocio(f"La NT está en estado {nt['estado']}; solo se puede enviar desde EN_CREACION.", 409)
        self.nts.cambiar_estado(id_nt, "REVISION_PSS")
        self.nts.bitacora(id_nt, usuario, "ENVIO_REVISION")
        auditoria_service.registrar(self.db, usuario, "notas_tecnicas", id_nt, "ENVIAR_CONCERTACION",
                                    despues={"codigo_nt": nt["codigo_nt"], "estado": "REVISION_PSS"})
        self.db.commit()
        return {"codigo_nt": nt["codigo_nt"], "estado": "REVISION_PSS"}

    def concertar(self, id_nt: int, usuario: int) -> dict:
        nt = self._nt(id_nt)
        if nt["estado"] != "REVISION_PSS":
            raise ErrorNegocio(f"La NT está en {nt['estado']}; solo se concerta desde REVISION_PSS.", 409)
        self.nts.cambiar_estado(id_nt, "CONCERTADA", fecha_concertacion=True)
        self.nts.bitacora(id_nt, usuario, "CONCERTADA")
        auditoria_service.registrar(self.db, usuario, "notas_tecnicas", id_nt, "CONCERTAR",
                                    despues={"codigo_nt": nt["codigo_nt"], "estado": "CONCERTADA"})
        self.db.commit()
        return {"codigo_nt": nt["codigo_nt"], "estado": "CONCERTADA"}

    def guardar_contrato(self, id_nt: int, numero: str, usuario: int) -> dict:
        """Guarda el número de contrato y MARCA la población de esta NT como
        asignada (user_asignado = codigo_nt), para que no se reutilice en otra NT."""
        nt = self._nt(id_nt)
        if not numero.strip():
            raise ErrorNegocio("El número de contrato es obligatorio.", 422)
        if nt["estado"] not in ("REVISION_PSS", "CONCERTADA", "EN_EVALUACION"):
            raise ErrorNegocio(f"La NT en estado {nt['estado']} no admite registrar contrato.", 409)

        self.nts.set_numero_contrato(id_nt, numero.strip())
        marcados = self.pob.marcar_asignados(nt["codigo_nt"], id_nt)

        self.nts.bitacora(id_nt, usuario, "AJUSTE_REALIZADO", f"Contrato {numero.strip()}")
        auditoria_service.registrar(self.db, usuario, "base_pob_suceptible", id_nt, "ASIGNAR_POBLACION",
                                    despues={"codigo_nt": nt["codigo_nt"], "numero_contrato": numero.strip(),
                                             "registros_marcados": marcados})
        self.db.commit()
        return {"codigo_nt": nt["codigo_nt"], "numero_contrato": numero.strip(),
                "poblacion_marcada": marcados}

    def enviar_a_ips(self, id_nt: int, usuario: int) -> dict:
        nt = self._nt(id_nt)
        if nt["estado"] != "CONCERTADA":
            raise ErrorNegocio(f"La NT está en {nt['estado']}; solo se envía a IPS desde CONCERTADA.", 409)
        self.nts.cambiar_estado(id_nt, "ENVIADO_IPS")
        self.nts.bitacora(id_nt, usuario, "ENVIADO_IPS")
        auditoria_service.registrar(self.db, usuario, "notas_tecnicas", id_nt, "ENVIAR_IPS",
                                    despues={"codigo_nt": nt["codigo_nt"], "estado": "ENVIADO_IPS"})
        self.db.commit()
        return {"codigo_nt": nt["codigo_nt"], "estado": "ENVIADO_IPS"}

    # ── Listados ──
    def listar_concertacion(self) -> list[dict]:
        """NTs que ya salieron de creación (para el panel de Concertación EPS)."""
        return self.nts.listar_por_estados_y_prestador(
            ["REVISION_PSS", "CONCERTADA", "ENVIADO_IPS", "EN_EVALUACION", "LIQUIDADA"])

    def listar_ips(self, cod_hab: str) -> list[dict]:
        """NTs enviadas a un prestador IPS (estado ENVIADO_IPS)."""
        return self.nts.listar_por_estados_y_prestador(["ENVIADO_IPS", "EN_EVALUACION"], cod_hab)
