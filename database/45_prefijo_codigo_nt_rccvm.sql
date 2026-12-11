-- ============================================================================
-- SONTEC · Prefijo del Código NT: NT-RCV- → NT-RCCVM-
-- ----------------------------------------------------------------------------
--   Antes:  NT-RCV-20270001
--   Ahora:  NT-RCCVM-20270001   (mismo año y mismo consecutivo; solo cambia el prefijo)
--
-- Convierte TODOS los lugares donde se guarda el código de la NT:
--   1. notas_tecnicas.codigo_nt            (código de la NT, UNIQUE)
--   2. notas_tecnicas.snapshot_enviado     (JSON de la versión enviada a concertación)
--   3. base_pob_suceptible.user_asignado   (población asignada a la NT)
--   4. base_pob_objeto.user_asignado       (por consistencia)
--   5. auditoria_log.antes / despues       (JSON del historial)
--   6. parametros_sistema.descripcion      (texto del formato del año del Código NT)
--
-- NO cambia: los id de las NT, el contrato (nt_cv_datos_basicos.numero_contrato), las
-- evaluaciones (nt_evaluaciones), el historial de concertación (nt_concertacion) ni las filas de
-- la NT: todas se enlazan por id_nota_tecnica, no por el código. Tampoco cambia el texto libre que
-- escriben los usuarios (observaciones, comentarios, nombre del archivo RIPS).
--
-- Seguridad:
--   · Solo convierte códigos con el formato real (NT-RCV- + al menos 8 dígitos); en los JSON el
--     código debe empezar palabra, así que «plantilla_NT-RCV.xlsx» no se toca.
--   · Si una NT-RCV-X ya tiene su equivalente NT-RCCVM-X, se DETIENE sin cambiar nada (no crea
--     códigos duplicados).
--   · Amplía codigo_nt / user_asignado solo si el código nuevo no cabe (hoy caben: 17 caracteres
--     en VARCHAR(50) y VARCHAR(30)).
--   · Es idempotente: una segunda ejecución no encuentra nada que convertir.
--   · Bloquea notas_tecnicas mientras corre, para que no se cree una NT a mitad de la conversión.
--     El backend 1.7.0 ya genera NT-RCCVM y cuenta los consecutivos de los dos prefijos, así que el
--     orden script/backend no produce códigos repetidos; aun así se recomienda ejecutarlo antes de
--     reiniciar el backend.
-- Es solo de datos: no tiene migración Alembic equivalente.
-- ============================================================================
SET client_encoding = 'UTF8';

BEGIN;

LOCK TABLE notas_tecnicas IN SHARE ROW EXCLUSIVE MODE;

-- ── 0) Validaciones previas ─────────────────────────────────────────────────
DO $$
DECLARE
    r       RECORD;
    largo   INT;
    maximo  INT;
    choques TEXT;
BEGIN
    -- a) Sin duplicados: ningún código viejo puede tener ya su equivalente con el prefijo nuevo
    SELECT string_agg(v.codigo_nt || ' ↔ ' || n.codigo_nt, ', ') INTO choques
      FROM notas_tecnicas v
      JOIN notas_tecnicas n ON n.codigo_nt = regexp_replace(v.codigo_nt, '^NT-RCV-', 'NT-RCCVM-')
     WHERE v.codigo_nt ~ '^NT-RCV-[0-9]{8,}$';
    IF choques IS NOT NULL THEN
        RAISE EXCEPTION 'Script 45 detenido, no se cambió nada: estos códigos quedarían repetidos: %', choques;
    END IF;

    -- b) Largo de las columnas: el prefijo nuevo tiene 2 caracteres más
    FOR r IN SELECT * FROM (VALUES ('notas_tecnicas', 'codigo_nt'),
                                   ('base_pob_suceptible', 'user_asignado'),
                                   ('base_pob_objeto', 'user_asignado')) AS t(tabla, columna)
    LOOP
        SELECT character_maximum_length INTO maximo
          FROM information_schema.columns
         WHERE table_schema = 'public' AND table_name = r.tabla AND column_name = r.columna;
        EXECUTE format('SELECT COALESCE(MAX(LENGTH(%1$I)) + 2, 0) FROM %2$I WHERE %1$I ~ ''^NT-RCV-[0-9]{8,}$''',
                       r.columna, r.tabla) INTO largo;
        IF maximo IS NOT NULL AND largo > maximo THEN
            EXECUTE format('ALTER TABLE %I ALTER COLUMN %I TYPE VARCHAR(%s)', r.tabla, r.columna, largo);
            RAISE NOTICE '%.% ampliada de % a % caracteres', r.tabla, r.columna, maximo, largo;
        END IF;
    END LOOP;
END $$;

-- ── 1) Código de la NT ──────────────────────────────────────────────────────
UPDATE notas_tecnicas
   SET codigo_nt = regexp_replace(codigo_nt, '^NT-RCV-([0-9]{8,})$', 'NT-RCCVM-\1')
 WHERE codigo_nt ~ '^NT-RCV-[0-9]{8,}$';

-- ── 2) Versión enviada (JSON) ───────────────────────────────────────────────
UPDATE notas_tecnicas
   SET snapshot_enviado = regexp_replace(snapshot_enviado::text,
                              '\mNT-RCV-([0-9]{8,})', 'NT-RCCVM-\1', 'g')::jsonb
 WHERE snapshot_enviado::text ~ '\mNT-RCV-[0-9]{8,}';

-- ── 3 y 4) Población marcada con el código de la NT ─────────────────────────
UPDATE base_pob_suceptible
   SET user_asignado = regexp_replace(user_asignado, '^NT-RCV-([0-9]{8,})$', 'NT-RCCVM-\1')
 WHERE user_asignado ~ '^NT-RCV-[0-9]{8,}$';

UPDATE base_pob_objeto
   SET user_asignado = regexp_replace(user_asignado, '^NT-RCV-([0-9]{8,})$', 'NT-RCCVM-\1')
 WHERE user_asignado ~ '^NT-RCV-[0-9]{8,}$';

-- ── 5) Historial de auditoría (JSON) ────────────────────────────────────────
UPDATE auditoria_log
   SET antes = regexp_replace(antes::text, '\mNT-RCV-([0-9]{8,})', 'NT-RCCVM-\1', 'g')::jsonb
 WHERE antes::text ~ '\mNT-RCV-[0-9]{8,}';

UPDATE auditoria_log
   SET despues = regexp_replace(despues::text, '\mNT-RCV-([0-9]{8,})', 'NT-RCCVM-\1', 'g')::jsonb
 WHERE despues::text ~ '\mNT-RCV-[0-9]{8,}';

-- ── 6) Descripción del parámetro del año ────────────────────────────────────
UPDATE parametros_sistema
   SET descripcion = REPLACE(descripcion, 'NT-RCV-{año}', 'NT-RCCVM-{año}')
 WHERE clave = 'anio_codigo_nt' AND descripcion LIKE '%NT-RCV-{año}%';

-- ── Registro en scripts_aplicados (solo si esa tabla existe) ────────────────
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
            USING '45_prefijo_codigo_nt_rccvm.sql';
        END IF;
    END IF;
END $$;

COMMIT;

-- ── Verificación ────────────────────────────────────────────────────────────
-- «con_NT_RCV» debe dar 0 en todas las filas; «con_NT_RCCVM» muestra lo convertido.
SELECT 'notas_tecnicas.codigo_nt' AS columna,
       COUNT(*) FILTER (WHERE codigo_nt LIKE 'NT-RCV-%')   AS "con_NT_RCV",
       COUNT(*) FILTER (WHERE codigo_nt LIKE 'NT-RCCVM-%') AS "con_NT_RCCVM"
  FROM notas_tecnicas
UNION ALL
SELECT 'notas_tecnicas.snapshot_enviado',
       COUNT(*) FILTER (WHERE snapshot_enviado::text ~ '\mNT-RCV-[0-9]{8,}'),
       COUNT(*) FILTER (WHERE snapshot_enviado::text LIKE '%NT-RCCVM-%')
  FROM notas_tecnicas
UNION ALL
SELECT 'base_pob_suceptible.user_asignado',
       COUNT(*) FILTER (WHERE user_asignado LIKE 'NT-RCV-%'),
       COUNT(*) FILTER (WHERE user_asignado LIKE 'NT-RCCVM-%')
  FROM base_pob_suceptible
UNION ALL
SELECT 'base_pob_objeto.user_asignado',
       COUNT(*) FILTER (WHERE user_asignado LIKE 'NT-RCV-%'),
       COUNT(*) FILTER (WHERE user_asignado LIKE 'NT-RCCVM-%')
  FROM base_pob_objeto
UNION ALL
SELECT 'auditoria_log.antes/despues',
       COUNT(*) FILTER (WHERE antes::text ~ '\mNT-RCV-[0-9]{8,}' OR despues::text ~ '\mNT-RCV-[0-9]{8,}'),
       COUNT(*) FILTER (WHERE antes::text LIKE '%NT-RCCVM-%' OR despues::text LIKE '%NT-RCCVM-%')
  FROM auditoria_log
UNION ALL
SELECT 'parametros_sistema.descripcion',
       COUNT(*) FILTER (WHERE descripcion LIKE '%NT-RCV-%'),
       COUNT(*) FILTER (WHERE descripcion LIKE '%NT-RCCVM-%')
  FROM parametros_sistema;

-- Próximo consecutivo por año (debe continuar la numeración que ya existía)
SELECT SUBSTRING(codigo_nt FROM '^NT-RCCVM-([0-9]{4})') AS anio,
       COUNT(*) AS notas,
       MAX(codigo_nt) AS ultimo_codigo
  FROM notas_tecnicas
 WHERE codigo_nt LIKE 'NT-RCCVM-%'
 GROUP BY 1
 ORDER BY 1;
