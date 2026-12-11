"""Acceso a datos de administración: usuarios, roles, permisos, prestadores, cargas."""
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.services.geo_catalogo import sql_norm


class AdminRepository:
    def __init__(self, db: Session):
        self.db = db

    # ─────────── USUARIOS ───────────
    def listar_usuarios(self, q: str | None, f: dict | None = None) -> list[dict]:
        cond = ["1=1"]; p: dict = {}
        f = f or {}
        if q:
            cond.append("(u.nombre_usuario ILIKE :q OR u.nombre ILIKE :q OR u.apellido ILIKE :q "
                        "OR u.email ILIKE :q OR (u.nombre || ' ' || u.apellido) ILIKE :q)")
            p["q"] = f"%{q.strip()}%"
        if f.get("id_rol"):
            cond.append("u.id_rol = :rol"); p["rol"] = int(f["id_rol"])
        if f.get("tipo") in ("EPS", "IPS"):
            cond.append("u.tipo_usuario = :tipo"); p["tipo"] = f["tipo"]
        if f.get("activo") in ("0", "1"):
            cond.append("u.activo = :act"); p["act"] = f["activo"] == "1"
        sql = text(f"""
            SELECT u.id, u.nombre_usuario, u.nombre, u.apellido, u.email, u.tipo_usuario,
                   u.cargo, u.telefono, u.activo, u.id_rol, r.nombre AS rol_nombre,
                   u.ultimo_acceso, u.id_prestador, p.razon_social AS prestador
            FROM usuarios u
            JOIN roles r ON r.id = u.id_rol
            LEFT JOIN prestadores p ON p.id = u.id_prestador
            WHERE {' AND '.join(cond)} ORDER BY u.id""")
        return [dict(r._mapping) for r in self.db.execute(sql, p)]

    def usuario_existe(self, campo: str, valor: str, excluir_id: int | None = None) -> bool:
        sql = f"SELECT 1 FROM usuarios WHERE LOWER({campo}) = LOWER(:v)"
        pr = {"v": valor}
        if excluir_id:
            sql += " AND id <> :id"; pr["id"] = excluir_id
        return self.db.execute(text(sql + " LIMIT 1"), pr).first() is not None

    def crear_usuario(self, d: dict) -> int:
        return int(self.db.execute(text("""
            INSERT INTO usuarios (id_rol, tipo_usuario, id_prestador, nombre_usuario, nombre,
                apellido, email, password_hash, cargo, telefono, activo)
            VALUES (:id_rol,:tipo_usuario,:id_prestador,:nombre_usuario,:nombre,:apellido,
                    :email,:password_hash,:cargo,:telefono,:activo)
            RETURNING id"""), d).scalar())

    def actualizar_usuario(self, id_: int, d: dict) -> None:
        d = dict(d, id=id_)
        sets = ("id_rol=:id_rol, tipo_usuario=:tipo_usuario, id_prestador=:id_prestador, "
                "nombre=:nombre, apellido=:apellido, email=:email, cargo=:cargo, "
                "telefono=:telefono, activo=:activo")
        if d.get("password_hash"):
            sets += ", password_hash=:password_hash"
        self.db.execute(text(f"UPDATE usuarios SET {sets} WHERE id=:id"), d)

    def usuario(self, id_: int) -> dict | None:
        r = self.db.execute(text("SELECT * FROM usuarios WHERE id=:id"), {"id": id_}).first()
        return dict(r._mapping) if r else None

    # ─────────── ROLES / PERMISOS ───────────
    def listar_roles(self) -> list[dict]:
        return [dict(r._mapping) for r in self.db.execute(text(
            """SELECT r.id, r.nombre, r.descripcion, r.activo,
                      (SELECT COUNT(*) FROM usuarios u WHERE u.id_rol = r.id) AS usuarios,
                      (SELECT COUNT(*) FROM usuarios u WHERE u.id_rol = r.id AND u.activo) AS usuarios_activos
               FROM roles r ORDER BY r.id"""))]

    def rol_existe(self, nombre: str, excluir_id: int | None = None) -> bool:
        sql = "SELECT 1 FROM roles WHERE LOWER(nombre)=LOWER(:n)"
        pr = {"n": nombre}
        if excluir_id:
            sql += " AND id <> :id"; pr["id"] = excluir_id
        return self.db.execute(text(sql + " LIMIT 1"), pr).first() is not None

    def actualizar_rol(self, id_: int, nombre: str, descripcion: str | None) -> None:
        self.db.execute(text(
            "UPDATE roles SET nombre=:n, descripcion=:d WHERE id=:id"),
            {"n": nombre, "d": descripcion, "id": id_})

    def crear_rol(self, nombre: str, descripcion: str | None) -> int:
        return int(self.db.execute(text(
            "INSERT INTO roles (nombre, descripcion, activo) VALUES (:n,:d,TRUE) RETURNING id"),
            {"n": nombre, "d": descripcion}).scalar())

    def listar_modulos(self) -> list[dict]:
        return [dict(r._mapping) for r in self.db.execute(text(
            "SELECT id, codigo, nombre, grupo, acciones FROM modulos WHERE activo = TRUE "
            "ORDER BY COALESCE(orden, 999), id"))]

    def acciones_modulos(self) -> dict[int, set[str]]:
        """Acciones que aplican a cada módulo: {id_modulo: {'ver','crear',...}}."""
        return {r.id: set((r.acciones or "ver,crear,editar,eliminar").split(","))
                for r in self.db.execute(text("SELECT id, acciones FROM modulos"))}

    def permisos_de_rol(self, id_rol: int) -> list[dict]:
        return [dict(r._mapping) for r in self.db.execute(text("""
            SELECT m.id AS id_modulo, m.codigo, m.nombre,
                   COALESCE(m.grupo, 'Otros') AS grupo,
                   COALESCE(m.acciones, 'ver,crear,editar,eliminar') AS acciones,
                   COALESCE(p.ver,FALSE) ver, COALESCE(p.crear,FALSE) crear,
                   COALESCE(p.editar,FALSE) editar, COALESCE(p.eliminar,FALSE) eliminar
            FROM modulos m
            LEFT JOIN permisos p ON p.id_modulo = m.id AND p.id_rol = :rol
            WHERE m.activo = TRUE ORDER BY COALESCE(m.orden, 999), m.id"""), {"rol": id_rol})]

    def set_permiso(self, id_rol: int, id_modulo: int, v: dict) -> None:
        existe = self.db.execute(text(
            "SELECT id FROM permisos WHERE id_rol=:r AND id_modulo=:m"),
            {"r": id_rol, "m": id_modulo}).first()
        pr = {"r": id_rol, "m": id_modulo, "ver": v["ver"], "crear": v["crear"],
              "editar": v["editar"], "eliminar": v["eliminar"]}
        if existe:
            self.db.execute(text(
                "UPDATE permisos SET ver=:ver,crear=:crear,editar=:editar,eliminar=:eliminar "
                "WHERE id_rol=:r AND id_modulo=:m"), pr)
        else:
            self.db.execute(text(
                "INSERT INTO permisos (id_rol,id_modulo,ver,crear,editar,eliminar) "
                "VALUES (:r,:m,:ver,:crear,:editar,:eliminar)"), pr)

    # ─────────── PRESTADORES ───────────
    def listar_prestadores(self, q: str | None, depto: str | None = None, mun: str | None = None) -> list[dict]:
        cond = ["1=1"]; p: dict = {}
        if q:
            cond.append("(razon_social ILIKE :q OR codigo_habilitacion ILIKE :q OR nit ILIKE :q)")
            p["q"] = f"%{q}%"
        # Departamento / municipio: comparación normalizada (sin tildes, espacios ni mayúsculas),
        # igual que en los demás módulos (catálogo único, geo_catalogo)
        if depto:
            cond.append(f"{sql_norm('departamento')} = {sql_norm(':depto')}"); p["depto"] = depto
        if mun:
            cond.append(f"{sql_norm('municipio')} = {sql_norm(':mun')}"); p["mun"] = mun
        # Nombre de la plantilla asignada (NULL = sin asignar → se usa la predeterminada)
        sql = text(f"""SELECT prestadores.*, pl.nombre AS plantilla_nombre
            FROM prestadores LEFT JOIN plantillas_nt pl ON pl.id = prestadores.id_plantilla
            WHERE {' AND '.join(cond)} ORDER BY razon_social""")
        return [dict(r._mapping) for r in self.db.execute(sql, p)]

    def crear_prestador(self, d: dict) -> int:
        return int(self.db.execute(text("""
            INSERT INTO prestadores (codigo_habilitacion, nit, razon_social, nivel_atencion,
                tipo, departamento, municipio, codigo_dane, direccion, telefono, email, zona, id_plantilla, activo)
            VALUES (:codigo_habilitacion,:nit,:razon_social,:nivel_atencion,:tipo,
                    :departamento,:municipio,:codigo_dane,:direccion,:telefono,:email,:zona,:id_plantilla,:activo)
            RETURNING id"""), d).scalar())

    def actualizar_prestador(self, id_: int, d: dict) -> None:
        d = dict(d, id=id_)
        self.db.execute(text("""
            UPDATE prestadores SET codigo_habilitacion=:codigo_habilitacion, nit=:nit,
                razon_social=:razon_social, nivel_atencion=:nivel_atencion, tipo=:tipo,
                departamento=:departamento, municipio=:municipio, codigo_dane=:codigo_dane, direccion=:direccion,
                telefono=:telefono, email=:email, zona=:zona, id_plantilla=:id_plantilla, activo=:activo
            WHERE id=:id"""), d)

    def prestador(self, id_: int) -> dict | None:
        r = self.db.execute(text("SELECT * FROM prestadores WHERE id=:id"), {"id": id_}).first()
        return dict(r._mapping) if r else None

    def prestador_cod_existe(self, cod: str, excluir_id: int | None = None) -> bool:
        sql = "SELECT 1 FROM prestadores WHERE TRIM(codigo_habilitacion)=TRIM(:c)"
        pr = {"c": cod}
        if excluir_id:
            sql += " AND id <> :id"; pr["id"] = excluir_id
        return self.db.execute(text(sql + " LIMIT 1"), pr).first() is not None

    # (GEO: los departamentos/municipios ya no se derivan de los datos; vienen del catálogo
    #  único app/data/departamentos_municipios.json → services/geo_catalogo.py)

    # ─────────── CARGAS ───────────
    def listar_cargas(self) -> list[dict]:
        return [dict(r._mapping) for r in self.db.execute(text("""
            SELECT bc.id, bc.tipo_base, bc.nombre_archivo, bc.total_filas, bc.filas_ok,
                   bc.filas_error, bc.estado, bc.created_at, u.nombre AS usuario
            FROM base_cargas bc LEFT JOIN usuarios u ON u.id = bc.uploaded_by
            ORDER BY bc.created_at DESC LIMIT 50"""))]

    def crear_carga(self, tipo: str, nombre: str, uploaded_by: int, anio_tarifa: int | None = None) -> int:
        """Registra la carga. anio_tarifa (solo «Actualizar tarifas», script 49): año de las tarifas cargadas."""
        if anio_tarifa is not None:
            return int(self.db.execute(text("""
                INSERT INTO base_cargas (tipo_base, nombre_archivo, estado, uploaded_by, created_at, anio_tarifa)
                VALUES (:t,:n,'PROC',:u, NOW(), :a) RETURNING id"""),
                {"t": tipo, "n": nombre, "u": uploaded_by, "a": anio_tarifa}).scalar())
        return int(self.db.execute(text("""
            INSERT INTO base_cargas (tipo_base, nombre_archivo, estado, uploaded_by, created_at)
            VALUES (:t,:n,'PROC',:u, NOW()) RETURNING id"""),
            {"t": tipo, "n": nombre, "u": uploaded_by}).scalar())

    def cerrar_carga(self, id_: int, total: int, ok_: int, err: int) -> None:
        self.db.execute(text("""
            UPDATE base_cargas SET total_filas=:t, filas_ok=:ok, filas_error=:er,
                estado = CASE WHEN :er > 0 THEN 'ERRORES' ELSE 'OK' END
            WHERE id=:id"""), {"t": total, "ok": ok_, "er": err, "id": id_})
