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
        # Se puede enviar desde creación o si fue DEVUELTA (reenvío tras corregir)
        if nt["estado"] not in ("EN_CREACION", "DEVUELTA"):
            raise ErrorNegocio(
                f"La NT está en estado {nt['estado']}; solo se envía desde EN_CREACION o DEVUELTA.", 409)
        self.nts.cambiar_estado(id_nt, "REVISION_PSS")
        # Guardar la versión ENVIADA (snapshot) para conservarla aunque luego se
        # ajuste en concertación. Import local para evitar dependencia circular.
        from app.services.nota_items_service import NotaItemsService
        NotaItemsService(self.db).guardar_snapshot_enviado(id_nt)
        self.nts.bitacora(id_nt, usuario, "ENVIO_REVISION")
        auditoria_service.registrar(self.db, usuario, "notas_tecnicas", id_nt, "ENVIAR_CONCERTACION",
                                    despues={"codigo_nt": nt["codigo_nt"], "estado": "REVISION_PSS"})
        self.db.commit()
        return {"codigo_nt": nt["codigo_nt"], "estado": "REVISION_PSS"}

    # ── Acciones de la bandeja de Concertación ──
    def devolver(self, id_nt: int, observaciones: str, usuario: int) -> dict:
        """DEVUELVE la NT a Notas Técnicas con observaciones obligatorias.
        Queda en estado DEVUELTA y vuelve a ser editable."""
        nt = self._nt(id_nt)
        if not (observaciones or "").strip():
            raise ErrorNegocio("Las observaciones de la devolución son obligatorias.", 422)
        if nt["estado"] not in ("REVISION_PSS", "CONCERTADA"):
            raise ErrorNegocio(f"La NT en estado {nt['estado']} no se puede devolver.", 409)
        self.nts.cambiar_estado(id_nt, "DEVUELTA")
        self.nts.bitacora(id_nt, usuario, "DEVOLUCION", observaciones.strip())
        auditoria_service.registrar(self.db, usuario, "notas_tecnicas", id_nt, "DEVOLVER",
                                    despues={"codigo_nt": nt["codigo_nt"], "estado": "DEVUELTA",
                                             "observaciones": observaciones.strip()})
        self.db.commit()
        return {"codigo_nt": nt["codigo_nt"], "estado": "DEVUELTA"}

    def asignar_contrato(self, id_nt: int, numero: str | None, usuario: int) -> dict:
        """APRUEBA la NT (estado CONTRATO_ASIGNADO) y MARCA su población como
        asignada (user_asignado = codigo_nt) para que no se use en otra NT."""
        nt = self._nt(id_nt)
        if nt["estado"] not in ("REVISION_PSS", "CONCERTADA"):
            raise ErrorNegocio(f"La NT en estado {nt['estado']} no admite asignar contrato.", 409)
        if numero and numero.strip():
            self.nts.set_numero_contrato(id_nt, numero.strip())
        self.nts.cambiar_estado(id_nt, "CONTRATO_ASIGNADO", fecha_concertacion=True)
        marcados = self.pob.marcar_asignados(nt["codigo_nt"], id_nt)
        self.nts.bitacora(id_nt, usuario, "CONTRATO_ASIGNADO",
                          f"Contrato {numero.strip()}" if (numero and numero.strip()) else None)
        auditoria_service.registrar(self.db, usuario, "base_pob_suceptible", id_nt, "ASIGNAR_CONTRATO",
                                    despues={"codigo_nt": nt["codigo_nt"], "estado": "CONTRATO_ASIGNADO",
                                             "numero_contrato": (numero or "").strip() or None,
                                             "registros_marcados": marcados})
        self.db.commit()
        return {"codigo_nt": nt["codigo_nt"], "estado": "CONTRATO_ASIGNADO",
                "poblacion_marcada": marcados, "numero_contrato": (numero or "").strip() or None}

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
    # Mapa del filtro de la bandeja → estados reales de la NT
    _FILTRO_ESTADOS = {
        "pendientes": ["REVISION_PSS", "CONCERTADA"],
        "devueltas": ["DEVUELTA"],
        "aprobadas": ["CONTRATO_ASIGNADO"],
    }
    _TODOS = ["REVISION_PSS", "CONCERTADA", "DEVUELTA", "CONTRATO_ASIGNADO"]

    def listar_concertacion(self, filtros: dict | None = None) -> list[dict]:
        """Bandeja de concertación (EPS) con filtros opcionales por estado y fechas.
        estado: pendientes | devueltas | aprobadas | todos (por defecto, todos)."""
        filtros = filtros or {}
        estado = (filtros.get("estado") or "todos").lower()
        estados = self._FILTRO_ESTADOS.get(estado, self._TODOS)
        return self.nts.bandeja_concertacion(estados, filtros.get("desde"), filtros.get("hasta"))

    def listar_ips(self, cod_hab: str) -> list[dict]:
        """NTs enviadas a un prestador IPS (estado ENVIADO_IPS)."""
        return self.nts.listar_por_estados_y_prestador(["ENVIADO_IPS", "EN_EVALUACION"], cod_hab)
