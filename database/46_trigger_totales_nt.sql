-- ============================================================================
-- SONTEC · Totales de la NT siempre al día (trigger)
-- ----------------------------------------------------------------------------
-- Problema: los totales guardados de la NT (notas_tecnicas.valor_total_servicios /
-- valor_total_medicamentos y nt_cv_datos_basicos.valor_nota_tecnica) solo se recalculaban desde la
-- aplicación. Un UPDATE directo por SQL de la tarifa (VALOR UNITARIO) o del costo unitario dejaba
-- el Resumen NT, los listados y el tablero con el total viejo, mientras el detalle y el Excel ya
-- mostraban el valor nuevo.
--
-- Solución: la base recalcula los totales de la NT cada vez que cambia una fila de servicios o de
-- medicamentos (INSERT, UPDATE o DELETE), con las MISMAS fórmulas y redondeos de la aplicación
-- (backend/app/services/calculo_servicio.py, Plantilla 2027 V2, hoja NT_RCV):
--   · Servicios    O = N × L = tarifa × (K × población)   con K = frec_anual_cache (frecuencia de uso
--                  del período, la guarda la aplicación).  Total = Σ O de las filas vigentes.
--   · Medicamentos N = K × L = (H × I × P) × costo unitario, redondeado a 4 decimales por fila;
--                  total = Σ N redondeado a pesos UNA sola vez.  P = período de la NT (periodo_meses).
--   · Valor de la NT = servicios + medicamentos.
--   Filas vigentes = sin excluir en Concertación (excluido_concertacion = FALSE).
--   Redondeo «,5 hacia arriba» (FLOOR(x + 0.5)), igual que redondear() de Python y Math.round de JS.
--
-- Qué crea:
--   1. fn_nt_recalcular_totales(ids)           recalcula y guarda los totales de esas NT.
--   2. Triggers de sentencia (tablas de transición) en nt_cv_servicios_nt y nt_cv_medicamentos_nt:
--      solo recalculan las NT cuyas filas cambiaron en tarifa, costo unitario, población,
--      frecuencia, exclusión o NT (un UPDATE masivo recalcula cada NT una sola vez).
--   3. nt_cv_servicios_nt.costo_total (VALOR TOTAL de la fila): si NO es columna generada, un
--      trigger de fila la mantiene = O. Si en esta base sigue siendo GENERADA, no se toca.
--   4. Sincronización inicial: recalcula los totales de TODAS las NT y muestra (NOTICE) las que
--      cambiaron, con su valor antes y después.
--
-- NO toca: tarifa_enviada, snapshot_enviado (versión enviada a Concertación), el catálogo, la
-- población ni las columnas generadas (costo_anual de medicamentos).
-- Limitación: si por SQL se cambia el período de la NT (periodo_meses) o la periodicidad del
-- catálogo, la frecuencia de uso K de cada fila (frec_anual_cache) no cambia hasta que la NT se
-- recalcule desde la aplicación (Guardar, Concertación o los botones de recalcular).
--
-- Es idempotente (CREATE OR REPLACE, DROP TRIGGER IF EXISTS): se puede ejecutar más de una vez.
-- Es solo de base de datos: no tiene migración Alembic equivalente.
-- ============================================================================
SET client_encoding = 'UTF8';

BEGIN;

-- ── 0) Totales ANTES (para informar qué NT cambian con la sincronización inicial) ───
CREATE TEMP TABLE tmp_totales_antes ON COMMIT DROP AS
SELECT id, codigo_nt, estado,
       COALESCE(valor_total_servicios, 0)    AS svc,
       COALESCE(valor_total_medicamentos, 0) AS med
FROM notas_tecnicas;

-- ── 1) Recalcular y guardar los totales de un grupo de NT ────────────────────
CREATE OR REPLACE FUNCTION fn_nt_recalcular_totales(p_ids INT[])
RETURNS VOID
LANGUAGE plpgsql
AS $$
BEGIN
    IF p_ids IS NULL OR cardinality(p_ids) = 0 THEN
        RETURN;
    END IF;

    WITH nts AS (
        SELECT n.id,
               -- PERIODO ≥ 1 (como periodo_valido(p or 12) de la aplicación: vacío o 0 → 12)
               CASE WHEN COALESCE(b.periodo_meses, 0) = 0 THEN 12
                    ELSE GREATEST(1, b.periodo_meses) END::NUMERIC AS periodo
        FROM notas_tecnicas n
        LEFT JOIN nt_cv_datos_basicos b ON b.id_nota_tecnica = n.id
        WHERE n.id = ANY (p_ids)
    ),
    svc AS (
        -- Σ O = Σ N × L de las filas vigentes (O redondeado a pesos por fila)
        SELECT s.id_nota_tecnica AS id,
               SUM(FLOOR(GREATEST(COALESCE(s.tarifa, 0), 0)::NUMERIC
                         * GREATEST(COALESCE(s.frec_anual_cache, 0), 0)
                         * GREATEST(COALESCE(s.poblacion_esperada, 0), 0)
                         + 0.5)) AS total
        FROM nt_cv_servicios_nt s
        WHERE s.id_nota_tecnica = ANY (p_ids) AND NOT COALESCE(s.excluido_concertacion, FALSE)
        GROUP BY s.id_nota_tecnica
    ),
    med AS (
        -- Σ N (4 decimales por fila, sin redondear a pesos)
        SELECT m.id_nota_tecnica AS id,
               SUM(FLOOR(GREATEST(COALESCE(m.poblacion, 0), 0)::NUMERIC
                         * GREATEST(COALESCE(m.frec_mensual_cache, 0), 0)
                         * nts.periodo
                         * GREATEST(COALESCE(m.costo_unitario, 0), 0)
                         * 10000 + 0.5) / 10000) AS total
        FROM nt_cv_medicamentos_nt m
        JOIN nts ON nts.id = m.id_nota_tecnica
        WHERE NOT COALESCE(m.excluido_concertacion, FALSE)
        GROUP BY m.id_nota_tecnica
    ),
    totales AS (
        SELECT nts.id,
               COALESCE(svc.total, 0)::BIGINT                     AS svc,
               FLOOR(COALESCE(med.total, 0) + 0.5)::BIGINT        AS med   -- a pesos UNA sola vez
        FROM nts
        LEFT JOIN svc ON svc.id = nts.id
        LEFT JOIN med ON med.id = nts.id
    ),
    nt_upd AS (
        UPDATE notas_tecnicas n
           SET valor_total_servicios    = t.svc,
               valor_total_medicamentos = t.med,
               updated_at               = NOW()
          FROM totales t
         WHERE n.id = t.id
           AND (n.valor_total_servicios    IS DISTINCT FROM t.svc
             OR n.valor_total_medicamentos IS DISTINCT FROM t.med)
        RETURNING n.id
    )
    UPDATE nt_cv_datos_basicos b
       SET valor_nota_tecnica = t.svc + t.med
      FROM totales t
     WHERE b.id_nota_tecnica = t.id
       AND b.valor_nota_tecnica IS DISTINCT FROM t.svc + t.med;
END;
$$;

COMMENT ON FUNCTION fn_nt_recalcular_totales(INT[]) IS
    'SONTEC (script 46): recalcula valor_total_servicios, valor_total_medicamentos y valor_nota_tecnica '
    'de las NT indicadas con las fórmulas de la Plantilla 2027 V2 (calculo_servicio.py).';

-- ── 2a) Trigger de sentencia: servicios ──────────────────────────────────────
CREATE OR REPLACE FUNCTION trg_fn_nt_servicios_totales()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
DECLARE
    ids INT[];
BEGIN
    IF TG_OP = 'INSERT' THEN
        SELECT array_agg(DISTINCT id_nota_tecnica) INTO ids FROM nuevas;
    ELSIF TG_OP = 'DELETE' THEN
        SELECT array_agg(DISTINCT id_nota_tecnica) INTO ids FROM viejas;
    ELSE
        -- Solo las filas en que cambió algo que mueve el total (la aplicación reescribe las
        -- frecuencias en cada recálculo aunque no cambien: esas no recalculan nada)
        SELECT array_agg(DISTINCT x.id_nt) INTO ids
        FROM (SELECT n.id_nota_tecnica AS id_nt, o.id_nota_tecnica AS id_viejo
                FROM nuevas n JOIN viejas o ON o.id = n.id
               WHERE (n.tarifa, n.poblacion_esperada, n.frec_anual_cache,
                      n.excluido_concertacion, n.id_nota_tecnica)
                     IS DISTINCT FROM
                     (o.tarifa, o.poblacion_esperada, o.frec_anual_cache,
                      o.excluido_concertacion, o.id_nota_tecnica)) c
        CROSS JOIN LATERAL (VALUES (c.id_nt), (c.id_viejo)) AS x(id_nt);
    END IF;
    PERFORM fn_nt_recalcular_totales(ids);
    RETURN NULL;
END;
$$;

DROP TRIGGER IF EXISTS trg_nt_servicios_totales_ins ON nt_cv_servicios_nt;
DROP TRIGGER IF EXISTS trg_nt_servicios_totales_upd ON nt_cv_servicios_nt;
DROP TRIGGER IF EXISTS trg_nt_servicios_totales_del ON nt_cv_servicios_nt;

CREATE TRIGGER trg_nt_servicios_totales_ins
    AFTER INSERT ON nt_cv_servicios_nt
    REFERENCING NEW TABLE AS nuevas
    FOR EACH STATEMENT EXECUTE FUNCTION trg_fn_nt_servicios_totales();
CREATE TRIGGER trg_nt_servicios_totales_upd
    AFTER UPDATE ON nt_cv_servicios_nt
    REFERENCING OLD TABLE AS viejas NEW TABLE AS nuevas
    FOR EACH STATEMENT EXECUTE FUNCTION trg_fn_nt_servicios_totales();
CREATE TRIGGER trg_nt_servicios_totales_del
    AFTER DELETE ON nt_cv_servicios_nt
    REFERENCING OLD TABLE AS viejas
    FOR EACH STATEMENT EXECUTE FUNCTION trg_fn_nt_servicios_totales();

-- ── 2b) Trigger de sentencia: medicamentos ───────────────────────────────────
CREATE OR REPLACE FUNCTION trg_fn_nt_medicamentos_totales()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
DECLARE
    ids INT[];
BEGIN
    IF TG_OP = 'INSERT' THEN
        SELECT array_agg(DISTINCT id_nota_tecnica) INTO ids FROM nuevas;
    ELSIF TG_OP = 'DELETE' THEN
        SELECT array_agg(DISTINCT id_nota_tecnica) INTO ids FROM viejas;
    ELSE
        SELECT array_agg(DISTINCT x.id_nt) INTO ids
        FROM (SELECT n.id_nota_tecnica AS id_nt, o.id_nota_tecnica AS id_viejo
                FROM nuevas n JOIN viejas o ON o.id = n.id
               WHERE (n.costo_unitario, n.poblacion, n.frec_mensual_cache,
                      n.excluido_concertacion, n.id_nota_tecnica)
                     IS DISTINCT FROM
                     (o.costo_unitario, o.poblacion, o.frec_mensual_cache,
                      o.excluido_concertacion, o.id_nota_tecnica)) c
        CROSS JOIN LATERAL (VALUES (c.id_nt), (c.id_viejo)) AS x(id_nt);
    END IF;
    PERFORM fn_nt_recalcular_totales(ids);
    RETURN NULL;
END;
$$;

DROP TRIGGER IF EXISTS trg_nt_medicamentos_totales_ins ON nt_cv_medicamentos_nt;
DROP TRIGGER IF EXISTS trg_nt_medicamentos_totales_upd ON nt_cv_medicamentos_nt;
DROP TRIGGER IF EXISTS trg_nt_medicamentos_totales_del ON nt_cv_medicamentos_nt;

CREATE TRIGGER trg_nt_medicamentos_totales_ins
    AFTER INSERT ON nt_cv_medicamentos_nt
    REFERENCING NEW TABLE AS nuevas
    FOR EACH STATEMENT EXECUTE FUNCTION trg_fn_nt_medicamentos_totales();
CREATE TRIGGER trg_nt_medicamentos_totales_upd
    AFTER UPDATE ON nt_cv_medicamentos_nt
    REFERENCING OLD TABLE AS viejas NEW TABLE AS nuevas
    FOR EACH STATEMENT EXECUTE FUNCTION trg_fn_nt_medicamentos_totales();
CREATE TRIGGER trg_nt_medicamentos_totales_del
    AFTER DELETE ON nt_cv_medicamentos_nt
    REFERENCING OLD TABLE AS viejas
    FOR EACH STATEMENT EXECUTE FUNCTION trg_fn_nt_medicamentos_totales();

-- ── 3) costo_total de cada servicio (O = N × L) ─────────────────────────────
-- Solo si costo_total NO es columna generada (la migración 0003 le quitó la expresión). Si sigue
-- siendo generada, la base la calcula sola y no se crea este trigger.
CREATE OR REPLACE FUNCTION trg_fn_nt_servicio_costo_total()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
BEGIN
    NEW.costo_total := FLOOR(GREATEST(COALESCE(NEW.tarifa, 0), 0)::NUMERIC
                             * GREATEST(COALESCE(NEW.frec_anual_cache, 0), 0)
                             * GREATEST(COALESCE(NEW.poblacion_esperada, 0), 0)
                             + 0.5);
    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_nt_servicio_costo_total ON nt_cv_servicios_nt;

DO $$
DECLARE
    generada TEXT;
    n        BIGINT;
BEGIN
    SELECT is_generated INTO generada
      FROM information_schema.columns
     WHERE table_schema = 'public' AND table_name = 'nt_cv_servicios_nt' AND column_name = 'costo_total';

    IF generada IS NULL THEN
        RAISE NOTICE 'nt_cv_servicios_nt no tiene la columna costo_total: no se crea su trigger.';
    ELSIF generada = 'ALWAYS' THEN
        RAISE NOTICE 'costo_total es columna GENERADA en esta base: la calcula PostgreSQL (no se crea trigger).';
    ELSE
        CREATE TRIGGER trg_nt_servicio_costo_total
            BEFORE INSERT OR UPDATE ON nt_cv_servicios_nt
            FOR EACH ROW EXECUTE FUNCTION trg_fn_nt_servicio_costo_total();
        -- Poner al día las filas que tengan el valor viejo
        UPDATE nt_cv_servicios_nt s
           SET costo_total = FLOOR(GREATEST(COALESCE(s.tarifa, 0), 0)::NUMERIC
                                   * GREATEST(COALESCE(s.frec_anual_cache, 0), 0)
                                   * GREATEST(COALESCE(s.poblacion_esperada, 0), 0)
                                   + 0.5)
         WHERE s.costo_total IS DISTINCT FROM
               FLOOR(GREATEST(COALESCE(s.tarifa, 0), 0)::NUMERIC
                     * GREATEST(COALESCE(s.frec_anual_cache, 0), 0)
                     * GREATEST(COALESCE(s.poblacion_esperada, 0), 0)
                     + 0.5);
        GET DIAGNOSTICS n = ROW_COUNT;
        RAISE NOTICE 'costo_total: trigger creado; % fila(s) de servicios puestas al día.', n;
    END IF;
END $$;

-- ── 4) Sincronización inicial: totales de TODAS las NT ──────────────────────
DO $$
DECLARE
    r RECORD;
    n INT := 0;
BEGIN
    PERFORM fn_nt_recalcular_totales(ARRAY(SELECT id FROM notas_tecnicas));
    FOR r IN
        SELECT a.codigo_nt, a.estado, a.svc AS svc_antes, a.med AS med_antes,
               nt.valor_total_servicios AS svc_ahora, nt.valor_total_medicamentos AS med_ahora
          FROM tmp_totales_antes a
          JOIN notas_tecnicas nt ON nt.id = a.id
         WHERE a.svc <> nt.valor_total_servicios OR a.med <> nt.valor_total_medicamentos
         ORDER BY a.codigo_nt
    LOOP
        n := n + 1;
        RAISE NOTICE 'NT % (%): servicios % → %, medicamentos % → %',
            r.codigo_nt, r.estado, r.svc_antes, r.svc_ahora, r.med_antes, r.med_ahora;
    END LOOP;
    RAISE NOTICE 'Sincronización inicial: % NT con totales corregidos.', n;
END $$;

-- ── 5) Registro en scripts_aplicados (solo si esa tabla existe) ─────────────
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
            USING '46_trigger_totales_nt.sql';
        END IF;
    END IF;
END $$;

COMMIT;

-- ── Verificación ────────────────────────────────────────────────────────────
-- Triggers creados
SELECT tgname AS trigger, tgrelid::regclass AS tabla
FROM pg_trigger
WHERE NOT tgisinternal AND tgname LIKE 'trg_nt_%'
ORDER BY 2, 1;

-- Totales guardados vs. suma de las filas (las columnas «dif_*» deben dar 0 en todas las NT)
SELECT nt.codigo_nt, nt.estado,
       nt.valor_total_servicios, nt.valor_total_medicamentos,
       b.valor_nota_tecnica,
       b.valor_nota_tecnica - (nt.valor_total_servicios + nt.valor_total_medicamentos) AS dif_valor_nt
FROM notas_tecnicas nt
LEFT JOIN nt_cv_datos_basicos b ON b.id_nota_tecnica = nt.id
ORDER BY nt.codigo_nt;
