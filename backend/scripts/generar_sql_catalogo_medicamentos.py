"""Genera database/41_catalogo_medicamentos_v2.sql: carga a nt_cv_catalogo_medicamentos el listado de
medicamentos de la Plantilla Nota Tecnica 2027 V2 (hoja NT_RCV, bloque «CODIGO CUMS»).

Mismo método que el catálogo de servicios (generar_sql_catalogo_servicios.py → 37_catalogo_servicios_v2.sql),
pero el origen es la PLANTILLA (no una base de datos). El script generado:
  · Identifica cada medicamento por CODIGO CUMS + CONCENTRACION (la plantilla repite el CUMS
    19977867-2 y 19980565-2 con concentraciones distintas). Se comparan sin espacios y en mayúsculas.
  · ACTUALIZA los medicamentos del catálogo que ya existen con esa clave (no cambia su id: las NT que
    los usan siguen apuntando a ellos) e INSERTA los nuevos.
  · Medicamentos del catálogo que no están en la plantilla: si alguna NT los usa quedan INACTIVOS
    (la NT los conserva con su costo); si ninguna los usa se BORRAN.
  · No modifica las NT existentes (su población, frecuencia y costo unitario quedan como estaban).
El catálogo no contiene datos de pacientes.

Uso (desde la carpeta backend; regenerarlo cuando cambie la plantilla):
    .venv\\Scripts\\python scripts/generar_sql_catalogo_medicamentos.py
    .venv\\Scripts\\python scripts/generar_sql_catalogo_medicamentos.py RUTA_PLANTILLA.xlsx RUTA_SALIDA.sql
"""
import sys
import warnings
from datetime import date
from decimal import Decimal
from pathlib import Path

from openpyxl import load_workbook

RAIZ = Path(__file__).resolve().parents[2]
PLANTILLA = RAIZ / "backend" / "app" / "data" / "plantillas_nt" / "Plantilla Nota Tecnica 2027 V2.xlsx"
SALIDA = RAIZ / "database" / "41_catalogo_medicamentos_v2.sql"
HOJA = "NT_RCV"

# Encabezados del bloque de medicamentos (A–N) y la columna del catálogo que llena cada dato.
# J, K, M y N son fórmulas de la NT (no se cargan al catálogo).
ENCABEZADOS = ["CODIGO CUMS", "CODIGO ATC", "PRINCIPIO ACTIVO", "FORMA FARMACEUTICA", "CONCENTRACION",
               "VIAS DE ADMINISTRACION", "FRECUENCIA DIARIA", "FRECUENCIA MENSUAL", "POBLACION",
               "TOTAL MEDICAMENTOS MENSUAL", "TOTAL MEDICAMENTOS ANUAL", "COSTO UNITARIO",
               "COSTO MENSUAL", "COSTO ANUAL"]
DATOS = {"codigo_cum": 0, "codigo_atc": 1, "principio_activo": 2, "forma_farmaceutica": 3,
         "concentracion": 4, "via_administracion": 5, "frec_diaria": 6, "frec_mensual": 7,
         "costo_unitario_referencia": 11}
NUMERICAS = {"frec_diaria", "frec_mensual", "costo_unitario_referencia"}
COLUMNAS = ["codigo_cum", "codigo_atc", "nombre", "principio_activo", "forma_farmaceutica", "concentracion",
            "via_administracion", "frec_diaria", "frec_mensual", "costo_unitario_referencia"]


def _texto(v) -> str:
    """Texto sin espacios en los extremos ni espacios repetidos."""
    return " ".join(str(v).split()) if v is not None else ""


def _numero(v) -> Decimal:
    """Número exacto de la celda (51.8075 → Decimal('51.8075'))."""
    if v is None or str(v).strip() == "":
        return Decimal(0)
    return Decimal(str(v))


def clave(cum: str, concentracion: str | None) -> tuple[str, str]:
    """CODIGO CUMS + CONCENTRACION sin espacios y en mayúsculas (la misma regla que usa el SQL)."""
    return ("".join(str(cum or "").split()).upper(), "".join(str(concentracion or "").split()).upper())


def leer_medicamentos(ruta: Path = PLANTILLA) -> list[dict]:
    """Medicamentos de la plantilla, en su orden: desde la fila siguiente al encabezado «CODIGO CUMS»
    hasta la primera fila sin CODIGO CUMS (después vienen los totales)."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")            # extensiones de Excel que openpyxl no maneja
        wb = load_workbook(ruta, read_only=True, data_only=True)
    try:
        ws = wb[HOJA]
        meds, en_bloque = [], False
        for fila in ws.iter_rows(min_col=1, max_col=len(ENCABEZADOS), values_only=True):
            celdas = list(fila) + [None] * (len(ENCABEZADOS) - len(fila))
            if not en_bloque:
                if _texto(celdas[0]).upper() == "CODIGO CUMS":
                    hallados = [_texto(c).upper() for c in celdas]
                    if hallados != ENCABEZADOS:
                        raise ValueError(f"Encabezados de medicamentos inesperados en {HOJA}: {hallados}")
                    en_bloque = True
                continue
            if not _texto(celdas[0]):
                break
            med = {col: (_numero(celdas[i]) if col in NUMERICAS else (_texto(celdas[i]) or None))
                   for col, i in DATOS.items()}
            med["nombre"] = med["principio_activo"] or med["codigo_cum"]     # el catálogo exige nombre
            meds.append(med)
    finally:
        wb.close()
    if not meds:
        raise ValueError(f"No se encontró el bloque de medicamentos («CODIGO CUMS») en la hoja {HOJA}.")
    vistos: dict = {}
    for m in meds:
        k = clave(m["codigo_cum"], m["concentracion"])
        if k in vistos:
            raise ValueError(f"Medicamento repetido en la plantilla (CUMS + concentración): {k}")
        vistos[k] = m
    return meds


def literal(v) -> str:
    """Valor de Python → literal SQL (texto con comillas escapadas, NULL, números exactos)."""
    if v is None:
        return "NULL"
    if isinstance(v, (int, Decimal)):
        return format(v, "f")
    return "'" + str(v).replace("'", "''") + "'"


def generar_sql(meds: list[dict], origen: str) -> str:
    suma = sum(m["costo_unitario_referencia"] for m in meds)
    valores = ",\n".join("(" + ", ".join(literal(m[c]) for c in COLUMNAS) + ")" for m in meds)
    cols = ", ".join(COLUMNAS)
    k_cat = ("UPPER(REGEXP_REPLACE(COALESCE(c.codigo_cum, ''), '\\s', '', 'g')), "
             "UPPER(REGEXP_REPLACE(COALESCE(c.concentracion, ''), '\\s', '', 'g'))")
    k_v2 = k_cat.replace("c.", "v.")
    asignaciones = ",\n       ".join(f"{c} = v.{c}" for c in COLUMNAS)
    return f"""-- ============================================================================
-- SONTEC · Catálogo de medicamentos de la Plantilla Nota Tecnica 2027 V2
-- ----------------------------------------------------------------------------
-- GENERADO con backend/scripts/generar_sql_catalogo_medicamentos.py el {date.today().isoformat()}: no lo edite
-- a mano; regenérelo si cambia la plantilla.
-- Origen: {origen}, hoja {HOJA}, bloque «CODIGO CUMS»:
--         {len(meds)} medicamentos, suma de COSTO UNITARIO {format(suma, 'f')}.
-- Cada medicamento se identifica por CODIGO CUMS + CONCENTRACION (sin espacios y en mayúsculas):
-- la plantilla repite algunos CUMS con concentraciones distintas. Este script:
--   · ACTUALIZA los medicamentos del catálogo que ya existen con esa clave (mismo id: las NT que los
--     usan siguen apuntando a ellos) y los deja activos; INSERTA los nuevos.
--   · Medicamentos del catálogo que no están en la plantilla: si alguna NT los usa quedan INACTIVOS
--     (la NT los conserva con su costo); si ninguna los usa se BORRAN.
-- No modifica las NT existentes (población, frecuencia y costo unitario de cada NT quedan igual).
-- Requiere 40_medicamentos_plantilla_v2.sql (columna codigo_atc y columnas NUMERIC).
-- Es idempotente: se puede ejecutar más de una vez.
-- ============================================================================

BEGIN;

-- Requiere el script 40 (si falta, se detiene sin cambiar nada)
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                    WHERE table_schema = 'public' AND table_name = 'nt_cv_catalogo_medicamentos'
                      AND column_name = 'codigo_atc') THEN
        RAISE EXCEPTION 'Ejecute primero 40_medicamentos_plantilla_v2.sql (falta la columna codigo_atc).';
    END IF;
END $$;

CREATE TEMP TABLE catalogo_med_v2 (
    codigo_cum                VARCHAR(30),
    codigo_atc                VARCHAR(10),
    nombre                    VARCHAR(250),
    principio_activo          VARCHAR(250),
    forma_farmaceutica        VARCHAR(100),
    concentracion             VARCHAR(60),
    via_administracion        VARCHAR(60),
    frec_diaria               NUMERIC(10,4),
    frec_mensual              NUMERIC(10,4),
    costo_unitario_referencia NUMERIC(14,4)
) ON COMMIT DROP;

INSERT INTO catalogo_med_v2 ({cols}) VALUES
{valores};

-- Existentes (misma clave CUMS + concentración): se actualizan con los datos de la plantilla
UPDATE nt_cv_catalogo_medicamentos c
   SET {asignaciones},
       activo = TRUE
  FROM catalogo_med_v2 v
 WHERE ({k_cat}) = ({k_v2});

-- Nuevos: se insertan
INSERT INTO nt_cv_catalogo_medicamentos ({cols}, activo)
SELECT {", ".join("v." + c for c in COLUMNAS)}, TRUE
  FROM catalogo_med_v2 v
 WHERE NOT EXISTS (SELECT 1 FROM nt_cv_catalogo_medicamentos c
                    WHERE ({k_cat}) = ({k_v2}));

-- Medicamentos que no están en la plantilla: inactivos si alguna NT los usa; si no, se borran
UPDATE nt_cv_catalogo_medicamentos c SET activo = FALSE
 WHERE NOT EXISTS (SELECT 1 FROM catalogo_med_v2 v WHERE ({k_cat}) = ({k_v2}))
   AND EXISTS (SELECT 1 FROM nt_cv_medicamentos_nt m WHERE m.id_catalogo = c.id)
   AND c.activo;

DELETE FROM nt_cv_catalogo_medicamentos c
 WHERE NOT EXISTS (SELECT 1 FROM catalogo_med_v2 v WHERE ({k_cat}) = ({k_v2}))
   AND NOT EXISTS (SELECT 1 FROM nt_cv_medicamentos_nt m WHERE m.id_catalogo = c.id);

-- ── Registro en scripts_aplicados (solo si esa tabla existe) ────────────────
DO $$
DECLARE
    col TEXT;
BEGIN
    IF to_regclass('public.scripts_aplicados') IS NOT NULL THEN
        SELECT column_name INTO col
        FROM information_schema.columns
        WHERE table_schema = 'public' AND table_name = 'scripts_aplicados'
          AND column_name IN ('script', 'nombre_script', 'nombre', 'archivo')
        ORDER BY ARRAY_POSITION(ARRAY['script', 'nombre_script', 'nombre', 'archivo'], column_name::text)
        LIMIT 1;
        IF col IS NOT NULL THEN
            EXECUTE format('INSERT INTO scripts_aplicados (%1$I) SELECT $1 '
                           'WHERE NOT EXISTS (SELECT 1 FROM scripts_aplicados WHERE %1$I = $1)', col)
            USING '41_catalogo_medicamentos_v2.sql';
        END IF;
    END IF;
END $$;

COMMIT;

-- Verificación: debe coincidir con la plantilla ({len(meds)} medicamentos activos; suma de COSTO UNITARIO {format(suma, 'f')})
SELECT COUNT(*) AS medicamentos_activos, SUM(costo_unitario_referencia) AS suma_costo_unitario
  FROM nt_cv_catalogo_medicamentos
 WHERE activo;

SELECT activo, COUNT(*) AS medicamentos FROM nt_cv_catalogo_medicamentos GROUP BY 1 ORDER BY 1;
"""


def generar(plantilla: Path, salida: Path) -> None:
    meds = leer_medicamentos(plantilla)
    salida.write_text(generar_sql(meds, plantilla.name), encoding="utf-8", newline="\n")
    suma = sum(m["costo_unitario_referencia"] for m in meds)
    print(f"{salida}: {len(meds)} medicamentos, suma de COSTO UNITARIO {format(suma, 'f')}.")


if __name__ == "__main__":
    generar(Path(sys.argv[1]) if len(sys.argv) > 1 else PLANTILLA,
            Path(sys.argv[2]) if len(sys.argv) > 2 else SALIDA)
