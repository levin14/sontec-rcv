"""Lógica de negocio de los ítems de una Nota Técnica NT-RCV.

Gestiona (CRUD) servicios/tecnologías y medicamentos de una NT, recalcula los
costos tras cada cambio y entrega las bases de población (susceptible/objeto)
con sus conteos. Todo acotado por el id de la NT.
"""
from decimal import Decimal
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core import ciclo_nt
from app.core.responses import ErrorNegocio
from app.repositories.nota_items_repository import NotaItemsRepository
from app.repositories.nota_tecnica_repository import NotaTecnicaRepository
from app.services import auditoria_service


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

    def _nt_en_proyeccion(self, id_nt: int, que: str) -> dict:
        """Bloqueo por etapa (ciclo de vida): servicios, medicamentos y población solo se
        modifican en ① Proyección (En proyección / Devuelta). Al pasar a Concertación, la NT
        queda bloqueada aquí aunque se llame a la API directamente."""
        nt = self._nt_o_404(id_nt)
        ciclo_nt.exigir_etapa(nt, ciclo_nt.PROYECCION, que)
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
        self._nt_en_proyeccion(id_nt, "agregar servicios")
        cat = self.repo.catalogo_servicio(id_cat)
        if not cat:
            raise ErrorNegocio("El servicio del catálogo no existe o está inactivo.", 422)
        tar = int(tarifa) if tarifa is not None else int(cat["tarifa_referencia"] or 0)
        self.repo.agregar_servicio(id_nt, id_cat, max(0, int(pob or 0)), max(0, tar),
                                   cat["frec_anual"], cat["frec_mensual"])
        return self._commit_y_resumen(id_nt)

    def editar_servicio(self, id_nt: int, id_item: int, pob: int, tarifa: int) -> dict:
        self._nt_en_proyeccion(id_nt, "editar servicios")
        if not self.repo.servicio_en_nt(id_nt, id_item):
            raise ErrorNegocio("El servicio no pertenece a esta NT.", 404)
        self.repo.actualizar_servicio(id_nt, id_item, max(0, int(pob or 0)), max(0, int(tarifa or 0)))
        return self._commit_y_resumen(id_nt)

    def asignar_tarifa_cups(self, id_nt: int, codigo_cups: str, tarifa: int, usuario: int) -> dict:
        """Concertación: asigna una tarifa a todas las filas de la NT con el mismo
        código CUPS, recalcula los costos y el resumen de la NT. Solo mientras la NT
        está en concertación (sin contrato asignado) y solo sobre ESTA NT."""
        nt = self._nt_o_404(id_nt)
        # Tarifa por CUPS: solo en ② Concertación (ciclo de vida)
        ciclo_nt.exigir_etapa(nt, ciclo_nt.CONCERTACION, "asignar tarifas por CUPS")
        cups = (codigo_cups or "").strip()
        if not cups:
            raise ErrorNegocio("Indique el código CUPS.", 422)
        if tarifa is None or int(tarifa) < 0:
            raise ErrorNegocio("La tarifa debe ser un valor igual o mayor que cero.", 422)
        tarifa = int(tarifa)
        filas = self.repo.asignar_tarifa_cups(id_nt, cups, tarifa)
        if filas == 0:
            raise ErrorNegocio(f"El CUPS {cups} no está en los servicios de esta NT.", 404)
        self.nts.bitacora(id_nt, usuario, "AJUSTE_REALIZADO",
                          f"Tarifa {tarifa} asignada al CUPS {cups} ({filas} fila(s))")
        auditoria_service.registrar(self.db, usuario, "nt_cv_servicios_nt", id_nt, "TARIFA_CUPS",
                                    despues={"codigo_nt": nt["codigo_nt"], "codigo_cups": cups,
                                             "tarifa": tarifa, "filas": filas})
        resumen = self._commit_y_resumen(id_nt)
        return {**resumen, "codigo_cups": cups, "tarifa": tarifa, "filas_actualizadas": filas}

    def eliminar_servicio(self, id_nt: int, id_item: int) -> dict:
        self._nt_en_proyeccion(id_nt, "eliminar servicios")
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
        self._nt_en_proyeccion(id_nt, "agregar medicamentos")
        cat = self.repo.catalogo_medicamento(id_cat)
        if not cat:
            raise ErrorNegocio("El medicamento del catálogo no existe o está inactivo.", 422)
        costo = int(cu) if cu is not None else int(cat["costo_unitario_referencia"] or 0)
        self.repo.agregar_medicamento(id_nt, id_cat, max(0, int(pob or 0)), max(0, costo), cat["frec_mensual"])
        return self._commit_y_resumen(id_nt)

    def editar_medicamento(self, id_nt: int, id_item: int, pob: int, cu: int) -> dict:
        self._nt_en_proyeccion(id_nt, "editar medicamentos")
        if not self.repo.medicamento_en_nt(id_nt, id_item):
            raise ErrorNegocio("El medicamento no pertenece a esta NT.", 404)
        self.repo.actualizar_medicamento(id_nt, id_item, max(0, int(pob or 0)), max(0, int(cu or 0)))
        return self._commit_y_resumen(id_nt)

    def eliminar_medicamento(self, id_nt: int, id_item: int) -> dict:
        self._nt_en_proyeccion(id_nt, "eliminar medicamentos")
        if self.repo.eliminar_medicamento(id_nt, id_item) == 0:
            raise ErrorNegocio("El medicamento no pertenece a esta NT.", 404)
        return self._commit_y_resumen(id_nt)

    # ─────────────── EXCEL de población: PLANTILLA OFICIAL de Nota Técnica ───────────────
    def excel_poblacion(self, id_nt: int) -> tuple[bytes, str]:
        """Genera la PLANTILLA OFICIAL «Plantilla Nota Tecnica 2027 V1» con la
        población de esta NT. El archivo conserva solo tres hojas:
          · BASE POBLACION SUCEPTIBLE (24 col.) ← base_pob_suceptible, desde la fila 2
          · BASE POBLACÓN OBJETO      (18 col.) ← base_pob_objeto, desde la fila 2
          · NT_RCV OK (intacta; sus fórmulas se recalculan al abrir en Excel)

        Susceptible: registros marcados con user_asignado = código de la NT.
        Objeto: registros del prestador de la NT (cod_habilitacion)."""
        from app.services import plantilla_nt_excel as plantilla

        nt = self._nt_o_404(id_nt)
        codigo = nt["codigo_nt"]
        cod_hab = nt.get("codigo_habilitacion") or ""

        def _texto(v):
            # IDENTIFICACION, NIT, teléfono, código de habilitación… siempre como TEXTO
            return None if v is None else str(v).strip()

        def _patologia(v):
            # La hoja NT_RCV OK cuenta "MIXTOS" (en la BD se guarda "MIXTO")
            v = _texto(v)
            return "MIXTOS" if v and v.upper() == "MIXTO" else v

        def _estadio(v):
            # NT_RCV OK cuenta los estadios 1, 2, 4 y 5 como NÚMERO y 3A, 3B y
            # "SIN ESTADIO" como texto
            v = _texto(v)
            return int(v) if v and v.isdigit() else v

        # ── BASE POBLACION SUCEPTIBLE (A..X). EDAD y CURSO DE VIDA = valores de la BD
        # (los mismos con que SONTEC calculó la NT). DIRECCION no existe en la tabla.
        susceptible = [[
            _texto(r["codigoSiris"]),      # A  CODIGO SIRIS
            _texto(r["tipo_id"]),          # B  TIPO DOCUMENTO
            _texto(r["identificacion"]),   # C  IDENTIFICACION (texto)
            r["nombre_completo"],          # D  NOMBRE COMPLETO
            _texto(r["genero"]),           # E  SEXO
            r["fecha_nacimiento"],         # F  FECHA NACIMIENTO (fecha)
            r["edad"],                     # G  EDAD
            r["curso_vida"],               # H  CURSO DE VIDA
            _texto(r["zona"]),             # I  AREA DE RESIDENCIA
            r["desc_tipo_poblacion"],      # J  TIPO DE POBLACION
            _texto(r["telefono"]),         # K  TELEFONO
            _texto(r["nit_prestador"]),    # L  NIT
            _texto(r["cod_habilitacion"]), # M  CODIGO HABILITACION (texto)
            r["razon_social"],             # N  IPS PRIMARIA
            r["departamento"],             # O  DEPARTAMENTO
            r["municipio"],                # P  MUNICIPIO
            None,                          # Q  DIRECCION (no está en base_pob_suceptible)
            r["regimen"],                  # R  REGIMEN
            r["estado"],                   # S  ESTADO
            _patologia(r["patologia"]),    # T  PATOLOGIA
            r["creatinina"],               # U  RESULTADO CREATININA
            r["fecha_creatinina"],         # V  FECHA TOMA CREATININA (fecha)
            r["tfg"],                      # W  TASA DE FILTRACION
            _estadio(r["estadio_erc"]),    # X  ESTADIO
        ] for r in self.db.execute(text(
            "SELECT * FROM base_pob_suceptible WHERE user_asignado = :c ORDER BY id"),
            {"c": codigo}).mappings()]

        # ── BASE POBLACÓN OBJETO (A..R). El nombre se arma con sus partes si el
        # registro no trae nombre_completo (cargas anteriores).
        def _nombre(r):
            return r["nombre_completo"] or " ".join(
                x for x in (r["nombre1"], r["nombre2"], r["apellido1"], r["apellido2"]) if x) or None

        objeto = [[
            _texto(r["codigoSiris"]),      # A  CODIGO SIRIS
            _texto(r["tipo_id"]),          # B  TIPO DOCUMENTO
            _texto(r["identificacion"]),   # C  IDENTIFICACION (texto)
            _nombre(r),                    # D  NOMBRE COMPLETO
            _texto(r["genero"]),           # E  SEXO
            r["fecha_nacimiento"],         # F  FECHA NACIMIENTO (fecha)
            r["edad"],                     # G  EDAD
            _texto(r["zona"]),             # H  AREA DE RESIDENCIA
            r["tipo_poblacion"],           # I  TIPO DE POBLACION
            _texto(r["telefono"]),         # J  TELEFONO
            _texto(r["nit_prestador"]),    # K  NIT
            _texto(r["cod_habilitacion"]), # L  CODIGO HABILITACION (texto)
            r["razon_social"],             # M  IPS PRIMARIA
            r["departamento"],             # N  DEPARTAMENTO
            r["municipio"],                # O  MUNICIPIO
            r["direccion"],                # P  DIRECCION
            r["regimen"],                  # Q  REGIMEN
            r["estado"],                   # R  ESTADO
        ] for r in self.db.execute(text(
            "SELECT * FROM base_pob_objeto WHERE TRIM(cod_habilitacion) = TRIM(:c) ORDER BY id"),
            {"c": cod_hab}).mappings()]

        try:
            contenido = plantilla.generar(susceptible, objeto)
        except FileNotFoundError as e:
            raise ErrorNegocio(str(e), 500)
        # Nombre del archivo = código de la NT, ej. "NT-RCV-20260001.xlsx"
        nombre = f"{codigo or f'NT-{id_nt}'}.xlsx"
        return contenido, nombre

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
