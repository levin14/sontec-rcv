-- ============================================================================
-- SONTEC · Actualizar tarifas: año de la tarifa en base_cargas
-- ----------------------------------------------------------------------------
-- «Actualizar tarifas» (Modificar Tecnologías) carga tarifas de un año (por defecto 2026) en las NT de
-- una vigencia (año del Código NT, por defecto 2027). El año de la tarifa es solo REFERENCIA: no filtra
-- las NT. Se guarda en la carga (base_cargas.anio_tarifa) y en auditoria_log (JSON de cada ítem).
--
-- Agrega base_cargas.anio_tarifa SMALLINT (NULL en las demás cargas) con la restricción 2000–2100.
-- No cambia datos. Es idempotente: se puede ejecutar más de una vez.
-- Equivale a la migración Alembic 0023_anio_tarifa_base_cargas.
-- ============================================================================
SET client_encoding = 'UTF8';

BEGIN;

ALTER TABLE base_cargas ADD COLUMN IF NOT EXISTS anio_tarifa SMALLINT;
ALTER TABLE base_cargas DROP CONSTRAINT IF EXISTS ck_base_cargas_anio_tarifa;
ALTER TABLE base_cargas ADD CONSTRAINT ck_base_cargas_anio_tarifa
    CHECK (anio_tarifa IS NULL OR anio_tarifa BETWEEN 2000 AND 2100);
COMMENT ON COLUMN base_cargas.anio_tarifa IS
    'Año de las tarifas cargadas con «Actualizar tarifas» (TARIFAS_CUPS / TARIFAS_CUMS); referencia, no filtra las NT';

-- Registro en scripts_aplicados (solo si esa tabla existe)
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
            USING '49_anio_tarifa_base_cargas.sql';
        END IF;
    END IF;
END $$;

COMMIT;

-- Verificación: la columna existe
SELECT column_name, data_type
FROM information_schema.columns
WHERE table_name = 'base_cargas' AND column_name = 'anio_tarifa';
