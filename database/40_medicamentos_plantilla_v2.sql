-- ============================================================================
-- SONTEC · Medicamentos con las columnas y fórmulas de la Plantilla Nota Tecnica 2027 V2
-- ----------------------------------------------------------------------------
--   Bloque de medicamentos de la hoja NT_RCV (encabezados en la fila 594):
--     A CODIGO CUMS · B CODIGO ATC · C PRINCIPIO ACTIVO · D FORMA FARMACEUTICA · E CONCENTRACION
--     F VIAS DE ADMINISTRACION · G FRECUENCIA DIARIA · H FRECUENCIA MENSUAL · I POBLACION
--     J TOTAL MEDICAMENTOS MENSUAL = H × I      K TOTAL MEDICAMENTOS ANUAL = J × período ($C$14)
--     L COSTO UNITARIO · M COSTO MENSUAL = J × L · N COSTO ANUAL = K × L      (sin redondeos)
--   Este script:
--   · nt_cv_catalogo_medicamentos: agrega CODIGO ATC (codigo_atc) y pasa a NUMERIC las frecuencias
--     (frec_diaria, frec_mensual) y el costo unitario de referencia, que en la plantilla pueden
--     traer decimales (p. ej. PRAZOSINA 51,8075).
--   · nt_cv_medicamentos_nt: pasa a NUMERIC frec_mensual_cache y costo_unitario y RECREA la columna
--     GENERADA costo_anual con la MISMA fórmula (población × frecuencia mensual × 12 × costo unitario),
--     calculada en NUMERIC: la anterior multiplicaba enteros y fallaba («entero fuera de rango»)
--     cuando población × costo unitario pasaba de ~6 millones. costo_anual sigue siendo el valor de
--     REFERENCIA a 12 meses; el costo del período de la NT (columna N) lo calcula el backend
--     (calcular_medicamento) con el período del contrato.
--   No se pierde ningún dato: los cambios de tipo conservan los valores y costo_anual se vuelve a
--   calcular sola para todas las filas existentes.
--   NO toca la columna generada costo_total de servicios.
-- Equivale a la migración backend/migrations/versions/0017_medicamentos_plantilla_v2.py.
-- Es idempotente: se puede ejecutar más de una vez.
-- ============================================================================
BEGIN;

-- ── 1) Catálogo de medicamentos ─────────────────────────────────────────────
ALTER TABLE nt_cv_catalogo_medicamentos ADD COLUMN IF NOT EXISTS codigo_atc VARCHAR(10);

COMMENT ON COLUMN nt_cv_catalogo_medicamentos.codigo_atc IS
    'CODIGO ATC (columna B del bloque de medicamentos de la Plantilla 2027 V2)';

-- Frecuencias y costo unitario con decimales (si ya son NUMERIC no se reescribe la tabla)
ALTER TABLE nt_cv_catalogo_medicamentos
    ALTER COLUMN frec_diaria               TYPE NUMERIC(10,4),
    ALTER COLUMN frec_mensual              TYPE NUMERIC(10,4),
    ALTER COLUMN costo_unitario_referencia TYPE NUMERIC(14,4);

-- ── 2) Medicamentos de cada NT ──────────────────────────────────────────────
-- costo_anual (GENERADA) depende de frec_mensual_cache y costo_unitario: para cambiarles el tipo hay
-- que quitarla y volver a crearla. Solo se hace si aún no se aplicó este script.
DO $$
BEGIN
    IF (SELECT data_type FROM information_schema.columns
         WHERE table_schema = 'public' AND table_name = 'nt_cv_medicamentos_nt'
           AND column_name = 'costo_unitario') <> 'numeric' THEN
        ALTER TABLE nt_cv_medicamentos_nt DROP COLUMN IF EXISTS costo_anual;
        ALTER TABLE nt_cv_medicamentos_nt
            ALTER COLUMN frec_mensual_cache TYPE NUMERIC(10,4),
            ALTER COLUMN costo_unitario     TYPE NUMERIC(14,4);
    END IF;
END $$;

-- Misma fórmula de 12 meses que antes, en NUMERIC (sin desborde). Se calcula sola para las filas existentes.
ALTER TABLE nt_cv_medicamentos_nt ADD COLUMN IF NOT EXISTS costo_anual NUMERIC(20,4)
    GENERATED ALWAYS AS (poblacion::NUMERIC * frec_mensual_cache * 12 * costo_unitario) STORED;

COMMENT ON COLUMN nt_cv_medicamentos_nt.costo_anual IS
    'Referencia a 12 meses: población × frecuencia mensual × 12 × costo unitario (columna GENERADA; no se escribe)';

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
            USING '40_medicamentos_plantilla_v2.sql';
        END IF;
    END IF;
END $$;

COMMIT;

-- ── Verificación ────────────────────────────────────────────────────────────
SELECT table_name, column_name, data_type, numeric_precision, numeric_scale, generation_expression
  FROM information_schema.columns
 WHERE table_schema = 'public'
   AND (table_name, column_name) IN (
        ('nt_cv_catalogo_medicamentos', 'codigo_atc'), ('nt_cv_catalogo_medicamentos', 'frec_diaria'),
        ('nt_cv_catalogo_medicamentos', 'frec_mensual'), ('nt_cv_catalogo_medicamentos', 'costo_unitario_referencia'),
        ('nt_cv_medicamentos_nt', 'frec_mensual_cache'), ('nt_cv_medicamentos_nt', 'costo_unitario'),
        ('nt_cv_medicamentos_nt', 'costo_anual'))
 ORDER BY table_name, column_name;

SELECT COUNT(*) AS medicamentos_en_nt, COALESCE(SUM(costo_anual), 0) AS suma_costo_anual
  FROM nt_cv_medicamentos_nt;
