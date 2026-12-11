"""Acceso a datos de los catálogos de servicios y medicamentos NT-RCCVM,
y de los catálogos de referencia CUPS / CUM-IUM."""
from sqlalchemy import text
from sqlalchemy.orm import Session


class CatalogoRepository:
    def __init__(self, db: Session):
        self.db = db

    # ─────────────── SERVICIOS ───────────────
    def listar_servicios(self, f: dict, pagina: int, por_pagina: int) -> dict:
        cond = ["1=1"]; p: dict = {}
        if f.get("q"):
            cond.append("(codigo_cups ILIKE :q OR descripcion ILIKE :q OR desc_agrupador ILIKE :q)")
            p["q"] = f"%{f['q']}%"
        if f.get("patologia"):
            cond.append("patologia = :pat"); p["pat"] = f["patologia"]
        if f.get("estadio"):
            cond.append("estadio = :est"); p["est"] = f["estadio"]
        if f.get("cups"):
            cond.append("codigo_cups ILIKE :cups"); p["cups"] = f"%{f['cups'].strip()}%"
        if f.get("activo") in ("0", "1"):
            cond.append("activo = :act"); p["act"] = (f["activo"] == "1")
        where = " AND ".join(cond)
        total = int(self.db.execute(
            text(f"SELECT COUNT(*) FROM nt_cv_catalogo_servicios WHERE {where}"), p).scalar() or 0)
        off = (max(1, pagina) - 1) * por_pagina
        p2 = dict(p, lim=por_pagina, off=off)
        filas = [dict(r._mapping) for r in self.db.execute(text(f"""
            SELECT c.*,
                   (SELECT COUNT(*) FROM nt_cv_servicios_nt s WHERE s.id_catalogo = c.id) AS en_uso
            FROM nt_cv_catalogo_servicios c
            WHERE {where} ORDER BY c.id LIMIT :lim OFFSET :off"""), p2)]
        return {"total": total, "pagina": pagina,
                "paginas": max(1, -(-total // por_pagina)), "data": filas}

    def crear_servicio(self, d: dict) -> int:
        return int(self.db.execute(text("""
            INSERT INTO nt_cv_catalogo_servicios
                (patologia, estadio, servicios_habilitados, sexo, codigo_cups, descripcion,
                 agrupador, desc_agrupador, frec_gpc, frec_anual, frec_mensual, tarifa_referencia, activo)
            VALUES (:patologia,:estadio,:hab,:sexo,:codigo_cups,:descripcion,:agrupador,:desc_agrupador,
                    :frec_gpc,:frec_anual,:frec_mensual,:tarifa_referencia,:activo)
            RETURNING id"""), d).scalar())

    def actualizar_servicio(self, id_: int, d: dict) -> None:
        d = dict(d, id=id_)
        self.db.execute(text("""
            UPDATE nt_cv_catalogo_servicios SET
                patologia=:patologia, estadio=:estadio, servicios_habilitados=:hab, sexo=:sexo,
                codigo_cups=:codigo_cups, descripcion=:descripcion, agrupador=:agrupador,
                desc_agrupador=:desc_agrupador, frec_gpc=:frec_gpc, frec_anual=:frec_anual,
                frec_mensual=:frec_mensual, tarifa_referencia=:tarifa_referencia, activo=:activo
            WHERE id=:id"""), d)

    # Columnas que se pueden igualar entre los registros de un mismo CUPS (nunca patología,
    # estadio ni estado: cada fila conserva los suyos). Lista cerrada: evita inyectar columnas.
    COLUMNAS_CUPS = ("descripcion", "agrupador", "desc_agrupador", "frec_gpc", "frec_anual",
                     "frec_mensual", "tarifa_referencia", "servicios_habilitados")

    def servicios_por_cups(self, codigo_cups: str, bloquear: bool = False) -> list[dict]:
        """Registros del catálogo con ese CUPS. bloquear=True los reserva (FOR UPDATE) hasta el
        commit, para que nadie los cambie a mitad de la actualización en grupo."""
        return [dict(r._mapping) for r in self.db.execute(text(
            "SELECT * FROM nt_cv_catalogo_servicios WHERE codigo_cups = :c ORDER BY id"
            + (" FOR UPDATE" if bloquear else "")), {"c": codigo_cups})]

    def actualizar_por_cups(self, codigo_cups: str, excluir_id: int, valores: dict) -> list[int]:
        """UPDATE de las columnas dadas en TODOS los registros del CUPS, salvo el ya editado."""
        cols = [c for c in valores if c in self.COLUMNAS_CUPS]
        if not cols:
            return []
        sets = ", ".join(f"{c} = :{c}" for c in cols)
        return list(self.db.execute(text(f"""
            UPDATE nt_cv_catalogo_servicios SET {sets}
            WHERE codigo_cups = :_cups AND id <> :_id RETURNING id"""),
            {**{c: valores[c] for c in cols}, "_cups": codigo_cups, "_id": excluir_id}).scalars())

    # ─────────────── MEDICAMENTOS ───────────────
    def listar_medicamentos(self, f: dict, pagina: int, por_pagina: int) -> dict:
        cond = ["1=1"]; p: dict = {}
        if f.get("q"):
            cond.append("(codigo_cum ILIKE :q OR codigo_atc ILIKE :q OR nombre ILIKE :q OR principio_activo ILIKE :q)")
            p["q"] = f"%{f['q']}%"
        if f.get("via"):
            cond.append("via_administracion = :via"); p["via"] = f["via"]
        if f.get("activo") in ("0", "1"):
            cond.append("activo = :act"); p["act"] = (f["activo"] == "1")
        where = " AND ".join(cond)
        total = int(self.db.execute(
            text(f"SELECT COUNT(*) FROM nt_cv_catalogo_medicamentos WHERE {where}"), p).scalar() or 0)
        off = (max(1, pagina) - 1) * por_pagina
        p2 = dict(p, lim=por_pagina, off=off)
        filas = [dict(r._mapping) for r in self.db.execute(text(f"""
            SELECT c.*,
                   (SELECT COUNT(*) FROM nt_cv_medicamentos_nt m WHERE m.id_catalogo = c.id) AS en_uso
            FROM nt_cv_catalogo_medicamentos c
            WHERE {where} ORDER BY c.id LIMIT :lim OFFSET :off"""), p2)]
        return {"total": total, "pagina": pagina,
                "paginas": max(1, -(-total // por_pagina)), "data": filas}

    def crear_medicamento(self, d: dict) -> int:
        return int(self.db.execute(text("""
            INSERT INTO nt_cv_catalogo_medicamentos
                (codigo_cum, codigo_atc, nombre, forma_farmaceutica, principio_activo, concentracion,
                 via_administracion, frec_diaria, frec_mensual, costo_unitario_referencia, activo)
            VALUES (:codigo_cum,:codigo_atc,:nombre,:forma_farmaceutica,:principio_activo,:concentracion,
                    :via_administracion,:frec_diaria,:frec_mensual,:costo_unitario_referencia,:activo)
            RETURNING id"""), d).scalar())

    def actualizar_medicamento(self, id_: int, d: dict) -> None:
        d = dict(d, id=id_)
        self.db.execute(text("""
            UPDATE nt_cv_catalogo_medicamentos SET
                codigo_cum=:codigo_cum, codigo_atc=:codigo_atc, nombre=:nombre, forma_farmaceutica=:forma_farmaceutica,
                principio_activo=:principio_activo, concentracion=:concentracion,
                via_administracion=:via_administracion, frec_diaria=:frec_diaria,
                frec_mensual=:frec_mensual, costo_unitario_referencia=:costo_unitario_referencia, activo=:activo
            WHERE id=:id"""), d)

    # ─────────────── genérico ───────────────
    def registro(self, tabla: str, id_: int) -> dict | None:
        r = self.db.execute(text(f"SELECT * FROM {tabla} WHERE id=:id"), {"id": id_}).first()
        return dict(r._mapping) if r else None

    def en_uso(self, tabla_uso: str, id_cat: int) -> int:
        return int(self.db.execute(
            text(f"SELECT COUNT(*) FROM {tabla_uso} WHERE id_catalogo=:id"), {"id": id_cat}).scalar() or 0)

    def inactivar(self, tabla: str, id_: int) -> None:
        self.db.execute(text(f"UPDATE {tabla} SET activo=FALSE WHERE id=:id"), {"id": id_})

    def eliminar(self, tabla: str, id_: int) -> None:
        self.db.execute(text(f"DELETE FROM {tabla} WHERE id=:id"), {"id": id_})

    # ─────────────── CUPS / CUM para los selectores ───────────────
    def buscar_cups(self, q: str) -> list[dict]:
        return [dict(r._mapping) for r in self.db.execute(text(
            "SELECT codigo, descripcion FROM cups_catalogo "
            "WHERE activo=TRUE AND (codigo ILIKE :q OR descripcion ILIKE :q) ORDER BY codigo LIMIT 20"),
            {"q": f"%{q}%"})]

    def buscar_cum(self, q: str) -> list[dict]:
        return [dict(r._mapping) for r in self.db.execute(text(
            "SELECT codigo, nombre_generico, concentracion, forma_farmaceutica, via_administracion "
            "FROM cum_ium_catalogo WHERE activo=TRUE AND (codigo ILIKE :q OR nombre_generico ILIKE :q) "
            "ORDER BY codigo LIMIT 20"), {"q": f"%{q}%"})]
