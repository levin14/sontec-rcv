"""Lógica de negocio de los ítems de una Nota Técnica NT-RCV.

Gestiona (CRUD) servicios/tecnologías y medicamentos de una NT, recalcula los
costos tras cada cambio y entrega las bases de población (susceptible/objeto)
con sus conteos. Todo acotado por el id de la NT.
"""
from decimal import Decimal
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.responses import ErrorNegocio
from app.repositories.nota_items_repository import NotaItemsRepository
from app.repositories.nota_tecnica_repository import NotaTecnicaRepository


def _f(v) -> float:
    return float(v) if isinstance(v, (int, float, Decimal)) else 0.0


class NotaItemsService:
    def __init__(self, db: Session):
        self.db = db
        self.repo = NotaItemsRepository(db)
        self.nts = NotaTecnicaRepository(db)

    def _nt_o_404(self, id_nt: int) -> dict:
        nt = self.nts.estado_actual(id_nt)
        if not nt:
            raise ErrorNegocio(f"Nota técnica #{id_nt} no encontrada.", 404)
        return nt

    # ─────────────── SERVICIOS Y TECNOLOGÍAS ───────────────
    def listar_servicios(self, id_nt: int) -> dict:
        self._nt_o_404(id_nt)
        filas = self.repo.listar_servicios(id_nt)
        # Cumplimiento anual/mensual para visualización (mismas fórmulas del SONTEC)
        for s in filas:
            pob = _f(s.get("poblacion_esperada"))
            fa = _f(s.get("frec_anual"))
            s["cumplimiento_anual"] = round(pob * fa, 2)
            s["cumplimiento_mensual"] = round(pob * fa / 12, 4)
            s["costo_total"] = int(s.get("costo_total") or 0)
        return {"items": filas, "resumen": self._resumen(id_nt)}

    def agregar_servicio(self, id_nt: int, id_cat: int, pob: int, tarifa: int | None) -> dict:
        self._nt_o_404(id_nt)
        cat = self.repo.catalogo_servicio(id_cat)
        if not cat:
            raise ErrorNegocio("El servicio del catálogo no existe o está inactivo.", 422)
        tar = int(tarifa) if tarifa is not None else int(cat["tarifa_referencia"] or 0)
        self.repo.agregar_servicio(id_nt, id_cat, max(0, int(pob or 0)), max(0, tar),
                                   cat["frec_anual"], cat["frec_mensual"])
        return self._commit_y_resumen(id_nt)

    def editar_servicio(self, id_nt: int, id_item: int, pob: int, tarifa: int) -> dict:
        self._nt_o_404(id_nt)
        if not self.repo.servicio_en_nt(id_nt, id_item):
            raise ErrorNegocio("El servicio no pertenece a esta NT.", 404)
        self.repo.actualizar_servicio(id_nt, id_item, max(0, int(pob or 0)), max(0, int(tarifa or 0)))
        return self._commit_y_resumen(id_nt)

    def eliminar_servicio(self, id_nt: int, id_item: int) -> dict:
        self._nt_o_404(id_nt)
        if self.repo.eliminar_servicio(id_nt, id_item) == 0:
            raise ErrorNegocio("El servicio no pertenece a esta NT.", 404)
        return self._commit_y_resumen(id_nt)

    # ─────────────── MEDICAMENTOS ───────────────
    def listar_medicamentos(self, id_nt: int) -> dict:
        self._nt_o_404(id_nt)
        filas = self.repo.listar_medicamentos(id_nt)
        for m in filas:
            m["costo_anual"] = int(m.get("costo_anual") or 0)
        return {"items": filas, "resumen": self._resumen(id_nt)}

    def agregar_medicamento(self, id_nt: int, id_cat: int, pob: int, cu: int | None) -> dict:
        self._nt_o_404(id_nt)
        cat = self.repo.catalogo_medicamento(id_cat)
        if not cat:
            raise ErrorNegocio("El medicamento del catálogo no existe o está inactivo.", 422)
        costo = int(cu) if cu is not None else int(cat["costo_unitario_referencia"] or 0)
        self.repo.agregar_medicamento(id_nt, id_cat, max(0, int(pob or 0)), max(0, costo), cat["frec_mensual"])
        return self._commit_y_resumen(id_nt)

    def editar_medicamento(self, id_nt: int, id_item: int, pob: int, cu: int) -> dict:
        self._nt_o_404(id_nt)
        if not self.repo.medicamento_en_nt(id_nt, id_item):
            raise ErrorNegocio("El medicamento no pertenece a esta NT.", 404)
        self.repo.actualizar_medicamento(id_nt, id_item, max(0, int(pob or 0)), max(0, int(cu or 0)))
        return self._commit_y_resumen(id_nt)

    def eliminar_medicamento(self, id_nt: int, id_item: int) -> dict:
        self._nt_o_404(id_nt)
        if self.repo.eliminar_medicamento(id_nt, id_item) == 0:
            raise ErrorNegocio("El medicamento no pertenece a esta NT.", 404)
        return self._commit_y_resumen(id_nt)

    # ─────────────── POBLACIÓN SUSCEPTIBLE ───────────────
    def poblacion_susceptible(self, id_nt: int, f: dict, pagina: int, por_pagina: int) -> dict:
        nt = self._nt_o_404(id_nt)
        res = self.repo.listar_susceptible(id_nt, f, pagina, por_pagina)
        conteos = self.repo.conteos_susceptible(id_nt)
        objeto = self.repo.conteos_objeto(nt.get("codigo_habilitacion") or "")
        res["conteos"] = {
            "total": int(conteos.get("total") or 0),
            "susceptible": int(conteos.get("total") or 0),
            "objeto": int(objeto.get("total") or 0),
            "femenino": int(conteos.get("femenino") or 0),
            "masculino": int(conteos.get("masculino") or 0),
        }
        res["filtros"] = self.repo.valores_filtro_susceptible(id_nt)
        return res

    # ─────────────── POBLACIÓN OBJETO ───────────────
    def poblacion_objeto(self, id_nt: int, pagina: int, por_pagina: int) -> dict:
        nt = self._nt_o_404(id_nt)
        cod = nt.get("codigo_habilitacion") or ""
        res = self.repo.listar_objeto(cod, pagina, por_pagina)
        c = self.repo.conteos_objeto(cod)
        res["conteos"] = {"total": int(c.get("total") or 0),
                          "femenino": int(c.get("femenino") or 0),
                          "masculino": int(c.get("masculino") or 0)}
        return res

    # ─────────────── Helpers ───────────────
    def _resumen(self, id_nt: int) -> dict:
        """Lee los totales actuales de la NT (sin recalcular)."""
        r = self.db.execute(text(
            "SELECT COALESCE(valor_total_servicios,0) AS svc, "
            "COALESCE(valor_total_medicamentos,0) AS med FROM notas_tecnicas WHERE id=:id"),
            {"id": id_nt}).first()
        svc = int(r.svc) if r else 0
        med = int(r.med) if r else 0
        return {"valor_total_servicios": svc, "valor_total_medicamentos": med, "valor_total": svc + med}

    def _commit_y_resumen(self, id_nt: int) -> dict:
        """Recalcula totales, confirma la transacción y devuelve el resumen."""
        resumen = self.repo.recalcular_totales(id_nt)
        self.db.commit()
        return resumen
