"""Lógica de negocio de los catálogos de tecnologías (servicios y medicamentos).

Eliminación protegida: si el registro está EN USO en alguna NT se INACTIVA
(eliminación lógica, activo=FALSE) en lugar de borrarse, para no afectar las NT.
"""
from sqlalchemy.orm import Session

from app.core.responses import ErrorNegocio
from app.repositories.catalogo_repository import CatalogoRepository
from app.services import auditoria_service

TABLA = {"svc": "nt_cv_catalogo_servicios", "med": "nt_cv_catalogo_medicamentos"}
TABLA_USO = {"svc": "nt_cv_servicios_nt", "med": "nt_cv_medicamentos_nt"}
PATOLOGIAS = ("DM", "HTA", "MIXTOS")
ESTADIOS = ("1y2", "2", "3A", "3B", "4", "5", "SIN ESTADIO")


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
        self._validar_servicio(d)
        payload = {
            "patologia": d["patologia"], "estadio": d["estadio"],
            "hab": int(d.get("servicios_habilitados", 1)),
            "codigo_cups": d["codigo_cups"].strip(), "descripcion": d["descripcion"].strip(),
            "agrupador": (d.get("agrupador") or None), "desc_agrupador": (d.get("desc_agrupador") or None),
            "frec_gpc": (d.get("frec_gpc") or None),
            "frec_anual": float(d["frec_anual"]), "frec_mensual": float(d["frec_mensual"]),
            "tarifa_referencia": int(d["tarifa_referencia"]), "activo": bool(d.get("activo", True)),
        }
        if id_:
            antes = self.repo.registro(TABLA["svc"], id_) or self._nf()
            self.repo.actualizar_servicio(id_, payload)
            accion = "UPDATE"
        else:
            id_ = self.repo.crear_servicio(payload); antes = None; accion = "CREATE"
        auditoria_service.registrar(self.db, usuario, TABLA["svc"], id_, accion,
                                    antes=antes, despues={"codigo_cups": payload["codigo_cups"]})
        self.db.commit()
        return {"id": id_}

    def guardar_medicamento(self, id_: int | None, d: dict, usuario: int) -> dict:
        self._validar_medicamento(d)
        payload = {
            "codigo_cum": d["codigo_cum"].strip(), "nombre": d["nombre"].strip(),
            "forma_farmaceutica": (d.get("forma_farmaceutica") or None),
            "principio_activo": (d.get("principio_activo") or None),
            "concentracion": (d.get("concentracion") or None),
            "via_administracion": (d.get("via_administracion") or None),
            "frec_diaria": int(d["frec_diaria"]), "frec_mensual": int(d["frec_mensual"]),
            "costo_unitario_referencia": int(d["costo_unitario_referencia"]),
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
        for campo in ("frec_anual", "frec_mensual", "tarifa_referencia"):
            try:
                if float(d.get(campo)) < 0: err.append(f"{campo} debe ser ≥ 0.")
            except (TypeError, ValueError):
                err.append(f"{campo} debe ser numérico.")
        if err: raise ErrorNegocio(" | ".join(err), 422)

    def _validar_medicamento(self, d: dict):
        err = []
        if not (d.get("codigo_cum") or "").strip(): err.append("El código CUM/IUM es obligatorio.")
        if not (d.get("nombre") or "").strip(): err.append("El nombre es obligatorio.")
        for campo in ("frec_diaria", "frec_mensual", "costo_unitario_referencia"):
            try:
                if int(d.get(campo)) < 0: err.append(f"{campo} debe ser ≥ 0.")
            except (TypeError, ValueError):
                err.append(f"{campo} debe ser entero.")
        if err: raise ErrorNegocio(" | ".join(err), 422)

    @staticmethod
    def _nf():
        return None
