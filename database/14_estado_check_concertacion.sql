-- ============================================================================
-- SONTEC-RCV · Actualizar el CHECK de notas_tecnicas.estado
-- ----------------------------------------------------------------------------
-- El flujo de Concertación agregó los estados 'DEVUELTA' y 'CONTRATO_ASIGNADO',
-- que la restricción CHECK original no permitía (notas_tecnicas_estado_check).
-- Se reemplaza la restricción por una que incluya TODOS los estados válidos.
-- No modifica datos; solo amplía los valores permitidos. Ejecutar una vez.
-- ============================================================================

ALTER TABLE notas_tecnicas DROP CONSTRAINT IF EXISTS notas_tecnicas_estado_check;

ALTER TABLE notas_tecnicas
  ADD CONSTRAINT notas_tecnicas_estado_check
  CHECK (estado IN (
    'EN_CREACION',        -- en creación / edición
    'REVISION_PSS',       -- enviada a concertación
    'DEVUELTA',           -- devuelta desde concertación (vuelve editable)
    'CONCERTADA',         -- en concertación (legado)
    'CONTRATO_ASIGNADO',  -- aprobada / contrato asignado
    'ENVIADO_IPS',        -- enviada a la IPS (legado)
    'EN_EVALUACION',
    'LIQUIDADA',
    'ANULADA'
  ));

-- Verificación de la definición vigente de la restricción
SELECT conname, pg_get_constraintdef(oid) AS definicion
  FROM pg_constraint
 WHERE conrelid = 'notas_tecnicas'::regclass AND conname = 'notas_tecnicas_estado_check';
