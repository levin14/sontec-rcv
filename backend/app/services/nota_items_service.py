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

    # ─────────────── Versiones ENVIADA / CONTRATADA ───────────────
    def construir_detalle(self, id_nt: int) -> dict:
        """Arma el detalle ACTUAL de la NT (datos básicos + servicios + medicamentos
        + totales) en un dict plano. Se usa para el snapshot 'enviada' y para la
        vista 'contratada' (estado vivo)."""
        det = self.nts.por_id_detalle(id_nt) or {}
        db = det.get("datos_basicos") or {}
        servicios = self.repo.listar_servicios(id_nt)
        for s in servicios:
            pob = _f(s.get("poblacion_esperada")); fa = _f(s.get("frec_anual"))
            s["cumplimiento_anual"] = round(pob * fa, 2)
            s["cumplimiento_mensual"] = round(pob * fa / 12, 4)
            s["costo_total"] = int(s.get("costo_total") or 0)
        medicamentos = self.repo.listar_medicamentos(id_nt)
        for m in medicamentos:
            m["costo_anual"] = int(m.get("costo_anual") or 0)
        svc = int(det.get("valor_total_servicios") or 0)
        med = int(det.get("valor_total_medicamentos") or 0)
        return {
            "codigo_nt": det.get("codigo_nt"), "estado": det.get("estado"),
            "numero_contrato": db.get("numero_contrato"),
            "regimen": db.get("regimen"), "modalidad_pago": db.get("modalidad_pago"),
            "periodo_meses": db.get("periodo_meses"),
            "pob_total": db.get("pob_total"), "pob_susceptible": db.get("pob_susceptible"),
            "pob_objeto": db.get("pob_objeto"),
            "valor_total_servicios": svc, "valor_total_medicamentos": med,
            "valor_total": svc + med,
            "servicios": servicios, "medicamentos": medicamentos,
        }

    def guardar_snapshot_enviado(self, id_nt: int) -> None:
        """Guarda en notas_tecnicas.snapshot_enviado la versión ACTUAL (la enviada)."""
        import json
        detalle = self.construir_detalle(id_nt)
        self.db.execute(text(
            "UPDATE notas_tecnicas SET snapshot_enviado = CAST(:j AS JSONB) WHERE id = :id"),
            {"j": json.dumps(detalle, default=str), "id": id_nt})

    def version(self, id_nt: int, tipo: str) -> dict:
        """Devuelve la NT en la versión pedida:
          - 'contratada' (por defecto): estado vivo actual (con ajustes de concertación).
          - 'enviada': el snapshot guardado al enviar a concertación; si no existe
            (NT aún no enviada) se devuelve el estado vivo como referencia."""
        self._nt_o_404(id_nt)
        if tipo == "enviada":
            row = self.db.execute(text(
                "SELECT snapshot_enviado FROM notas_tecnicas WHERE id = :id"), {"id": id_nt}).first()
            snap = row[0] if row else None
            if snap:
                # psycopg2 devuelve JSONB ya como dict; si viniera texto, parsear
                if isinstance(snap, str):
                    import json
                    snap = json.loads(snap)
                snap["version"] = "enviada"
                return snap
            det = self.construir_detalle(id_nt); det["version"] = "enviada"
            det["_sin_snapshot"] = True
            return det
        det = self.construir_detalle(id_nt); det["version"] = "contratada"
        return det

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

    # ─────────────── EXCEL de población (susceptible + objeto) por NT ───────────────
    def excel_poblacion(self, id_nt: int) -> tuple[bytes, str]:
        """Genera un Excel (.xlsx) con DOS hojas: la población susceptible y la
        objeto asociadas a esta NT, incluyendo TODAS las columnas reales de
        base_pob_suceptible y base_pob_objeto.

        Susceptible: registros marcados con user_asignado = código de la NT.
        Objeto: registros del prestador de la NT (cod_habilitacion)."""
        from datetime import datetime, date
        from decimal import Decimal
        try:
            from openpyxl import Workbook
            from openpyxl.styles import Font, PatternFill
        except ImportError:
            raise ErrorNegocio("Falta la librería openpyxl en el backend.", 500)

        nt = self._nt_o_404(id_nt)
        codigo = nt["codigo_nt"]
        cod_hab = nt.get("codigo_habilitacion") or ""
        # Número de contrato asignado de la NT (puede ser None si aún no está asignado)
        numero_contrato = self.db.execute(text(
            "SELECT numero_contrato FROM nt_cv_datos_basicos WHERE id_nota_tecnica = :id"),
            {"id": id_nt}).scalar()

        def _val(v):
            # openpyxl no acepta Decimal; convertir a tipos nativos
            if isinstance(v, Decimal):
                return float(v)
            if isinstance(v, (datetime, date, int, float, str)) or v is None:
                return v
            return str(v)

        def _hoja(ws, sql, params):
            res = self.db.execute(text(sql), params)
            # Se EXCLUYE la columna 'id' y se AGREGA 'numero_contrato' al final.
            cols_src = [c for c in res.keys() if c != "id"]
            cols = cols_src + ["numero_contrato"]
            ws.append(cols)
            relleno = PatternFill("solid", fgColor="E6E6E6")
            for i, _ in enumerate(cols, start=1):
                c = ws.cell(row=1, column=i)
                c.font = Font(bold=True); c.fill = relleno
                ws.column_dimensions[c.column_letter].width = 18
            ws.freeze_panes = "A2"
            for row in res:
                m = row._mapping
                ws.append([_val(m[c]) for c in cols_src] + [numero_contrato or ""])

        wb = Workbook()
        ws1 = wb.active
        ws1.title = "POB_SUSCEPTIBLE"
        _hoja(ws1, "SELECT * FROM base_pob_suceptible WHERE user_asignado = :c ORDER BY id",
              {"c": codigo})
        ws2 = wb.create_sheet("POB_OBJETO")
        _hoja(ws2, "SELECT * FROM base_pob_objeto WHERE TRIM(cod_habilitacion) = TRIM(:c) ORDER BY id",
              {"c": cod_hab})

        import io
        buf = io.BytesIO(); wb.save(buf)
        # Nombre del archivo "NT-RCV_<numero>" (código sin prefijo NT-CV- ni guiones)
        num = (codigo or "").replace("NT-CV-", "").replace("-", "")
        nombre = f"NT-RCV_{num}.xlsx"
        return buf.getvalue(), nombre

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
