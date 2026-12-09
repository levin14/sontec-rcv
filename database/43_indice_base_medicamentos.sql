-- ============================================================================
-- SONTEC · Índice para la POBLACION de medicamentos de la Nota Técnica
-- ----------------------------------------------------------------------------
--   La columna POBLACION de la tabla de medicamentos de la NT se calcula desde la Base de
--   Medicamentos cargada: registros por CODIGO CUMS que coinciden con la NT en código de
--   habilitación, departamento, municipio y ModalidadPago, en UNA consulta agrupada
--   (backend/app/services/poblacion_medicamentos.py). Compara normalizado:
--       TRIM(cod_habilitacion)
--       UPPER(TRANSLATE(TRIM(departamento | municipio | "ModalidadPago"), 'ÁÉÍÓÚÜÑáéíóúüñ', 'AEIOUUNaeiouun'))
--   Este índice de expresiones usa EXACTAMENTE esas expresiones para que la consulta no recorra
--   toda la tabla.
--   Solo crea un índice: NO modifica datos, columnas ni columnas generadas.
-- Equivale a la migración backend/migrations/versions/0019_indice_base_medicamentos.py.
-- Es idempotente: se puede ejecutar más de una vez.
-- ============================================================================
-- Las expresiones llevan letras con tilde y Ñ: se leen en UTF-8 para que coincidan con las del backend
SET client_encoding = 'UTF8';

BEGIN;

CREATE INDEX IF NOT EXISTS ix_basemed_cruce_nt
    ON base_medicamentos (
        (TRIM(cod_habilitacion)),
        (UPPER(TRANSLATE(TRIM(departamento), 'ÁÉÍÓÚÜÑáéíóúüñ', 'AEIOUUNaeiouun'))),
        (UPPER(TRANSLATE(TRIM(municipio), 'ÁÉÍÓÚÜÑáéíóúüñ', 'AEIOUUNaeiouun'))),
        (UPPER(TRANSLATE(TRIM("ModalidadPago"), 'ÁÉÍÓÚÜÑáéíóúüñ', 'AEIOUUNaeiouun')))
    );

COMMENT ON INDEX ix_basemed_cruce_nt IS
    'POBLACION de medicamentos de la NT: código de habilitación, departamento, municipio y modalidad normalizados';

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
            USING '43_indice_base_medicamentos.sql';
        END IF;
    END IF;
END $$;

COMMIT;

-- ── Verificación ────────────────────────────────────────────────────────────
-- 1) Índice creado
SELECT indexname, indexdef
  FROM pg_indexes
 WHERE schemaname = 'public' AND tablename = 'base_medicamentos'
 ORDER BY indexname;
