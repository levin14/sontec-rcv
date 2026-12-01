"""Lógica de negocio del flujo de concertación de la NT-RCV.

Las transiciones de estado siguen el CICLO DE VIDA definido en app/core/ciclo_nt.py:
  ① Proyección → (enviar_a_concertacion) → ② Concertación
  ② REVISION_PSS «Concertación» → (devolver) → DEVUELTA (vuelve a ①)
  ② REVISION_PSS «Concertación» → (asignar_contrato) → CONCERTADA «Concertada»
  ② CONCERTADA → (enviar_a_evaluacion) → ③ EN_EVALUACION
(«Contratada» / CONTRATO_ASIGNADO se unificó con «Concertada»: migración 26.)

Cada acción valida el estado actual (no se saltan etapas), registra bitácora
(nt_concertacion) y auditoría con estado anterior → nuevo, y está acotada a la NT indicada.
"""
from datetime import date

from sqlalchemy.orm import Session

from app.core import ciclo_nt
from app.core.responses import ErrorNegocio
from app.repositories.nota_items_repository import NotaItemsRepository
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
        """① → ②: desde En proyección o Devuelta (reenvío tras corregir)."""
        nt = self._nt(id_nt)
        ciclo_nt.validar_transicion(nt, "enviar_concertacion")   # antes de tocar nada
        # Guardar la versión ENVIADA (snapshot) para conservarla aunque luego se
        # ajuste en concertación. Import local para evitar dependencia circular.
        from app.services.nota_items_service import NotaItemsService
        NotaItemsService(self.db).guardar_snapshot_enviado(id_nt)
        estado = ciclo_nt.transicionar(self.db, self.nts, nt, "enviar_concertacion", usuario)
        self.nts.bitacora(id_nt, usuario, "ENVIO_REVISION")
        self.db.commit()
        return {"codigo_nt": nt["codigo_nt"], "estado": estado}

    # ── Acciones de la bandeja de Concertación ──
    def devolver(self, id_nt: int, observaciones: str, usuario: int) -> dict:
        """DEVUELVE la NT a Notas Técnicas con observaciones obligatorias.
        Queda en estado DEVUELTA y vuelve a ser editable."""
        nt = self._nt(id_nt)
        if not (observaciones or "").strip():
            raise ErrorNegocio("Las observaciones de la devolución son obligatorias.", 422)
        estado = ciclo_nt.transicionar(self.db, self.nts, nt, "devolver", usuario,
                                       detalle={"observaciones": observaciones.strip()})
        self.nts.bitacora(id_nt, usuario, "DEVOLUCION", observaciones.strip())
        self.db.commit()
        return {"codigo_nt": nt["codigo_nt"], "estado": estado}

    def asignar_contrato(self, id_nt: int, numero: str | None, usuario: int,
                         fecha_inicio: date | None = None, fecha_fin: date | None = None) -> dict:
        """APRUEBA la NT (queda «Concertada»: CONCERTADA), guarda número y VIGENCIA del
        contrato (fecha_inicio / fecha_fin) y MARCA su población como asignada
        (user_asignado = codigo_nt) para que no se use en otra NT."""
        nt = self._nt(id_nt)
        ciclo_nt.validar_transicion(nt, "asignar_contrato")
        # Vigencia del contrato: ambas fechas obligatorias y fin >= inicio
        if not fecha_inicio or not fecha_fin:
            raise ErrorNegocio("La fecha de inicio y la fecha de fin del contrato son obligatorias.", 422)
        if fecha_fin < fecha_inicio:
            raise ErrorNegocio("La fecha fin del contrato no puede ser anterior a la fecha inicio.", 422)

        numero = (numero or "").strip() or None
        self.nts.set_datos_contrato(id_nt, numero, fecha_inicio, fecha_fin)
        # Desde que «Guardar Nota Técnica» reserva la población, aquí ya viene marcada; esto
        # solo completa las NT guardadas antes de ese cambio (marca las que sigan pendientes).
        marcados = self.pob.marcar_asignados(nt["codigo_nt"], id_nt)
        estado = ciclo_nt.transicionar(self.db, self.nts, nt, "asignar_contrato", usuario, fecha_concertacion=True,
                                       detalle={"numero_contrato": numero, "fecha_inicio": fecha_inicio.isoformat(),
                                                "fecha_fin": fecha_fin.isoformat(), "registros_marcados": marcados})
        vigencia = f"Vigencia {fecha_inicio.isoformat()} a {fecha_fin.isoformat()}"
        # Bitácora: «CONTRATO_ASIGNADO» es el TIPO DE ACCIÓN (se asignó el contrato), no un estado;
        # el estado de la NT queda en CONCERTADA.
        self.nts.bitacora(id_nt, usuario, "CONTRATO_ASIGNADO",
                          f"Contrato {numero} · {vigencia}" if numero else vigencia)
        self.db.commit()
        return {"codigo_nt": nt["codigo_nt"], "estado": estado,
                "poblacion_marcada": self.pob.contar_asignados(nt["codigo_nt"]), "numero_contrato": numero,
                "fecha_inicio": fecha_inicio.isoformat(), "fecha_fin": fecha_fin.isoformat()}

    # Fases de atención admitidas (mismas opciones del formulario de la NT)
    FASES = ("Tratamiento", "Promoción", "Prevención", "Diagnóstico", "Rehabilitación")

    def guardar_ajustes(self, id_nt: int, periodo_meses: int, fase_atencion: str | None,
                        usuario: int) -> dict:
        """Guarda los ajustes que Contrataciones hace a la NT en Concertación:
        período (meses a contratar) y fase de atención; recalcula el valor de la
        NT para ese período. Solo afecta a la NT indicada y solo mientras está
        pendiente (con contrato asignado ya no se modifica)."""
        nt = self._nt(id_nt)
        ciclo_nt.exigir_etapa(nt, ciclo_nt.CONCERTACION, "guardar ajustes de concertación")
        if not isinstance(periodo_meses, int) or not 1 <= periodo_meses <= 12:
            raise ErrorNegocio("El período debe estar entre 1 y 12 meses.", 422)
        fase = (fase_atencion or "").strip() or None
        if fase and fase not in self.FASES:
            raise ErrorNegocio("Fase de atención no válida.", 422)

        antes = self.nts.datos_ajuste(id_nt)
        if antes is None:
            raise ErrorNegocio("La NT no tiene datos básicos para ajustar.", 404)
        self.nts.guardar_ajustes(id_nt, periodo_meses, fase)
        # Recalcula servicios y valor de la NT para el nuevo período (función única de cálculo)
        valor = NotaItemsRepository(self.db).recalcular_totales(id_nt)["valor_total"]
        self.nts.bitacora(id_nt, usuario, "AJUSTE_REALIZADO",
                          f"Período {periodo_meses} mes(es)" + (f" · Fase {fase}" if fase else ""))
        despues = {"periodo_meses": periodo_meses, "fase_atencion": fase or antes.get("fase_atencion"),
                   "valor_nota_tecnica": valor}
        auditoria_service.registrar(self.db, usuario, "nt_cv_datos_basicos", id_nt, "AJUSTE_CONCERTACION",
                                    antes={k: antes.get(k) for k in despues}, despues=despues)
        self.db.commit()
        return {"codigo_nt": nt["codigo_nt"], **despues}

    # (Se eliminó concertar(): pasaba a CONCERTADA sin contrato. Desde la unificación,
    #  «Concertada» solo se alcanza al ASIGNAR CONTRATO.)

    def enviar_a_evaluacion(self, id_nt: int, usuario: int) -> dict:
        """② → ③: una NT «Concertada» (con contrato) pasa a Evaluación NT (queda «En evaluación»).
        Desde aquí Concertación ya no la modifica; la evalúa el rol Seguimiento.
        Requiere N.º de contrato: «Asignar contrato» admite dejarlo vacío, pero sin él la NT no puede
        evaluarse (los RIPS se concilian por número de contrato). La transición queda en auditoria_log."""
        nt = self._nt(id_nt)
        ciclo_nt.validar_transicion(nt, "enviar_evaluacion")      # primero: que esté «Concertada»
        if not self.nts.numero_contrato(id_nt):
            raise ErrorNegocio(f"La NT {nt['codigo_nt']} no tiene N.º de contrato asignado: primero asigne "
                               "el contrato y luego pásela a Evaluación.", 422)
        estado = ciclo_nt.transicionar(self.db, self.nts, nt, "enviar_evaluacion", usuario)
        self.nts.bitacora(id_nt, usuario, "ENVIO_EVALUACION")
        self.db.commit()
        return {"codigo_nt": nt["codigo_nt"], "estado": estado}

    def guardar_contrato(self, id_nt: int, numero: str, usuario: int) -> dict:
        """Guarda el número de contrato y MARCA la población de esta NT como
        asignada (user_asignado = codigo_nt), para que no se reutilice en otra NT."""
        nt = self._nt(id_nt)
        if not numero.strip():
            raise ErrorNegocio("El número de contrato es obligatorio.", 422)
        # Solo en la etapa de Concertación (antes también admitía EN_EVALUACION: saltaba el ciclo)
        ciclo_nt.exigir_etapa(nt, ciclo_nt.CONCERTACION, "registrar el contrato")

        self.nts.set_numero_contrato(id_nt, numero.strip())
        # Desde que «Guardar Nota Técnica» reserva la población, aquí ya viene marcada; esto
        # solo completa las NT guardadas antes de ese cambio (marca las que sigan pendientes).
        marcados = self.pob.marcar_asignados(nt["codigo_nt"], id_nt)

        self.nts.bitacora(id_nt, usuario, "AJUSTE_REALIZADO", f"Contrato {numero.strip()}")
        auditoria_service.registrar(self.db, usuario, "base_pob_suceptible", id_nt, "ASIGNAR_POBLACION",
                                    despues={"codigo_nt": nt["codigo_nt"], "numero_contrato": numero.strip(),
                                             "registros_marcados": marcados})
        self.db.commit()
        return {"codigo_nt": nt["codigo_nt"], "numero_contrato": numero.strip(),
                "poblacion_marcada": self.pob.contar_asignados(nt["codigo_nt"])}

    # (Se eliminó enviar_a_ips(): flujo IPS anterior que salía desde CONCERTADA. Con el estado
    #  unificado, «Concertada» es la NT contratada y debe pasar a Evaluación NT, no saltarla.)

    # ── Listados ──
    # Estados de la bandeja = subconjunto de la LISTA CANÓNICA (ciclo_nt.ESTADOS_FILTRO):
    # todo el ciclo menos «En proyección» (esas NT aún no llegan a Concertación).
    _TODOS = list(ciclo_nt.ESTADOS_FILTRO["concertacion"])
    # Grupos ANTERIORES (pestañas Pendientes / Devueltas / Contratadas). La pantalla ya no los usa:
    # envía el estado real; se conservan solo por compatibilidad con otros clientes del endpoint.
    _GRUPOS_ANTERIORES = {
        "pendientes": ["REVISION_PSS"],          # «Concertada» ya no es pendiente: tiene contrato
        "devueltas": ["DEVUELTA"],
        "aprobadas": ["CONCERTADA", "EN_EVALUACION", "EVALUADA"],
    }

    def listar_concertacion(self, filtros: dict | None = None) -> list[dict]:
        """Bandeja de concertación (EPS) con filtros opcionales: estado, código, año,
        departamento, municipio y fechas.
        estado: valor REAL de la NT de la lista canónica (p. ej. REVISION_PSS, DEVUELTA,
        CONCERTADA…); vacío o «todos» = todos los estados de la bandeja."""
        filtros = filtros or {}
        estado = (filtros.get("estado") or "").strip()
        if not estado or estado.lower() == "todos":
            estados = self._TODOS
        elif estado.lower() in self._GRUPOS_ANTERIORES:
            estados = self._GRUPOS_ANTERIORES[estado.lower()]
        else:
            estados = [ciclo_nt.estado_filtro(estado, "concertacion")]   # 422 si no es válido
        return self.nts.bandeja_concertacion(estados, filtros.get("desde"), filtros.get("hasta"),
                                             filtros.get("codigo"), filtros.get("anio"),
                                             filtros.get("depto"), filtros.get("mun"))

    def listar_ips(self, cod_hab: str) -> list[dict]:
        """NTs enviadas a un prestador IPS (estado ENVIADO_IPS)."""
        return self.nts.listar_por_estados_y_prestador(["ENVIADO_IPS", "EN_EVALUACION"], cod_hab)
