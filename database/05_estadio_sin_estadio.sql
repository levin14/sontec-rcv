-- ============================================================================
-- SONTEC-RCV · Cambio de 'NA' por 'SIN ESTADIO' en EstadiodeERC
-- ----------------------------------------------------------------------------
-- El Excel ahora trae 'SIN ESTADIO' (11 caracteres) en lugar de 'NA'.
-- Este script:
--   1) Garantiza que las columnas de estadio puedan almacenar 'SIN ESTADIO'.
--   2) Convierte los valores heredados 'NA' a 'SIN ESTADIO'.
-- Ejecútalo UNA vez antes de recargar el Excel.
-- ============================================================================

-- 1) Asegurar ancho suficiente (si ya es >= 11 no pasa nada; VARCHAR(20) es holgado)
ALTER TABLE base_pob_suceptible    ALTER COLUMN estadio_erc TYPE VARCHAR(20);
ALTER TABLE nt_cv_base_susceptible ALTER COLUMN estadio     TYPE VARCHAR(20);

-- 2) Migrar los valores heredados 'NA' (y variantes) a 'SIN ESTADIO'
UPDATE base_pob_suceptible
   SET estadio_erc = 'SIN ESTADIO'
 WHERE UPPER(TRIM(COALESCE(estadio_erc, ''))) IN ('NA', 'N/A', 'N.A', 'SE', 'S/E', '');

UPDATE nt_cv_base_susceptible
   SET estadio = 'SIN ESTADIO'
 WHERE UPPER(TRIM(COALESCE(estadio, ''))) IN ('NA', 'N/A', 'N.A', 'SE', 'S/E', '');

-- 3) Verificación: distribución de valores de estadio
SELECT estadio_erc AS estadio, COUNT(*) AS filas
  FROM base_pob_suceptible
 GROUP BY estadio_erc
 ORDER BY estadio_erc;
