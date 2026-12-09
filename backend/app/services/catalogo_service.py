"""Lógica de negocio de los catálogos de tecnologías (servicios y medicamentos).

Eliminación protegida: si el registro está EN USO en alguna NT se INACTIVA
(eliminación lógica, activo=FALSE) en lugar de borrarse, para no afectar las NT.
"""
from sqlalchemy.orm import Session

from app.core.responses import ErrorNegocio
from app.repositories.catalogo_repository import CatalogoRepository
from app.services import auditoria_service
from app.services.calculo_servicio import (PERIODICIDADES, SEXOS, frecuencias_referencia,
                                           normalizar_periodicidad, periodicidad_valida)

TABLA = {"svc": "nt_cv_catalogo_servicios", "med": "nt_cv_catalogo_medicamentos"}
TABLA_USO = {"svc": "nt_cv_servicios_nt", "med": "nt_cv_medicamentos_nt"}
# Patologías del catálogo: la BD solo admite MIXTO (CHECK); «MIXTOS» se acepta y se guarda como MIXTO
PATOLOGIAS = ("DM", "HTA", "MIXTO")
ESTADIOS = ("1y2", "2", "3A", "3B", "4", "5", "SIN ESTADIO")
# Agrupadores de servicios (columna F de la plantilla) → código de capítulo CUPS que se guarda en «agrupador»
AGRUPADORES = {
    "CONSULTA, MEDICIONES ANATÓMICAS, FISIOLÓGICAS, EXÁMENES MANUALES Y ANATOMOPATOLÓGICOS": "89",
    "IMAGENOLOGÍA CON OTRAS TÉCNICAS NO RADIOLÓGICAS": "88",
    "LABORATORIO CLÍNICO": "90",
}


def _patologia(valor) -> str:
    u = str(valor or "").strip().upper()
    return "MIXTO" if u == "MIXTOS" else u


class CatalogoService:
    def __init__(self, db: Session):
        self.db = db
        self.repo = CatalogoRepository(db)

    def listar(self, tipo: str, f: dict, pagina: int, por_pagina: int) -> dict:
        if tipo == "svc":
            return self.repo.listar_servicios(f, pagina, por_pagina)
        return self.repo.listar_medicamentos(f, pagina, por_pagina)

    # ── Guardar (crear o actualizar) ──
    def guardar_servicio(self, id_: int | None, d: dict, usuario: int) -> dict:
        d = {**d, "patologia": _patologia(d.get("patologia"))}
        self._validar_servicio(d)
        # Frecuencias de referencia (período de 12 meses) calculadas por la función ÚNICA según la
        # periodicidad GPC; no se toman del formulario. En cada NT se recalculan para su período.
        gpc = normalizar_periodicidad(d.get("frec_gpc"))
        frec_anual, frec_mensual = frecuencias_referencia(gpc)
        payload = {
            "patologia": d["patologia"], "estadio": d["estadio"],
            "hab": int(d.get("servicios_habilitados", 1)),
            "sexo": (d.get("sexo") or "AMBOS").strip().upper(),          # columna D (SEXO) de la V2
            "codigo_cups": d["codigo_cups"].strip(), "descripcion": d["descripcion"].strip(),
            # Agrupador: la descripción (lista cerrada) define su código; no se toma el código del formulario
            "agrupador": AGRUPADORES[d["desc_agrupador"].strip()], "desc_agrupador": d["desc_agrupador"].strip(),
            "frec_gpc": gpc,
            "frec_anual": frec_anual, "frec_mensual": frec_mensual,
            "tarifa_referencia": int(d["tarifa_referencia"]), "activo": bool(d.get("activo", True)),
        }
        otros: list[int] = []
        tarifa_cups: list[int] = []
        if id_:
            antes = self.repo.registro(TABLA["svc"], id_)
            if not antes:
                raise ErrorNegocio("Registro no encontrado.", 404)
            # Mismo CUPS: los campos cambiados en el formulario se copian a TODOS los registros
            # con el CUPS original (cada uno conserva su patología, estadio y estado). Se valida
            # antes de escribir y todo va en la misma transacción (todo o nada).
            valores = self._valores_cups(d.get("campos_cups"), payload)
            self.repo.actualizar_servicio(id_, payload)
            accion = "UPDATE"
            if valores:
                previos = {r["id"]: r for r in self.repo.servicios_por_cups(antes["codigo_cups"], bloquear=True)}
                otros = self.repo.actualizar_por_cups(antes["codigo_cups"], id_, valores)
                for i in otros:
                    auditoria_service.registrar(
                        self.db, usuario, TABLA["svc"], i, "UPDATE_CUPS",
                        antes={c: previos[i][c] for c in valores},
                        despues={**valores, "codigo_cups": antes["codigo_cups"], "desde_id": id_})
        else:
            id_ = self.repo.crear_servicio(payload); antes = None; accion = "CREATE"
        # Catálogo de TARIFAS POR CUPS: el VALOR UNITARIO (N) es uno solo por código CUPS. La tarifa
        # guardada se iguala SIEMPRE en todos los registros del CUPS (aunque no se marque el campo),
        # para que todas las filas de la NT con ese CUPS tengan el mismo valor unitario.
        previos_tar = {r["id"]: r["tarifa_referencia"] for r in self.repo.servicios_por_cups(payload["codigo_cups"])
                       if r["id"] != id_ and r["tarifa_referencia"] != payload["tarifa_referencia"]}
        if previos_tar:
            tarifa_cups = self.repo.actualizar_por_cups(payload["codigo_cups"], id_,
                                                       {"tarifa_referencia": payload["tarifa_referencia"]})
            for i in tarifa_cups:
                auditoria_service.registrar(
                    self.db, usuario, TABLA["svc"], i, "UPDATE_CUPS",
                    antes={"tarifa_referencia": previos_tar.get(i)},
                    despues={"tarifa_referencia": payload["tarifa_referencia"],
                             "codigo_cups": payload["codigo_cups"], "desde_id": id_})
        actualizados = {id_} | set(otros) | set(i for i in tarifa_cups if i in previos_tar)
        auditoria_service.registrar(self.db, usuario, TABLA["svc"], id_, accion,
                                    antes=antes, despues={"codigo_cups": payload["codigo_cups"],
                                                          "registros_mismo_cups": len(actualizados) - 1})
        self.db.commit()
        return {"id": id_, "codigo_cups": payload["codigo_cups"], "actualizados": len(actualizados)}

    # Campo del formulario → columnas que se igualan en el mismo CUPS
    CAMPOS_CUPS = {
        "descripcion": ("descripcion",),
        "desc_agrupador": ("agrupador", "desc_agrupador"),          # el código va con su descripción
        "frec_gpc": ("frec_gpc", "frec_anual", "frec_mensual"),     # las frecuencias salen de la periodicidad
        "tarifa_referencia": ("tarifa_referencia",),
        "servicios_habilitados": ("servicios_habilitados",),
    }

    def _valores_cups(self, campos, payload: dict) -> dict:
        """Columnas (con su valor ya validado) a igualar en los registros del mismo CUPS.
        Solo los campos que el usuario cambió: así, cambiar la tarifa no borra la frecuencia
        propia de cada estadio ni las descripciones «(Inicial)/(Segunda)/(Tercera)»."""
        if not campos:
            return {}
        desconocidos = [c for c in campos if c not in self.CAMPOS_CUPS]
        if desconocidos:
            raise ErrorNegocio(f"Campos no válidos para el mismo CUPS: {', '.join(desconocidos)}.", 422)
        fuente = {**payload, "servicios_habilitados": payload["hab"]}
        return {col: fuente[col] for c in campos for col in self.CAMPOS_CUPS[c]}

    def resumen_cups(self, id_: int) -> dict:
        """Para la confirmación previa: cuántos registros tienen el CUPS del servicio y los
        valores distintos que hay hoy en cada campo que se puede igualar."""
        reg = self.repo.registro(TABLA["svc"], id_)
        if not reg:
            raise ErrorNegocio("Registro no encontrado.", 404)
        filas = self.repo.servicios_por_cups(reg["codigo_cups"])
        valores = {c: sorted({str(f[c]) for f in filas}) for c in self.CAMPOS_CUPS}
        return {"codigo_cups": reg["codigo_cups"], "total": len(filas), "valores": valores}

    def guardar_medicamento(self, id_: int | None, d: dict, usuario: int) -> dict:
        self._validar_medicamento(d)
        payload = {
            "codigo_cum": d["codigo_cum"].strip(), "nombre": d["nombre"].strip(),
            "codigo_atc": ((d.get("codigo_atc") or "").strip().upper() or None),
            "forma_farmaceutica": (d.get("forma_farmaceutica") or None),
            "principio_activo": (d.get("principio_activo") or None),
            "concentracion": (d.get("concentracion") or None),
            "via_administracion": (d.get("via_administracion") or None),
            # Con decimales, como la plantilla V2 (NUMERIC(10,4) / NUMERIC(14,4))
            "frec_diaria": float(d["frec_diaria"]), "frec_mensual": float(d["frec_mensual"]),
            "costo_unitario_referencia": float(d["costo_unitario_referencia"]),
            "activo": bool(d.get("activo", True)),
        }
        if id_:
            antes = self.repo.registro(TABLA["med"], id_) or self._nf()
            self.repo.actualizar_medicamento(id_, payload)
            accion = "UPDATE"
        else:
            id_ = self.repo.crear_medicamento(payload); antes = None; accion = "CREATE"
        auditoria_service.registrar(self.db, usuario, TABLA["med"], id_, accion,
                                    antes=antes, despues={"codigo_cum": payload["codigo_cum"]})
        self.db.commit()
        return {"id": id_}

    # ── Eliminar (lógico si está en uso) ──
    def eliminar(self, tipo: str, id_: int, usuario: int) -> dict:
        if tipo not in TABLA:
            raise ErrorNegocio("Tipo de catálogo no válido.", 422)
        reg = self.repo.registro(TABLA[tipo], id_)
        if not reg:
            raise ErrorNegocio("Registro no encontrado.", 404)
        usos = self.repo.en_uso(TABLA_USO[tipo], id_)
        if usos > 0:
            self.repo.inactivar(TABLA[tipo], id_)
            modo, msg = "logico", (f"El registro está en uso en {usos} NT. Se INACTIVÓ "
                                   f"(eliminación lógica) para no afectar las NT existentes.")
            accion = "DELETE_LOGICO"
        else:
            self.repo.eliminar(TABLA[tipo], id_)
            modo, msg = "fisico", "Registro eliminado definitivamente (no estaba en uso)."
            accion = "DELETE"
        auditoria_service.registrar(self.db, usuario, TABLA[tipo], id_, accion,
                                    antes=reg, despues={"modo": modo, "usos": usos})
        self.db.commit()
        return {"modo": modo, "mensaje": msg}

    # ── Validaciones ──
    def _validar_servicio(self, d: dict):
        err = []
        if d.get("patologia") not in PATOLOGIAS: err.append("Patología no válida.")
        if d.get("estadio") not in ESTADIOS: err.append("Estadio no válido.")
        if not (d.get("codigo_cups") or "").strip(): err.append("El código CUPS es obligatorio.")
        if not (d.get("descripcion") or "").strip(): err.append("La descripción es obligatoria.")
        if (d.get("desc_agrupador") or "").strip() not in AGRUPADORES:
            err.append("Agrupador no válido. Use: " + " · ".join(AGRUPADORES) + ".")
        if (d.get("sexo") or "AMBOS").strip().upper() not in SEXOS:
            err.append(f"Sexo no válido. Use: {', '.join(SEXOS)}.")
        if not periodicidad_valida(d.get("frec_gpc")):
            err.append(f"Frecuencia GPC no válida. Use: {', '.join(PERIODICIDADES)} o «A LOS n MESES DE …».")
        for campo, entero in (("servicios_habilitados", True), ("tarifa_referencia", True)):
            try:
                v = float(d.get(campo))
                if v < 0 or (entero and v != int(v)): err.append(f"{campo} debe ser un entero ≥ 0.")
            except (TypeError, ValueError):
                err.append(f"{campo} debe ser numérico.")
        if err: raise ErrorNegocio(" | ".join(err), 422)

    def _validar_medicamento(self, d: dict):
        err = []
        if not (d.get("codigo_cum") or "").strip(): err.append("El código CUM/IUM es obligatorio.")
        if not (d.get("nombre") or "").strip(): err.append("El nombre es obligatorio.")
        if len((d.get("codigo_atc") or "").strip()) > 10: err.append("El código ATC admite máximo 10 caracteres.")
        for campo in ("frec_diaria", "frec_mensual", "costo_unitario_referencia"):
            try:
                if float(d.get(campo)) < 0: err.append(f"{campo} debe ser ≥ 0.")
            except (TypeError, ValueError):
                err.append(f"{campo} debe ser numérico.")
        if err: raise ErrorNegocio(" | ".join(err), 422)

    @staticmethod
    def _nf():
        return None
