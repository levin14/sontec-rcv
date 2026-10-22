-- ============================================================================
-- SONTEC-RCV · REINICIAR SISTEMA
-- ----------------------------------------------------------------------------
-- Elimina la información CARGADA (bases de población) y las NOTAS TÉCNICAS
-- generadas con todas sus tablas hijas. Deja intacto lo "maestro":
--   · Catálogos  (nt_cv_catalogo_servicios, nt_cv_catalogo_medicamentos,
--                 cups_catalogo, cum_ium_catalogo)
--   · Prestadores, usuarios, roles, módulos y permisos
--
-- Úsalo cuando quieras volver a empezar: recargar el Excel y generar NTs de cero.
-- RECOMENDADO ejecutarlo dentro de una transacción para poder revertir:
--
--     BEGIN;
--        \i 08_reiniciar_sistema.sql     -- (o pega el contenido)
--        -- revisa la verificación final; si todo está en 0:
--     COMMIT;    -- o   ROLLBACK;  para deshacer
-- ============================================================================

BEGIN;

-- 1) Tablas hijas de cada Nota Técnica (primero por las llaves foráneas)
DELETE FROM nt_cv_servicios_nt;
DELETE FROM nt_cv_medicamentos_nt;
DELETE FROM nt_cv_curso_vida;
DELETE FROM nt_cv_estadios;
DELETE FROM nt_cv_base_susceptible;
DELETE FROM nt_cv_datos_basicos;
DELETE FROM nt_concertacion;         -- bitácora de concertación (si tiene datos)

-- 2) Las notas técnicas
DELETE FROM notas_tecnicas;

-- 3) Información cargada: bases de población e historial de cargas
DELETE FROM base_pob_suceptible;
DELETE FROM base_pob_objeto;
DELETE FROM base_cargas;

-- 4) (Opcional) Auditoría de esas operaciones. Descomenta si quieres limpiarla.
-- DELETE FROM auditoria_log
--  WHERE tabla IN ('notas_tecnicas','base_pob_suceptible','base_pob_objeto','base_cargas');

-- 5) Reiniciar los contadores de id para que todo arranque en 1 de nuevo.
--    Se usa pg_get_serial_sequence por si el nombre de la secuencia varía.
SELECT setval(pg_get_serial_sequence('notas_tecnicas',        'id'), 1, false);
SELECT setval(pg_get_serial_sequence('nt_cv_datos_basicos',   'id'), 1, false);
SELECT setval(pg_get_serial_sequence('nt_cv_curso_vida',      'id'), 1, false);
SELECT setval(pg_get_serial_sequence('nt_cv_estadios',        'id'), 1, false);
SELECT setval(pg_get_serial_sequence('nt_cv_servicios_nt',    'id'), 1, false);
SELECT setval(pg_get_serial_sequence('nt_cv_medicamentos_nt', 'id'), 1, false);
SELECT setval(pg_get_serial_sequence('nt_cv_base_susceptible','id'), 1, false);
SELECT setval(pg_get_serial_sequence('nt_concertacion',       'id'), 1, false);
SELECT setval(pg_get_serial_sequence('base_pob_suceptible',   'id'), 1, false);
SELECT setval(pg_get_serial_sequence('base_pob_objeto',       'id'), 1, false);
SELECT setval(pg_get_serial_sequence('base_cargas',           'id'), 1, false);

-- 6) Verificación: todo debe quedar en 0
SELECT 'notas_tecnicas'         AS tabla, COUNT(*) AS filas FROM notas_tecnicas
UNION ALL SELECT 'nt_cv_servicios_nt',      COUNT(*) FROM nt_cv_servicios_nt
UNION ALL SELECT 'nt_cv_medicamentos_nt',   COUNT(*) FROM nt_cv_medicamentos_nt
UNION ALL SELECT 'nt_cv_curso_vida',        COUNT(*) FROM nt_cv_curso_vida
UNION ALL SELECT 'nt_cv_estadios',          COUNT(*) FROM nt_cv_estadios
UNION ALL SELECT 'nt_cv_base_susceptible',  COUNT(*) FROM nt_cv_base_susceptible
UNION ALL SELECT 'nt_cv_datos_basicos',     COUNT(*) FROM nt_cv_datos_basicos
UNION ALL SELECT 'nt_concertacion',         COUNT(*) FROM nt_concertacion
UNION ALL SELECT 'base_pob_suceptible',     COUNT(*) FROM base_pob_suceptible
UNION ALL SELECT 'base_pob_objeto',         COUNT(*) FROM base_pob_objeto
UNION ALL SELECT 'base_cargas',             COUNT(*) FROM base_cargas;

COMMIT;

-- ─────────────────────────────────────────────────────────────────────────────
-- NOTA: Este script NO borra catálogos, prestadores ni usuarios.
-- Si además quieres limpiar los catálogos de servicios/medicamentos, hazlo aparte:
--   DELETE FROM nt_cv_catalogo_servicios;
--   DELETE FROM nt_cv_catalogo_medicamentos;
-- (y vuelve a cargar los seeds 06_/07_ si los necesitas).
-- ─────────────────────────────────────────────────────────────────────────────
