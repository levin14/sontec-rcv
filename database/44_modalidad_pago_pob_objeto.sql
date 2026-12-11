-- ============================================================================
-- SONTEC · Modalidad de pago en la Población Objeto
-- ----------------------------------------------------------------------------
--   «Generar NT» filtra la Población Objeto y la Base de Medicamentos con el MISMO filtro de la
--   Población Susceptible: código de habilitación, razón social, departamento, municipio, régimen,
--   zona y modalidad de pago (backend/app/services/filtro_prestador.py). La Población Objeto no tenía
--   columna de modalidad de pago: este script la agrega, con el mismo nombre y tamaño que en
--   base_pob_suceptible y base_medicamentos ("ModalidadPago", 'Cápita' o 'PGP').
--
--   IMPORTANTE: los registros ya cargados quedan con "ModalidadPago" en NULL y NO se cuentan en
--   ninguna NT hasta volver a cargar el Excel de Población Objeto con la columna ModalidadPago
--   (la carga completa la modalidad de esos registros sin duplicarlos).
--
--   Solo agrega una columna (sin valor por defecto): NO modifica datos ni columnas generadas.
-- Equivale a la migración backend/migrations/versions/0020_modalidad_pago_pob_objeto.py.
-- Es idempotente: se puede ejecutar más de una vez.
-- ============================================================================
SET client_encoding = 'UTF8';

BEGIN;

ALTER TABLE base_pob_objeto ADD COLUMN IF NOT EXISTS "ModalidadPago" VARCHAR(20);

COMMENT ON COLUMN base_pob_objeto."ModalidadPago" IS
    'Modalidad de pago del registro (Cápita o PGP). Filtra la Población Objeto de la NT; NULL = cargado antes del script 44';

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
            USING '44_modalidad_pago_pob_objeto.sql';
        END IF;
    END IF;
END $$;

COMMIT;

-- ── Verificación ────────────────────────────────────────────────────────────
-- 1) Columna creada
SELECT column_name, data_type, character_maximum_length
  FROM information_schema.columns
 WHERE table_schema = 'public' AND table_name = 'base_pob_objeto' AND column_name = 'ModalidadPago';

-- 2) Registros que esperan la nueva carga del Excel de Población Objeto (sin modalidad)
SELECT COUNT(*) FILTER (WHERE "ModalidadPago" IS NULL OR TRIM("ModalidadPago") = '') AS sin_modalidad,
       COUNT(*) AS total
  FROM base_pob_objeto;
