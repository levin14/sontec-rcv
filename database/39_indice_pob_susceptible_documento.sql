-- ============================================================================
-- SONTEC · Índice para el cruce de Población Objeto contra Población Susceptible
-- ----------------------------------------------------------------------------
--   La carga de Población Objeto (paso 3 · Cruce con la base de datos) rechaza los usuarios que ya
--   están en base_pob_suceptible. Compara tipo de documento + identificación sin espacios en los
--   extremos y en mayúsculas:
--       UPPER(TRIM(identificacion)) y UPPER(TRIM(tipo_id))
--   El índice existente idx_pobsus_ident (identificacion) no sirve para esa comparación; este índice
--   de expresiones permite resolver el cruce de todo el archivo en una sola consulta.
--   Solo crea un índice: NO modifica datos, columnas ni columnas generadas.
-- Equivale a la migración backend/migrations/versions/0016_indice_pobsus_documento.py.
-- Es idempotente: se puede ejecutar más de una vez.
-- ============================================================================
BEGIN;

CREATE INDEX IF NOT EXISTS ix_pobsus_documento
    ON base_pob_suceptible ((UPPER(TRIM(identificacion))), (UPPER(TRIM(tipo_id))));

COMMENT ON INDEX ix_pobsus_documento IS
    'Cruce de la carga de Población Objeto contra Población Susceptible (tipo de documento + identificación normalizados)';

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
            USING '39_indice_pob_susceptible_documento.sql';
        END IF;
    END IF;
END $$;

COMMIT;

-- ── Verificación ────────────────────────────────────────────────────────────
SELECT indexname, indexdef
FROM pg_indexes
WHERE tablename = 'base_pob_suceptible' AND indexname = 'ix_pobsus_documento';
