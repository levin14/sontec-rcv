-- ============================================================================
-- SONTEC · Tipo de población: «Otro grupo poblacional» pasa a llamarse «No indígena»
-- ----------------------------------------------------------------------------
-- Valores permitidos del tipo de población: "Comunidades indígenas" y "No indígena" (es el texto
-- que cuenta la hoja NT_RCV de la Plantilla 2027 V2). Se actualizan los registros guardados con el
-- texto anterior (sin distinguir mayúsculas ni espacios en los extremos):
--   · base_pob_suceptible.desc_tipo_poblacion  (población susceptible cargada)
--   · base_pob_objeto.tipo_poblacion           (población objeto cargada)
--   · nt_cv_base_susceptible.tipo_poblacion    (población guardada con cada NT)
-- Los conteos de las NT (nt_cv_datos_basicos.pob_otro_grupo) no cambian: es la misma población.
-- No hay CHECK ni ENUM sobre estos campos (la validación está en backend/app/services/carga_service.py).
-- Equivale a la migración alembic 0012_tipo_poblacion_no_indigena.
-- Es idempotente: se puede ejecutar más de una vez.
-- ============================================================================

BEGIN;

UPDATE base_pob_suceptible SET desc_tipo_poblacion = 'No indígena'
 WHERE LOWER(TRIM(desc_tipo_poblacion)) = 'otro grupo poblacional';

UPDATE base_pob_objeto SET tipo_poblacion = 'No indígena'
 WHERE LOWER(TRIM(tipo_poblacion)) = 'otro grupo poblacional';

UPDATE nt_cv_base_susceptible SET tipo_poblacion = 'No indígena'
 WHERE LOWER(TRIM(tipo_poblacion)) = 'otro grupo poblacional';

COMMIT;

-- Verificación: no debe quedar «Otro grupo poblacional»
SELECT 'base_pob_suceptible' AS tabla, desc_tipo_poblacion AS valor, COUNT(*) FROM base_pob_suceptible GROUP BY 2
UNION ALL
SELECT 'base_pob_objeto', tipo_poblacion, COUNT(*) FROM base_pob_objeto GROUP BY 2
UNION ALL
SELECT 'nt_cv_base_susceptible', tipo_poblacion, COUNT(*) FROM nt_cv_base_susceptible GROUP BY 2
ORDER BY 1, 2;
