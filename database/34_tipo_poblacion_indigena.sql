-- ============================================================================
-- SONTEC · Tipo de población: «Comunidades indígenas» pasa a llamarse «Indígena»
-- ----------------------------------------------------------------------------
-- Valores permitidos del tipo de población en las dos bases: "Indígena" y "No indígena" (los textos
-- que cuenta la hoja NT_RCV de la Plantilla 2027 V2). Se actualizan los registros guardados con el
-- texto anterior, o con «indígena» escrito de otra forma (sin distinguir mayúsculas, tildes
-- compuestas o combinadas, ni espacios en los extremos):
--   · base_pob_suceptible.desc_tipo_poblacion  (población susceptible cargada)
--   · base_pob_objeto.tipo_poblacion           (población objeto cargada)
--   · nt_cv_base_susceptible.tipo_poblacion    (población guardada con cada NT)
-- Los conteos de las NT (nt_cv_datos_basicos.pob_indigena) no cambian: es la misma población.
-- No hay CHECK ni ENUM sobre estos campos (la validación está en backend/app/services/carga_service.py).
-- Requiere una base UTF8 (NORMALIZE). Equivale a la migración alembic 0014_tipo_poblacion_indigena.
-- Es idempotente: se puede ejecutar más de una vez.
-- ============================================================================

BEGIN;

UPDATE base_pob_suceptible SET desc_tipo_poblacion = 'Indígena'
 WHERE LOWER(TRIM(NORMALIZE(desc_tipo_poblacion, NFC)))
       IN ('comunidades indígenas', 'comunidades indigenas', 'indígena', 'indigena')
   AND desc_tipo_poblacion <> 'Indígena';

UPDATE base_pob_objeto SET tipo_poblacion = 'Indígena'
 WHERE LOWER(TRIM(NORMALIZE(tipo_poblacion, NFC)))
       IN ('comunidades indígenas', 'comunidades indigenas', 'indígena', 'indigena')
   AND tipo_poblacion <> 'Indígena';

UPDATE nt_cv_base_susceptible SET tipo_poblacion = 'Indígena'
 WHERE LOWER(TRIM(NORMALIZE(tipo_poblacion, NFC)))
       IN ('comunidades indígenas', 'comunidades indigenas', 'indígena', 'indigena')
   AND tipo_poblacion <> 'Indígena';

COMMIT;

-- Verificación: solo deben quedar «Indígena» y «No indígena» (y NULL donde no se diligenció)
SELECT 'base_pob_suceptible' AS tabla, desc_tipo_poblacion AS valor, COUNT(*) FROM base_pob_suceptible GROUP BY 2
UNION ALL
SELECT 'base_pob_objeto', tipo_poblacion, COUNT(*) FROM base_pob_objeto GROUP BY 2
UNION ALL
SELECT 'nt_cv_base_susceptible', tipo_poblacion, COUNT(*) FROM nt_cv_base_susceptible GROUP BY 2
ORDER BY 1, 2;
