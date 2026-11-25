-- ============================================================================
-- SONTEC · Fechas de vigencia del contrato
-- ----------------------------------------------------------------------------
-- Al asignar el contrato de una NT se registran su fecha de inicio y de fin.
-- Se guardan junto al número de contrato, en nt_cv_datos_basicos.
--   (No confundir con notas_tecnicas.periodo_inicio / periodo_fin, que son el
--    período de cobertura de la NT y determinan si está vigente.)
-- Es idempotente: se puede ejecutar más de una vez.
-- ============================================================================

BEGIN;

DO $$
BEGIN
  ALTER TABLE nt_cv_datos_basicos ADD COLUMN IF NOT EXISTS fecha_inicio DATE;
  ALTER TABLE nt_cv_datos_basicos ADD COLUMN IF NOT EXISTS fecha_fin    DATE;

  -- La fecha fin no puede ser anterior a la fecha inicio
  IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'chk_contrato_fechas') THEN
    ALTER TABLE nt_cv_datos_basicos
      ADD CONSTRAINT chk_contrato_fechas
      CHECK (fecha_inicio IS NULL OR fecha_fin IS NULL OR fecha_fin >= fecha_inicio);
  END IF;

  COMMENT ON COLUMN nt_cv_datos_basicos.fecha_inicio IS 'Fecha de inicio de vigencia del contrato';
  COMMENT ON COLUMN nt_cv_datos_basicos.fecha_fin    IS 'Fecha de fin de vigencia del contrato';
END $$;

COMMIT;

-- Verificación
SELECT column_name, data_type FROM information_schema.columns
WHERE table_name = 'nt_cv_datos_basicos' AND column_name IN ('fecha_inicio', 'fecha_fin');
