-- ============================================================================
-- SONTEC · Tipo de Población: solo "Indígena" y "Otro grupo poblacional"
-- ----------------------------------------------------------------------------
-- La NT mostraba 4 categorías (Indígena, Discapacitada, Afrodescendiente,
-- No Indígena). La base de población solo admite "Comunidades indígenas" u
-- "Otro grupo poblacional", así que en nt_cv_datos_basicos:
--   · pob_no_indigena   → se RENOMBRA a pob_otro_grupo (conserva sus valores)
--   · pob_discapacitada y pob_afrodescendiente → se suman a pob_otro_grupo
--     (por si alguna NT tuviera valores) y se ELIMINAN.
-- Ejecutar con el backend detenido. Es idempotente.
-- ============================================================================

BEGIN;

DO $$
BEGIN
  IF EXISTS (SELECT 1 FROM information_schema.columns
             WHERE table_name = 'nt_cv_datos_basicos' AND column_name = 'pob_no_indigena') THEN
    ALTER TABLE nt_cv_datos_basicos RENAME COLUMN pob_no_indigena TO pob_otro_grupo;
  END IF;
  IF EXISTS (SELECT 1 FROM information_schema.columns
             WHERE table_name = 'nt_cv_datos_basicos' AND column_name = 'pob_discapacitada') THEN
    UPDATE nt_cv_datos_basicos
       SET pob_otro_grupo = COALESCE(pob_otro_grupo, 0) + COALESCE(pob_discapacitada, 0)
                          + COALESCE(pob_afrodescendiente, 0);
    ALTER TABLE nt_cv_datos_basicos DROP COLUMN pob_discapacitada;
    ALTER TABLE nt_cv_datos_basicos DROP COLUMN IF EXISTS pob_afrodescendiente;
  END IF;
END $$;

COMMIT;

-- Verificación
SELECT id_nota_tecnica, pob_indigena, pob_otro_grupo, pob_susceptible
FROM nt_cv_datos_basicos ORDER BY id_nota_tecnica;
