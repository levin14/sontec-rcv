"""Catálogo ÚNICO de departamentos y municipios de SONTEC (fuente de verdad).

Datos: app/data/departamentos_municipios.json (sin consultas a internet). Lo consumen:
  · el frontend (todos los selectores y filtros), vía GET /api/catalogos/geo
  · la validación al guardar prestadores (admin_service)
  · la validación de Carga de Bases de Población: susceptible y objeto (carga_service)
  · los filtros por departamento/municipio en SQL (sql_norm)

NORMALIZACIÓN (la misma en todos lados): sin tildes ni diéresis (también Ñ → N), sin
espacios sobrantes y en MAYÚSCULAS. Así «Túquerres», «TUQUERRES» y « tuquerres » coinciden.
El catálogo guarda los municipios ya SIN TILDE y el departamento tal como lo usa el sistema
(p. ej. «NARIÑO»); la normalización solo se aplica para COMPARAR.
"""
import json
import re
import unicodedata
from functools import lru_cache
from pathlib import Path

_RUTA = Path(__file__).resolve().parent.parent / "data" / "departamentos_municipios.json"

# Caracteres que quita la normalización en SQL (equivalente a norm() en Python)
_SQL_CON_TILDE, _SQL_SIN_TILDE = "ÁÉÍÓÚÜÑáéíóúüñ", "AEIOUUNaeiouun"


def norm(s: str | None) -> str:
    """Normaliza para comparar: sin tildes (Ñ → N), espacios simples y en MAYÚSCULAS."""
    s = unicodedata.normalize("NFD", (s or "").strip())
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    return re.sub(r"\s+", " ", s).upper()


def sql_norm(expr: str) -> str:
    """Misma normalización en PostgreSQL, para filtrar columnas de departamento/municipio:
    UPPER(TRANSLATE(TRIM(expr), 'ÁÉÍÓÚÜÑáéíóúüñ', 'AEIOUUNaeiouun'))."""
    return f"UPPER(TRANSLATE(TRIM({expr}), '{_SQL_CON_TILDE}', '{_SQL_SIN_TILDE}'))"


@lru_cache(maxsize=1)
def _datos() -> list[dict]:
    """Departamentos del archivo, en orden alfabético y con municipios ordenados."""
    try:
        with open(_RUTA, encoding="utf-8") as fh:
            deps = json.load(fh).get("departamentos", [])
    except Exception:
        deps = []
    return sorted(({"nombre": d["nombre"].strip(), "municipios": sorted(m.strip() for m in d.get("municipios", []))}
                   for d in deps if d.get("nombre")), key=lambda d: norm(d["nombre"]))


@lru_cache(maxsize=1)
def _indice() -> dict:
    """{departamento_norm: (nombre, {municipio_norm: municipio})}"""
    return {norm(d["nombre"]): (d["nombre"], {norm(m): m for m in d["municipios"]}) for d in _datos()}


def catalogo() -> dict:
    """Catálogo completo para el frontend: {departamentos: [{nombre, municipios: [...]}]}."""
    return {"departamentos": _datos()}


def departamentos() -> list[str]:
    return [d["nombre"] for d in _datos()]


def municipios(departamento: str) -> list[str]:
    """Municipios del departamento (comparación normalizada); [] si no existe."""
    entry = _indice().get(norm(departamento))
    return list(entry[1].values()) if entry else []


def nombre_departamento(valor: str | None) -> str | None:
    """Nombre del catálogo para un departamento escrito de cualquier forma ('Nariño' → 'NARIÑO');
    None si no está en el catálogo."""
    entry = _indice().get(norm(valor))
    return entry[0] if entry else None


def nombre_municipio(departamento: str | None, municipio: str | None) -> str | None:
    """Nombre del catálogo para un municipio del departamento ('Túquerres' → 'TUQUERRES'); None si no está."""
    entry = _indice().get(norm(departamento))
    return entry[1].get(norm(municipio)) if entry else None


def existe_departamento(departamento: str) -> bool:
    return norm(departamento) in _indice()


def municipio_valido(departamento: str, municipio: str) -> bool:
    """True si el municipio existe en el catálogo y PERTENECE al departamento indicado."""
    entry = _indice().get(norm(departamento))
    return bool(entry) and norm(municipio) in entry[1]


# Alias conservado (antes se usaba con este nombre)
pertenece = municipio_valido
