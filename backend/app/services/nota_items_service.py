"""Lógica de negocio de los ítems de una Nota Técnica NT-RCV.

Gestiona (CRUD) servicios/tecnologías y medicamentos de una NT, recalcula los
costos tras cada cambio y entrega las bases de población (susceptible/objeto)
con sus conteos. Todo acotado por el id de la NT.
"""
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core import ciclo_nt
from app.core.responses import ErrorNegocio
from app.repositories.nota_items_repository import NotaItemsRepository
from app.repositories.nota_tecnica_repository import NotaTecnicaRepository
from app.services import auditoria_service, geo_catalogo
from app.services.calculo_servicio import a_numero, calcular_medicamento, calcular_servicio
# Regla única de Pob.Esp. por servicio (patología + estadio), la misma de Nueva NT
from app.services.nota_tecnica_service import poblacion_por_servicio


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
        servicios = self._servicios_calculados(id_nt)
        medicamentos = self._medicamentos_calculados(id_nt)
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

    # ─────────────── SERVICIOS Y TECNOLOGÍAS ───────────────
    def _servicios_calculados(self, id_nt: int) -> list[dict]:
        """Servicios de la NT con las columnas de la V2 calculadas por la función ÚNICA para el
        PERIODO de la NT: K frecuencia de uso, L y M intervenciones, N valor unitario, O valor total."""
        p = self.repo.periodo_nt(id_nt)
        filas = self.repo.listar_servicios(id_nt)
        for s in filas:
            s.update(calcular_servicio(p, s.get("frec_gpc"), s.get("poblacion_esperada"), s.get("tarifa")))
        return filas

    def _medicamentos_calculados(self, id_nt: int) -> list[dict]:
        """Medicamentos de la NT con las columnas de la V2 (J, K, M y N) para el PERIODO de la NT.
        Lo que suma al valor de la NT es costo_periodo (N = K × costo unitario).
        Las columnas NUMERIC (frecuencias, costo unitario, costo_anual) se entregan como número
        (entero si no tienen decimales), también en el snapshot de la versión enviada."""
        p = self.repo.periodo_nt(id_nt)
        filas = self.repo.listar_medicamentos(id_nt)
        for m in filas:
            for campo in ("frec_diaria", "frec_mensual", "costo_unitario", "costo_anual"):
                m[campo] = a_numero(m.get(campo))
            m.update(calcular_medicamento(m.get("poblacion"), m.get("frec_mensual"), m.get("costo_unitario"), p))
        return filas

    def listar_servicios(self, id_nt: int) -> dict:
        self._nt_o_404(id_nt)
        return {"items": self._servicios_calculados(id_nt), "resumen": self._resumen(id_nt),
                "periodo_meses": self.repo.periodo_nt(id_nt)}

    def _catalogo_o_422(self, id_cat: int) -> dict:
        cat = self.repo.catalogo_servicio(id_cat)
        if not cat:
            raise ErrorNegocio("El servicio del catálogo no existe o está inactivo.", 422)
        return cat

    def poblacion_servicio(self, id_nt: int, id_cat: int) -> dict:
        """Formulario «Agregar Servicio / Tecnología» (Editar NT): Pob.Esp. que tendría ese servicio
        con la población de la NT (misma regla que Nueva NT), la tarifa del catálogo por CUPS y si ya está."""
        self._nt_o_404(id_nt)
        cat = self._catalogo_o_422(id_cat)
        return {"id_catalogo": id_cat,
                "poblacion_esperada": poblacion_por_servicio(self.repo.filas_poblacion_nt(id_nt), cat),
                "tarifa": int(cat["tarifa_referencia"] or 0),
                "ya_en_nt": self.repo.catalogo_en_nt(id_nt, id_cat)}

    def agregar_servicio(self, id_nt: int, id_cat: int, pob: int | None, tarifa: int | None) -> dict:
        """Agrega un servicio del catálogo a ESTA NT. Sin población → se calcula con la población de
        la NT (como en Nueva NT); sin tarifa → la del catálogo por CUPS. Si ya está → 409
        (antes se sobrescribía en silencio su población y tarifa)."""
        self._nt_en_proyeccion(id_nt, "agregar servicios")
        cat = self._catalogo_o_422(id_cat)
        if self.repo.catalogo_en_nt(id_nt, id_cat):
            raise ErrorNegocio(f"El servicio {cat['codigo_cups']} ({cat['patologia']} · estadio "
                               f"{cat['estadio']}) ya está en esta NT.", 409)
        if pob is None:
            pob = poblacion_por_servicio(self.repo.filas_poblacion_nt(id_nt), cat)
        tar = int(tarifa) if tarifa is not None else int(cat["tarifa_referencia"] or 0)
        self.repo.agregar_servicio(id_nt, id_cat, max(0, int(pob or 0)), max(0, tar),
                                   cat["frec_anual"], cat["frec_mensual"])
        return self._commit_y_resumen(id_nt)

    def asignar_tarifa_cups(self, id_nt: int, codigo_cups: str, tarifa: int, usuario: int) -> dict:
        """Concertación: AJUSTA el valor unitario (N) de todas las filas de la NT con el mismo
        código CUPS (el inicial sale del catálogo de tarifas por CUPS), recalcula los costos y el
        resumen de la NT. Solo mientras la NT está en concertación (sin contrato asignado) y solo
        sobre ESTA NT: el catálogo no cambia."""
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
        return {"items": self._medicamentos_calculados(id_nt), "resumen": self._resumen(id_nt),
                "periodo_meses": self.repo.periodo_nt(id_nt)}

    def agregar_medicamento(self, id_nt: int, id_cat: int, pob: int, cu: float | None) -> dict:
        self._nt_en_proyeccion(id_nt, "agregar medicamentos")
        cat = self.repo.catalogo_medicamento(id_cat)
        if not cat:
            raise ErrorNegocio("El medicamento del catálogo no existe o está inactivo.", 422)
        # Costo unitario con decimales (como la plantilla); vacío → el de referencia del catálogo
        costo = float(cu) if cu is not None else float(cat["costo_unitario_referencia"] or 0)
        self.repo.agregar_medicamento(id_nt, id_cat, max(0, int(pob or 0)), max(0.0, costo), cat["frec_mensual"])
        return self._commit_y_resumen(id_nt)

    def editar_medicamento(self, id_nt: int, id_item: int, pob: int, cu: float) -> dict:
        self._nt_en_proyeccion(id_nt, "editar medicamentos")
        if not self.repo.medicamento_en_nt(id_nt, id_item):
            raise ErrorNegocio("El medicamento no pertenece a esta NT.", 404)
        self.repo.actualizar_medicamento(id_nt, id_item, max(0, int(pob or 0)), max(0.0, float(cu or 0)))
        return self._commit_y_resumen(id_nt)

    def eliminar_medicamento(self, id_nt: int, id_item: int) -> dict:
        self._nt_en_proyeccion(id_nt, "eliminar medicamentos")
        if self.repo.eliminar_medicamento(id_nt, id_item) == 0:
            raise ErrorNegocio("El medicamento no pertenece a esta NT.", 404)
        return self._commit_y_resumen(id_nt)

    # ─────────────── GUARDAR (Editar NT en ① Proyección) ───────────────
    def guardar_proyeccion(self, id_nt: int, eliminar_servicios: list[int], eliminar_medicamentos: list[int],
                           medicamentos: list[dict], usuario: int | None) -> dict:
        """Botón «Guardar» de Editar NT: aplica TODOS los ajustes pendientes de la vista en UNA
        transacción acotada a ESTA NT: elimina servicios y medicamentos, actualiza población /
        costo unitario de medicamentos, recalcula los costos (Resumen NT) y audita.
        Solo en ① Proyección (En proyección / Devuelta). Si una fila no es de esta NT → 404 y no se
        guarda nada (todo o nada)."""
        nt = self._nt_en_proyeccion(id_nt, "guardar la NT")
        antes = self._resumen(id_nt)
        svc_ids = sorted({int(i) for i in eliminar_servicios or []})
        med_ids = sorted({int(i) for i in eliminar_medicamentos or []})
        # Validación previa: toda fila indicada debe pertenecer a esta NT
        ajenos = [f"servicio #{i}" for i in svc_ids if not self.repo.servicio_en_nt(id_nt, i)]
        ajenos += [f"medicamento #{i}" for i in med_ids if not self.repo.medicamento_en_nt(id_nt, i)]
        ajenos += [f"medicamento #{m['id']}" for m in medicamentos or []
                   if int(m["id"]) not in med_ids and not self.repo.medicamento_en_nt(id_nt, int(m["id"]))]
        if ajenos:
            self.db.rollback()
            raise ErrorNegocio(f"No pertenecen a la NT {nt['codigo_nt']}: {', '.join(ajenos)}. "
                               "No se guardó ningún cambio.", 404)
        for i in svc_ids:
            self.repo.eliminar_servicio(id_nt, i)
        for i in med_ids:
            self.repo.eliminar_medicamento(id_nt, i)
        editados = [m for m in medicamentos or [] if int(m["id"]) not in med_ids]   # los eliminados no se editan
        for m in editados:
            self.repo.actualizar_medicamento(id_nt, int(m["id"]), max(0, int(m.get("poblacion") or 0)),
                                             max(0.0, float(m.get("costo_unitario") or 0)))
        despues = self.repo.recalcular_totales(id_nt)
        auditoria_service.registrar(
            self.db, usuario, "notas_tecnicas", id_nt, "GUARDAR_PROYECCION",
            antes=antes,
            despues={**despues, "codigo_nt": nt["codigo_nt"], "servicios_eliminados": svc_ids,
                     "medicamentos_eliminados": med_ids, "medicamentos_editados": [int(m["id"]) for m in editados]})
        self.db.commit()
        return {**despues, "servicios_eliminados": len(svc_ids), "medicamentos_eliminados": len(med_ids),
                "medicamentos_editados": len(editados)}

    # ─────────────── EXCEL de población: PLANTILLA OFICIAL de Nota Técnica ───────────────
    def excel_poblacion(self, id_nt: int) -> tuple[bytes, str]:
        """Genera el Excel de la NT con la PLANTILLA ASIGNADA AL PRESTADOR de la NT
        (prestadores.id_plantilla → plantillas_nt, Control plantillas) o, si no tiene, con la
        PREDETERMINADA. El archivo se lee de la carpeta PLANTILLAS_DIR. Conserva las hojas fijas:
          · BASE POBLACION SUCEPTIBLE (24 col.) ← base_pob_suceptible, desde la fila 2
          · BASE POBLACÓN OBJETO      (18 col.) ← base_pob_objeto, desde la fila 2
          · NT_RCV (u «NT_RCV OK»): Código NT («Id») y datos básicos de la NT en la columna C; desde la
            fila «PATOLOGIA» los servicios y medicamentos VIGENTES de la NT con las columnas y fórmulas
            de la Plantilla 2027 V2 (K, L, M, O y totales); lo demás intacto (Excel recalcula al abrir)
        Sin plantilla (ni predeterminada) → ErrorNegocio 409 «Plantilla no disponible…»; archivo
        ausente → 409 «La plantilla X no se encuentra; vuelva a cargarla en Control plantillas».

        Susceptible: registros marcados con user_asignado = código de la NT.
        Objeto: registros del prestador de la NT (cod_habilitacion)."""
        from app.services import plantilla_nt_excel as plantilla
        from app.services.control_plantillas_service import ControlPlantillasService

        nt = self._nt_o_404(id_nt)
        codigo = nt["codigo_nt"]
        cod_hab = nt.get("codigo_habilitacion") or ""
        periodo = self.repo.periodo_nt(id_nt)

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
        # (los mismos con que SONTEC calculó la NT).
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
            r["direccion"],                # Q  DIRECCION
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

        # Plantilla asignada al PRESTADOR de la NT (prestadores.id_plantilla) y datos básicos de la NT
        # para el bloque C4:C16 de «NT_RCV OK» (el Código NT va en C4, «ID»)
        d = self.db.execute(text("""
            SELECT nt.codigo_nt, p.id_plantilla, p.razon_social, p.nit, p.codigo_habilitacion,
                   p.departamento, p.municipio, db.regimen, db.numero_contrato, db.periodo_meses,
                   db.modalidad_pago, db.fecha_inicio, db.fecha_fin,
                   COALESCE(nt.valor_total_servicios, 0) + COALESCE(nt.valor_total_medicamentos, 0) AS valor_nt
            FROM notas_tecnicas nt
            JOIN prestadores p ON p.id = nt.id_prestador
            LEFT JOIN nt_cv_datos_basicos db ON db.id_nota_tecnica = nt.id
            WHERE nt.id = :id"""), {"id": id_nt}).mappings().first() or {}
        razon = d.get("razon_social") or "de la NT"
        # Archivo de la plantilla del prestador o de la predeterminada (errores claros si falta)
        ruta_plantilla, nombre_plantilla = ControlPlantillasService(self.db).archivo_para_prestador(
            d.get("id_plantilla"), razon)

        def _mayus(v):
            # Como los escribe la plantilla: SUBSIDIADO, CAPITA (mayúsculas, sin tildes)
            return geo_catalogo.norm(v) if v else None

        def _fecha(v):
            return v.strftime("%d/%m/%Y") if v else None

        datos_basicos = {
            "codigo_nt": codigo,                       # C4  ID → Código NT (nombre de la NT)
            "departamento": d.get("departamento"),     # C5
            "municipio": d.get("municipio"),           # C6
            "nit": _texto(d.get("nit")),               # C7
            "codigo_habilitacion": _texto(d.get("codigo_habilitacion")),   # C8
            "razon_social": d.get("razon_social"),     # C9
            "regimen": _mayus(d.get("regimen")),       # C10
            "numero_contrato": _texto(d.get("numero_contrato")),           # C11
            # PERIODO de la NT (DATEDIF de las fechas del contrato si las hay): lo usan las fórmulas
            "periodo_meses": periodo,
            "valor_nt": d.get("valor_nt"),             # se reemplaza por =Σ O + Σ N (fórmula)
            "modalidad_pago": _mayus(d.get("modalidad_pago")),             # C14
            "fecha_inicio": _fecha(d.get("fecha_inicio")),                 # C15
            "fecha_fin": _fecha(d.get("fecha_fin")),                       # C16
        }
        # Servicios y medicamentos VIGENTES de la NT (sin los excluidos en Concertación), calculados con
        # la función única para el PERIODO de la NT (los valores van como resultado de las fórmulas)
        # (como en la V2: patología MIXTO y estadios 4 y 5 como número)
        servicios = [{**s, "estadio": _estadio(s.get("estadio"))}
                     for s in self._servicios_calculados(id_nt) if not s.get("excluido_concertacion")]
        medicamentos = [m for m in self._medicamentos_calculados(id_nt) if not m.get("excluido_concertacion")]
        try:
            contenido = plantilla.generar(susceptible, objeto, ruta_plantilla, datos_basicos,
                                          servicios=servicios, medicamentos=medicamentos)
        except plantilla.PlantillaNoDisponible as e:
            raise ErrorNegocio(f"Plantilla no disponible: {e}.", 409)
        except FileNotFoundError:
            # El archivo se borró entre la verificación y la lectura
            raise ErrorNegocio(f"La plantilla «{nombre_plantilla}» no se encuentra; vuelva a cargarla en "
                               "Control plantillas.", 409)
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
