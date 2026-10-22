-- ============================================================================
-- SONTEC-RCV · Ampliar curso_vida para admitir la etiqueta larga del Ministerio
-- ----------------------------------------------------------------------------
-- El archivo de población trae curso_vida como etiqueta larga
-- (ej. 'VEJEZ : 60 años y más'), que no cabe en VARCHAR(10) y hacía fallar el
-- INSERT. Se amplía la columna a VARCHAR(60) para conservar el valor tal cual.
-- El motor de la NT normaliza esa etiqueta al agrupar por grupo etáreo.
-- Ejecutar una vez.
-- ============================================================================

ALTER TABLE base_pob_suceptible    ALTER COLUMN curso_vida TYPE VARCHAR(60);
-- El snapshot de la NT (copia individual) también guarda curso_vida
ALTER TABLE nt_cv_base_susceptible ALTER COLUMN curso_vida TYPE VARCHAR(60);

-- Verificación
SELECT DISTINCT curso_vida FROM base_pob_suceptible ORDER BY curso_vida;
