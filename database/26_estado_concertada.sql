-- ============================================================================
-- SONTEC · Unificación de estados de la NT: «Contratada» = «Concertada»
-- ----------------------------------------------------------------------------
-- · CONTRATO_ASIGNADO («Contratada») y CONCERTADA («Concertada») eran el mismo estado:
--   se deja SOLO CONCERTADA («Concertada»), que es el estado al que pasa la NT cuando
--   Concertación le ASIGNA EL CONTRATO (población marcada, NT bloqueada, lista para
--   enviarse a Evaluación NT).
-- · REVISION_PSS conserva su valor; solo cambia su etiqueta en la aplicación:
--   «Enviada a concertación» → «Concertación» (no requiere cambio en la base de datos).
-- · El historial (auditoria_log y nt_concertacion) NO se modifica: es trazabilidad.
--   Seguimiento NT interpreta el antiguo CONTRATO_ASIGNADO como «Concertada».
-- Es idempotente: se puede ejecutar más de una vez.
-- ============================================================================
BEGIN;

-- 1) NT que hoy estén «Contratada» → estado unificado «Concertada»
UPDATE notas_tecnicas
   SET estado = 'CONCERTADA', updated_at = NOW()
 WHERE estado = 'CONTRATO_ASIGNADO';

-- 2) De aquí en adelante solo el valor unificado: CONTRATO_ASIGNADO sale del CHECK
ALTER TABLE notas_tecnicas DROP CONSTRAINT IF EXISTS notas_tecnicas_estado_check;
ALTER TABLE notas_tecnicas ADD CONSTRAINT notas_tecnicas_estado_check CHECK (estado IN (
    -- ① Proyección
    'EN_CREACION',        -- en proyección
    'DEVUELTA',           -- devuelta desde concertación (vuelve a proyección, editable)
    -- ② Concertación
    'REVISION_PSS',       -- «Concertación» (enviada, en revisión de Concertación)
    'CONCERTADA',         -- «Concertada» (contrato asignado; antes también CONTRATO_ASIGNADO)
    -- ③ Evaluación NT
    'EN_EVALUACION',      -- en evaluación
    'EVALUADA',           -- evaluación finalizada
    -- Fuera del ciclo (flujo IPS anterior y cierres administrativos)
    'ENVIADO_IPS', 'LIQUIDADA', 'ANULADA'
));

COMMIT;
