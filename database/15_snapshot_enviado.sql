-- ============================================================================
-- SONTEC-RCV · Versión ENVIADA de la NT (snapshot al enviar a concertación)
-- ----------------------------------------------------------------------------
-- Guarda una copia (JSON) de la NT tal como se envió a concertación, para poder
-- consultarla aunque luego se le hagan AJUSTES en concertación (versión
-- contratada = estado vivo de la NT). No afecta datos existentes.
-- Ejecutar una vez.
-- ============================================================================

ALTER TABLE notas_tecnicas ADD COLUMN IF NOT EXISTS snapshot_enviado JSONB;
