"""POBLACION de los medicamentos de la Nota Técnica, calculada desde la Base de Medicamentos.

Regla (columna I «POBLACION» de la tabla de medicamentos de la Plantilla 2027 V2):
    POBLACION de un medicamento = número de registros (COUNT de filas) de la Base de Medicamentos
    cargada (Carga de Bases de Población → plantilla_medicamentos.xlsx) con su CODIGO CUMS que
    coinciden con la NT en los 4 campos:
        · cod_habilitacion  ← código de habilitación del prestador de la NT
        · departamento      ← departamento del prestador de la NT
        · municipio         ← municipio del prestador de la NT
        · ModalidadPago     ← modalidad de pago de la NT (datos básicos)
    Se cuentan TODOS los registros cargados (sin filtro por FECHA PRESTACION).

Comparaciones con la MISMA normalización de la carga y de los filtros de población:
    · código de habilitación: TRIM
    · departamento, municipio y modalidad: geo_catalogo.sql_norm (TRIM, MAYÚSCULAS y sin tildes),
      así «NARIÑO» = «Nariño» y «CAPITA» = «Cápita»
    · CODIGO CUMS: sin ningún espacio y en MAYÚSCULAS (CargaService._clave_codigo)

Cruce con el catálogo (nt_cv_catalogo_medicamentos, activos):
    · un CUMS de la base que no está en el catálogo NO se agrega a la NT: se informa en la advertencia
      «N medicamentos de la base no están en el catálogo; agréguelos en Modificar Tecnologías».
    · un CUMS repetido en el catálogo recibe el conteo solo en su PRIMERA fila (menor id); se advierte.

Un SOLO lugar para el cálculo: una consulta agrupada (GROUP BY CUMS) que usa el índice
ix_basemed_cruce_nt (script 43). La usan la vista previa de Nueva NT, el guardado de la NT nueva,
«Actualizar datos» y «Recalcular población y costo de medicamentos» de Editar NT.

COSTO UNITARIO: siempre el del catálogo (costo_unitario_referencia, Modificar Tecnologías). Se copia a
la NT al crearla y al recalcular (solo en ① Proyección); ni la población ni el costo se reciben del
navegador.
"""
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.services.geo_catalogo import sql_norm

# Clave comparable del CODIGO CUMS en SQL: sin ningún espacio y en mayúsculas
# (equivale a CargaService._clave_codigo). El índice del script 43 usa la MISMA expresión.
CLAVE_CUMS_SQL = "UPPER(REGEXP_REPLACE({col}, '\\s', '', 'g'))"

MSG_FUERA_CATALOGO = ("{n} medicamentos de la base no están en el catálogo; "
                      "agréguelos en Modificar Tecnologías")

# Ayuda de la columna POBLACION (la misma del frontend)
AYUDA_POBLACION = ("Registros de la base de medicamentos con este CUMS para el prestador, "
                   "departamento, municipio y modalidad de la NT")


def _conteo_por_cums(db: Session, cod: str, departamento: str, municipio: str, modalidad: str) -> list:
    """UNA consulta agrupada: registros de la base por CUMS para los 4 campos de la NT."""
    clave = CLAVE_CUMS_SQL.format(col="codigo_cum")
    return db.execute(text(f"""
        SELECT {clave} AS cums, COUNT(*) AS registros,
               MIN(TRIM(codigo_cum)) AS codigo_cum, MIN(TRIM(codigo_atc)) AS codigo_atc,
               MIN(TRIM(nombre_medicamento)) AS nombre
        FROM base_medicamentos
        WHERE TRIM(cod_habilitacion) = TRIM(:cod)
          AND {sql_norm('departamento')} = {sql_norm(':dep')}
          AND {sql_norm('municipio')} = {sql_norm(':mun')}
          AND {sql_norm('"ModalidadPago"')} = {sql_norm(':mod')}
        GROUP BY 1
        ORDER BY 1
    """), {"cod": cod or "", "dep": departamento or "", "mun": municipio or "",
           "mod": modalidad or ""}).all()


def _catalogo_por_cums(db: Session) -> dict:
    """{clave CUMS: [ids del catálogo activo, de menor a mayor]} (para detectar repetidos)."""
    clave = CLAVE_CUMS_SQL.format(col="codigo_cum")
    por_cums: dict = {}
    for r in db.execute(text(
            f"SELECT id, {clave} AS cums FROM nt_cv_catalogo_medicamentos "
            "WHERE activo = TRUE AND codigo_cum IS NOT NULL ORDER BY id")):
        por_cums.setdefault(r.cums, []).append(int(r.id))
    return por_cums


def calcular(db: Session, cod: str, departamento: str, municipio: str, modalidad: str) -> dict:
    """Población de cada medicamento del catálogo para los 4 campos de una NT.

    Devuelve:
      · por_catalogo:   {id del catálogo: registros} (solo los que tienen registros; el resto es 0)
      · fuera_catalogo: CUMS de la base que no están en el catálogo (no se agregan a la NT)
      · repetidos:      CUMS repetidos en el catálogo con registros (el conteo va al menor id)
      · registros:      total de registros de la base que coinciden con la NT
      · advertencias:   textos para mostrar en pantalla
    """
    catalogo = _catalogo_por_cums(db)
    por_catalogo: dict[int, int] = {}
    fuera, repetidos, total = [], [], 0
    for r in _conteo_por_cums(db, cod, departamento, municipio, modalidad):
        n = int(r.registros)
        total += n
        ids = catalogo.get(r.cums)
        if not ids:
            fuera.append({"codigo_cum": r.codigo_cum, "codigo_atc": r.codigo_atc,
                          "nombre": r.nombre, "registros": n})
            continue
        por_catalogo[ids[0]] = n                      # primera fila del catálogo (menor id)
        if len(ids) > 1:
            repetidos.append({"codigo_cum": r.codigo_cum, "ids": ids, "id_asignado": ids[0], "registros": n})

    advertencias = []
    if fuera:
        advertencias.append(MSG_FUERA_CATALOGO.format(n=len(fuera)))
    for rep in repetidos:
        advertencias.append(
            f"El CUMS {rep['codigo_cum']} está repetido en el catálogo (ids "
            f"{', '.join(str(i) for i in rep['ids'])}): sus {rep['registros']} registro(s) se "
            f"asignaron solo al primero (id {rep['id_asignado']}).")
    return {"por_catalogo": por_catalogo, "fuera_catalogo": fuera, "repetidos": repetidos,
            "registros": total, "advertencias": advertencias}


def parametros_nt(db: Session, id_nt: int) -> dict | None:
    """Los 4 campos de la NT: código, departamento y municipio del prestador + modalidad de pago."""
    r = db.execute(text("""
        SELECT p.codigo_habilitacion AS cod, p.departamento, p.municipio, d.modalidad_pago AS modalidad
        FROM notas_tecnicas nt
        JOIN prestadores p ON p.id = nt.id_prestador
        LEFT JOIN nt_cv_datos_basicos d ON d.id_nota_tecnica = nt.id
        WHERE nt.id = :id
    """), {"id": id_nt}).first()
    return dict(r._mapping) if r else None


def calcular_para_nt(db: Session, id_nt: int) -> dict:
    """calcular() con los 4 campos guardados en la NT."""
    p = parametros_nt(db, id_nt) or {}
    return calcular(db, p.get("cod"), p.get("departamento"), p.get("municipio"), p.get("modalidad"))


def aplicar_a_nt(db: Session, id_nt: int, resultado: dict) -> dict:
    """Guarda la POBLACION calculada y el COSTO UNITARIO del catálogo en nt_cv_medicamentos_nt de
    ESTA NT (sin commit).

      · Cada medicamento de la NT queda con sus registros de la base (0 si no aparece) y con el costo
        unitario actual del catálogo (costo_unitario_referencia).
      · Los medicamentos del catálogo con registros que faltan en la NT se agregan (con el costo
        unitario del catálogo).
    El llamador recalcula los totales (fórmulas V2) y confirma la transacción.
    """
    por_cat = resultado["por_catalogo"]
    ids, ns = list(por_cat.keys()), list(por_cat.values())
    # Un solo UPDATE: solo las filas cuya población o costo cambia (costo_anual es GENERADA: no se escribe)
    actualizados = db.execute(text("""
        UPDATE nt_cv_medicamentos_nt m
        SET poblacion = COALESCE(v.registros, 0),
            costo_unitario = COALESCE(c.costo_unitario_referencia, 0)
        FROM nt_cv_medicamentos_nt m2
        JOIN nt_cv_catalogo_medicamentos c ON c.id = m2.id_catalogo
        LEFT JOIN unnest(CAST(:ids AS integer[]), CAST(:ns AS integer[])) AS v(id_catalogo, registros)
               ON v.id_catalogo = m2.id_catalogo
        WHERE m.id = m2.id AND m.id_nota_tecnica = :id
          AND (m.poblacion IS DISTINCT FROM COALESCE(v.registros, 0)
               OR m.costo_unitario IS DISTINCT FROM COALESCE(c.costo_unitario_referencia, 0))
    """), {"id": id_nt, "ids": ids, "ns": ns}).rowcount or 0
    # Medicamentos del catálogo con registros que no están en la NT
    agregados = db.execute(text("""
        INSERT INTO nt_cv_medicamentos_nt
            (id_nota_tecnica, id_catalogo, poblacion, frec_mensual_cache, costo_unitario)
        SELECT :id, c.id, v.registros, c.frec_mensual, COALESCE(c.costo_unitario_referencia, 0)
        FROM unnest(CAST(:ids AS integer[]), CAST(:ns AS integer[])) AS v(id_catalogo, registros)
        JOIN nt_cv_catalogo_medicamentos c ON c.id = v.id_catalogo AND c.activo = TRUE
        WHERE v.registros > 0
          AND NOT EXISTS (SELECT 1 FROM nt_cv_medicamentos_nt m
                          WHERE m.id_nota_tecnica = :id AND m.id_catalogo = c.id)
    """), {"id": id_nt, "ids": ids, "ns": ns}).rowcount or 0
    return {"actualizados": int(actualizados), "agregados": int(agregados)}
