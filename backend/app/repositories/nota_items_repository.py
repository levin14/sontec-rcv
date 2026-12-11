"""Acceso a datos de los ítems de una Nota Técnica NT-RCCVM:
servicios/tecnologías, medicamentos y las bases de población (susceptible/objeto).

Toda consulta/operación va acotada por el id de la NT (no afecta otras NT).
Servicios: frec_anual_cache (K FRECUENCIA DE USO) y frec_mensual_cache (K / P) los calcula
recalcular_servicios() con la función ÚNICA app.services.calculo_servicio (fórmulas de la Plantilla Nota
Técnica 2027 V2) para el PERIODO de la NT; costo_total (O VALOR TOTAL = tarifa × K × población) lo
mantiene la base (trigger del script 46). Medicamentos: el COSTO DEL PERÍODO (N = frec. mensual ×
población × P × costo unitario) lo calcula calcular_medicamento y el total, total_medicamentos;
costo_anual sigue siendo una columna GENERADA en la BD (referencia a 12 meses, solo informativa: nunca se escribe).
"""
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.services import filtro_prestador
from app.services.calculo_servicio import (calcular_medicamento, calcular_servicio, periodo_valido,
                                           total_medicamentos)


class NotaItemsRepository:
    def __init__(self, db: Session):
        self.db = db

    # ══════════════════ SERVICIOS Y TECNOLOGÍAS ══════════════════
    def listar_servicios(self, id_nt: int) -> list[dict]:
        """Servicios de la NT unidos al catálogo para traer los campos de display."""
        sql = text("""
            SELECT s.id, s.id_catalogo, s.poblacion_esperada,
                   s.frec_anual_cache  AS frec_anual,
                   s.frec_mensual_cache AS frec_mensual,
                   s.tarifa, s.costo_total, s.excluido_concertacion,
                   c.patologia, c.estadio, c.servicios_habilitados, c.sexo, c.agrupador,
                   c.desc_agrupador, c.codigo_cups, c.descripcion, c.frec_gpc
            FROM nt_cv_servicios_nt s
            JOIN nt_cv_catalogo_servicios c ON c.id = s.id_catalogo
            WHERE s.id_nota_tecnica = :id
            ORDER BY s.id
        """)
        return [dict(r._mapping) for r in self.db.execute(sql, {"id": id_nt})]

    def servicio_en_nt(self, id_nt: int, id_item: int) -> dict | None:
        r = self.db.execute(text(
            "SELECT * FROM nt_cv_servicios_nt WHERE id = :it AND id_nota_tecnica = :id"),
            {"it": id_item, "id": id_nt}).first()
        return dict(r._mapping) if r else None

    def catalogo_servicio(self, id_cat: int) -> dict | None:
        r = self.db.execute(text(
            "SELECT id, patologia, estadio, sexo, codigo_cups, frec_anual, frec_mensual, tarifa_referencia "
            "FROM nt_cv_catalogo_servicios WHERE id = :id AND activo = TRUE"), {"id": id_cat}).first()
        return dict(r._mapping) if r else None

    def catalogo_en_nt(self, id_nt: int, id_cat: int) -> bool:
        """¿Ese servicio del catálogo ya está en la NT? (una fila por catálogo y NT)"""
        return self.db.execute(text(
            "SELECT 1 FROM nt_cv_servicios_nt WHERE id_nota_tecnica = :id AND id_catalogo = :cat"),
            {"id": id_nt, "cat": id_cat}).first() is not None

    def filas_poblacion_nt(self, id_nt: int) -> list[dict]:
        """Población guardada de la NT (patología, estadio y sexo), para calcular la Pob.Esp."""
        return [dict(r._mapping) for r in self.db.execute(text(
            "SELECT patologia, estadio AS estadio_erc, sexo AS genero FROM nt_cv_base_susceptible "
            "WHERE id_nota_tecnica = :id"), {"id": id_nt})]

    def agregar_servicio(self, id_nt: int, id_cat: int, pob: int, tarifa: int,
                         fa, fm) -> int:
        """Inserta (o actualiza si ya existe) un servicio del catálogo en la NT."""
        return int(self.db.execute(text("""
            INSERT INTO nt_cv_servicios_nt
                (id_nota_tecnica, id_catalogo, poblacion_esperada,
                 frec_anual_cache, frec_mensual_cache, tarifa)
            VALUES (:id, :cat, :pob, :fa, :fm, :tar)
            ON CONFLICT (id_nota_tecnica, id_catalogo)
            DO UPDATE SET poblacion_esperada = EXCLUDED.poblacion_esperada,
                          tarifa = EXCLUDED.tarifa
            RETURNING id
        """), {"id": id_nt, "cat": id_cat, "pob": pob, "tar": tarifa, "fa": fa, "fm": fm}).scalar())

    def asignar_tarifa_cups(self, id_nt: int, codigo_cups: str, tarifa: int) -> int:
        """Asigna la misma tarifa a TODAS las filas de servicios de ESTA NT cuyo
        catálogo tenga el código CUPS indicado (el costo se recalcula después con
        recalcular_totales). Devuelve cuántas filas cambió."""
        return self.db.execute(text("""
            UPDATE nt_cv_servicios_nt s SET tarifa = :tar
              FROM nt_cv_catalogo_servicios c
             WHERE c.id = s.id_catalogo
               AND s.id_nota_tecnica = :id
               AND TRIM(c.codigo_cups) = TRIM(:cups)
        """), {"tar": tarifa, "id": id_nt, "cups": codigo_cups}).rowcount or 0

    def tomar_tarifas_catalogo(self, id_nt: int) -> int:
        """VALOR UNITARIO de cada servicio de ESTA NT = tarifa actual del catálogo (tarifa_referencia).
        Solo cambia las filas cuya tarifa es distinta; no toca tarifa_enviada (versión enviada).
        Devuelve cuántas filas cambió (los totales los recalcula recalcular_totales y el trigger)."""
        return self.db.execute(text("""
            UPDATE nt_cv_servicios_nt s SET tarifa = COALESCE(c.tarifa_referencia, 0)
              FROM nt_cv_catalogo_servicios c
             WHERE c.id = s.id_catalogo
               AND s.id_nota_tecnica = :id
               AND s.tarifa IS DISTINCT FROM COALESCE(c.tarifa_referencia, 0)
        """), {"id": id_nt}).rowcount or 0

    def eliminar_servicio(self, id_nt: int, id_item: int) -> int:
        return self.db.execute(text(
            "DELETE FROM nt_cv_servicios_nt WHERE id = :it AND id_nota_tecnica = :id"),
            {"it": id_item, "id": id_nt}).rowcount or 0

    # ══════════════════ MEDICAMENTOS ══════════════════
    def listar_medicamentos(self, id_nt: int) -> list[dict]:
        sql = text("""
            SELECT m.id, m.id_catalogo, m.poblacion,
                   m.frec_mensual_cache AS frec_mensual,
                   m.costo_unitario, m.costo_anual, m.excluido_concertacion,
                   c.codigo_cum, c.codigo_atc, c.nombre, c.principio_activo, c.forma_farmaceutica,
                   c.concentracion, c.via_administracion, c.frec_diaria
            FROM nt_cv_medicamentos_nt m
            JOIN nt_cv_catalogo_medicamentos c ON c.id = m.id_catalogo
            WHERE m.id_nota_tecnica = :id
            ORDER BY m.id
        """)
        return [dict(r._mapping) for r in self.db.execute(sql, {"id": id_nt})]

    def medicamento_en_nt(self, id_nt: int, id_item: int) -> dict | None:
        r = self.db.execute(text(
            "SELECT * FROM nt_cv_medicamentos_nt WHERE id = :it AND id_nota_tecnica = :id"),
            {"it": id_item, "id": id_nt}).first()
        return dict(r._mapping) if r else None

    def catalogo_medicamento(self, id_cat: int) -> dict | None:
        r = self.db.execute(text(
            "SELECT id, frec_mensual, costo_unitario_referencia "
            "FROM nt_cv_catalogo_medicamentos WHERE id = :id AND activo = TRUE"), {"id": id_cat}).first()
        return dict(r._mapping) if r else None

    def agregar_medicamento(self, id_nt: int, id_cat: int, pob: int, cu: float, fm) -> int:
        return int(self.db.execute(text("""
            INSERT INTO nt_cv_medicamentos_nt
                (id_nota_tecnica, id_catalogo, poblacion, frec_mensual_cache, costo_unitario)
            VALUES (:id, :cat, :pob, :fm, :cu)
            ON CONFLICT (id_nota_tecnica, id_catalogo)
            DO UPDATE SET poblacion = EXCLUDED.poblacion, costo_unitario = EXCLUDED.costo_unitario
            RETURNING id
        """), {"id": id_nt, "cat": id_cat, "pob": pob, "cu": cu, "fm": fm}).scalar())

    def eliminar_medicamento(self, id_nt: int, id_item: int) -> int:
        return self.db.execute(text(
            "DELETE FROM nt_cv_medicamentos_nt WHERE id = :it AND id_nota_tecnica = :id"),
            {"it": id_item, "id": id_nt}).rowcount or 0

    # ══════════════════ VERSIÓN DE CONCERTACIÓN (migración 0007) ══════════════════
    # Las filas de servicios y medicamentos son las mismas en Proyección y Concertación. Lo que
    # Concertación quita se MARCA (excluido_concertacion), no se borra; al devolver se restaura.
    TABLAS_ITEMS = {"svc": "nt_cv_servicios_nt", "med": "nt_cv_medicamentos_nt"}   # lista cerrada

    def marcar_excluidos(self, id_nt: int, tipo: str, ids: list[int], excluir: bool, usuario: int | None) -> int:
        """Excluye (o restaura) en Concertación las filas indicadas de ESTA NT. Devuelve cuántas cambió."""
        if not ids:
            return 0
        tabla = self.TABLAS_ITEMS[tipo]
        return self.db.execute(text(f"""
            UPDATE {tabla}
               SET excluido_concertacion = :ex,
                   excluido_por = CASE WHEN :ex THEN :u ELSE NULL END,
                   excluido_en  = CASE WHEN :ex THEN NOW() ELSE NULL END
             WHERE id_nota_tecnica = :id AND id = ANY(:ids) AND excluido_concertacion <> :ex"""),
            {"ex": excluir, "u": usuario, "id": id_nt, "ids": list(ids)}).rowcount or 0

    def guardar_version_enviada(self, id_nt: int) -> None:
        """Al ENVIAR a concertación: guarda la tarifa de cada servicio y el período (lo que se
        restaura al devolver) y deja todas las filas vigentes (sin marcas)."""
        self.db.execute(text(
            "UPDATE nt_cv_servicios_nt SET tarifa_enviada = tarifa, excluido_concertacion = FALSE, "
            "excluido_por = NULL, excluido_en = NULL WHERE id_nota_tecnica = :id"), {"id": id_nt})
        self.db.execute(text(
            "UPDATE nt_cv_medicamentos_nt SET excluido_concertacion = FALSE, excluido_por = NULL, "
            "excluido_en = NULL WHERE id_nota_tecnica = :id"), {"id": id_nt})
        self.db.execute(text(
            "UPDATE nt_cv_datos_basicos SET periodo_meses_enviado = periodo_meses WHERE id_nota_tecnica = :id"),
            {"id": id_nt})

    def restaurar_version_enviada(self, id_nt: int) -> dict:
        """Al DEVOLVER: la NT vuelve EXACTAMENTE como se envió: quita las exclusiones de Concertación
        y restaura tarifas y período enviados. (Si la NT se envió antes de la migración 0007 no hay
        valores enviados guardados: se conservan los actuales.) Devuelve qué se restauró."""
        svc = self.db.execute(text(
            "SELECT COUNT(*) FILTER (WHERE excluido_concertacion) AS exc, "
            "COUNT(*) FILTER (WHERE tarifa_enviada IS NOT NULL AND tarifa_enviada <> tarifa) AS tar "
            "FROM nt_cv_servicios_nt WHERE id_nota_tecnica = :id"), {"id": id_nt}).one()
        med = self.db.execute(text(
            "SELECT COUNT(*) FROM nt_cv_medicamentos_nt WHERE id_nota_tecnica = :id AND excluido_concertacion"),
            {"id": id_nt}).scalar()
        per = self.db.execute(text(
            "SELECT periodo_meses, periodo_meses_enviado FROM nt_cv_datos_basicos WHERE id_nota_tecnica = :id"),
            {"id": id_nt}).first()
        self.db.execute(text(
            "UPDATE nt_cv_servicios_nt SET tarifa = COALESCE(tarifa_enviada, tarifa), excluido_concertacion = FALSE, "
            "excluido_por = NULL, excluido_en = NULL WHERE id_nota_tecnica = :id"), {"id": id_nt})
        self.db.execute(text(
            "UPDATE nt_cv_medicamentos_nt SET excluido_concertacion = FALSE, excluido_por = NULL, "
            "excluido_en = NULL WHERE id_nota_tecnica = :id"), {"id": id_nt})
        self.db.execute(text(
            "UPDATE nt_cv_datos_basicos SET periodo_meses = COALESCE(periodo_meses_enviado, periodo_meses) "
            "WHERE id_nota_tecnica = :id"), {"id": id_nt})
        return {"servicios_restaurados": int(svc.exc), "medicamentos_restaurados": int(med or 0),
                "tarifas_restauradas": int(svc.tar),
                "periodo": {"antes": per.periodo_meses if per else None,
                            "enviado": per.periodo_meses_enviado if per else None}}

    # ══════════════════ RECÁLCULO DE TOTALES ══════════════════
    def periodo_nt(self, id_nt: int) -> int:
        """PERIODO de la NT en meses (≥ 1; 12 si no hay datos básicos). Con contrato asignado es
        DATEDIF(fecha inicio; fecha fin + 1; "M") (se guarda en periodo_meses al asignarlo, y puede
        pasar de 12 meses); sin contrato, el período elegido en la NT o en Concertación."""
        p = self.db.execute(text("SELECT periodo_meses FROM nt_cv_datos_basicos WHERE id_nota_tecnica = :id"),
                            {"id": id_nt}).scalar()
        return periodo_valido(p or 12)

    def recalcular_servicios(self, id_nt: int) -> int:
        """Recalcula TODAS las filas de servicios de la NT con la función única calcular_servicio
        para el PERIODO de la NT: guarda K (frec_anual_cache) y K / P (frec_mensual_cache).
        costo_total (= tarifa × frec_anual_cache × poblacion_esperada = N × L = O, el mismo VALOR TOTAL
        de calcular_servicio) no se escribe aquí: lo mantiene el trigger del script 46 (o la base, si en
        esa instalación sigue siendo columna generada), también ante un UPDATE directo por SQL.
        Devuelve el total de servicios: Σ O (como el =SUM(O…) de la V2)."""
        p = self.periodo_nt(id_nt)
        filas = self.db.execute(text("""
            SELECT s.id, s.poblacion_esperada, s.tarifa, c.frec_gpc, s.excluido_concertacion
            FROM nt_cv_servicios_nt s JOIN nt_cv_catalogo_servicios c ON c.id = s.id_catalogo
            WHERE s.id_nota_tecnica = :id"""), {"id": id_nt}).mappings().all()
        cambios, total = [], 0
        for f in filas:
            r = calcular_servicio(p, f["frec_gpc"], f["poblacion_esperada"], f["tarifa"])
            cambios.append({"it": f["id"], "fa": r["frec_anual"], "fm": r["frec_mensual"]})
            # Σ O de las filas VIGENTES (sin las excluidas en Concertación): cuadra con la columna
            if not f["excluido_concertacion"]:
                total += r["costo_total"]
        if cambios:
            self.db.execute(text("""
                UPDATE nt_cv_servicios_nt SET frec_anual_cache = :fa, frec_mensual_cache = :fm
                WHERE id = :it"""), cambios)          # costo_total: la mantiene la base (script 46)
        return total

    def recalcular_totales(self, id_nt: int) -> dict:
        """Recalcula servicios y totales de la NT como la hoja NT_RCV de la Plantilla 2027 V2:
          · servicios     = Σ VALOR TOTAL (O = N × L) de las filas vigentes          (O592 =SUM(O…))
          · medicamentos  = Σ COSTO DEL PERÍODO (N = J × P × L) de las vigentes      (N687 =SUM(N…))
          · valor de la NT = servicios + medicamentos                                (C15 VALOR CONTRATADO)
        El trigger del script 46 hace el mismo cálculo en la base cada vez que cambia una fila (tarifa,
        costo unitario, población…), así los totales quedan al día también tras un UPDATE por SQL."""
        p = self.periodo_nt(id_nt)
        svc = self.recalcular_servicios(id_nt)
        meds = self.db.execute(text(
            "SELECT poblacion, frec_mensual_cache, costo_unitario FROM nt_cv_medicamentos_nt "
            "WHERE id_nota_tecnica=:id AND NOT excluido_concertacion"), {"id": id_nt}).all()
        # Σ N sin redondear por fila; el total se redondea a pesos una sola vez (como Excel)
        med = total_medicamentos(calcular_medicamento(m[0], m[1], m[2], p)["costo_periodo"] for m in meds)
        self.db.execute(text(
            "UPDATE notas_tecnicas SET valor_total_servicios=:s, valor_total_medicamentos=:m, "
            "updated_at=NOW() WHERE id=:id"), {"s": svc, "m": med, "id": id_nt})
        self.db.execute(text(
            "UPDATE nt_cv_datos_basicos SET valor_nota_tecnica = :v WHERE id_nota_tecnica=:id"),
            {"v": svc + med, "id": id_nt})
        return {"valor_total_servicios": svc, "valor_total_medicamentos": med, "valor_total": svc + med,
                "periodo_meses": p}

    # ══════════════════ POBLACIÓN SUSCEPTIBLE (snapshot de la NT) ══════════════════
    def _where_sus(self, id_nt: int, f: dict) -> tuple[str, dict]:
        cond = ["id_nota_tecnica = :id"]
        params: dict = {"id": id_nt}
        if f.get("patologia"):
            cond.append("UPPER(TRIM(patologia)) = UPPER(TRIM(:pat))"); params["pat"] = f["patologia"]
        if f.get("estadio"):
            cond.append("UPPER(TRIM(estadio)) = UPPER(TRIM(:est))"); params["est"] = f["estadio"]
        if f.get("q"):
            cond.append("(identificacion ILIKE :q OR ips_primaria ILIKE :q "
                        "OR municipio ILIKE :q OR nombre1 ILIKE :q)")
            params["q"] = f"%{f['q']}%"
        return " AND ".join(cond), params

    def listar_susceptible(self, id_nt: int, f: dict, pagina: int, por_pagina: int) -> dict:
        where, params = self._where_sus(id_nt, f)
        total = int(self.db.execute(
            text(f"SELECT COUNT(*) FROM nt_cv_base_susceptible WHERE {where}"), params).scalar() or 0)
        off = (max(1, pagina) - 1) * por_pagina
        p2 = dict(params, lim=por_pagina, off=off)
        filas = [dict(r._mapping) for r in self.db.execute(text(f"""
            SELECT id, tipo_documento, identificacion, sexo, fecha_nacimiento, edad,
                   TRIM(CONCAT_WS(' ', nombre1, nombre2, apellido1, apellido2)) AS nombre,
                   codigo_habilitacion, ips_primaria, departamento, municipio, regimen,
                   patologia, resultado_creatinina, fecha_creatinina, tasa_filtracion, estadio
            FROM nt_cv_base_susceptible WHERE {where}
            ORDER BY id LIMIT :lim OFFSET :off"""), p2)]
        return {"total": total, "pagina": pagina,
                "paginas": max(1, -(-total // por_pagina)), "data": filas}

    def conteos_susceptible(self, id_nt: int) -> dict:
        r = self.db.execute(text("""
            SELECT COUNT(*) AS total,
                   COUNT(*) FILTER (WHERE UPPER(TRIM(sexo)) = 'F') AS femenino,
                   COUNT(*) FILTER (WHERE UPPER(TRIM(sexo)) = 'M') AS masculino
            FROM nt_cv_base_susceptible WHERE id_nota_tecnica = :id
        """), {"id": id_nt}).first()
        return dict(r._mapping) if r else {"total": 0, "femenino": 0, "masculino": 0}

    def valores_filtro_susceptible(self, id_nt: int) -> dict:
        """Patologías y estadios REALES presentes en la NT (para los filtros)."""
        pats = [r[0] for r in self.db.execute(text(
            "SELECT DISTINCT patologia FROM nt_cv_base_susceptible "
            "WHERE id_nota_tecnica=:id AND patologia IS NOT NULL AND patologia<>'' ORDER BY patologia"),
            {"id": id_nt})]
        ests = [r[0] for r in self.db.execute(text(
            "SELECT DISTINCT estadio FROM nt_cv_base_susceptible "
            "WHERE id_nota_tecnica=:id AND estadio IS NOT NULL AND estadio<>'' ORDER BY estadio"),
            {"id": id_nt})]
        return {"patologias": pats, "estadios": ests}

    # ══════════ POBLACIÓN OBJETO (base_pob_objeto con el filtro ÚNICO de la NT, filtro_prestador) ══════════
    def listar_objeto(self, f: dict, pagina: int, por_pagina: int) -> dict:
        """f: filtro_prestador.de_nt (código, razón social, departamento, municipio, régimen, zona,
        modalidad de pago y sin asignar a otra NT)."""
        total = filtro_prestador.contar_objeto(self.db, f)
        off = (max(1, pagina) - 1) * por_pagina
        filas = filtro_prestador.filas_objeto(self.db, f, """
            id, tipo_id AS tipo_documento, identificacion, genero AS sexo,
            fecha_nacimiento, edad,
            -- La carga nueva guarda el nombre en nombre_completo; las anteriores, en partes
            COALESCE(NULLIF(TRIM(nombre_completo), ''),
                     TRIM(CONCAT_WS(' ', nombre1, nombre2, apellido1, apellido2))) AS nombre,
            cod_habilitacion AS codigo_habilitacion, razon_social AS ips_primaria,
            departamento, municipio, regimen, estado""",
            limite=por_pagina, desplazamiento=off)
        return {"total": total, "pagina": pagina,
                "paginas": max(1, -(-total // por_pagina)), "data": filas}

    def conteos_objeto(self, f: dict) -> dict:
        return filtro_prestador.conteos_objeto(self.db, f)
