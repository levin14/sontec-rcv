-- ============================================================================
-- SONTEC · DIRECCION en la carga de POBLACIÓN SUSCEPTIBLE
-- ----------------------------------------------------------------------------
-- La plantilla de cargue plantilla_susceptible.xlsx trae la columna DIRECCION a la derecha de
-- MUNICIPIO (igual que plantilla_objeto.xlsx). base_pob_suceptible no la tenía.
--   · direccion VARCHAR(250), opcional (mismo largo que base_pob_objeto.direccion).
-- La columna se agrega vacía (NULL): no afecta los datos existentes.
-- Equivale a la migración alembic 0010_pob_susceptible_direccion.
-- Es idempotente: se puede ejecutar más de una vez.
-- ============================================================================

BEGIN;

ALTER TABLE base_pob_suceptible ADD COLUMN IF NOT EXISTS direccion VARCHAR(250);

COMMENT ON COLUMN base_pob_suceptible.direccion IS 'Dirección de residencia (opcional)';

COMMIT;

-- Verificación
SELECT column_name, data_type, character_maximum_length FROM information_schema.columns
WHERE table_name = 'base_pob_suceptible' AND column_name = 'direccion';
