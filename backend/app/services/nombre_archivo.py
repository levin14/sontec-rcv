"""Nombre ÚNICO de los archivos Excel de una Nota Técnica (función compartida por todas las descargas).

  <Código NT>-<código DANE del municipio del prestador>.xlsx       NT-RCCVM-20270001-52356.xlsx
  evaluacion-<Código NT>-<código DANE>-<año>-T<trimestre>.xlsx      evaluacion-NT-RCCVM-20270001-52356-2027-T1.xlsx

Solo cambia el NOMBRE DEL ARCHIVO: el Código NT guardado en la base, el de las pantallas, el de DATOS
BÁSICOS DEL PRESTADOR, el de dentro del Excel y el de user_asignado siguen iguales.
Si el prestador no tiene código DANE (prestadores.codigo_dane, script 47) el archivo sale sin el sufijo y
la respuesta lleva la cabecera X-Sin-Codigo-Dane: 1 para que el frontend avise «El prestador no tiene
código DANE registrado; regístrelo en Prestadores».
El nombre solo tiene letras, números y guiones (sin espacios, tildes ni otros caracteres) y el frontend
usa el que envía el backend (Content-Disposition).
"""
import re
import unicodedata

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.services.geo_catalogo import codigo_dane_valido

CABECERA_SIN_DANE = "X-Sin-Codigo-Dane"        # (expuesta en CORS: app/main.py)
MEDIA_XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def nombre_seguro(texto: str) -> str:
    """Solo letras, números y guiones: quita tildes (Ñ → N), cambia cualquier otro carácter por un
    guion y no deja guiones repetidos ni en los extremos. «NT RCCVM_2027/01» → «NT-RCCVM-2027-01»."""
    t = unicodedata.normalize("NFD", str(texto or ""))
    t = "".join(c for c in t if unicodedata.category(c) != "Mn")
    return re.sub(r"-{2,}", "-", re.sub(r"[^A-Za-z0-9-]", "-", t)).strip("-")


def codigo_dane_de_nt(db: Session, id_nt: int) -> str | None:
    """Código DANE del municipio del prestador de la NT (None si no lo tiene registrado)."""
    return db.execute(text(
        "SELECT p.codigo_dane FROM notas_tecnicas nt JOIN prestadores p ON p.id = nt.id_prestador "
        "WHERE nt.id = :id"), {"id": id_nt}).scalar()


def nombre_excel_nt(codigo_nt: str | None, codigo_dane: str | None, prefijo: str | None = None,
                    sufijos: tuple = ()) -> tuple[str, bool]:
    """(nombre del archivo, sin_dane). El código DANE va justo después del Código NT; si no es válido
    (vacío o distinto de 5 dígitos) se omite y sin_dane = True."""
    dane = (codigo_dane or "").strip()
    sin_dane = not codigo_dane_valido(dane)
    partes = [prefijo, codigo_nt or "NT", None if sin_dane else dane, *sufijos]
    base = "-".join(nombre_seguro(p) for p in partes if p not in (None, ""))
    return f"{base or 'NT'}.xlsx", sin_dane


def cabeceras_descarga(nombre: str, sin_dane: bool) -> dict:
    """Cabeceras HTTP de la descarga: nombre del archivo y aviso de prestador sin código DANE."""
    cab = {"Content-Disposition": f'attachment; filename="{nombre}"'}
    if sin_dane:
        cab[CABECERA_SIN_DANE] = "1"
    return cab
