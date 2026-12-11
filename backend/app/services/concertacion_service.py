"""Lógica de negocio del flujo de concertación de la NT-RCCVM.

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

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core import ciclo_nt
from app.core.responses import ErrorNegocio
from app.repositories.nota_items_repository import NotaItemsRepository
from app.repositories.nota_tecnica_repository import NotaTecnicaRepository
from app.repositories.poblacion_repository import PoblacionRepository
from app.services import auditoria_service
from app.services.calculo_servicio import periodo_contrato
from app.services.zona import ZONA_TODAS, zona_de_nt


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

    def resumen_envio(self, id_nt: int) -> dict:
        """Detalle de la NT para el MODAL de confirmación «Enviar a concertación» (Notas Técnicas
        RCV). Solo lectura. `puede_enviar` / `motivo` usan la MISMA validación del ciclo de vida que
        el envío real (el backend vuelve a validarla al confirmar)."""
        nt = self.nts.por_id_detalle(id_nt)
        if not nt:
            raise ErrorNegocio(f"Nota técnica #{id_nt} no encontrada.", 404)
        try:
            ciclo_nt.validar_transicion(nt, "enviar_concertacion")
            puede, motivo = True, ""
        except ErrorNegocio as e:
            puede, motivo = False, e.message
        b = nt.get("datos_basicos") or {}
        # Conteos VIGENTES y EXCLUIDOS en Concertación (también lo usa el modal «Contrato»). En
        # Proyección no hay exclusiones (al devolver se restauran), así que ahí excluidos = 0.
        n_svc, x_svc = self.db.execute(text(
            "SELECT COUNT(*) FILTER (WHERE NOT excluido_concertacion), COUNT(*) FILTER (WHERE excluido_concertacion) "
            "FROM nt_cv_servicios_nt WHERE id_nota_tecnica = :i"), {"i": id_nt}).one()
        n_med, x_med = self.db.execute(text(
            "SELECT COUNT(*) FILTER (WHERE NOT excluido_concertacion), COUNT(*) FILTER (WHERE excluido_concertacion) "
            "FROM nt_cv_medicamentos_nt WHERE id_nota_tecnica = :i"), {"i": id_nt}).one()
        svc, med = int(nt.get("valor_total_servicios") or 0), int(nt.get("valor_total_medicamentos") or 0)
        # Ítems vigentes SIN TARIFA (valor / costo unitario 0): el modal lo advierte, pero no bloquea el envío
        sin_svc = self.db.execute(text(
            "SELECT COUNT(*) FROM nt_cv_servicios_nt WHERE id_nota_tecnica = :i AND NOT excluido_concertacion "
            "AND COALESCE(tarifa, 0) = 0"), {"i": id_nt}).scalar()
        sin_med = self.db.execute(text(
            "SELECT COUNT(*) FROM nt_cv_medicamentos_nt WHERE id_nota_tecnica = :i AND NOT excluido_concertacion "
            "AND COALESCE(costo_unitario, 0) = 0"), {"i": id_nt}).scalar()
        return {
            "id": id_nt, "codigo_nt": nt["codigo_nt"],
            "servicios_sin_tarifa": int(sin_svc or 0), "medicamentos_sin_tarifa": int(sin_med or 0),
            "estado": nt["estado"], "estado_destino": "REVISION_PSS",
            "puede_enviar": puede, "motivo": motivo,
            "prestador": nt.get("razon_social"), "codigo_habilitacion": nt.get("codigo_habilitacion"),
            "nit": nt.get("nit"), "departamento": nt.get("pss_departamento"), "municipio": nt.get("pss_municipio"),
            "regimen": b.get("regimen"), "modalidad_pago": b.get("modalidad_pago"),
            "zona": zona_de_nt(b) or ZONA_TODAS, "periodo_meses": b.get("periodo_meses"),
            "fase_atencion": b.get("fase_atencion"),
            "pob_total": int(b.get("pob_total") or 0), "pob_susceptible": int(b.get("pob_susceptible") or 0),
            "pob_objeto": int(b.get("pob_objeto") or 0),
            "poblacion_asignada": self.pob.contar_asignados(nt["codigo_nt"]),
            "servicios": int(n_svc or 0), "medicamentos": int(n_med or 0),
            "servicios_excluidos": int(x_svc or 0), "medicamentos_excluidos": int(x_med or 0),
            "valor_total_servicios": svc, "valor_total_medicamentos": med, "valor_total": svc + med,
            "created_at": nt.get("created_at"),
            "poblacion_pat_estadio": self._poblacion_pat_estadio(id_nt),
        }

    # Orden fijo del desglose del modal (patologías del catálogo y estadios de ERC)
    PATOLOGIAS_DESGLOSE = ("DM", "HTA", "MIXTO")
    ESTADIOS_DESGLOSE = ("1", "2", "3A", "3B", "4", "5", "SIN ESTADIO")

    def _poblacion_pat_estadio(self, id_nt: int) -> dict:
        """Población de la NT (nt_cv_base_susceptible) por PATOLOGÍA × ESTADIO, para el modal de envío.
        'MIXTOS' cuenta como MIXTO y el estadio vacío / 'NA' como SIN ESTADIO. Un estadio fuera de la
        lista se agrega como columna propia (no se pierde ningún registro)."""
        filas = self.db.execute(text("""
            SELECT CASE WHEN UPPER(TRIM(patologia)) IN ('MIXTO','MIXTOS') THEN 'MIXTO'
                        ELSE UPPER(TRIM(patologia)) END AS pat,
                   CASE WHEN COALESCE(TRIM(estadio), '') IN ('', 'NA') THEN 'SIN ESTADIO'
                        ELSE UPPER(TRIM(estadio)) END AS est,
                   COUNT(*) AS n
            FROM nt_cv_base_susceptible WHERE id_nota_tecnica = :i GROUP BY 1, 2"""), {"i": id_nt}).all()
        pats = list(self.PATOLOGIAS_DESGLOSE) + sorted({f.pat for f in filas if f.pat not in self.PATOLOGIAS_DESGLOSE})
        ests = list(self.ESTADIOS_DESGLOSE) + sorted({f.est for f in filas if f.est not in self.ESTADIOS_DESGLOSE})
        conteos = {p: {e: 0 for e in ests} for p in pats}
        for f in filas:
            conteos[f.pat][f.est] += int(f.n)
        return {
            "patologias": pats, "estadios": ests, "conteos": conteos,
            "total_patologia": {p: sum(conteos[p].values()) for p in pats},
            "total_estadio": {e: sum(conteos[p][e] for p in pats) for e in ests},
            "total": sum(int(f.n) for f in filas),
        }

    def enviar_a_concertacion(self, id_nt: int, usuario: int) -> dict:
        """① → ②: desde En proyección o Devuelta (reenvío tras corregir)."""
        nt = self._nt(id_nt)
        ciclo_nt.validar_transicion(nt, "enviar_concertacion")   # antes de tocar nada
        # Guardar la versión ENVIADA (snapshot) para conservarla aunque luego se
        # ajuste en concertación. Import local para evitar dependencia circular.
        from app.services.nota_items_service import NotaItemsService
        NotaItemsService(self.db).guardar_snapshot_enviado(id_nt)
        # Versión enviada en las filas: tarifas y período (lo que se restaura si se devuelve)
        NotaItemsRepository(self.db).guardar_version_enviada(id_nt)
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
        ciclo_nt.validar_transicion(nt, "devolver")   # antes de tocar nada
        # La NT vuelve a Proyección EXACTAMENTE como se envió: sin las exclusiones de Concertación y
        # con las tarifas y el período enviados (ej.: 564 servicios enviados, 10 excluidos → 564)
        items = NotaItemsRepository(self.db)
        restaurado = items.restaurar_version_enviada(id_nt)
        restaurado["valor_total"] = items.recalcular_totales(id_nt)["valor_total"]
        estado = ciclo_nt.transicionar(self.db, self.nts, nt, "devolver", usuario,
                                       detalle={"observaciones": observaciones.strip()})
        self.nts.bitacora(id_nt, usuario, "DEVOLUCION", observaciones.strip())
        auditoria_service.registrar(self.db, usuario, "notas_tecnicas", id_nt, "RESTAURAR_AL_DEVOLVER",
                                    despues={"codigo_nt": nt["codigo_nt"], **restaurado})
        self.db.commit()
        return {"codigo_nt": nt["codigo_nt"], "estado": estado, "restaurado": restaurado}

    def asignar_contrato(self, id_nt: int, numero: str | None, usuario: int,
                         fecha_inicio: date | None = None, fecha_fin: date | None = None) -> dict:
        """APRUEBA la NT (queda «Concertada»: CONCERTADA), guarda número y VIGENCIA del
        contrato (fecha_inicio / fecha_fin) y MARCA su población como asignada
        (user_asignado = codigo_nt) para que no se use en otra NT.
        PERIODO de la NT = DATEDIF(fecha inicio; fecha fin + 1; "M") (Plantilla 2027 V2): se guarda en
        periodo_meses y el VALOR CONTRATADO se recalcula con ese período (debe ser de al menos 1 mes)."""
        nt = self._nt(id_nt)
        ciclo_nt.validar_transicion(nt, "asignar_contrato")
        # Vigencia del contrato: ambas fechas obligatorias y fin >= inicio
        if not fecha_inicio or not fecha_fin:
            raise ErrorNegocio("La fecha de inicio y la fecha de fin del contrato son obligatorias.", 422)
        if fecha_fin < fecha_inicio:
            raise ErrorNegocio("La fecha fin del contrato no puede ser anterior a la fecha inicio.", 422)
        periodo = periodo_contrato(fecha_inicio, fecha_fin)
        if periodo < 1:
            raise ErrorNegocio("La vigencia del contrato debe ser de al menos un mes completo "
                               "(PERIODO = DATEDIF(inicio; fin + 1; \"M\") > 0).", 422)

        numero = (numero or "").strip() or None
        items = NotaItemsRepository(self.db)
        periodo_antes = items.periodo_nt(id_nt)
        self.nts.set_datos_contrato(id_nt, numero, fecha_inicio, fecha_fin, periodo)
        totales = items.recalcular_totales(id_nt)       # VALOR CONTRATADO con el PERIODO del contrato
        # Desde que «Guardar Nota Técnica» reserva la población, aquí ya viene marcada; esto
        # solo completa las NT guardadas antes de ese cambio (marca las que sigan pendientes).
        marcados = self.pob.marcar_asignados(nt["codigo_nt"], id_nt)
        estado = ciclo_nt.transicionar(self.db, self.nts, nt, "asignar_contrato", usuario, fecha_concertacion=True,
                                       detalle={"numero_contrato": numero, "fecha_inicio": fecha_inicio.isoformat(),
                                                "fecha_fin": fecha_fin.isoformat(), "registros_marcados": marcados})
        vigencia = f"Vigencia {fecha_inicio.isoformat()} a {fecha_fin.isoformat()} ({periodo} meses)"
        if periodo != periodo_antes:
            vigencia += f" · período ajustado de {periodo_antes} a {periodo} meses"
        # Bitácora: «CONTRATO_ASIGNADO» es el TIPO DE ACCIÓN (se asignó el contrato), no un estado;
        # el estado de la NT queda en CONCERTADA.
        self.nts.bitacora(id_nt, usuario, "CONTRATO_ASIGNADO",
                          f"Contrato {numero} · {vigencia}" if numero else vigencia)
        self.db.commit()
        return {"codigo_nt": nt["codigo_nt"], "estado": estado,
                "poblacion_marcada": self.pob.contar_asignados(nt["codigo_nt"]), "numero_contrato": numero,
                "fecha_inicio": fecha_inicio.isoformat(), "fecha_fin": fecha_fin.isoformat(),
                "periodo_meses": periodo, "valor_total": totales["valor_total"]}

    # Fases de atención admitidas (mismas opciones del formulario de la NT)
    FASES = ("Tratamiento", "Promoción", "Prevención", "Diagnóstico", "Rehabilitación")

    def guardar_ajustes(self, id_nt: int, periodo_meses: int, fase_atencion: str | None,
                        usuario: int, excluir: dict | None = None, restaurar: dict | None = None) -> dict:
        """Guarda los ajustes que Contrataciones hace a la NT en Concertación: período (meses a
        contratar), fase de atención y las EXCLUSIONES de servicios / medicamentos (excluir y
        restaurar: {"svc": [ids], "med": [ids]}). Recalcula el valor de la NT (sin las filas
        excluidas). Todo en UNA transacción, solo sobre la NT indicada y solo en Concertación.

        Las exclusiones son LOCALES a Concertación: la fila se MARCA (no se borra), así la versión
        de Proyección queda intacta y se restaura completa si la NT se devuelve."""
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
        items = NotaItemsRepository(self.db)
        excluir = {k: sorted({int(i) for i in (excluir or {}).get(k) or []}) for k in ("svc", "med")}
        restaurar = {k: sorted({int(i) for i in (restaurar or {}).get(k) or []}) for k in ("svc", "med")}
        # Validación previa (todo o nada): cada fila debe ser de ESTA NT
        en_nt = {"svc": items.servicio_en_nt, "med": items.medicamento_en_nt}
        ajenos = [f"{'servicio' if k == 'svc' else 'medicamento'} #{i}"
                  for k in ("svc", "med") for i in excluir[k] + restaurar[k] if not en_nt[k](id_nt, i)]
        if ajenos:
            raise ErrorNegocio(f"No pertenecen a la NT {nt['codigo_nt']}: {', '.join(ajenos)}. "
                               "No se guardó ningún cambio.", 404)

        self.nts.guardar_ajustes(id_nt, periodo_meses, fase)
        cambios = {}
        for k in ("svc", "med"):
            cambios[f"excluidos_{k}"] = items.marcar_excluidos(id_nt, k, excluir[k], True, usuario)
            cambios[f"restaurados_{k}"] = items.marcar_excluidos(id_nt, k, restaurar[k], False, usuario)
        # Recalcula servicios y valor de la NT para el nuevo período y SIN las filas excluidas
        valor = items.recalcular_totales(id_nt)["valor_total"]
        detalle = f"Período {periodo_meses} mes(es)" + (f" · Fase {fase}" if fase else "")
        if any(cambios.values()):
            detalle += (f" · Excluidos: {cambios['excluidos_svc']} servicio(s), {cambios['excluidos_med']} medicamento(s)"
                        f" · Restaurados: {cambios['restaurados_svc']} servicio(s), {cambios['restaurados_med']} medicamento(s)")
        self.nts.bitacora(id_nt, usuario, "AJUSTE_REALIZADO", detalle)
        despues = {"periodo_meses": periodo_meses, "fase_atencion": fase or antes.get("fase_atencion"),
                   "valor_nota_tecnica": valor}
        auditoria_service.registrar(self.db, usuario, "nt_cv_datos_basicos", id_nt, "AJUSTE_CONCERTACION",
                                    antes={k: antes.get(k) for k in despues}, despues=despues)
        if any(cambios.values()):
            auditoria_service.registrar(
                self.db, usuario, "notas_tecnicas", id_nt, "EXCLUSION_CONCERTACION",
                despues={"codigo_nt": nt["codigo_nt"], "excluir": excluir, "restaurar": restaurar, **cambios})
        self.db.commit()
        return {"codigo_nt": nt["codigo_nt"], **despues, **cambios}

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
