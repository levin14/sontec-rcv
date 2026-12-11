"""«Fijar período NT»: año con el que se genera el Código NT (NT-RCCVM-{año}{consecutivo}).

El año se guarda en parametros_sistema (clave 'anio_codigo_nt'), no en la sesión: aplica a
todos los usuarios. El consecutivo es POR AÑO (ver NotaTecnicaRepository.generar_codigo_nt):
al fijar un año nuevo, su numeración empieza en 0001 y la de los otros años no cambia.
"""
from datetime import date

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core import codigo_nt
from app.core.responses import ErrorNegocio
from app.services import auditoria_service

CLAVE = "anio_codigo_nt"
ANIO_MIN, ANIO_MAX = 2026, 2035


def obtener_anio(db: Session) -> int:
    """Año fijado para el Código NT. Si el parámetro aún no existe (BD sin la migración 25),
    se usa el año del servidor, como antes, para no romper la generación de NT."""
    v = db.execute(text("SELECT valor FROM parametros_sistema WHERE clave = :c"), {"c": CLAVE}).scalar() \
        if _tabla_existe(db) else None
    try:
        return int(v) if v else date.today().year
    except ValueError:
        return date.today().year


def _tabla_existe(db: Session) -> bool:
    return bool(db.execute(text("SELECT to_regclass('public.parametros_sistema') IS NOT NULL")).scalar())


class PeriodoNTService:
    def __init__(self, db: Session):
        self.db = db

    def _siguiente_consecutivo(self, anio: int) -> int:
        """Consecutivo que tendría la próxima NT de ese año (sin reservarlo). Mismo criterio que
        NotaTecnicaRepository.generar_codigo_nt: cuenta los prefijos NT-RCCVM- y NT-RCV-."""
        n = self.db.execute(text("""
            SELECT COALESCE(MAX(CAST(SUBSTRING(codigo_nt FROM :patron) AS INTEGER)), 0)
            FROM notas_tecnicas WHERE codigo_nt ~ :patron"""),
            {"patron": codigo_nt.patron_consecutivo(anio)}).scalar() or 0
        return int(n) + 1

    def estado(self) -> dict:
        """Año fijado, rango permitido, próximo código y última modificación."""
        anio = obtener_anio(self.db)
        meta = self.db.execute(text("""
            SELECT p.updated_at, u.nombre_usuario
            FROM parametros_sistema p LEFT JOIN usuarios u ON u.id = p.updated_by
            WHERE p.clave = :c"""), {"c": CLAVE}).first() if _tabla_existe(self.db) else None
        return {
            "anio": anio, "anio_min": ANIO_MIN, "anio_max": ANIO_MAX,
            "anios": list(range(ANIO_MIN, ANIO_MAX + 1)),
            "anio_servidor": date.today().year,
            "proximo_codigo": codigo_nt.codigo(anio, self._siguiente_consecutivo(anio)),
            "actualizado_en": meta[0] if meta else None,
            "actualizado_por": meta[1] if meta else None,
        }

    def fijar(self, anio: int, usuario: int) -> dict:
        """Fija el año del Código NT (2026–2035) y lo registra en auditoria_log."""
        if not isinstance(anio, int) or not ANIO_MIN <= anio <= ANIO_MAX:
            raise ErrorNegocio(f"El año debe estar entre {ANIO_MIN} y {ANIO_MAX}.", 422)
        anterior = obtener_anio(self.db)
        self.db.execute(text("""
            INSERT INTO parametros_sistema (clave, valor, descripcion, updated_by, updated_at)
            VALUES (:c, :v, 'Año con el que se genera el Código NT', :u, NOW())
            ON CONFLICT (clave) DO UPDATE SET valor = EXCLUDED.valor, updated_by = EXCLUDED.updated_by,
                                              updated_at = NOW()"""),
            {"c": CLAVE, "v": str(anio), "u": usuario})
        auditoria_service.registrar(self.db, usuario, "parametros_sistema", None, "FIJAR_PERIODO_NT",
                                    antes={"clave": CLAVE, "anio": anterior},
                                    despues={"clave": CLAVE, "anio": anio})
        self.db.commit()
        return self.estado()
