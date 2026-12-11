-- ============================================================================
-- SONTEC · EJEMPLOS: cambiar VALORES UNITARIOS directamente por SQL
-- ----------------------------------------------------------------------------
-- Este archivo NO es un script numerado: no se ejecuta completo. Copie el bloque que necesite,
-- reemplace los valores de ejemplo (<<...>>) y ejecútelo en psql. Todos los UPDATE están comentados.
--
-- Dónde vive cada valor (fuente ÚNICA; la pantalla y el Excel «Descargar NT-RCCVM (Excel)» los leen
-- de aquí):
--   · VALOR UNITARIO de un servicio de una NT ........ nt_cv_servicios_nt.tarifa         (ENTERO, pesos)
--   · COSTO UNITARIO de un medicamento de una NT ..... nt_cv_medicamentos_nt.costo_unitario (con decimales)
--   · Valores de referencia del catálogo (para NT nuevas o recalculadas en proyección / devueltas):
--       nt_cv_catalogo_servicios.tarifa_referencia       (por código CUPS)
--       nt_cv_catalogo_medicamentos.costo_unitario_referencia (por código CUMS)
--
-- Totales: con el script 46_trigger_totales_nt.sql aplicado, la base recalcula SOLA los totales de
-- cada NT tocada (valor_total_servicios, valor_total_medicamentos y valor_nota_tecnica) y el
-- costo_total de cada servicio. No hay que escribirlos (y nunca se escriben columnas generadas,
-- como costo_anual de medicamentos).
--
-- NO tocar: tarifa_enviada ni snapshot_enviado (versión enviada a Concertación: es el histórico).
--
-- Cambiar el catálogo NO cambia ninguna NT existente: las NT nuevas toman el valor del catálogo y
-- las que están en proyección o devueltas lo toman al pulsar «Actualizar valores unitarios del
-- catálogo» (servicios) o «Recalcular población y costo de medicamentos» (medicamentos). Las
-- enviadas, concertadas o evaluadas nunca cambian por el catálogo.
--
-- Estados de la NT: EN_CREACION (en proyección), DEVUELTA, REVISION_PSS (concertación),
-- CONCERTADA, EN_EVALUACION, EVALUADA.
-- ============================================================================
SET client_encoding = 'UTF8';

-- ── 0) Antes de empezar: ¿está el trigger de totales? (6 o 7 filas) ─────
SELECT tgname AS trigger, tgrelid::regclass AS tabla
FROM pg_trigger
WHERE NOT tgisinternal AND tgname LIKE 'trg_nt_%' AND tgname <> 'trg_nt_updated'
ORDER BY 2, 1;
-- 6 o 7 filas (7 si costo_total no es columna generada). Si no sale ninguna, aplique primero
-- database/46_trigger_totales_nt.sql: sin él, los totales guardados quedan desactualizados.


-- ════════════════════════════════════════════════════════════════════════════
-- A) SERVICIOS · VALOR UNITARIO (tarifa)
-- ════════════════════════════════════════════════════════════════════════════

-- A.1 Verificación ANTES / DESPUÉS: tarifa de un CUPS en una NT
SELECT nt.codigo_nt, nt.estado, c.codigo_cups, c.descripcion,
       s.poblacion_esperada, s.frec_anual_cache AS frecuencia_uso,
       s.tarifa AS valor_unitario, s.tarifa_enviada, s.costo_total AS valor_total,
       nt.valor_total_servicios
FROM nt_cv_servicios_nt s
JOIN nt_cv_catalogo_servicios c ON c.id = s.id_catalogo
JOIN notas_tecnicas nt          ON nt.id = s.id_nota_tecnica
WHERE nt.codigo_nt = '<<NT-RCCVM-20270001>>'
  AND TRIM(c.codigo_cups) = '<<890201>>';

-- A.2 Cambiar la tarifa de UN CUPS en UNA NT (por código NT + CUPS)
-- BEGIN;
-- UPDATE nt_cv_servicios_nt s
--    SET tarifa = <<45000>>                                  -- pesos, entero
--   FROM nt_cv_catalogo_servicios c, notas_tecnicas nt
--  WHERE c.id = s.id_catalogo
--    AND nt.id = s.id_nota_tecnica
--    AND nt.codigo_nt = '<<NT-RCCVM-20270001>>'
--    AND TRIM(c.codigo_cups) = '<<890201>>';
-- -- Revise el número de filas («UPDATE n») y la consulta A.1; si todo está bien:
-- COMMIT;          -- (o ROLLBACK; para deshacer)

-- A.3 Cambiar la tarifa de un CUPS en TODAS las NT en proyección o devueltas
-- BEGIN;
-- UPDATE nt_cv_servicios_nt s
--    SET tarifa = <<45000>>
--   FROM nt_cv_catalogo_servicios c, notas_tecnicas nt
--  WHERE c.id = s.id_catalogo
--    AND nt.id = s.id_nota_tecnica
--    AND nt.estado IN ('EN_CREACION', 'DEVUELTA')
--    AND TRIM(c.codigo_cups) = '<<890201>>'
--    AND s.tarifa IS DISTINCT FROM <<45000>>;
-- COMMIT;

-- A.4 Verificación: NT afectadas por un CUPS (antes y después de A.3)
SELECT nt.codigo_nt, nt.estado, s.tarifa AS valor_unitario, s.costo_total AS valor_total,
       nt.valor_total_servicios, nt.valor_total_medicamentos,
       nt.valor_total_servicios + nt.valor_total_medicamentos AS valor_nt
FROM nt_cv_servicios_nt s
JOIN nt_cv_catalogo_servicios c ON c.id = s.id_catalogo
JOIN notas_tecnicas nt          ON nt.id = s.id_nota_tecnica
WHERE TRIM(c.codigo_cups) = '<<890201>>'
ORDER BY nt.estado, nt.codigo_nt;


-- ════════════════════════════════════════════════════════════════════════════
-- B) MEDICAMENTOS · COSTO UNITARIO
-- ════════════════════════════════════════════════════════════════════════════
-- Un mismo CUMS puede estar en el catálogo con varias CONCENTRACIONES (clave CUMS + concentración):
-- revise B.1 y, si hace falta, agregue «AND c.concentracion = '<<...>>'» al WHERE.

-- B.1 Verificación ANTES / DESPUÉS: costo de un CUMS en una NT
SELECT nt.codigo_nt, nt.estado, c.codigo_cum, c.concentracion, c.principio_activo,
       m.poblacion, m.frec_mensual_cache AS frecuencia_mensual,
       m.costo_unitario, nt.valor_total_medicamentos
FROM nt_cv_medicamentos_nt m
JOIN nt_cv_catalogo_medicamentos c ON c.id = m.id_catalogo
JOIN notas_tecnicas nt             ON nt.id = m.id_nota_tecnica
WHERE nt.codigo_nt = '<<NT-RCCVM-20270001>>'
  AND TRIM(c.codigo_cum) = '<<20014493-9>>';

-- B.2 Cambiar el costo unitario de UN CUMS en UNA NT (por código NT + CUMS)
-- BEGIN;
-- UPDATE nt_cv_medicamentos_nt m
--    SET costo_unitario = <<51.8075>>                       -- admite decimales
--   FROM nt_cv_catalogo_medicamentos c, notas_tecnicas nt
--  WHERE c.id = m.id_catalogo
--    AND nt.id = m.id_nota_tecnica
--    AND nt.codigo_nt = '<<NT-RCCVM-20270001>>'
--    AND TRIM(c.codigo_cum) = '<<20014493-9>>';
-- COMMIT;

-- B.3 Cambiar el costo unitario de un CUMS en TODAS las NT en proyección o devueltas
-- BEGIN;
-- UPDATE nt_cv_medicamentos_nt m
--    SET costo_unitario = <<51.8075>>
--   FROM nt_cv_catalogo_medicamentos c, notas_tecnicas nt
--  WHERE c.id = m.id_catalogo
--    AND nt.id = m.id_nota_tecnica
--    AND nt.estado IN ('EN_CREACION', 'DEVUELTA')
--    AND TRIM(c.codigo_cum) = '<<20014493-9>>'
--    AND m.costo_unitario IS DISTINCT FROM <<51.8075>>;
-- COMMIT;

-- B.4 Verificación: NT afectadas por un CUMS (antes y después de B.3)
SELECT nt.codigo_nt, nt.estado, c.concentracion, m.costo_unitario,
       nt.valor_total_servicios, nt.valor_total_medicamentos,
       nt.valor_total_servicios + nt.valor_total_medicamentos AS valor_nt
FROM nt_cv_medicamentos_nt m
JOIN nt_cv_catalogo_medicamentos c ON c.id = m.id_catalogo
JOIN notas_tecnicas nt             ON nt.id = m.id_nota_tecnica
WHERE TRIM(c.codigo_cum) = '<<20014493-9>>'
ORDER BY nt.estado, nt.codigo_nt;


-- ════════════════════════════════════════════════════════════════════════════
-- C) CATÁLOGO · valores de referencia (solo NT nuevas o recalculadas en proyección / devueltas)
-- ════════════════════════════════════════════════════════════════════════════
-- Estos UPDATE no cambian ninguna NT existente ni sus totales.

-- C.1 Tarifa de referencia de un CUPS
SELECT id, codigo_cups, descripcion, patologia, estadio, tarifa_referencia, activo
FROM nt_cv_catalogo_servicios
WHERE TRIM(codigo_cups) = '<<890201>>';

-- BEGIN;
-- UPDATE nt_cv_catalogo_servicios
--    SET tarifa_referencia = <<45000>>
--  WHERE TRIM(codigo_cups) = '<<890201>>';
-- COMMIT;

-- C.2 Costo unitario de referencia de un CUMS
SELECT id, codigo_cum, concentracion, principio_activo, costo_unitario_referencia, activo
FROM nt_cv_catalogo_medicamentos
WHERE TRIM(codigo_cum) = '<<20014493-9>>';

-- BEGIN;
-- UPDATE nt_cv_catalogo_medicamentos
--    SET costo_unitario_referencia = <<51.8075>>
--  WHERE TRIM(codigo_cum) = '<<20014493-9>>';
--    -- AND concentracion = '<<1 MG>>'
-- COMMIT;


-- ════════════════════════════════════════════════════════════════════════════
-- D) VERIFICACIÓN GENERAL (antes y después): totales guardados = suma de las filas
-- ════════════════════════════════════════════════════════════════════════════
-- Mismas fórmulas de la aplicación y del Excel (Plantilla 2027 V2). Las columnas dif_* deben dar 0.
WITH per AS (
    SELECT n.id,
           CASE WHEN COALESCE(b.periodo_meses, 0) = 0 THEN 12
                ELSE GREATEST(1, b.periodo_meses) END::NUMERIC AS p
    FROM notas_tecnicas n
    LEFT JOIN nt_cv_datos_basicos b ON b.id_nota_tecnica = n.id
),
svc AS (
    SELECT s.id_nota_tecnica AS id,
           SUM(FLOOR(GREATEST(s.tarifa, 0)::NUMERIC * GREATEST(s.frec_anual_cache, 0)
                     * GREATEST(s.poblacion_esperada, 0) + 0.5)) AS total
    FROM nt_cv_servicios_nt s
    WHERE NOT s.excluido_concertacion
    GROUP BY 1
),
med AS (
    SELECT m.id_nota_tecnica AS id,
           FLOOR(SUM(FLOOR(GREATEST(m.poblacion, 0)::NUMERIC * GREATEST(m.frec_mensual_cache, 0) * per.p
                           * GREATEST(m.costo_unitario, 0) * 10000 + 0.5) / 10000) + 0.5) AS total
    FROM nt_cv_medicamentos_nt m
    JOIN per ON per.id = m.id_nota_tecnica
    WHERE NOT m.excluido_concertacion
    GROUP BY 1
)
SELECT nt.codigo_nt, nt.estado,
       nt.valor_total_servicios, COALESCE(svc.total, 0) AS servicios_calculado,
       nt.valor_total_servicios - COALESCE(svc.total, 0)       AS dif_servicios,
       nt.valor_total_medicamentos, COALESCE(med.total, 0) AS medicamentos_calculado,
       nt.valor_total_medicamentos - COALESCE(med.total, 0)    AS dif_medicamentos,
       b.valor_nota_tecnica - (nt.valor_total_servicios + nt.valor_total_medicamentos) AS dif_valor_nt
FROM notas_tecnicas nt
LEFT JOIN nt_cv_datos_basicos b ON b.id_nota_tecnica = nt.id
LEFT JOIN svc ON svc.id = nt.id
LEFT JOIN med ON med.id = nt.id
ORDER BY nt.codigo_nt;
