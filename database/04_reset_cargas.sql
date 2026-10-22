-- ============================================================================
-- SONTEC-RCV · Script de limpieza para volver a cargar el Excel de población
-- ----------------------------------------------------------------------------
-- Ejecuta SOLO la opción que necesites. Cada bloque está separado y comentado.
-- Recomendación: haz un respaldo antes (pg_dump) y ejecútalo dentro de una
-- transacción para poder revertir si algo sale mal:
--
--     BEGIN;
--       -- (pega aquí el bloque que necesites)
--     -- Revisa los conteos; si todo está bien:
--     COMMIT;      -- o   ROLLBACK;  para deshacer
-- ============================================================================


-- ────────────────────────────────────────────────────────────────────────────
-- OPCIÓN A — Lo que pediste: vaciar SOLO el snapshot nt_cv_base_susceptible
-- ────────────────────────────────────────────────────────────────────────────
-- Esta tabla guarda la "foto" de la población que quedó dentro de cada NT.
-- Vaciarla NO borra la base original (base_pob_suceptible) ni las notas técnicas.

-- Borrar TODO el snapshot:
DELETE FROM nt_cv_base_susceptible;

-- (Alternativa más rápida que además reinicia el contador de id)
-- TRUNCATE TABLE nt_cv_base_susceptible RESTART IDENTITY;

-- Si solo quieres borrar el snapshot de UNA nota técnica concreta:
-- DELETE FROM nt_cv_base_susceptible WHERE id_nota_tecnica = <ID_NT>;


-- ────────────────────────────────────────────────────────────────────────────
-- OPCIÓN B — Liberar la población para poder reasignarla (SIN borrar la base)
-- ────────────────────────────────────────────────────────────────────────────
-- Al guardar/enviar una NT, los registros quedan marcados con user_asignado = código
-- de la NT y dejan de estar "Pendiente por asignar". Esto los vuelve a dejar libres.

-- Liberar TODA la población:
UPDATE base_pob_suceptible SET user_asignado = NULL
WHERE user_asignado IS NOT NULL AND user_asignado <> '';

-- Liberar solo la población de una NT concreta (por su código):
-- UPDATE base_pob_suceptible SET user_asignado = NULL WHERE user_asignado = 'NT-CV-2026-0001';


-- ────────────────────────────────────────────────────────────────────────────
-- OPCIÓN C — Reset COMPLETO para recargar el Excel desde cero
-- ────────────────────────────────────────────────────────────────────────────
-- Borra las notas técnicas generadas + su snapshot y agregados, la base de
-- población susceptible/objeto y el historial de cargas. Deja los CATÁLOGOS
-- (servicios/medicamentos) y los PRESTADORES intactos.
-- El orden respeta las dependencias (primero las tablas hijas de la NT).

-- 1) Tablas hijas de cada nota técnica
DELETE FROM nt_cv_servicios_nt;
DELETE FROM nt_cv_medicamentos_nt;
DELETE FROM nt_cv_curso_vida;
DELETE FROM nt_cv_estadios;
DELETE FROM nt_cv_base_susceptible;
DELETE FROM nt_cv_datos_basicos;
DELETE FROM nt_concertacion;        -- historial de concertación (si existe)

-- 2) Las notas técnicas
DELETE FROM notas_tecnicas;

-- 3) La base de población y el historial de cargas (lo que llena el Excel)
DELETE FROM base_pob_suceptible;
DELETE FROM base_pob_objeto;
DELETE FROM base_cargas;

-- 4) (Opcional) Reiniciar los contadores de id para que arranquen en 1 de nuevo.
--    Hazlo solo si quieres los IDs "limpios"; no es obligatorio.
-- ALTER SEQUENCE notas_tecnicas_id_seq        RESTART WITH 1;
-- ALTER SEQUENCE base_pob_suceptible_id_seq   RESTART WITH 1;
-- ALTER SEQUENCE base_pob_objeto_id_seq       RESTART WITH 1;
-- ALTER SEQUENCE base_cargas_id_carga_seq     RESTART WITH 1;
-- ALTER SEQUENCE nt_cv_base_susceptible_id_seq RESTART WITH 1;
--  (Si no sabes el nombre exacto de la secuencia, consulta:)
--   SELECT pg_get_serial_sequence('base_pob_suceptible','id');


-- ────────────────────────────────────────────────────────────────────────────
-- VERIFICACIÓN — conteos después de limpiar
-- ────────────────────────────────────────────────────────────────────────────
SELECT 'nt_cv_base_susceptible' AS tabla, COUNT(*) AS filas FROM nt_cv_base_susceptible
UNION ALL SELECT 'base_pob_suceptible', COUNT(*) FROM base_pob_suceptible
UNION ALL SELECT 'base_pob_objeto',     COUNT(*) FROM base_pob_objeto
UNION ALL SELECT 'base_cargas',         COUNT(*) FROM base_cargas
UNION ALL SELECT 'notas_tecnicas',      COUNT(*) FROM notas_tecnicas;
