"""Ciclo de vida de la Nota Técnica (fuente única de estados, etapas y transiciones).

  ① Proyección (Nueva NT RCV)   EN_CREACION ─┐
                                 DEVUELTA ────┴─ enviar_concertacion ─→ REVISION_PSS
  ② Concertación                 REVISION_PSS («Concertación») ─ devolver ─→ DEVUELTA (vuelve a ①)
                                 REVISION_PSS ─ asignar_contrato ─→ CONCERTADA («Concertada»)
                                 CONCERTADA ─ enviar_evaluacion ─→ EN_EVALUACION
  ③ Evaluación NT                EN_EVALUACION ─ finalizar_evaluacion ─→ EVALUADA

«Concertada» y «Contratada» eran el mismo estado: desde la migración 26 solo existe
CONCERTADA (contrato asignado). El antiguo CONTRATO_ASIGNADO solo aparece en el historial.

Reglas:
  · La NT no salta etapas: solo se aplican las transiciones de esta tabla (otra → 409).
  · Cada etapa solo modifica la NT mientras está en sus estados (exigir_etapa); al avanzar,
    la etapa anterior queda bloqueada para edición.
  · Toda transición afecta SOLO a la NT indicada (UPDATE … WHERE id = :id) y queda en
    auditoria_log con el estado anterior y el nuevo, el usuario y la fecha.
ENVIADO_IPS, LIQUIDADA y ANULADA quedan fuera del ciclo (flujo IPS anterior / cierres).
"""
from app.core.responses import ErrorNegocio
from app.services import auditoria_service

# ── Etapas del ciclo ──
PROYECCION, CONCERTACION, EVALUACION, SEGUIMIENTO = "PROYECCION", "CONCERTACION", "EVALUACION", "SEGUIMIENTO"
ETAPAS = {
    PROYECCION: {"orden": 1, "nombre": "Proyección", "modulo": "Nueva Nota Técnica RCV"},
    CONCERTACION: {"orden": 2, "nombre": "Concertación", "modulo": "Concertación"},
    EVALUACION: {"orden": 3, "nombre": "Evaluación", "modulo": "Evaluación NT"},
    # ④ Etapa del módulo Seguimiento NT (en construcción): aún sin estados ni transiciones
    SEGUIMIENTO: {"orden": 4, "nombre": "Seguimiento", "modulo": "Seguimiento NT"},
}

# ── Estados: etapa a la que pertenecen y etiqueta visible ──
ESTADOS = {
    "EN_CREACION": {"etapa": PROYECCION, "etiqueta": "En proyección"},
    "DEVUELTA": {"etapa": PROYECCION, "etiqueta": "Devuelta"},
    "REVISION_PSS": {"etapa": CONCERTACION, "etiqueta": "Concertación"},   # antes «Enviada a concertación»
    "CONCERTADA": {"etapa": CONCERTACION, "etiqueta": "Concertada"},       # contrato asignado (antes también «Contratada»)
    "EN_EVALUACION": {"etapa": EVALUACION, "etiqueta": "En evaluación"},
    "EVALUADA": {"etapa": EVALUACION, "etiqueta": "Evaluada"},
}

# ── LISTA CANÓNICA de estados para los FILTROS (fuente única; en el orden del ciclo) ──
# Son los valores reales de notas_tecnicas.estado. ENVIADO_IPS, LIQUIDADA y ANULADA quedan
# fuera (flujo anterior / cierres: ninguna NT del ciclo los usa). El frontend tiene la misma
# lista en utils/cicloNT.js (ESTADOS_CICLO) y cada módulo muestra un subconjunto de ella.
ESTADOS_CICLO = tuple(ESTADOS)
ESTADOS_FILTRO = {
    "notas": ESTADOS_CICLO,                                              # Notas Técnicas RCV
    "concertacion": tuple(e for e in ESTADOS_CICLO if e != "EN_CREACION"),  # bandeja (no llegan en proyección)
    "evaluacion": ("EN_EVALUACION",),                                    # Evaluación NT (solo pendientes)
    "nt_evaluadas": ("EVALUADA",),                                       # NT Evaluadas (solo consulta)
    "seguimiento": ESTADOS_CICLO,                                        # Seguimiento NT
}


def estado_filtro(estado: str | None, modulo: str) -> str | None:
    """Valida el parámetro `estado` de un filtro: None/'' = todos los estados; si no, debe ser
    un valor real de la lista canónica permitido en ese módulo (si no, 422 con un mensaje claro)."""
    if not estado or not estado.strip():
        return None
    valor = estado.strip().upper()
    permitidos = ESTADOS_FILTRO[modulo]
    if valor not in permitidos:
        raise ErrorNegocio(
            f"Estado «{estado}» no válido para este filtro. Use uno de: "
            f"{', '.join(f'{e} ({etiqueta(e)})' for e in permitidos)}.", 422)
    return valor


# Estados en los que cada etapa puede MODIFICAR la NT
EDITABLE_EN = {
    PROYECCION: ("EN_CREACION", "DEVUELTA"),            # servicios, medicamentos, población
    # Solo «Concertación» (REVISION_PSS): ajustes, tarifa por CUPS, devolver y asignar contrato.
    # «Concertada» ya tiene contrato: queda bloqueada (solo se envía a Evaluación NT).
    CONCERTACION: ("REVISION_PSS",),
    EVALUACION: ("EN_EVALUACION",),                     # evaluaciones trimestrales
}

# ── Transiciones permitidas: acción → (estados de origen, estado destino, acción de auditoría) ──
TRANSICIONES = {
    "enviar_concertacion": (("EN_CREACION", "DEVUELTA"), "REVISION_PSS", "ENVIAR_CONCERTACION"),
    "devolver": (("REVISION_PSS",), "DEVUELTA", "DEVOLVER"),
    # Asignar contrato = concertar: la NT queda «Concertada» (antes CONTRATO_ASIGNADO)
    "asignar_contrato": (("REVISION_PSS",), "CONCERTADA", "ASIGNAR_CONTRATO"),
    "enviar_evaluacion": (("CONCERTADA",), "EN_EVALUACION", "ENVIAR_EVALUACION"),
    "finalizar_evaluacion": (("EN_EVALUACION",), "EVALUADA", "FINALIZAR_EVALUACION"),
}
_NOMBRE_ACCION = {
    "enviar_concertacion": "enviar a Concertación", "devolver": "devolver",
    "asignar_contrato": "asignar contrato", "enviar_evaluacion": "enviar a evaluación",
    "finalizar_evaluacion": "finalizar la evaluación de",
}


def etiqueta(estado: str | None) -> str:
    return ESTADOS.get(estado or "", {}).get("etiqueta", estado or "—")


def etapa(estado: str | None) -> str | None:
    return ESTADOS.get(estado or "", {}).get("etapa")


def exigir_etapa(nt: dict, etapa_req: str, que: str) -> None:
    """Bloqueo por etapa: la acción `que` solo se permite mientras la NT está en un estado
    editable de `etapa_req`. Si ya avanzó (o aún no llega), responde 409 con un mensaje claro."""
    if nt["estado"] in EDITABLE_EN[etapa_req]:
        return
    actual = ETAPAS.get(etapa(nt["estado"]) or "", {}).get("nombre", "fuera del ciclo")
    raise ErrorNegocio(
        f"No se puede {que}: la NT {nt['codigo_nt']} está «{etiqueta(nt['estado'])}» (etapa {actual}). "
        f"Esta acción solo se permite en la etapa {ETAPAS[etapa_req]['nombre']} "
        f"({', '.join(etiqueta(e) for e in EDITABLE_EN[etapa_req])}).", 409)


def validar_transicion(nt: dict, accion: str) -> str:
    """Comprueba que la acción esté permitida desde el estado actual; devuelve el estado destino."""
    origenes, destino, _ = TRANSICIONES[accion]
    if nt["estado"] not in origenes:
        raise ErrorNegocio(
            f"No se puede {_NOMBRE_ACCION[accion]} la NT {nt['codigo_nt']}: está «{etiqueta(nt['estado'])}». "
            f"Solo se permite desde: {', '.join(etiqueta(e) for e in origenes)}.", 409)
    return destino


def transicionar(db, repo_nt, nt: dict, accion: str, usuario: int, detalle: dict | None = None,
                 fecha_concertacion: bool = False) -> str:
    """Aplica una transición del ciclo a UNA NT: valida el origen, cambia el estado
    (solo esa NT) y registra en auditoria_log quién, cuándo y de qué estado a cuál.
    No hace commit: lo hace el servicio que llama, junto con el resto de cambios."""
    destino = validar_transicion(nt, accion)
    repo_nt.cambiar_estado(nt["id"], destino, fecha_concertacion=fecha_concertacion)
    auditoria_service.registrar(
        db, usuario, "notas_tecnicas", nt["id"], TRANSICIONES[accion][2],
        antes={"estado": nt["estado"], "etapa": etapa(nt["estado"])},
        despues={"codigo_nt": nt["codigo_nt"], "estado": destino, "etapa": etapa(destino), **(detalle or {})})
    return destino
