"""Control plantillas: plantillas Excel de Nota Técnica cargadas por el administrador.

  · Cargar: valida el archivo (.xlsx, máx. 20 MB, hojas y encabezados que usa el generador) y lo
    guarda en la carpeta PLANTILLAS_DIR (fuera de Git) con un nombre interno único. Si algo falla
    no se guarda nada (ni el archivo ni el registro).
  · Administrar: descargar el original, marcar como predeterminada (una sola), activar/inactivar y
    eliminar. No se puede eliminar ni inactivar la predeterminada ni una asignada a prestadores.
  · Resolver la plantilla de una NT: la asignada al prestador (prestadores.id_plantilla) o, si no
    tiene, la predeterminada. Si el archivo no está en disco → error claro (409), no un error 500.
"""
import uuid
from pathlib import Path

from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.responses import ErrorNegocio
from app.repositories.plantillas_nt_repository import PlantillasNTRepository
from app.services import auditoria_service, plantilla_nt_excel

TAMANO_MAXIMO = 20 * 1024 * 1024          # 20 MB
LARGO_NOMBRE = 120
LARGO_DESCRIPCION = 500


def carpeta_plantillas() -> Path:
    """Carpeta donde se guardan los archivos de las plantillas (PLANTILLAS_DIR); se crea si no existe."""
    carpeta = settings.plantillas_dir
    carpeta.mkdir(parents=True, exist_ok=True)
    return carpeta


def _plural(n: int) -> str:
    return f"{n} prestador" if n == 1 else f"{n} prestadores"


class ControlPlantillasService:
    def __init__(self, db: Session):
        self.db = db
        self.repo = PlantillasNTRepository(db)

    # ─────────── Consultas ───────────
    def listar(self) -> list[dict]:
        """Todas las plantillas con el N° de prestadores que la tienen asignada. En la predeterminada se
        informa también cuántos prestadores sin asignación la usan."""
        sin_asignar = self.repo.prestadores_sin_plantilla()
        filas = self.repo.listar()
        for f in filas:
            f["prestadores_sin_asignar"] = sin_asignar if f["predeterminada"] else 0
            f["archivo_disponible"] = (carpeta_plantillas() / f["ruta_archivo"]).is_file()
        return filas

    def activas(self) -> list[dict]:
        """Plantillas activas para el select PLANTILLA de Prestadores."""
        return self.repo.activas()

    def _o_404(self, id_: int) -> dict:
        p = self.repo.por_id(id_)
        if not p:
            raise ErrorNegocio("La plantilla no existe.", 404)
        return p

    # ─────────── Cargar ───────────
    def cargar(self, nombre: str, descripcion: str | None, nombre_archivo: str, contenido: bytes,
               actor: int) -> dict:
        nombre = " ".join((nombre or "").split())
        descripcion = (descripcion or "").strip() or None
        if not nombre:
            raise ErrorNegocio("El nombre de la plantilla es obligatorio.", 422)
        if len(nombre) > LARGO_NOMBRE:
            raise ErrorNegocio(f"El nombre admite máximo {LARGO_NOMBRE} caracteres.", 422)
        if descripcion and len(descripcion) > LARGO_DESCRIPCION:
            raise ErrorNegocio(f"La descripción admite máximo {LARGO_DESCRIPCION} caracteres.", 422)
        if self.repo.nombre_existe(nombre):
            raise ErrorNegocio(f"Ya existe una plantilla con el nombre «{nombre}».", 409)
        nombre_archivo = Path(nombre_archivo or "").name
        if Path(nombre_archivo).suffix.lower() != ".xlsx":
            raise ErrorNegocio("Solo se permiten archivos Excel .xlsx.", 422)
        if not contenido:
            raise ErrorNegocio("El archivo está vacío.", 422)
        if len(contenido) > TAMANO_MAXIMO:
            raise ErrorNegocio("El archivo supera el tamaño máximo de 20 MB.", 422)

        # Estructura que necesita el generador del Excel de la NT (hojas y encabezados de la fila 27)
        faltantes = plantilla_nt_excel.validar_plantilla(contenido)
        if faltantes:
            raise ErrorNegocio("La plantilla no tiene la estructura requerida y no se cargó: "
                               + "; ".join(faltantes) + ".", 422)

        # Archivo con nombre interno único; si el registro falla, se borra el archivo
        interno = f"plantilla_{uuid.uuid4().hex}.xlsx"
        destino = carpeta_plantillas() / interno
        temporal = destino.with_suffix(".tmp")
        temporal.write_bytes(contenido)
        temporal.replace(destino)
        try:
            # La primera plantilla que se carga queda como predeterminada (si no había ninguna)
            predeterminada = self.repo.predeterminada() is None
            id_ = self.repo.crear({"nombre": nombre, "descripcion": descripcion, "nombre_archivo": nombre_archivo,
                                   "ruta_archivo": interno, "predeterminada": predeterminada,
                                   "cargado_por": actor})
            auditoria_service.registrar(self.db, actor, "plantillas_nt", id_, "CREATE",
                                        despues={"nombre": nombre, "nombre_archivo": nombre_archivo,
                                                 "ruta_archivo": interno, "predeterminada": predeterminada})
            self.db.commit()
        except Exception:
            self.db.rollback()
            destino.unlink(missing_ok=True)
            raise
        return {"id": id_, "nombre": nombre, "predeterminada": predeterminada}

    # ─────────── Descargar el archivo original ───────────
    def archivo(self, id_: int) -> tuple[Path, str]:
        p = self._o_404(id_)
        ruta = carpeta_plantillas() / p["ruta_archivo"]
        if not ruta.is_file():
            raise ErrorNegocio(f"La plantilla «{p['nombre']}» no se encuentra; vuelva a cargarla en Control plantillas.", 404)
        return ruta, p["nombre_archivo"]

    # ─────────── Predeterminada / estado / eliminar ───────────
    def marcar_predeterminada(self, id_: int, actor: int) -> dict:
        p = self._o_404(id_)
        if not p["activa"]:
            raise ErrorNegocio(f"La plantilla «{p['nombre']}» está inactiva: actívela antes de marcarla como predeterminada.", 409)
        if not p["predeterminada"]:
            anterior = self.repo.predeterminada()
            self.repo.cambiar_predeterminada(id_)
            auditoria_service.registrar(self.db, actor, "plantillas_nt", id_, "UPDATE",
                                        antes={"predeterminada": anterior["id"] if anterior else None},
                                        despues={"predeterminada": id_})
            self.db.commit()
        return {"id": id_, "predeterminada": True}

    def _validar_sin_uso(self, p: dict, accion: str) -> None:
        """No se puede eliminar ni inactivar la predeterminada ni una plantilla asignada a prestadores."""
        if p["predeterminada"]:
            sin = self.repo.prestadores_sin_plantilla()
            usan = self.repo.prestadores_con_plantilla(p["id"]) + sin
            raise ErrorNegocio(f"No se puede {accion} la plantilla «{p['nombre']}»: es la predeterminada "
                               f"(la usan {_plural(usan)}). Marque otra como predeterminada primero.", 409)
        n = self.repo.prestadores_con_plantilla(p["id"])
        if n:
            raise ErrorNegocio(f"No se puede {accion} la plantilla «{p['nombre']}»: está asignada a {_plural(n)}. "
                               "Asígneles otra plantilla en Prestadores primero.", 409)

    def cambiar_estado(self, id_: int, activa: bool, actor: int) -> dict:
        p = self._o_404(id_)
        if p["activa"] == activa:
            return {"id": id_, "activa": activa}
        if not activa:
            self._validar_sin_uso(p, "inactivar")
        self.repo.cambiar_estado(id_, activa)
        auditoria_service.registrar(self.db, actor, "plantillas_nt", id_, "UPDATE",
                                    antes={"activa": p["activa"]}, despues={"activa": activa})
        self.db.commit()
        return {"id": id_, "activa": activa}

    def eliminar(self, id_: int, actor: int) -> dict:
        p = self._o_404(id_)
        self._validar_sin_uso(p, "eliminar")
        self.repo.eliminar(id_)
        auditoria_service.registrar(self.db, actor, "plantillas_nt", id_, "DELETE",
                                    antes={"nombre": p["nombre"], "nombre_archivo": p["nombre_archivo"],
                                           "ruta_archivo": p["ruta_archivo"]})
        self.db.commit()
        # El archivo se borra después de confirmar el cambio en la base
        (carpeta_plantillas() / p["ruta_archivo"]).unlink(missing_ok=True)
        return {"id": id_}

    # ─────────── Plantilla para generar el Excel de una NT ───────────
    def archivo_para_prestador(self, id_plantilla: int | None, razon_social: str = "") -> tuple[Path, str]:
        """Archivo de la plantilla asignada al prestador o, si no tiene, de la predeterminada.
        Devuelve (ruta, nombre de la plantilla). Errores claros (409) si no hay plantilla o falta el archivo."""
        p = self.repo.por_id(id_plantilla) if id_plantilla else None
        if p is None:
            p = self.repo.predeterminada()
        if p is None:
            raise ErrorNegocio(f"Plantilla no disponible: el prestador {razon_social or 'de la NT'} no tiene plantilla "
                               "asignada y no hay una plantilla predeterminada. Cárguela en Administración › "
                               "Control plantillas.", 409)
        ruta = carpeta_plantillas() / p["ruta_archivo"]
        if not ruta.is_file():
            raise ErrorNegocio(f"La plantilla «{p['nombre']}» no se encuentra; vuelva a cargarla en Control plantillas.", 409)
        return ruta, p["nombre"]
