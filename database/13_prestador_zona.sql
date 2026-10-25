-- ============================================================================
-- SONTEC-RCV · Columna ZONA en prestadores (Rural / Urbano)
-- ----------------------------------------------------------------------------
-- Asegura que exista la columna 'zona' y la amplía a VARCHAR(20) para que quepa
-- 'Urbano' (6 caracteres). No afecta los datos existentes. Ejecutar una vez.
-- ============================================================================

ALTER TABLE public.prestadores ADD COLUMN IF NOT EXISTS zona VARCHAR(20);
ALTER TABLE public.prestadores ALTER COLUMN zona TYPE VARCHAR(20);

-- Verificación
SELECT DISTINCT zona FROM public.prestadores ORDER BY 1;
