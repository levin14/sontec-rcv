"""Catálogo de departamentos y municipios de Colombia (datos de apoyo DANE/DIVIPOLA).

Se usa como fuente oficial para los selectores dependientes del formulario de
prestadores (y para validar la coherencia departamento↔municipio). Los datos se
cargan una sola vez desde app/data/geo_colombia.json; no requiere tabla en BD.
"""
import json
import unicodedata
from functools import lru_cache
from pathlib import Path

_RUTA = Path(__file__).resolve().parent.parent / "data" / "geo_colombia.json"

# ── Departamentos que NO se muestran en los selectores ──
# Se mantienen en el JSON (no se borran); solo se ocultan de la lista.
# Escribe el nombre EXACTO tal como aparece en geo_colombia.json (con tildes).
# Deja el conjunto vacío {} o set() para mostrarlos todos.
DEPARTAMENTOS_OCULTOS = {"Amazonas", "Vaupés", "Vichada", "Guainía"}


def _norm(s: str) -> str:
    """Normaliza para comparar: minúsculas, sin acentos ni espacios extremos."""
    s = (s or "").strip().lower()
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")


@lru_cache(maxsize=1)
def _catalogo() -> list[dict]:
    try:
        with open(_RUTA, encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        return []


@lru_cache(maxsize=1)
def _indice() -> dict:
    """Mapa normalizado depto → (nombre_oficial, {municipio_norm: municipio_oficial})."""
    idx = {}
    for d in _catalogo():
        dep = d.get("departamento", "")
        muns = {_norm(m): m for m in d.get("ciudades", [])}
        idx[_norm(dep)] = (dep, muns)
    return idx


# Conjunto normalizado de ocultos (para comparar sin importar acentos/mayúsculas)
_OCULTOS_NORM = {_norm(x) for x in DEPARTAMENTOS_OCULTOS}


def departamentos() -> list[str]:
    """Lista de departamentos (nombre oficial), ordenada, SIN los ocultos."""
    return sorted(
        d.get("departamento", "") for d in _catalogo()
        if _norm(d.get("departamento", "")) not in _OCULTOS_NORM
    )


def municipios(departamento: str) -> list[str]:
    """Municipios del departamento indicado (comparación sin acentos/mayúsculas).
    Si el departamento está oculto, no devuelve municipios."""
    if _norm(departamento) in _OCULTOS_NORM:
        return []
    entry = _indice().get(_norm(departamento))
    return sorted(entry[1].values()) if entry else []


def pertenece(departamento: str, municipio: str) -> bool:
    """True si el municipio pertenece al departamento (según el catálogo).
    Un departamento oculto se considera no válido para guardar."""
    if _norm(departamento) in _OCULTOS_NORM:
        return False
    entry = _indice().get(_norm(departamento))
    if not entry:
        return False
    return _norm(municipio) in entry[1]


# ── Validadores que IGNORAN la lista de ocultos (para guardar prestadores) ──
# Comparan contra TODO el catálogo, sin acentos ni mayúsculas, de modo que un
# departamento válido (ej. AMAZONAS) no se rechace por estar oculto en selectores.
def existe_departamento(departamento: str) -> bool:
    return _norm(departamento) in _indice()


def municipio_valido(departamento: str, municipio: str) -> bool:
    entry = _indice().get(_norm(departamento))
    return bool(entry) and _norm(municipio) in entry[1]
