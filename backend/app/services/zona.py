"""ZONA: lógica ÚNICA para la zona de la población y la del prestador.

· Población (base_pob_suceptible.zona) guarda el área de residencia con 4 códigos:
    R1, R2 → RURAL      U1, U2 → URBANA
  El filtro «Zona» de Nueva NT RCV envía RURAL / URBANA y aquí se traduce a esos códigos.

· Prestador (prestadores.zona) guarda una de: AMBAS / RURAL / URBANA (por defecto AMBAS).
  Los valores anteriores ('Rural' / 'Urbano') se normalizan a las nuevas opciones.
  Nueva NT RCV precarga su filtro «Zona» con la zona del prestador (AMBAS = sin filtro).
"""
from app.core.responses import ErrorNegocio

# Zona del filtro → códigos reales de base_pob_suceptible.zona
ZONAS_POBLACION = {"RURAL": ("R1", "R2"), "URBANA": ("U1", "U2")}

# Opciones válidas de prestadores.zona
ZONAS_PRESTADOR = ("AMBAS", "RURAL", "URBANA")

# Valores anteriores / variantes → opción nueva (comparación en mayúsculas, sin espacios)
_ALIAS = {"RURAL": "RURAL", "URBANA": "URBANA", "URBANO": "URBANA", "AMBAS": "AMBAS", "AMBOS": "AMBAS"}


def _limpia(valor) -> str:
    return str(valor or "").strip().upper()


def codigos_zona_poblacion(valor) -> tuple[str, ...] | None:
    """RURAL → ('R1','R2') · URBANA → ('U1','U2') · vacío o AMBAS → None (sin filtro).
    Un valor desconocido es un error 422 (no se ignora en silencio: cambiaría la población)."""
    z = _ALIAS.get(_limpia(valor), _limpia(valor))
    if not z or z == "AMBAS":
        return None
    if z not in ZONAS_POBLACION:
        raise ErrorNegocio(f"Zona '{valor}' no válida. Use: RURAL o URBANA.", 422)
    return ZONAS_POBLACION[z]


def normalizar_zona_prestador(valor) -> str:
    """'Rural' → RURAL · 'Urbano' → URBANA · 'Ambas' → AMBAS · vacío → AMBAS (todo prestador tiene
    zona; AMBAS es el valor por defecto). Otro valor → 422."""
    z = _limpia(valor)
    if not z:
        return "AMBAS"
    if z not in _ALIAS:
        raise ErrorNegocio(f"Zona '{valor}' no válida. Use: {', '.join(ZONAS_PRESTADOR)}.", 422)
    return _ALIAS[z]


def zona_de_nt(datos_basicos: dict | None) -> str | None:
    """Zona con que quedó la población de una NT, según sus conteos guardados (U1/U2/R1/R2):
    solo rural → RURAL · solo urbana → URBANA · mixta o sin datos → None (sin filtro).
    La usa «Actualizar datos» para no agregar población de la otra zona."""
    b = datos_basicos or {}
    rural = int(b.get("pob_r1_rural") or 0) + int(b.get("pob_r2_disperso") or 0)
    urbana = int(b.get("pob_u1_cabecera") or 0) + int(b.get("pob_u2_centro") or 0)
    if rural and not urbana:
        return "RURAL"
    if urbana and not rural:
        return "URBANA"
    return None
