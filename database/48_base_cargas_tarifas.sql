-- ============================================================================
-- SONTEC · Actualizar tarifas: tipos de carga TARIFAS_CUPS y TARIFAS_CUMS en base_cargas
-- ----------------------------------------------------------------------------
-- «Actualizar tarifas» (Modificar Tecnologías) registra cada aplicación del Excel en base_cargas con
-- tipo_base = 'TARIFAS_CUPS' (VALOR UNITARIO de servicios por CUPS) o 'TARIFAS_CUMS' (COSTO UNITARIO de
-- medicamentos por CUMS). La restricción base_cargas_tipo_base_check solo admitía PRESTADORES,
-- POB_SUCEPTIBLE, POB_OBJETO y MEDICAMENTOS: se reemplaza por una que admite también los dos nuevos.
--
-- No cambia datos ni otras tablas. Es idempotente: se puede ejecutar más de una vez.
-- Equivale a la migración Alembic 0022_base_cargas_tarifas.
-- ============================================================================
SET client_encoding = 'UTF8';

BEGIN;

ALTER TABLE base_cargas DROP CONSTRAINT IF EXISTS base_cargas_tipo_base_check;
ALTER TABLE base_cargas ADD CONSTRAINT base_cargas_tipo_base_check
    CHECK (tipo_base IN ('PRESTADORES', 'POB_SUCEPTIBLE', 'POB_OBJETO', 'MEDICAMENTOS',
                         'TARIFAS_CUPS', 'TARIFAS_CUMS'));

COMMIT;

-- Verificación: debe listar los 6 tipos
SELECT pg_get_constraintdef(oid) AS restriccion_tipo_base
FROM pg_constraint
WHERE conname = 'base_cargas_tipo_base_check' AND conrelid = 'base_cargas'::regclass;
