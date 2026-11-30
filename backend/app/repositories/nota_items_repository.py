"""Acceso a datos de los ítems de una Nota Técnica NT-RCV:
servicios/tecnologías, medicamentos y las bases de población (susceptible/objeto).

Toda consulta/operación va acotada por el id de la NT (no afecta otras NT).
Servicios: frec_anual_cache, frec_mensual_cache y costo_total los calcula recalcular_servicios()
con la función ÚNICA app.services.calculo_servicio (fórmulas de la plantilla NT_RCV) para el
período de la NT. costo_total = COSTO TOTAL mensual (N = tarifa × cumplimiento mensual × servicios
habilitados). Medicamentos: costo_anual sigue siendo una columna GENERADA en la BD.
"""
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.services.calculo_servicio import calcular_servicio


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
                   s.tarifa, s.costo_total,
                   c.patologia, c.estadio, c.codigo_cups, c.descripcion,
                   c.desc_agrupador, c.frec_gpc, c.servicios_habilitados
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
            "SELECT id, frec_anual, frec_mensual, tarifa_referencia "
            "FROM nt_cv_catalogo_servicios WHERE id = :id AND activo = TRUE"), {"id": id_cat}).first()
        return dict(r._mapping) if r else None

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

    def actualizar_servicio(self, id_nt: int, id_item: int, pob: int, tarifa: int) -> None:
        self.db.execute(text("""
            UPDATE nt_cv_servicios_nt SET poblacion_esperada = :pob, tarifa = :tar
            WHERE id = :it AND id_nota_tecnica = :id
        """), {"pob": pob, "tar": tarifa, "it": id_item, "id": id_nt})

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

    def eliminar_servicio(self, id_nt: int, id_item: int) -> int:
        return self.db.execute(text(
            "DELETE FROM nt_cv_servicios_nt WHERE id = :it AND id_nota_tecnica = :id"),
            {"it": id_item, "id": id_nt}).rowcount or 0

    # ══════════════════ MEDICAMENTOS ══════════════════
    def listar_medicamentos(self, id_nt: int) -> list[dict]:
        sql = text("""
            SELECT m.id, m.id_catalogo, m.poblacion,
                   m.frec_mensual_cache AS frec_mensual,
                   m.costo_unitario, m.costo_anual,
                   c.codigo_cum, c.nombre, c.principio_activo, c.concentracion,
                   c.via_administracion, c.frec_diaria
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

    def agregar_medicamento(self, id_nt: int, id_cat: int, pob: int, cu: int, fm) -> int:
        return int(self.db.execute(text("""
            INSERT INTO nt_cv_medicamentos_nt
                (id_nota_tecnica, id_catalogo, poblacion, frec_mensual_cache, costo_unitario)
            VALUES (:id, :cat, :pob, :fm, :cu)
            ON CONFLICT (id_nota_tecnica, id_catalogo)
            DO UPDATE SET poblacion = EXCLUDED.poblacion, costo_unitario = EXCLUDED.costo_unitario
            RETURNING id
        """), {"id": id_nt, "cat": id_cat, "pob": pob, "cu": cu, "fm": fm}).scalar())

    def actualizar_medicamento(self, id_nt: int, id_item: int, pob: int, cu: int) -> None:
        self.db.execute(text("""
            UPDATE nt_cv_medicamentos_nt SET poblacion = :pob, costo_unitario = :cu
            WHERE id = :it AND id_nota_tecnica = :id
        """), {"pob": pob, "cu": cu, "it": id_item, "id": id_nt})

    def eliminar_medicamento(self, id_nt: int, id_item: int) -> int:
        return self.db.execute(text(
            "DELETE FROM nt_cv_medicamentos_nt WHERE id = :it AND id_nota_tecnica = :id"),
            {"it": id_item, "id": id_nt}).rowcount or 0

    # ══════════════════ RECÁLCULO DE TOTALES ══════════════════
    def periodo_nt(self, id_nt: int) -> int:
        """Meses a contratar de la NT (1 a 12; 12 si no hay datos básicos)."""
        p = self.db.execute(text("SELECT periodo_meses FROM nt_cv_datos_basicos WHERE id_nota_tecnica = :id"),
                            {"id": id_nt}).scalar()
        return max(1, min(12, int(p or 12)))

    def recalcular_servicios(self, id_nt: int) -> int:
        """Recalcula TODAS las filas de servicios de la NT con la función única
        calcular_servicio para el período de la NT: guarda frecuencias (H, I) y el COSTO TOTAL
        mensual (N). Devuelve el valor de los servicios en el período (Σ N × P)."""
        p = self.periodo_nt(id_nt)
        filas = self.db.execute(text("""
            SELECT s.id, s.poblacion_esperada, s.tarifa, c.frec_gpc, c.servicios_habilitados
            FROM nt_cv_servicios_nt s JOIN nt_cv_catalogo_servicios c ON c.id = s.id_catalogo
            WHERE s.id_nota_tecnica = :id"""), {"id": id_nt}).mappings().all()
        cambios, total = [], 0
        for f in filas:
            r = calcular_servicio(p, f["frec_gpc"], f["poblacion_esperada"], f["tarifa"], f["servicios_habilitados"])
            cambios.append({"it": f["id"], "fa": r["frec_anual"], "fm": r["frec_mensual"], "n": r["costo_total"]})
            total += r["valor_periodo"]
        if cambios:
            self.db.execute(text("""
                UPDATE nt_cv_servicios_nt SET frec_anual_cache = :fa, frec_mensual_cache = :fm, costo_total = :n
                WHERE id = :it"""), cambios)
        return total

    def recalcular_totales(self, id_nt: int) -> dict:
        """Recalcula servicios y totales de la NT. TODOS los valores son del PERÍODO de la NT:
          · servicios     = Σ (COSTO TOTAL mensual × período)        (fórmulas de la plantilla)
          · medicamentos  = Σ costo_anual × período / 12             (costo_anual: columna generada)
          · valor de la NT = servicios + medicamentos"""
        p = self.periodo_nt(id_nt)
        svc = self.recalcular_servicios(id_nt)
        med_anual = float(self.db.execute(text(
            "SELECT COALESCE(SUM(costo_anual),0) FROM nt_cv_medicamentos_nt WHERE id_nota_tecnica=:id"),
            {"id": id_nt}).scalar() or 0)
        med = round(med_anual * p / 12)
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

    # ══════════════════ POBLACIÓN OBJETO (base_pob_objeto por prestador) ══════════════════
    def listar_objeto(self, cod_hab: str, pagina: int, por_pagina: int) -> dict:
        cond = "TRIM(cod_habilitacion) = TRIM(:c)"
        params = {"c": cod_hab}
        total = int(self.db.execute(
            text(f"SELECT COUNT(*) FROM base_pob_objeto WHERE {cond}"), params).scalar() or 0)
        off = (max(1, pagina) - 1) * por_pagina
        p2 = dict(params, lim=por_pagina, off=off)
        filas = [dict(r._mapping) for r in self.db.execute(text(f"""
            SELECT id, tipo_id AS tipo_documento, identificacion, genero AS sexo,
                   fecha_nacimiento, edad,
                   -- La carga nueva guarda el nombre en nombre_completo; las anteriores, en partes
                   COALESCE(NULLIF(TRIM(nombre_completo), ''),
                            TRIM(CONCAT_WS(' ', nombre1, nombre2, apellido1, apellido2))) AS nombre,
                   cod_habilitacion AS codigo_habilitacion, razon_social AS ips_primaria,
                   departamento, municipio, regimen, estado
            FROM base_pob_objeto WHERE {cond}
            ORDER BY id LIMIT :lim OFFSET :off"""), p2)]
        return {"total": total, "pagina": pagina,
                "paginas": max(1, -(-total // por_pagina)), "data": filas}

    def conteos_objeto(self, cod_hab: str) -> dict:
        r = self.db.execute(text("""
            SELECT COUNT(*) AS total,
                   COUNT(*) FILTER (WHERE UPPER(TRIM(genero)) = 'F') AS femenino,
                   COUNT(*) FILTER (WHERE UPPER(TRIM(genero)) = 'M') AS masculino
            FROM base_pob_objeto WHERE TRIM(cod_habilitacion) = TRIM(:c)
        """), {"c": cod_hab}).first()
        return dict(r._mapping) if r else {"total": 0, "femenino": 0, "masculino": 0}
