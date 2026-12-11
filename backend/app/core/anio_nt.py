"""Año de la Nota Técnica para los FILTROS POR AÑO (fuente única del criterio).

El año de una NT es el que lleva su CÓDIGO: NT-RCCVM-{AAAA}{consecutivo}, p. ej.
NT-RCCVM-20270001 → 2027 (también reconoce el prefijo anterior NT-RCV-, ver core/codigo_nt.py).
Ese año es el FIJADO en «Fijar período NT» al crear la NT
(parametros_sistema.anio_codigo_nt), por eso NO se usa la fecha de creación: una NT
creada en noviembre de 2026 con el período 2027 pertenece a 2027.

Lo usan: Notas Técnicas RCV, Concertación (bandeja), Evaluación NT, Seguimiento NT y
Consulta Población (por la NT asignada: user_asignado guarda el código de la NT).
El parámetro `anio` es OPCIONAL en los endpoints: sin él no se filtra («Todos»).
El frontend envía 2027 por defecto (ANIO_INICIAL en components/FiltroAnio.jsx).
"""

# Rango de años válidos del filtro (el frontend ofrece 2027–2035 + «Todos»)
ANIO_MIN, ANIO_MAX = 2000, 2100


def sql_anio_codigo(columna: str = "nt.codigo_nt") -> str:
    """Expresión SQL (PostgreSQL) con el año del código de NT de `columna`;
    NULL si el texto no tiene el formato NT-RCCVM-AAAA… (o el anterior NT-RCV-AAAA…).
    Va DENTRO del texto SQL (text()): por eso usa regexp_match con grupos normales y no «(?:…)»,
    cuyos dos puntos SQLAlchemy leería como un parámetro."""
    return f"CAST((regexp_match({columna}, '^NT-(RCCVM|RCV)-([0-9]{{4}})'))[2] AS INTEGER)"


def anio_valido(anio) -> int | None:
    """Convierte el parámetro `anio` a entero; None (sin filtro) si viene vacío o fuera de rango."""
    try:
        a = int(anio)
    except (TypeError, ValueError):
        return None
    return a if ANIO_MIN <= a <= ANIO_MAX else None
