"""Genera database/37_catalogo_servicios_v2.sql: copia del catálogo de servicios (nt_cv_catalogo_servicios)
de la base configurada en backend/.env (la de desarrollo, con el catálogo de la Plantilla 2027 V2).

Para qué: una base creada solo con los scripts de database/ trae el catálogo anterior
(06_seed_catalogo_servicios.sql: 541 servicios, tarifas antiguas). El script generado deja en la base
destino EXACTAMENTE el catálogo de la base de origen, sin perder la historia de las NT:
  · Inserta o actualiza cada servicio por id (mismo id, mismas columnas que en origen).
  · Si un id del catálogo nuevo ya existe en destino con OTRO servicio (patología, estadio o CUPS
    distintos) y alguna NT lo usa, se DETIENE sin cambiar nada (esas NT quedarían apuntando a otro
    servicio).
  · Los servicios del destino que no están en el catálogo nuevo: si alguna NT los usa quedan
    INACTIVOS (activo = FALSE, la NT los conserva); si ninguna los usa se BORRAN.
  · Ajusta la secuencia del id al máximo id.
El catálogo no contiene datos de pacientes.

Uso (desde la carpeta backend; regenerarlo cuando cambie el catálogo de origen):
    .venv\\Scripts\\python scripts/generar_sql_catalogo_servicios.py
    .venv\\Scripts\\python scripts/generar_sql_catalogo_servicios.py RUTA_SALIDA.sql
"""
import sys
from datetime import date
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy import text  # noqa: E402

from app.db.session import engine  # noqa: E402

SALIDA = Path(__file__).resolve().parents[2] / "database" / "37_catalogo_servicios_v2.sql"
COLUMNAS = ["id", "patologia", "estadio", "servicios_habilitados", "codigo_cups", "descripcion", "agrupador",
            "desc_agrupador", "frec_gpc", "frec_anual", "frec_mensual", "tarifa_referencia", "activo", "sexo"]


def literal(v) -> str:
    """Valor de Python → literal SQL (texto con comillas escapadas, NULL, TRUE/FALSE, números exactos)."""
    if v is None:
        return "NULL"
    if isinstance(v, bool):
        return "TRUE" if v else "FALSE"
    if isinstance(v, (int, Decimal)):
        return str(v)
    return "'" + str(v).replace("'", "''") + "'"


def generar(salida: Path) -> None:
    with engine.connect() as c:
        filas = c.execute(text(f"SELECT {', '.join(COLUMNAS)} FROM nt_cv_catalogo_servicios ORDER BY id")).all()
        por_pat = c.execute(text("SELECT patologia, COUNT(*) FROM nt_cv_catalogo_servicios "
                                 "GROUP BY 1 ORDER BY 1")).all()
        suma = c.execute(text("SELECT COALESCE(SUM(tarifa_referencia), 0) FROM nt_cv_catalogo_servicios")).scalar()
    if not filas:
        sys.exit("El catálogo de origen está vacío: no se genera el script.")
    activos = sum(1 for f in filas if f.activo)
    resumen = ", ".join(f"{p} {n}" for p, n in por_pat)
    valores = ",\n".join("(" + ", ".join(literal(getattr(f, col)) for col in COLUMNAS) + ")" for f in filas)
    asignaciones = ",\n    ".join(f"{col} = EXCLUDED.{col}" for col in COLUMNAS if col != "id")

    sql = f"""-- ============================================================================
-- SONTEC · Catálogo de servicios de la Plantilla 2027 V2 (copia del catálogo de desarrollo)
-- ----------------------------------------------------------------------------
-- GENERADO con backend/scripts/generar_sql_catalogo_servicios.py el {date.today().isoformat()}: no lo edite
-- a mano; regenérelo si cambia el catálogo de origen.
-- Origen: {len(filas)} servicios ({activos} activos; {resumen}), ids {filas[0].id}–{filas[-1].id},
--         suma de tarifas de referencia {suma}.
-- Una base creada solo con los scripts de database/ trae el catálogo anterior
-- (06_seed_catalogo_servicios.sql: 541 servicios y tarifas antiguas). Este script:
--   · Inserta o actualiza cada servicio por id (mismas columnas que en origen).
--   · Se DETIENE sin cambiar nada si un id del catálogo nuevo ya existe en destino con OTRO servicio
--     (patología, estadio o CUPS distintos) que alguna NT usa.
--   · Servicios del destino que no están en el catálogo nuevo: si alguna NT los usa quedan
--     INACTIVOS (la NT los conserva con su tarifa y su costo); si ninguna los usa se BORRAN.
--   · Ajusta la secuencia del id.
-- No modifica las NT existentes (sus servicios, tarifas y costos quedan como estaban).
-- Requiere 29_nt_plantilla_v2.sql (columna sexo) y 36_largos_foto_y_patologia_mixto.sql (MIXTO).
-- Es idempotente: se puede ejecutar más de una vez.
-- ============================================================================

BEGIN;

CREATE TEMP TABLE catalogo_v2 (LIKE nt_cv_catalogo_servicios INCLUDING DEFAULTS) ON COMMIT DROP;

INSERT INTO catalogo_v2 ({', '.join(COLUMNAS)}) VALUES
{valores};

-- Un id del catálogo nuevo ocupado por OTRO servicio que alguna NT usa → se detiene sin cambiar nada
DO $$
DECLARE n INT;
BEGIN
    SELECT COUNT(*) INTO n
      FROM nt_cv_catalogo_servicios c
      JOIN catalogo_v2 v ON v.id = c.id
     WHERE (c.patologia, c.estadio, TRIM(c.codigo_cups)) IS DISTINCT FROM (v.patologia, v.estadio, TRIM(v.codigo_cups))
       AND EXISTS (SELECT 1 FROM nt_cv_servicios_nt s WHERE s.id_catalogo = c.id);
    IF n > 0 THEN
        RAISE EXCEPTION 'Hay % servicio(s) del catálogo con el mismo id que el catálogo nuevo pero otro servicio, y en uso por NT: revíselos antes de copiar el catálogo.', n;
    END IF;
END $$;

-- Servicios que no están en el catálogo nuevo: inactivos si alguna NT los usa; si no, se borran
UPDATE nt_cv_catalogo_servicios c SET activo = FALSE
 WHERE NOT EXISTS (SELECT 1 FROM catalogo_v2 v WHERE v.id = c.id)
   AND EXISTS (SELECT 1 FROM nt_cv_servicios_nt s WHERE s.id_catalogo = c.id)
   AND c.activo;

DELETE FROM nt_cv_catalogo_servicios c
 WHERE NOT EXISTS (SELECT 1 FROM catalogo_v2 v WHERE v.id = c.id)
   AND NOT EXISTS (SELECT 1 FROM nt_cv_servicios_nt s WHERE s.id_catalogo = c.id);

-- Catálogo nuevo: inserta o actualiza por id
INSERT INTO nt_cv_catalogo_servicios ({', '.join(COLUMNAS)})
SELECT {', '.join(COLUMNAS)} FROM catalogo_v2
ON CONFLICT (id) DO UPDATE SET
    {asignaciones};

SELECT setval(pg_get_serial_sequence('nt_cv_catalogo_servicios', 'id'),
              (SELECT MAX(id) FROM nt_cv_catalogo_servicios));

COMMIT;

-- Verificación: los servicios del catálogo nuevo deben coincidir con el origen
-- (esperado: {activos} activos; {resumen}; suma de tarifas {suma})
SELECT patologia, COUNT(*) AS servicios, SUM(tarifa_referencia) AS suma_tarifas
  FROM nt_cv_catalogo_servicios
 WHERE id BETWEEN {filas[0].id} AND {filas[-1].id}
 GROUP BY ROLLUP (patologia) ORDER BY 1;

SELECT activo, COUNT(*) AS servicios FROM nt_cv_catalogo_servicios GROUP BY 1 ORDER BY 1;
"""
    salida.write_text(sql, encoding="utf-8", newline="\n")
    print(f"{salida}: {len(filas)} servicios ({resumen}), suma de tarifas {suma}.")


if __name__ == "__main__":
    generar(Path(sys.argv[1]) if len(sys.argv) > 1 else SALIDA)
