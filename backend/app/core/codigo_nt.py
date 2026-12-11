"""Formato del Código NT (fuente única del prefijo).

Código NT = NT-RCCVM-{AAAA}{consecutivo de 4 dígitos}, p. ej. NT-RCCVM-20270001.
Hasta la versión 1.6.0 el prefijo era NT-RCV-; el script database/45_prefijo_codigo_nt_rccvm.sql
convierte los códigos ya guardados (conserva año y consecutivo).

Mientras ese script no se haya ejecutado pueden existir códigos con el prefijo anterior. Por eso el
CONSECUTIVO y el AÑO se leen de los DOS prefijos: así una NT nueva nunca repite el número de una NT
todavía sin migrar (NT-RCV-20270003 → la siguiente es NT-RCCVM-20270004, nunca NT-RCCVM-20270003),
y el filtro por año sigue encontrando las NT antiguas.
"""

PREFIJO = "NT-RCCVM"

# Expresión regular (PostgreSQL) que reconoce los dos prefijos; (?:…) no captura.
# Solo se usa como VALOR de un parámetro (:patron), nunca escrita dentro del texto SQL de text():
# SQLAlchemy leería «:RCCVM» como un parámetro.
PATRON_PREFIJOS = "NT-(?:RCCVM|RCV)"


def prefijo_anio(anio: int) -> str:
    """Inicio del código de las NT nuevas de ese año: NT-RCCVM-2027."""
    return f"{PREFIJO}-{int(anio)}"


def codigo(anio: int, consecutivo: int) -> str:
    """Código NT completo: codigo(2027, 1) → NT-RCCVM-20270001."""
    return f"{prefijo_anio(anio)}{int(consecutivo):04d}"


def patron_consecutivo(anio: int) -> str:
    """Expresión regular (PostgreSQL) de los códigos de ese año, con el consecutivo como ÚNICO
    grupo capturado: sirve para `codigo_nt ~ patron` y para `SUBSTRING(codigo_nt FROM patron)`."""
    return f"^{PATRON_PREFIJOS}-{int(anio)}([0-9]{{4,}})$"
