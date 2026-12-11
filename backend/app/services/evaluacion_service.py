"""Servicio del módulo Evaluación de Nota Técnica.

Flujo (equivalente al de EvaluarNT, pero guardado en PostgreSQL):
  1) calcular(): se carga el Excel de RIPS para una NT + año + trimestre; el motor cuenta lo
     EJECUTADO por actividad y mes, y el resultado queda como BORRADOR (si ya había un borrador
     de ese periodo, se recalcula; las observaciones por actividad se conservan).
  2) guardar(): observaciones generales y por actividad (solo en BORRADOR).
  3) cerrar(): la evaluación queda CERRADA (solo lectura).
  4) diagnosticar(): para una actividad, en qué filtro se pierden los registros RIPS.
  5) exportar_excel(): reporte de la evaluación.
Cada acción queda en auditoria_log. El estado de la NT no cambia.
"""
import io
from datetime import date

from sqlalchemy.orm import Session

from app.core import ciclo_nt
from app.core.responses import ErrorNegocio
from app.repositories.evaluacion_repository import EvaluacionRepository
from app.repositories.nota_tecnica_repository import NotaTecnicaRepository
from app.services import auditoria_service, nombre_archivo
from app.services import evaluacion_motor as motor

# Umbrales del semáforo de cumplimiento (%): verde ≥ 90, amarillo 70–89, rojo < 70
UMBRAL_VERDE, UMBRAL_AMARILLO = 90, 70


def semaforo(cumplimiento) -> str | None:
    if cumplimiento is None:
        return None
    c = float(cumplimiento)
    return "verde" if c >= UMBRAL_VERDE else "amarillo" if c >= UMBRAL_AMARILLO else "rojo"


class EvaluacionService:
    def __init__(self, db: Session):
        self.db = db
        self.repo = EvaluacionRepository(db)

    # ── Listado ──
    def notas(self, anio: int | None = None, estado: str | None = None,
              depto: str | None = None, mun: str | None = None) -> list[dict]:
        """Submódulo «Evaluación NT» (realizar la evaluación): SOLO las NT pendientes de evaluar
        («En evaluación»). Las ya «Evaluadas» se consultan en el submódulo «NT Evaluadas».
        anio: año de la NT (código NT); None = todos los años."""
        estado = ciclo_nt.estado_filtro(estado, "evaluacion") or "EN_EVALUACION"
        notas = self.repo.notas_evaluables(anio, estado, depto, mun)   # depto/mun: del prestador
        for n in notas:
            for e in n["evaluaciones"]:
                e["semaforo"] = semaforo(e["cumplimiento"])
        return notas

    # ── Cálculo (crea o actualiza el borrador del periodo) ──
    def calcular(self, id_nt: int, anio: int, trimestre: int, meses: list[str],
                 desde: date | None, hasta: date | None, nombre_archivo: str, contenido: bytes,
                 usuario: int) -> dict:
        nt = self.repo.nota(id_nt)
        if not nt:
            raise ErrorNegocio("Nota técnica no encontrada.", 404)
        # Ciclo de vida: solo se evalúa en ③ (En evaluación). Una NT contratada debe enviarse
        # antes desde Concertación; una NT Evaluada ya no admite nuevas evaluaciones.
        ciclo_nt.exigir_etapa(nt, ciclo_nt.EVALUACION, "calcular una evaluación")
        if trimestre not in motor.TRIMESTRES:
            raise ErrorNegocio("Trimestre no válido (1 a 4).", 422)
        if not 2000 <= anio <= 2100:
            raise ErrorNegocio("Año no válido.", 422)
        meses_trim = motor.TRIMESTRES[trimestre]
        # Cada posición del trimestre (mes 1, 2, 3) se evalúa solo si viene marcada
        sel = {motor.normalizar_mes(m) for m in meses if m}
        meses_eval = [m if m in sel else None for m in meses_trim]
        if not any(meses_eval):
            raise ErrorNegocio("Seleccione al menos un mes del trimestre.", 422)
        if desde and hasta and hasta < desde:
            raise ErrorNegocio("La fecha final no puede ser anterior a la inicial.", 422)

        previa = self.repo.evaluacion_periodo(id_nt, anio, trimestre)
        if previa and previa["estado"] == "CERRADA":
            raise ErrorNegocio(f"La evaluación del trimestre {trimestre} de {anio} ya está cerrada; no se puede recalcular.", 409)

        actividades = self.repo.actividades_nt(id_nt)
        if not actividades:
            raise ErrorNegocio("La NT no tiene actividades (servicios y tecnologías) para evaluar.", 409)

        # Motor: leer RIPS → acotar al prestador de la NT → rango de fechas → contar
        rips = motor.leer_rips(contenido)
        registros, criterio = motor.seleccionar_prestador(
            rips["registros"], nt["numero_contrato"], nt["nit"], nt["departamento"], nt["municipio"])
        registros = motor.filtrar_por_fecha(registros, desde, hasta)
        detalle, combos = motor.evaluar(actividades, registros, meses_eval)
        sin_conc = motor.no_conciliados(registros, combos, meses_eval)

        meses_n = {m for m in meses_eval if m}
        en_meses = [r for r in registros if r["mes"] in meses_n]
        n_sin = sum(s["registros"] for s in sin_conc)
        n_meses = len(meses_n)
        programado = sum(float(d["programado_mes"] or 0) for d in detalle) * n_meses
        ejecutado = sum(d["ejecutado_total"] for d in detalle)
        cab = {
            "id_nt": id_nt, "anio": anio, "trimestre": trimestre, "meses": ",".join(m for m in meses_eval if m),
            "desde": desde, "hasta": hasta, "criterio": criterio, "archivo": (nombre_archivo or "")[:255],
            "total_rips": len(en_meses), "conciliados": len(en_meses) - n_sin, "sin_conciliar": n_sin,
            "programado": round(programado, 2), "ejecutado": ejecutado,
            "cumplimiento": round(ejecutado / programado * 100, 2) if programado > 0 else None,
            "usuario": usuario,
        }
        filas_det = [{
            "id_servicio_nt": d["id_servicio_nt"], "patologia": d["patologia"], "estadio": d["estadio"],
            "codigo_cups": d["codigo_cups"], "descripcion": d["descripcion"], "programado_mes": d["programado_mes"],
            "m1": d["ejecutado"][0], "m2": d["ejecutado"][1], "m3": d["ejecutado"][2],
            "ejecutado_total": d["ejecutado_total"], "cumplimiento": d["cumplimiento"],
        } for d in detalle]
        filas_rips = [{"mes": r["mes"][:12], "patologia": r["patologia"][:40], "estadio": r["estadio"][:40],
                       "codigo": r["codigo"][:40], "fecha": r["fecha"], "departamento": r["departamento"][:100],
                       "municipio": r["municipio"][:100]} for r in registros]

        id_eval = self.repo.guardar_calculo(previa["id"] if previa else None, cab, filas_det, sin_conc, filas_rips)
        auditoria_service.registrar(self.db, usuario, "nt_evaluaciones", id_eval,
                                    "EVALUACION_RECALCULAR" if previa else "EVALUACION_CALCULAR",
                                    despues={"codigo_nt": nt["codigo_nt"], "anio": anio, "trimestre": trimestre,
                                             "meses": cab["meses"], "criterio": criterio, "archivo": cab["archivo"],
                                             "registros_rips": cab["total_rips"], "cumplimiento": cab["cumplimiento"]})
        self.db.commit()
        res = self.obtener(id_eval)
        res["lectura"] = {"hoja": rips["hoja"], "registros_archivo": len(rips["registros"]),
                          "registros_prestador": len(registros), "columnas": rips["columnas"]}
        return res

    # ── Separación de submódulos (se valida en el SERVIDOR, no solo en la interfaz) ──
    def exigir_submodulo(self, id_eval: int, submodulo: str) -> dict:
        """Cada evaluación pertenece a UN submódulo según el estado de su NT:
          · 'evaluar'   (Evaluación NT): NT aún «En evaluación» → se evalúa ahí.
          · 'evaluadas' (NT Evaluadas):  NT ya «Evaluada» → solo se consulta ahí.
        Así quien evalúa no consulta las evaluadas y quien consulta no entra a evaluar."""
        ev = self.repo.evaluacion(id_eval)
        if not ev:
            raise ErrorNegocio("Evaluación no encontrada.", 404)
        evaluada = ev["estado_nt"] == "EVALUADA"
        if submodulo == "evaluar" and evaluada:
            raise ErrorNegocio(f"La NT {ev['codigo_nt']} ya está «Evaluada»: su evaluación se consulta en "
                               "«NT Evaluadas».", 403)
        if submodulo == "evaluadas" and not evaluada:
            raise ErrorNegocio(f"La NT {ev['codigo_nt']} aún no está «Evaluada»: no aparece en «NT Evaluadas».", 404)
        return ev

    # ── Consulta ──
    def obtener(self, id_eval: int) -> dict:
        ev = self.repo.evaluacion(id_eval)
        if not ev:
            raise ErrorNegocio("Evaluación no encontrada.", 404)
        meses_trim = motor.TRIMESTRES[ev["trimestre"]]
        evaluados = set((ev["meses"] or "").split(","))
        ev["meses_trimestre"] = [{"mes": m, "evaluado": m in evaluados} for m in meses_trim]
        ev["semaforo"] = semaforo(ev["cumplimiento"])
        detalle = self.repo.detalle(id_eval)
        for d in detalle:
            prog = float(d["programado_mes"] or 0)
            d["cumplimiento_mes"] = [
                (round(v / prog * 100, 2) if (v is not None and prog > 0) else None)
                for v in (d["ejecutado_m1"], d["ejecutado_m2"], d["ejecutado_m3"])]
            d["semaforo"] = semaforo(d["cumplimiento"])
        ev["detalle"] = detalle
        ev["sin_conciliar"] = self.repo.sin_conciliar(id_eval)
        ev["umbrales"] = {"verde": UMBRAL_VERDE, "amarillo": UMBRAL_AMARILLO}
        return ev

    # ── Guardar observaciones / cerrar ──
    def _borrador(self, id_eval: int) -> dict:
        ev = self.repo.evaluacion(id_eval)
        if not ev:
            raise ErrorNegocio("Evaluación no encontrada.", 404)
        if ev["estado"] == "CERRADA":
            raise ErrorNegocio("La evaluación está cerrada; no se puede modificar.", 409)
        # Ciclo de vida: con la NT ya «Evaluada» no se modifican sus evaluaciones
        ciclo_nt.exigir_etapa(self.repo.nota(ev["id_nota_tecnica"]), ciclo_nt.EVALUACION, "modificar la evaluación")
        return ev

    # ── Cierre del ciclo de la NT: ③ En evaluación → Evaluada ──
    def finalizar_nt(self, id_nt: int, usuario: int) -> dict:
        """Marca la NT como EVALUADA. Requisitos: al menos una evaluación trimestral CERRADA
        y ningún borrador pendiente. Después la NT queda en solo lectura en Evaluación NT."""
        nt = self.repo.nota(id_nt)
        if not nt:
            raise ErrorNegocio("Nota técnica no encontrada.", 404)
        ciclo_nt.validar_transicion(nt, "finalizar_evaluacion")
        evs = [e for n in self.repo.notas_evaluables() if n["id"] == id_nt for e in n["evaluaciones"]]
        cerradas = [e for e in evs if e["estado"] == "CERRADA"]
        borradores = [f"T{e['trimestre']} {e['anio']}" for e in evs if e["estado"] == "BORRADOR"]
        if borradores:
            raise ErrorNegocio(f"Hay evaluaciones en borrador ({', '.join(borradores)}): ciérrelas antes de finalizar.", 409)
        if not cerradas:
            raise ErrorNegocio("Para finalizar, la NT debe tener al menos una evaluación trimestral cerrada.", 409)
        estado = ciclo_nt.transicionar(self.db, NotaTecnicaRepository(self.db), nt, "finalizar_evaluacion", usuario,
                                       detalle={"evaluaciones_cerradas": len(cerradas)})
        self.db.commit()
        return {"codigo_nt": nt["codigo_nt"], "estado": estado}

    def guardar(self, id_eval: int, observaciones: str | None, por_detalle: dict, usuario: int) -> dict:
        ev = self._borrador(id_eval)
        self.repo.guardar_observaciones(id_eval, (observaciones or "").strip() or None, por_detalle or {}, usuario)
        auditoria_service.registrar(self.db, usuario, "nt_evaluaciones", id_eval, "EVALUACION_GUARDAR",
                                    antes={"observaciones": ev["observaciones"]},
                                    despues={"observaciones": observaciones,
                                             "observaciones_actividad": len([v for v in (por_detalle or {}).values() if v])})
        self.db.commit()
        return self.obtener(id_eval)

    def cerrar(self, id_eval: int, usuario: int) -> dict:
        ev = self._borrador(id_eval)
        self.repo.cerrar(id_eval, usuario)
        auditoria_service.registrar(self.db, usuario, "nt_evaluaciones", id_eval, "EVALUACION_CERRAR",
                                    despues={"codigo_nt": ev["codigo_nt"], "anio": ev["anio"], "trimestre": ev["trimestre"],
                                             # Decimal de la BD → float (la auditoría se guarda como JSON)
                                             "cumplimiento": float(ev["cumplimiento"]) if ev["cumplimiento"] is not None else None})
        self.db.commit()
        return self.obtener(id_eval)

    # ── Diagnóstico de una actividad ──
    def diagnosticar(self, id_eval: int, id_detalle: int, mes: str) -> dict:
        det = next((d for d in self.repo.detalle(id_eval) if d["id"] == id_detalle), None)
        if not det:
            raise ErrorNegocio("Actividad no encontrada en la evaluación.", 404)
        registros = [{**r, "mes": r["mes"] or "", "patologia": r["patologia"] or "",
                      "estadio": r["estadio"] or "", "codigo": r["codigo"] or ""} for r in self.repo.rips(id_eval)]
        res = motor.diagnosticar(registros, det["patologia"], det["estadio"], det["codigo_cups"], mes)
        res["actividad"] = {k: det[k] for k in ("patologia", "estadio", "codigo_cups", "descripcion")}
        return res

    # ── Exportar a Excel ──
    def exportar_excel(self, id_eval: int) -> tuple[bytes, str, bool]:
        from openpyxl import Workbook
        from openpyxl.styles import Font, PatternFill, Alignment
        ev = self.obtener(id_eval)
        meses = [m["mes"] for m in ev["meses_trimestre"]]
        wb = Workbook()
        ws = wb.active
        ws.title = "Evaluación"
        negrita, gris = Font(bold=True), PatternFill("solid", fgColor="E7F0F1")
        info = [
            ("Nota técnica", ev["codigo_nt"]), ("Prestador", ev["prestador"]),
            ("N.º contrato", ev["numero_contrato"] or "—"), ("Periodo", f"Trimestre {ev['trimestre']} de {ev['anio']}"),
            ("Meses evaluados", ev["meses"].replace(",", ", ")), ("Archivo RIPS", ev["archivo_rips"]),
            ("Criterio de cruce", ev["criterio_cruce"]), ("Registros RIPS", ev["total_rips"]),
            ("Sin conciliar", ev["rips_sin_conciliar"]),
            ("Cumplimiento global (%)", float(ev["cumplimiento"]) if ev["cumplimiento"] is not None else "—"),
            ("Estado", ev["estado"]), ("Observaciones", ev["observaciones"] or ""),
        ]
        for i, (k, v) in enumerate(info, start=1):
            ws.cell(i, 1, k).font = negrita
            ws.cell(i, 2, v)
        fila = len(info) + 2
        enc = ["Patología", "Estadio", "CUPS", "Servicio / tecnología", "Programado mes"]
        for m in meses:
            enc += [f"Ejecutado {m}", f"Cumplimiento {m} (%)"]
        enc += ["Ejecutado trimestre", "Cumplimiento trimestre (%)", "Observación"]
        for j, h in enumerate(enc, start=1):
            c = ws.cell(fila, j, h)
            c.font, c.fill, c.alignment = negrita, gris, Alignment(wrap_text=True, vertical="center")
        for d in ev["detalle"]:
            fila += 1
            vals = [d["patologia"], d["estadio"], d["codigo_cups"], d["descripcion"], float(d["programado_mes"])]
            for k, v in enumerate((d["ejecutado_m1"], d["ejecutado_m2"], d["ejecutado_m3"])):
                vals += [v, d["cumplimiento_mes"][k]]
            vals += [d["ejecutado_total"], float(d["cumplimiento"]) if d["cumplimiento"] is not None else None,
                     d["observacion"] or ""]
            for j, v in enumerate(vals, start=1):
                ws.cell(fila, j, v)
        for col, ancho in zip("ABCDEFGHIJKLM", (10, 12, 10, 50, 12, 12, 14, 12, 14, 12, 14, 14, 40)):
            ws.column_dimensions[col].width = ancho
        ws2 = wb.create_sheet("Sin conciliar")
        ws2.append(["Mes", "Patología", "Estadio", "Código", "Registros"])
        for c in ws2[1]:
            c.font, c.fill = negrita, gris
        for s in ev["sin_conciliar"]:
            ws2.append([s["mes"], s["patologia"], s["estadio"], s["codigo"], s["registros"]])
        buf = io.BytesIO()
        wb.save(buf)
        # Nombre (función ÚNICA): "evaluacion-NT-RCCVM-20270001-52356-2027-T1.xlsx"; sin código DANE del
        # prestador, sin ese sufijo y sin_dane = True (el frontend avisa)
        nombre, sin_dane = nombre_archivo.nombre_excel_nt(
            ev["codigo_nt"], nombre_archivo.codigo_dane_de_nt(self.db, ev["id_nota_tecnica"]),
            prefijo="evaluacion", sufijos=(ev["anio"], f"T{ev['trimestre']}"))
        return buf.getvalue(), nombre, sin_dane
