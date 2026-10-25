-- ============================================================================
-- SONTEC-RCV · Nueva columna ModalidadPago en base_pob_suceptible
-- ----------------------------------------------------------------------------
-- Almacena la modalidad de pago del registro (Cápita o PGP). Se usa como filtro
-- adicional en la selección de población al generar la NT.
-- Se usa comilla doble porque el nombre tiene mayúsculas (igual que "codigoSiris").
-- No afecta los datos existentes (las filas previas quedan con NULL).
-- Ejecutar una vez.
-- ============================================================================

ALTER TABLE public.base_pob_suceptible
  ADD COLUMN IF NOT EXISTS "ModalidadPago" VARCHAR(20);

-- Verificación
SELECT DISTINCT "ModalidadPago" FROM public.base_pob_suceptible ORDER BY 1;
