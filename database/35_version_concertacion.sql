-- ============================================================================
-- SONTEC · Versión de Concertación separada de la de Proyección
-- ----------------------------------------------------------------------------
-- Columnas que usan Proyección, Concertación, «Generar NT», el cálculo de costos y el Excel de la NT.
-- Sin ellas falla, entre otros, POST /api/notas/generar con:
--   column s.excluido_concertacion does not exist
-- Proyección y Concertación comparten las mismas filas de servicios y medicamentos de la NT; lo que
-- Concertación quita se MARCA (no se borra) para no tocar la versión de Proyección:
--   · nt_cv_servicios_nt / nt_cv_medicamentos_nt
--       excluido_concertacion  BOOLEAN — la fila se excluye en Concertación
--       excluido_por / excluido_en     — quién y cuándo la excluyó (trazabilidad)
--   · nt_cv_servicios_nt.tarifa_enviada       — tarifa con que la NT se envió a concertación
--   · nt_cv_datos_basicos.periodo_meses_enviado — período con que se envió
-- Equivale a la migración alembic 0007_version_concertacion (que no tenía script en esta carpeta:
-- una base creada solo con los scripts de database/ quedaba sin estas columnas).
-- Es idempotente: se puede ejecutar más de una vez (no cambia los datos existentes).
-- ============================================================================

BEGIN;

ALTER TABLE nt_cv_servicios_nt
    ADD COLUMN IF NOT EXISTS excluido_concertacion BOOLEAN NOT NULL DEFAULT FALSE,
    ADD COLUMN IF NOT EXISTS excluido_por INT REFERENCES usuarios(id) ON DELETE SET NULL,
    ADD COLUMN IF NOT EXISTS excluido_en TIMESTAMP,
    ADD COLUMN IF NOT EXISTS tarifa_enviada INTEGER;

ALTER TABLE nt_cv_medicamentos_nt
    ADD COLUMN IF NOT EXISTS excluido_concertacion BOOLEAN NOT NULL DEFAULT FALSE,
    ADD COLUMN IF NOT EXISTS excluido_por INT REFERENCES usuarios(id) ON DELETE SET NULL,
    ADD COLUMN IF NOT EXISTS excluido_en TIMESTAMP;

ALTER TABLE nt_cv_datos_basicos
    ADD COLUMN IF NOT EXISTS periodo_meses_enviado SMALLINT;

COMMIT;

-- Verificación: deben aparecer las 8 columnas
SELECT table_name, column_name, data_type
  FROM information_schema.columns
 WHERE table_schema = 'public'
   AND (table_name, column_name) IN (
       ('nt_cv_servicios_nt', 'excluido_concertacion'), ('nt_cv_servicios_nt', 'excluido_por'),
       ('nt_cv_servicios_nt', 'excluido_en'), ('nt_cv_servicios_nt', 'tarifa_enviada'),
       ('nt_cv_medicamentos_nt', 'excluido_concertacion'), ('nt_cv_medicamentos_nt', 'excluido_por'),
       ('nt_cv_medicamentos_nt', 'excluido_en'), ('nt_cv_datos_basicos', 'periodo_meses_enviado'))
 ORDER BY 1, 2;
