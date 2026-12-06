-- ============================================================================
-- SONTEC · Municipio de Bogotá alineado con el catálogo único de departamentos y municipios
-- ----------------------------------------------------------------------------
-- El catálogo (backend/app/data/departamentos_municipios.json) trae BOGOTA → «BOGOTA D.C.».
-- La normalización compara sin tildes ni espacios sobrantes, pero NO quita la coma: un registro
-- guardado como «BOGOTA, D.C.» no coincidiría (al editar el prestador saldría «municipio no válido»).
-- Se unifica la escritura en prestadores y en las bases de población. Idempotente.
-- Equivale a la migración alembic 0013_municipio_bogota.
-- ============================================================================

BEGIN;

UPDATE prestadores         SET municipio = 'BOGOTA D.C.' WHERE UPPER(TRIM(municipio)) IN ('BOGOTA, D.C.', 'BOGOTÁ, D.C.', 'BOGOTÁ D.C.');
UPDATE base_pob_suceptible SET municipio = 'BOGOTA D.C.' WHERE UPPER(TRIM(municipio)) IN ('BOGOTA, D.C.', 'BOGOTÁ, D.C.', 'BOGOTÁ D.C.');
UPDATE base_pob_objeto     SET municipio = 'BOGOTA D.C.' WHERE UPPER(TRIM(municipio)) IN ('BOGOTA, D.C.', 'BOGOTÁ, D.C.', 'BOGOTÁ D.C.');

COMMIT;

-- Verificación
SELECT id, codigo_habilitacion, departamento, municipio FROM prestadores WHERE municipio ILIKE 'BOGOT%';
