-- ============================================================================
-- SONTEC · Campos de la carga de POBLACIÓN OBJETO
-- ----------------------------------------------------------------------------
-- El Excel de población objeto (hoja "BASE POBLACÓN OBJETO", 18 columnas) trae
-- tres datos que base_pob_objeto no tenía:
--   · CODIGO SIRIS     → "codigoSiris"    (igual que en base_pob_suceptible)
--   · nombre_completo  → nombre_completo  (el archivo trae el nombre en un solo campo;
--                                          apellido1/nombre1… se conservan por compatibilidad)
--   · DIRECCION        → direccion
-- Las columnas se agregan vacías (NULL): no afecta los datos existentes.
-- Es idempotente: se puede ejecutar más de una vez.
-- ============================================================================

BEGIN;

ALTER TABLE base_pob_objeto ADD COLUMN IF NOT EXISTS "codigoSiris"   VARCHAR(15);
ALTER TABLE base_pob_objeto ADD COLUMN IF NOT EXISTS nombre_completo VARCHAR(250);
ALTER TABLE base_pob_objeto ADD COLUMN IF NOT EXISTS direccion       VARCHAR(250);

COMMENT ON COLUMN base_pob_objeto."codigoSiris"   IS 'Código SIRIS (numérico, máx. 15 caracteres)';
COMMENT ON COLUMN base_pob_objeto.nombre_completo IS 'Nombre completo tal como viene en el archivo de carga';
COMMENT ON COLUMN base_pob_objeto.direccion       IS 'Dirección de residencia (opcional)';

COMMIT;

-- Verificación
SELECT column_name, data_type, character_maximum_length FROM information_schema.columns
WHERE table_name = 'base_pob_objeto' AND column_name IN ('codigoSiris', 'nombre_completo', 'direccion');
