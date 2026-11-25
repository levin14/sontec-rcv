-- ============================================================================
-- SONTEC · Ciclo de vida de la Nota Técnica
-- ----------------------------------------------------------------------------
--   ① Proyección (Nueva NT RCV)  EN_CREACION · DEVUELTA
--   ② Concertación                REVISION_PSS · CONCERTADA · CONTRATO_ASIGNADO
--   ③ Evaluación NT               EN_EVALUACION · EVALUADA (nuevo)
-- Las transiciones permitidas se validan en el backend (app/core/ciclo_nt.py).
--
-- 1) La restricción CHECK de notas_tecnicas.estado admite el estado nuevo 'EVALUADA'
--    (se conservan todos los anteriores; no se modifican datos).
-- 2) El rol «Evaluacion» pasa a llamarse «Seguimiento» (mismos usuarios y permisos):
--    es el rol de la etapa ③ Evaluación NT.
-- Es idempotente: se puede ejecutar más de una vez.
-- ============================================================================
BEGIN;

ALTER TABLE notas_tecnicas DROP CONSTRAINT IF EXISTS notas_tecnicas_estado_check;
ALTER TABLE notas_tecnicas
  ADD CONSTRAINT notas_tecnicas_estado_check
  CHECK (estado IN (
    -- ① Proyección
    'EN_CREACION',        -- creada / en proyección
    'DEVUELTA',           -- devuelta desde concertación (vuelve a proyección, editable)
    -- ② Concertación
    'REVISION_PSS',       -- enviada a concertación
    'CONCERTADA',         -- en concertación
    'CONTRATO_ASIGNADO',  -- contratada (sale de concertación)
    -- ③ Evaluación NT
    'EN_EVALUACION',      -- enviada a evaluación / en evaluación
    'EVALUADA',           -- evaluación finalizada
    -- Fuera del ciclo (flujo IPS anterior y cierres administrativos)
    'ENVIADO_IPS', 'LIQUIDADA', 'ANULADA'
  ));

-- Rol de la etapa ③ (solo si aún no existe «Seguimiento»)
UPDATE roles SET nombre = 'Seguimiento',
       descripcion = 'Evaluación y seguimiento de las notas técnicas contratadas (Evaluación NT)'
WHERE nombre = 'Evaluacion' AND NOT EXISTS (SELECT 1 FROM roles WHERE nombre = 'Seguimiento');

COMMIT;

-- Verificación
SELECT pg_get_constraintdef(oid) AS check_estado FROM pg_constraint
 WHERE conrelid = 'notas_tecnicas'::regclass AND conname = 'notas_tecnicas_estado_check';
SELECT id, nombre, descripcion FROM roles ORDER BY id;
