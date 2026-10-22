-- ============================================================
-- SONTEC-RCV — Migración: agregar columna codigoSiris
-- Tabla: base_pob_suceptible
-- Código numérico, longitud máxima 15 caracteres. Se guarda como
-- VARCHAR(15) para conservar posibles ceros a la izquierda.
-- Ejecutar en la BD existente (psql o pgAdmin).
-- ============================================================
ALTER TABLE base_pob_suceptible
    ADD COLUMN IF NOT EXISTS "codigoSiris" VARCHAR(15);

COMMENT ON COLUMN base_pob_suceptible."codigoSiris" IS
  'Código SIRIS (numérico, máx. 15 caracteres)';
