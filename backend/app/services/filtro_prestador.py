"""Filtro ÚNICO de la Población Objeto y de la Base de Medicamentos de una NT.

Un registro de base_pob_objeto o de base_medicamentos es de la NT cuando coincide con ella en:
  · código de habilitación   TRIM
  · razón social             sin mayúsculas, tildes ni espacios sobrantes o repetidos (la carga ya
                             exige que coincida con la del prestador registrado)
  · departamento y municipio geo_catalogo.sql_norm (TRIM, MAYÚSCULAS y sin tildes)
  · régimen                  sql_norm (la NT guarda SUBSIDIADO; las bases, Subsidiado)
  · zona                     RURAL → R1, R2 · URBANA → U1, U2 · TODAS → sin filtro (services/zona)
  · modalidad de pago        sql_norm, la MISMA normalización de la Población Susceptible
                             (CAPITA = Cápita = CÁPITA)
Población Objeto, además: solo registros SIN asignar (user_asignado vacío, como la susceptible) o ya
asignados a ESTA NT.

Lo usan: «Generar NT» (preview) y «Guardar Nota Técnica» (generar) con lo elegido en pantalla, y
Editar NT (pestaña Población Objeto, «Actualizar datos», «Recalcular población y costo de
medicamentos», «Agregar medicamento») y el Excel de la NT con lo guardado en la NT.
"""
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.services.geo_catalogo import sql_norm
from app.services.zona import codigos_zona_poblacion, zona_de_nt

# Modalidad con que se guarda la NT cuando no se indica (NotaTecnicaService._insertar_datos_basicos)
MODALIDAD_POR_DEFECTO = "CAPITA"


def sql_razon(expr: str) -> str:
    """Razón social comparable en SQL: sql_norm y un solo espacio entre palabras."""
    return f"REGEXP_REPLACE({sql_norm(expr)}, '\\s+', ' ', 'g')"


def desde_pantalla(filtros: dict, prestador: dict) -> dict:
    """Filtro de «Generar NT» y «Guardar Nota Técnica»: lo elegido en Nueva NT (código, departamento,
    municipio, régimen, zona y modalidad) + la razón social del prestador registrado."""
    return {
        "cod": filtros.get("cod") or prestador.get("codigo_habilitacion"),
        "razon_social": prestador.get("razon_social"),
        "depto": filtros.get("depto") or prestador.get("departamento"),
        "mun": filtros.get("mun") or prestador.get("municipio"),
        "regimen": filtros.get("regimen"),
        "zona": filtros.get("zona"),
        "modalidad_pago": filtros.get("modalidad_pago") or MODALIDAD_POR_DEFECTO,
        "codigo_nt": None,
    }


def de_nt(db: Session, id_nt: int) -> dict | None:
    """Filtro de una NT ya guardada: prestador (código, razón social, departamento y municipio) +
    régimen y modalidad de sus datos básicos + zona deducida de sus conteos U1/U2/R1/R2 (la misma
    regla de «Actualizar datos», zona.zona_de_nt)."""
    r = db.execute(text("""
        SELECT nt.codigo_nt, p.codigo_habilitacion, p.razon_social, p.departamento, p.municipio,
               d.regimen, d.modalidad_pago,
               d.pob_u1_cabecera, d.pob_u2_centro, d.pob_r1_rural, d.pob_r2_disperso
        FROM notas_tecnicas nt
        JOIN prestadores p ON p.id = nt.id_prestador
        LEFT JOIN nt_cv_datos_basicos d ON d.id_nota_tecnica = nt.id
        WHERE nt.id = :id
    """), {"id": id_nt}).mappings().first()
    if not r:
        return None
    return {
        "cod": r["codigo_habilitacion"], "razon_social": r["razon_social"],
        "depto": r["departamento"], "mun": r["municipio"],
        "regimen": r["regimen"], "zona": zona_de_nt(dict(r)),
        "modalidad_pago": r["modalidad_pago"] or MODALIDAD_POR_DEFECTO,
        "codigo_nt": r["codigo_nt"],
    }


def condiciones(f: dict, objeto: bool = False) -> tuple[str, dict]:
    """WHERE (sin la palabra WHERE) y parámetros del filtro `f` sobre base_pob_objeto o
    base_medicamentos (las dos tienen las mismas columnas de filtro).
    objeto=True: además, solo población sin asignar o asignada a la NT de `f` (codigo_nt)."""
    cond = ["TRIM(cod_habilitacion) = TRIM(:fp_cod)"]
    params: dict = {"fp_cod": f.get("cod") or ""}
    if f.get("razon_social"):
        cond.append(f"{sql_razon('razon_social')} = {sql_razon(':fp_razon')}")
        params["fp_razon"] = f["razon_social"]
    if f.get("depto"):
        cond.append(f"{sql_norm('departamento')} = {sql_norm(':fp_dep')}")
        params["fp_dep"] = f["depto"]
    if f.get("mun"):
        cond.append(f"{sql_norm('municipio')} = {sql_norm(':fp_mun')}")
        params["fp_mun"] = f["mun"]
    if f.get("regimen"):
        cond.append(f"{sql_norm('regimen')} = {sql_norm(':fp_reg')}")
        params["fp_reg"] = f["regimen"]
    zonas = codigos_zona_poblacion(f.get("zona"))
    if zonas:
        cond.append("UPPER(TRIM(zona)) = ANY(:fp_zonas)")
        params["fp_zonas"] = list(zonas)
    # Modalidad de pago: siempre (la NT siempre tiene una); misma normalización que la susceptible
    cond.append(f"{sql_norm(chr(34) + 'ModalidadPago' + chr(34))} = {sql_norm(':fp_mod')}")
    params["fp_mod"] = f.get("modalidad_pago") or MODALIDAD_POR_DEFECTO
    if objeto:
        if f.get("codigo_nt"):
            cond.append("(user_asignado IS NULL OR user_asignado = '' OR user_asignado = :fp_nt)")
            params["fp_nt"] = f["codigo_nt"]
        else:
            cond.append("(user_asignado IS NULL OR user_asignado = '')")
    return " AND ".join(cond), params


# ───────────────────────── Población Objeto ─────────────────────────
def contar_objeto(db: Session, f: dict) -> int:
    where, params = condiciones(f, objeto=True)
    return int(db.execute(text(f"SELECT COUNT(*) FROM base_pob_objeto WHERE {where}"), params).scalar() or 0)


def conteos_objeto(db: Session, f: dict) -> dict:
    """Total, femenino y masculino de la Población Objeto de la NT."""
    where, params = condiciones(f, objeto=True)
    r = db.execute(text(f"""
        SELECT COUNT(*) AS total,
               COUNT(*) FILTER (WHERE UPPER(TRIM(genero)) = 'F') AS femenino,
               COUNT(*) FILTER (WHERE UPPER(TRIM(genero)) = 'M') AS masculino
        FROM base_pob_objeto WHERE {where}
    """), params).mappings().first()
    return dict(r) if r else {"total": 0, "femenino": 0, "masculino": 0}


def filas_objeto(db: Session, f: dict, columnas: str = "*", limite: int | None = None,
                 desplazamiento: int = 0) -> list[dict]:
    """Filas de la Población Objeto de la NT, en orden de carga (id). columnas: lista SQL fija del
    código que llama (nunca del usuario)."""
    where, params = condiciones(f, objeto=True)
    pagina = ""
    if limite is not None:
        pagina = " LIMIT :fp_lim OFFSET :fp_off"
        params.update(fp_lim=limite, fp_off=desplazamiento)
    return [dict(r) for r in db.execute(text(
        f"SELECT {columnas} FROM base_pob_objeto WHERE {where} ORDER BY id{pagina}"), params).mappings()]
