-- ============================================================================
-- SONTEC · NT existentes: VALOR UNITARIO y COSTO UNITARIO en 0 (NT en proyección y devueltas)
-- ----------------------------------------------------------------------------
-- Desde la 1.12.0 las NT nacen sin tarifas: el VALOR UNITARIO de los servicios
-- (nt_cv_servicios_nt.tarifa) y el COSTO UNITARIO de los medicamentos
-- (nt_cv_medicamentos_nt.costo_unitario) se asignan solo con «Actualizar tarifas» (Modificar
-- Tecnologías) o «Asignar tarifa» (Concertación). Este script deja en 0 esos valores en las NT que
-- ya existían con los valores del catálogo, para que se asignen de nuevo con «Actualizar tarifas».
--
-- Alcance: SOLO las NT en estado EN_CREACION (En proyección) y DEVUELTA.
-- NO toca: las NT en Concertación (REVISION_PSS), Concertadas, En evaluación ni Evaluadas; la versión
-- enviada (tarifa_enviada, snapshot_enviado); el catálogo; ni columnas generadas (costo_anual).
-- Los totales de cada NT (valor_total_servicios, valor_total_medicamentos, valor_nota_tecnica) y el
-- costo_total de cada servicio los recalcula el trigger del script 46 (por eso se exige que exista).
--
-- Registra en auditoria_log una fila por NT (accion TARIFAS_EN_CERO) y, si existe, en scripts_aplicados.
-- Es idempotente: una segunda ejecución no encuentra valores > 0 y no cambia nada.
-- Requisitos: scripts 46, 47, 48 y 49 aplicados y backend 1.12.0 desplegado (con la 1.11.0, «Recalcular
-- población y costo de medicamentos» y «Actualizar valores unitarios del catálogo» volverían a poner
-- los valores del catálogo). Ejecutar cuando nadie esté editando NT.
-- ============================================================================
SET client_encoding = 'UTF8';

BEGIN;

-- 0) El trigger de totales (script 46) debe existir: sin él los totales quedarían desactualizados
DO $$
BEGIN
    IF to_regprocedure('fn_nt_recalcular_totales(integer[])') IS NULL
       OR NOT EXISTS (SELECT 1 FROM pg_trigger WHERE tgname = 'trg_nt_servicios_totales_upd')
       OR NOT EXISTS (SELECT 1 FROM pg_trigger WHERE tgname = 'trg_nt_medicamentos_totales_upd') THEN
        RAISE EXCEPTION 'Falta el trigger de totales: ejecute primero 46_trigger_totales_nt.sql. No se cambió nada.';
    END IF;
END $$;

-- 1) NT del alcance: se bloquean hasta el COMMIT (nadie las cambia de estado ni las edita mientras
--    tanto) y se cuenta cuántos ítems tienen valor distinto de 0
DO $$
BEGIN
    PERFORM 1 FROM notas_tecnicas WHERE estado IN ('EN_CREACION', 'DEVUELTA') FOR UPDATE;
END $$;

CREATE TEMP TABLE tmp_tarifas_en_cero ON COMMIT DROP AS
SELECT nt.id                                       AS id_nt,
       nt.codigo_nt,
       nt.estado,
       COALESCE(nt.valor_total_servicios, 0)       AS servicios_antes,
       COALESCE(nt.valor_total_medicamentos, 0)    AS medicamentos_antes,
       (SELECT COUNT(*) FROM nt_cv_servicios_nt s
         WHERE s.id_nota_tecnica = nt.id AND s.tarifa IS DISTINCT FROM 0)          AS servicios_en_cero,
       (SELECT COUNT(*) FROM nt_cv_medicamentos_nt m
         WHERE m.id_nota_tecnica = nt.id AND m.costo_unitario IS DISTINCT FROM 0)  AS medicamentos_en_cero
FROM notas_tecnicas nt
WHERE nt.estado IN ('EN_CREACION', 'DEVUELTA');

-- 2) VALOR UNITARIO de los servicios en 0 (tarifa_enviada no se toca)
UPDATE nt_cv_servicios_nt s
   SET tarifa = 0
 WHERE s.id_nota_tecnica IN (SELECT id_nt FROM tmp_tarifas_en_cero)
   AND s.tarifa IS DISTINCT FROM 0;

-- 3) COSTO UNITARIO de los medicamentos en 0 (costo_anual es GENERADA: no se escribe)
UPDATE nt_cv_medicamentos_nt m
   SET costo_unitario = 0
 WHERE m.id_nota_tecnica IN (SELECT id_nt FROM tmp_tarifas_en_cero)
   AND m.costo_unitario IS DISTINCT FROM 0;

-- 4) Auditoría: una fila por NT que cambió
INSERT INTO auditoria_log (id_usuario, tabla, id_registro, accion, antes, despues)
SELECT NULL, 'notas_tecnicas', t.id_nt, 'TARIFAS_EN_CERO',
       jsonb_build_object('valor_total_servicios', t.servicios_antes,
                          'valor_total_medicamentos', t.medicamentos_antes),
       jsonb_build_object('codigo_nt', t.codigo_nt, 'estado', t.estado,
                          'servicios_en_cero', t.servicios_en_cero,
                          'medicamentos_en_cero', t.medicamentos_en_cero,
                          'valor_total_servicios', COALESCE(nt.valor_total_servicios, 0),
                          'valor_total_medicamentos', COALESCE(nt.valor_total_medicamentos, 0),
                          'origen', '50_tarifas_en_cero_nt_proyeccion.sql')
FROM tmp_tarifas_en_cero t
JOIN notas_tecnicas nt ON nt.id = t.id_nt
WHERE t.servicios_en_cero > 0 OR t.medicamentos_en_cero > 0;

-- 5) Registro en scripts_aplicados (solo si esa tabla existe)
DO $$
DECLARE
    col TEXT;
BEGIN
    IF to_regclass('public.scripts_aplicados') IS NOT NULL THEN
        SELECT column_name INTO col
        FROM information_schema.columns
        WHERE table_schema = 'public' AND table_name = 'scripts_aplicados'
          AND column_name IN ('script', 'nombre_script', 'nombre', 'archivo')
        ORDER BY ARRAY_POSITION(ARRAY['script', 'nombre_script', 'nombre', 'archivo'], column_name::text)
        LIMIT 1;
        IF col IS NOT NULL THEN
            EXECUTE format('INSERT INTO scripts_aplicados (%1$I) SELECT $1 '
                           'WHERE NOT EXISTS (SELECT 1 FROM scripts_aplicados WHERE %1$I = $1)', col)
            USING '50_tarifas_en_cero_nt_proyeccion.sql';
        END IF;
    END IF;
END $$;

-- 6) Resultado por NT: ítems puestos en 0 y totales antes / después (recalculados por el trigger 46)
SELECT t.codigo_nt,
       t.estado,
       t.servicios_en_cero,
       t.medicamentos_en_cero,
       t.servicios_antes,
       COALESCE(nt.valor_total_servicios, 0)    AS servicios_despues,
       t.medicamentos_antes,
       COALESCE(nt.valor_total_medicamentos, 0) AS medicamentos_despues,
       b.valor_nota_tecnica                     AS valor_nt_despues
FROM tmp_tarifas_en_cero t
JOIN notas_tecnicas nt ON nt.id = t.id_nt
LEFT JOIN nt_cv_datos_basicos b ON b.id_nota_tecnica = t.id_nt
ORDER BY t.codigo_nt;

COMMIT;

-- Verificación (después del COMMIT): las NT en proyección y devueltas no tienen valores > 0;
-- las demás conservan los suyos
SELECT nt.estado,
       COUNT(DISTINCT nt.id)                                         AS nts,
       COUNT(s.id) FILTER (WHERE s.tarifa > 0)                       AS servicios_valor_mayor_0,
       (SELECT COUNT(*) FROM nt_cv_medicamentos_nt m JOIN notas_tecnicas n2 ON n2.id = m.id_nota_tecnica
         WHERE n2.estado = nt.estado AND m.costo_unitario > 0)      AS medicamentos_costo_mayor_0
FROM notas_tecnicas nt
LEFT JOIN nt_cv_servicios_nt s ON s.id_nota_tecnica = nt.id
GROUP BY nt.estado
ORDER BY nt.estado;
