"""Módulo «Seguimiento NT»: LÍNEA DE TIEMPO del ciclo de vida de cada Nota Técnica.

Para una NT reconstruye, en orden, cada cambio de estado con su FECHA y el USUARIO
responsable, y calcula los días transcurridos (total, por hito y por etapa).

Fuentes (solo lectura; este módulo no modifica nada):
  · notas_tecnicas.created_at / created_by      → hito «Creada»
  · nt_concertacion (bitácora de Concertación)  → envíos, devoluciones (con motivo),
                                                  concertación, contrato y envío a evaluación
  · auditoria_log (tabla notas_tecnicas)        → transiciones del ciclo (ciclo_nt.transicionar),
                                                  incluida «Finalizar evaluación»
Ambas fuentes registran casi todas las transiciones; los eventos repetidos (mismo estado
destino con pocos segundos de diferencia) se unen en uno solo.

Hitos de la barra de avance (en el orden del ciclo de ciclo_nt.py):
  Creada → Concertación → Concertada → En evaluación → Evaluada
(«Concertada» = contrato asignado; el antiguo CONTRATO_ASIGNADO del historial se lee como CONCERTADA.)
Si Concertación DEVUELVE la NT, vuelve a Proyección: los hitos posteriores a «Creada»
quedan pendientes otra vez y se completan de nuevo cuando la NT se reenvía.
"""
from datetime import datetime, timedelta

from sqlalchemy import bindparam, text
from sqlalchemy.orm import Session

from app.core import ciclo_nt
from app.core.anio_nt import anio_valido, sql_anio_codigo
from app.core.responses import ErrorNegocio

# ── Hitos de la barra de avance ──
HITOS = [
    {"clave": "CREADA", "titulo": "Creada", "modulo": "Nueva Nota Técnica RCV"},
    # Títulos = etiquetas de la fuente única (ciclo_nt.ESTADOS)
    {"clave": "ENVIADA", "titulo": ciclo_nt.etiqueta("REVISION_PSS"), "modulo": "Concertación"},
    {"clave": "CONCERTADA", "titulo": ciclo_nt.etiqueta("CONCERTADA"), "modulo": "Concertación"},
    {"clave": "EVALUACION", "titulo": "En evaluación", "modulo": "Evaluación NT"},
    {"clave": "EVALUADA", "titulo": "Evaluada", "modulo": "Evaluación NT"},
]
# Estado de la NT → índice del hito al que corresponde
HITO_DE_ESTADO = {"EN_CREACION": 0, "DEVUELTA": 0, "REVISION_PSS": 1, "CONCERTADA": 2,
                  "EN_EVALUACION": 3, "EVALUADA": 4}
# Valores de estado que solo quedan en el HISTORIAL (antes de la unificación) → estado actual
_ESTADO_HISTORICO = {"CONTRATO_ASIGNADO": "CONCERTADA"}

# Bitácora de Concertación: tipo_accion → estado al que pasa la NT
# (AJUSTE_REALIZADO no cambia el estado: no es un hito). «CONTRATO_ASIGNADO» es la acción
# de asignar el contrato → la NT queda CONCERTADA; «CONCERTADA» es la acción anterior equivalente.
_BITACORA = {"ENVIO_REVISION": "REVISION_PSS", "DEVOLUCION": "DEVUELTA", "CONCERTADA": "CONCERTADA",
             "CONTRATO_ASIGNADO": "CONCERTADA", "ENVIO_EVALUACION": "EN_EVALUACION"}
# Acciones de auditoría que son transiciones del ciclo (+ CONCERTAR, ya eliminada, por el historial)
_ACCIONES_CICLO = tuple(t[2] for t in ciclo_nt.TRANSICIONES.values()) + ("CONCERTAR",)
# Nombre del evento en el historial, según el estado al que pasa la NT
_EVENTO = {"EN_CREACION": "NT creada", "REVISION_PSS": ciclo_nt.etiqueta("REVISION_PSS"),
           "DEVUELTA": "Devuelta a proyección", "CONCERTADA": ciclo_nt.etiqueta("CONCERTADA"),
           "EN_EVALUACION": "Enviada a evaluación", "EVALUADA": "Evaluación finalizada"}
_UNIR_SEGUNDOS = 5     # dos registros del mismo cambio con ≤ 5 s de diferencia = un solo evento


def _dias(desde: datetime, hasta: datetime) -> int:
    """Días calendario entre dos fechas (el mismo día = 0)."""
    return max((hasta.date() - desde.date()).days, 0)


class SeguimientoService:
    def __init__(self, db: Session):
        self.db = db

    # ─────────────── lectura de datos ───────────────
    def _notas(self, id_nt: int | None = None, anio: int | None = None) -> list[dict]:
        filtro = "WHERE nt.id = :id" if id_nt else "WHERE nt.estado IN :estados"
        params: dict = {}
        # Año de la NT = el de su código (NT-RCCVM-2027… → 2027); sin año = todos
        if not id_nt and anio_valido(anio):
            filtro += f" AND {sql_anio_codigo()} = :anio"; params["anio"] = anio_valido(anio)
        sql = text(f"""
            SELECT nt.id, nt.codigo_nt, nt.estado, nt.created_at, nt.created_by,
                   p.razon_social AS prestador, p.codigo_habilitacion, p.departamento, p.municipio,
                   db.numero_contrato, db.fecha_inicio, db.fecha_fin
            FROM notas_tecnicas nt
            JOIN prestadores p ON p.id = nt.id_prestador
            LEFT JOIN nt_cv_datos_basicos db ON db.id_nota_tecnica = nt.id
            {filtro}
            ORDER BY nt.created_at DESC""")
        if id_nt:
            return [dict(r._mapping) for r in self.db.execute(sql, {"id": id_nt})]
        sql = sql.bindparams(bindparam("estados", expanding=True))
        return [dict(r._mapping) for r in self.db.execute(sql, {"estados": list(HITO_DE_ESTADO), **params})]

    def _eventos(self, notas: list[dict]) -> dict[int, list[dict]]:
        """Eventos (cambios de estado) de cada NT, unidos de la bitácora y la auditoría."""
        if not notas:
            return {}
        ids = [n["id"] for n in notas]
        crudos: dict[int, list[dict]] = {i: [] for i in ids}

        bitacora = text("""
            SELECT id_nota_tecnica AS id_nt, tipo_accion, comentario, id_usuario, fecha_accion AS fecha
            FROM nt_concertacion WHERE id_nota_tecnica IN :ids""").bindparams(bindparam("ids", expanding=True))
        for r in self.db.execute(bitacora, {"ids": ids}).mappings():
            if r["tipo_accion"] in _BITACORA:
                crudos[r["id_nt"]].append({"fecha": r["fecha"], "estado": _BITACORA[r["tipo_accion"]],
                                           "usuario": r["id_usuario"], "comentario": r["comentario"]})

        auditoria = text("""
            SELECT id_registro AS id_nt, despues->>'estado' AS estado, id_usuario, created_at AS fecha
            FROM auditoria_log
            WHERE tabla = 'notas_tecnicas' AND id_registro IN :ids AND accion IN :acciones
        """).bindparams(bindparam("ids", expanding=True), bindparam("acciones", expanding=True))
        creada = {n["id"]: n["created_at"] for n in notas}
        for r in self.db.execute(auditoria, {"ids": ids, "acciones": list(_ACCIONES_CICLO)}).mappings():
            # Estado del historial anterior a la unificación (CONTRATO_ASIGNADO) → CONCERTADA
            estado = _ESTADO_HISTORICO.get(r["estado"], r["estado"])
            # Se ignoran registros anteriores a la creación (ids reutilizados de NT borradas)
            if estado in HITO_DE_ESTADO and r["fecha"] >= creada[r["id_nt"]] - timedelta(seconds=1):
                crudos[r["id_nt"]].append({"fecha": r["fecha"], "estado": estado,
                                           "usuario": r["id_usuario"], "comentario": None})

        salida = {}
        for id_nt, lista in crudos.items():
            lista.sort(key=lambda e: e["fecha"])
            unidos: list[dict] = []
            for e in lista:
                previo = next((u for u in reversed(unidos[-3:]) if u["estado"] == e["estado"]
                               and abs((e["fecha"] - u["fecha"]).total_seconds()) <= _UNIR_SEGUNDOS), None)
                if previo:   # mismo cambio registrado en las dos fuentes
                    previo["comentario"] = previo["comentario"] or e["comentario"]
                    previo["usuario"] = previo["usuario"] or e["usuario"]
                else:
                    unidos.append(dict(e))
            salida[id_nt] = unidos
        return salida

    def _usuarios(self, ids: set) -> dict[int, str]:
        ids = [i for i in ids if i]
        if not ids:
            return {}
        sql = text("""SELECT id, COALESCE(NULLIF(TRIM(CONCAT(nombre, ' ', apellido)), ''), nombre_usuario) AS n
                      FROM usuarios WHERE id IN :ids""").bindparams(bindparam("ids", expanding=True))
        return {r.id: r.n for r in self.db.execute(sql, {"ids": ids})}

    # ─────────────── cálculo de la línea de tiempo ───────────────
    def _linea(self, nt: dict, eventos: list[dict], nombres: dict[int, str], ahora: datetime) -> dict:
        historial = [{"fecha": nt["created_at"], "estado": "EN_CREACION",
                      "usuario": nt["created_by"], "comentario": None}] + eventos

        # Hitos alcanzados en el recorrido VIGENTE (una devolución reinicia los posteriores)
        alcanzado: dict[int, dict] = {}
        envios = devoluciones = 0
        primer_envio = next((e["fecha"] for e in historial if e["estado"] == "REVISION_PSS"), None)
        for e in historial:
            idx = HITO_DE_ESTADO[e["estado"]]
            if e["estado"] == "DEVUELTA":
                devoluciones += 1
                for k in [k for k in alcanzado if k >= 1]:
                    del alcanzado[k]
                continue
            if e["estado"] == "REVISION_PSS":
                envios += 1
            alcanzado[idx] = {"evento": e}

        terminado = nt["estado"] == "EVALUADA"
        actual = HITO_DE_ESTADO.get(nt["estado"])
        # Fecha en que entró al estado actual = último evento del historial
        entrada_actual = historial[-1]["fecha"]
        fin = alcanzado[4]["evento"]["fecha"] if terminado and 4 in alcanzado else ahora

        hitos = []
        for i, h in enumerate(HITOS):
            ev = alcanzado.get(i, {}).get("evento")
            if terminado or (actual is not None and i < actual):
                estado_hito = "completado"
            elif i == actual:
                estado_hito = "actual"
            else:
                estado_hito = "pendiente"
            # Días en el hito: hasta el siguiente hito alcanzado; el actual, hasta hoy
            siguiente = next((alcanzado[k]["evento"]["fecha"] for k in range(i + 1, len(HITOS)) if k in alcanzado), None)
            dias = None
            if ev and estado_hito == "completado" and siguiente:
                dias = _dias(ev["fecha"], siguiente)
            elif ev and estado_hito == "actual":
                dias = _dias(ev["fecha"], ahora)
            hitos.append({
                **h, "estado": estado_hito,
                "fecha": ev["fecha"] if ev else None,
                "usuario": nombres.get(ev["usuario"]) if ev else None,
                "comentario": ev["comentario"] if ev else None,
                "dias": dias,
                # Envíos a concertación (si hubo devoluciones se reenvía más de una vez)
                "intentos": envios if h["clave"] == "ENVIADA" and envios > 1 else None,
                "primera_fecha": primer_envio if h["clave"] == "ENVIADA" and envios > 1 else None,
            })
        # NT devuelta: el hito actual es «Creada», pero lo que corre es el tiempo desde la devolución
        if nt["estado"] == "DEVUELTA":
            hitos[0]["devuelta"] = {"fecha": entrada_actual, "usuario": nombres.get(historial[-1]["usuario"]),
                                    "motivo": historial[-1]["comentario"]}

        # Días por ETAPA (suma de todos los tramos, incluidas las idas y vueltas)
        por_etapa = {k: 0.0 for k in ("PROYECCION", "CONCERTACION", "EVALUACION")}
        for e, sig in zip(historial, historial[1:] + [None]):
            hasta = sig["fecha"] if sig else fin
            et = ciclo_nt.etapa(e["estado"])
            if et in por_etapa and not (terminado and e["estado"] == "EVALUADA"):
                por_etapa[et] += max((hasta - e["fecha"]).total_seconds(), 0) / 86400

        # Historial completo (con días desde el evento anterior)
        detalle = []
        for i, e in enumerate(historial):
            detalle.append({
                "fecha": e["fecha"], "estado": e["estado"], "evento": _EVENTO.get(e["estado"], e["estado"]),
                "etapa": ciclo_nt.ETAPAS.get(ciclo_nt.etapa(e["estado"]) or "", {}).get("nombre"),
                "usuario": nombres.get(e["usuario"]), "comentario": e["comentario"],
                "dias_desde_anterior": _dias(historial[i - 1]["fecha"], e["fecha"]) if i else None,
            })

        completados = sum(1 for h in hitos if h["estado"] == "completado")
        return {
            "nt": {k: nt[k] for k in ("id", "codigo_nt", "estado", "prestador", "codigo_habilitacion",
                                      "departamento", "municipio", "numero_contrato", "fecha_inicio", "fecha_fin",
                                      "created_at")},
            "etiqueta_estado": ciclo_nt.etiqueta(nt["estado"]),
            "terminado": terminado,
            "hitos": hitos,
            "hito_actual": None if terminado else actual,
            # Avance de la barra: hitos completados sobre los tramos del ciclo (0–100 %)
            "avance": round(100 * (len(HITOS) - 1 if terminado else (actual or 0)) / (len(HITOS) - 1)),
            "completados": completados,
            "dias_total": _dias(nt["created_at"], fin),
            "fecha_fin_conteo": fin if terminado else None,
            "dias_estado_actual": None if terminado else _dias(entrada_actual, ahora),
            "desde_estado_actual": entrada_actual,
            "devoluciones": devoluciones,
            "dias_por_etapa": [{"etapa": k, "nombre": ciclo_nt.ETAPAS[k]["nombre"], "dias": round(v, 1)}
                               for k, v in por_etapa.items()],
            "historial": detalle,
        }

    # ─────────────── API del servicio ───────────────
    def listar(self, anio: int | None = None) -> list[dict]:
        """NT del ciclo con su resumen: hito actual, avance y días (para el listado).
        anio (opcional): año de la NT según su código; sin anio = todos los años."""
        notas = self._notas(anio=anio)
        eventos = self._eventos(notas)
        nombres = self._usuarios({e["usuario"] for l in eventos.values() for e in l} | {n["created_by"] for n in notas})
        ahora = datetime.now()
        salida = []
        for nt in notas:
            lt = self._linea(nt, eventos.get(nt["id"], []), nombres, ahora)
            salida.append({**lt["nt"], "etiqueta_estado": lt["etiqueta_estado"], "terminado": lt["terminado"],
                           "hito_actual": lt["hito_actual"], "avance": lt["avance"],
                           "dias_total": lt["dias_total"], "dias_estado_actual": lt["dias_estado_actual"],
                           "devoluciones": lt["devoluciones"]})
        return salida

    def linea_tiempo(self, id_nt: int) -> dict:
        notas = self._notas(id_nt)
        if not notas:
            raise ErrorNegocio(f"Nota técnica #{id_nt} no encontrada.", 404)
        nt = notas[0]
        if nt["estado"] not in HITO_DE_ESTADO:
            raise ErrorNegocio(f"La NT {nt['codigo_nt']} está fuera del ciclo de vida ({ciclo_nt.etiqueta(nt['estado'])}).", 409)
        eventos = self._eventos(notas)
        nombres = self._usuarios({e["usuario"] for e in eventos.get(id_nt, [])} | {nt["created_by"]})
        return self._linea(nt, eventos.get(id_nt, []), nombres, datetime.now())
