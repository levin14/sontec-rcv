"""Lógica de negocio de administración: usuarios, roles/permisos y prestadores."""
import re
from sqlalchemy.orm import Session

from app.core.responses import ErrorNegocio
from app.core.security import pwd_context
from app.repositories.admin_repository import AdminRepository
from app.repositories.plantillas_nt_repository import PlantillasNTRepository
from app.services import auditoria_service, geo_catalogo
from app.services.zona import normalizar_zona_prestador


class AdminService:
    def __init__(self, db: Session):
        self.db = db
        self.repo = AdminRepository(db)

    # ─────────── USUARIOS ───────────
    def listar_usuarios(self, q=None, f: dict | None = None):
        return self.repo.listar_usuarios(q, f)

    def guardar_usuario(self, id_: int | None, d: dict, actor: int) -> dict:
        err = []
        if len(d.get("nombre_usuario", "").strip()) < 4:
            err.append("El usuario debe tener al menos 4 caracteres.")
        elif not re.match(r"^[a-zA-Z0-9._]+$", d["nombre_usuario"].strip()):
            err.append("El usuario solo admite letras, números, punto y guion bajo.")
        if len(d.get("nombre", "").strip()) < 2: err.append("El nombre es obligatorio.")
        # Apellido opcional (p. ej. el usuario "admin" no tiene); si se escribe, mínimo 2 caracteres
        if 0 < len((d.get("apellido") or "").strip()) < 2: err.append("El apellido debe tener al menos 2 caracteres.")
        if not re.match(r"[^@]+@[^@]+\.[^@]+", d.get("email", "")): err.append("Correo no válido.")
        if d.get("tipo_usuario") not in ("EPS", "IPS"): err.append("Tipo de usuario no válido.")
        if not d.get("id_rol"): err.append("Seleccione un rol.")
        if d.get("tipo_usuario") == "IPS" and not d.get("id_prestador"):
            err.append("Un usuario IPS requiere prestador vinculado.")
        # Contraseña: obligatoria al crear; opcional al editar
        pwd = d.get("password") or ""
        if not id_ and len(pwd) < 8:
            err.append("La contraseña debe tener al menos 8 caracteres.")
        if pwd and (not re.search(r"[A-Z]", pwd) or not re.search(r"[0-9]", pwd)):
            err.append("La contraseña debe incluir una mayúscula y un número.")
        # Un administrador no puede bloquearse a sí mismo (desactivarse o quitarse el rol)
        if id_ and id_ == actor:
            actual = self.repo.usuario(id_) or {}
            if not d.get("activo", True):
                err.append("No puede desactivar su propio usuario.")
            if actual.get("id_rol") and int(d.get("id_rol") or 0) != int(actual["id_rol"]):
                err.append("No puede cambiar su propio rol.")
        if err:
            raise ErrorNegocio(" | ".join(err), 422)

        nu = d["nombre_usuario"].strip()
        email = d["email"].strip().lower()
        if self.repo.usuario_existe("nombre_usuario", nu, id_):
            raise ErrorNegocio("El nombre de usuario ya está en uso.", 409)
        if self.repo.usuario_existe("email", email, id_):
            raise ErrorNegocio("El correo ya está registrado.", 409)

        payload = {
            "id_rol": int(d["id_rol"]), "tipo_usuario": d["tipo_usuario"],
            # Solo los usuarios IPS quedan vinculados a un prestador
            "id_prestador": int(d["id_prestador"]) if d.get("id_prestador") and d["tipo_usuario"] == "IPS" else None,
            "nombre_usuario": nu, "nombre": d["nombre"].strip(), "apellido": (d.get("apellido") or "").strip(),
            "email": email, "cargo": (d.get("cargo") or None), "telefono": (d.get("telefono") or None),
            "activo": bool(d.get("activo", True)),
            "password_hash": pwd_context.hash(pwd) if pwd else None,
        }
        if id_:
            self.repo.actualizar_usuario(id_, payload); accion = "UPDATE"
        else:
            id_ = self.repo.crear_usuario(payload); accion = "CREATE"
        auditoria_service.registrar(self.db, actor, "usuarios", id_, accion,
                                    despues={"nombre_usuario": nu, "id_rol": payload["id_rol"]})
        self.db.commit()
        return {"id": id_}

    # ─────────── ROLES / PERMISOS ───────────
    def roles(self): return self.repo.listar_roles()
    def modulos(self): return self.repo.listar_modulos()
    def permisos(self, id_rol): return self.repo.permisos_de_rol(id_rol)

    def crear_rol(self, nombre: str, descripcion: str | None, actor: int) -> dict:
        nombre = (nombre or "").strip()
        if len(nombre) < 3:
            raise ErrorNegocio("El nombre del rol debe tener al menos 3 caracteres.", 422)
        if self.repo.rol_existe(nombre):
            raise ErrorNegocio("Ya existe un rol con ese nombre.", 409)
        id_rol = self.repo.crear_rol(nombre, (descripcion or "").strip() or None)
        auditoria_service.registrar(self.db, actor, "roles", id_rol, "CREATE",
                                    despues={"nombre": nombre})
        self.db.commit()
        return {"id": id_rol, "nombre": nombre}

    def guardar_permisos(self, id_rol: int, permisos: list[dict], actor: int) -> dict:
        aplica = self.repo.acciones_modulos()
        for p in permisos:
            permitidas = aplica.get(int(p["id_modulo"]), {"ver", "crear", "editar", "eliminar"})
            # Solo se guardan las acciones que aplican al módulo (ej. "Descargar plantilla" solo tiene "ver")
            v = {k: bool(p.get(k)) and k in permitidas for k in ("ver", "crear", "editar", "eliminar")}
            # Crear / editar / eliminar implican poder ver el módulo
            if v["crear"] or v["editar"] or v["eliminar"]:
                v["ver"] = True
            self.repo.set_permiso(id_rol, int(p["id_modulo"]), v)
        auditoria_service.registrar(self.db, actor, "permisos", id_rol, "UPDATE",
                                    despues={"id_rol": id_rol, "modulos": len(permisos)})
        self.db.commit()
        return {"id_rol": id_rol, "modulos": len(permisos)}

    def actualizar_rol(self, id_: int, nombre: str, descripcion: str | None, actor: int) -> dict:
        nombre = (nombre or "").strip()
        if len(nombre) < 3:
            raise ErrorNegocio("El nombre del rol debe tener al menos 3 caracteres.", 422)
        if self.repo.rol_existe(nombre, id_):
            raise ErrorNegocio("Ya existe otro rol con ese nombre.", 409)
        self.repo.actualizar_rol(id_, nombre, (descripcion or "").strip() or None)
        auditoria_service.registrar(self.db, actor, "roles", id_, "UPDATE", despues={"nombre": nombre})
        self.db.commit()
        return {"id": id_, "nombre": nombre}

    # ─────────── PRESTADORES ───────────
    def listar_prestadores(self, q=None, depto=None, mun=None):
        return self.repo.listar_prestadores(q, depto, mun)

    def guardar_prestador(self, id_: int | None, d: dict, actor: int) -> dict:
        if not (d.get("codigo_habilitacion") or "").strip():
            raise ErrorNegocio("El código de habilitación es obligatorio.", 422)
        if not (d.get("razon_social") or "").strip():
            raise ErrorNegocio("La razón social es obligatoria.", 422)
        cod = d["codigo_habilitacion"].strip()
        if self.repo.prestador_cod_existe(cod, id_):
            raise ErrorNegocio("Ya existe un prestador con ese código de habilitación.", 409)

        # Validación de coherencia departamento ↔ municipio contra el catálogo oficial
        dep = (d.get("departamento") or "").strip()
        mun = (d.get("municipio") or "").strip()
        # Validación tolerante a acentos/mayúsculas e independiente de ocultos de la vista
        if dep and not geo_catalogo.existe_departamento(dep):
            raise ErrorNegocio(f"El departamento '{dep}' no es válido.", 422)
        if mun and not geo_catalogo.municipio_valido(dep, mun):
            raise ErrorNegocio(f"El municipio '{mun}' no pertenece al departamento '{dep}'.", 422)

        # Código DANE del municipio (va en el nombre de los Excel de la NT): exactamente 5 dígitos, como
        # texto (conserva el cero). Obligatorio para prestadores NUEVOS; los ya registrados pueden seguir
        # sin código hasta que se les registre. Si no empieza por el código del departamento: advertencia.
        dane = (d.get("codigo_dane") or "").strip() or None
        if dane is None and not id_:
            raise ErrorNegocio("El código DANE del municipio es obligatorio (5 dígitos, p. ej. 52356).", 422)
        if dane is not None and not geo_catalogo.codigo_dane_valido(dane):
            raise ErrorNegocio("El código DANE debe tener exactamente 5 dígitos (p. ej. 52356 o 05001).", 422)
        advertencias = []
        if geo_catalogo.dane_coincide_departamento(dane, dep) is False:
            advertencias.append(f"Los 2 primeros dígitos del código DANE ({dane[:2]}) no corresponden al "
                                f"departamento {dep} ({geo_catalogo.codigo_dane_departamento(dep)}).")

        # Plantilla Excel de NT asignada (Control plantillas): una ACTIVA o ninguna (→ la predeterminada).
        # Si el prestador ya la tenía asignada se conserva aunque hoy esté inactiva.
        id_plantilla = d.get("id_plantilla") or None
        if id_plantilla:
            pl = PlantillasNTRepository(self.db).por_id(int(id_plantilla))
            actual = (self.repo.prestador(id_) or {}).get("id_plantilla") if id_ else None
            if pl is None:
                raise ErrorNegocio("La plantilla seleccionada no existe.", 422)
            if not pl["activa"] and pl["id"] != actual:
                raise ErrorNegocio(f"La plantilla «{pl['nombre']}» está inactiva; elija una plantilla activa.", 422)

        payload = {
            # Se conserva 'nivel_atencion' con el valor existente (si lo hubiera); el
            # formulario ya no envía este dato (campo Nivel eliminado de la vista).
            "codigo_habilitacion": cod, "nit": (d.get("nit") or None),
            "razon_social": d["razon_social"].strip(), "nivel_atencion": (d.get("nivel_atencion") or None),
            "tipo": (d.get("tipo") or None), "departamento": (dep or None),
            "municipio": (mun or None), "codigo_dane": dane, "direccion": (d.get("direccion") or None),
            "telefono": (d.get("telefono") or None), "email": (d.get("email") or None),
            # 'TODAS' | 'RURAL' | 'URBANA' (vacío → TODAS; los anteriores 'Rural'/'Urbano'/'AMBAS' se normalizan; otro → 422)
            "zona": normalizar_zona_prestador(d.get("zona")),
            "id_plantilla": int(id_plantilla) if id_plantilla else None,   # None → la predeterminada
            "activo": bool(d.get("activo", True)),
        }
        antes = None
        if id_:
            previo = self.repo.prestador(id_) or {}
            antes = {"codigo_habilitacion": previo.get("codigo_habilitacion"),
                     "codigo_dane": previo.get("codigo_dane")}
            self.repo.actualizar_prestador(id_, payload); accion = "UPDATE"
        else:
            id_ = self.repo.crear_prestador(payload); accion = "CREATE"
        auditoria_service.registrar(self.db, actor, "prestadores", id_, accion, antes=antes,
                                    despues={"codigo_habilitacion": cod, "codigo_dane": dane})
        self.db.commit()
        return {"id": id_, "codigo_dane": dane, "advertencias": advertencias}

    # Geo: usan el catálogo oficial DANE (datos de apoyo), no datos derivados
    def geo_departamentos(self): return geo_catalogo.departamentos()
    def geo_municipios(self, depto): return geo_catalogo.municipios(depto)

    def listar_cargas(self): return self.repo.listar_cargas()
