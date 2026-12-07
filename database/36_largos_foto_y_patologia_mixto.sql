-- ============================================================================
-- SONTEC · Alinea una base creada con los scripts de database/ con la de desarrollo
-- ----------------------------------------------------------------------------
-- 1) nt_cv_base_susceptible (foto de la población de cada NT): sus columnas eran más cortas que las
--    de base_pob_suceptible, de donde se copian sin recortar. Un teléfono como
--    «3122725752 3207267191» (21 caracteres) o una razón social de más de 150 hacía fallar
--    «Generar NT» (value too long). Se igualan a las de origen.
--    Equivale a la parte de nt_cv_base_susceptible de la migración alembic 0002_corrige_largos
--    (prestadores.zona VARCHAR(20) ya lo hace 13_prestador_zona.sql).
--    Solo AMPLÍA: si una columna ya es igual o más larga, no se toca. Ampliar un VARCHAR en
--    PostgreSQL solo cambia el catálogo (no reescribe la tabla ni pierde datos).
-- 2) nt_cv_catalogo_servicios.patologia: 01_schema.sql y 06_seed_catalogo_servicios.sql usan
--    'MIXTOS', pero la aplicación guarda 'MIXTO' (catalogo_service: «MIXTOS» se acepta y se guarda
--    como MIXTO). Con el CHECK anterior, crear o editar un servicio MIXTO desde la administración del
--    catálogo fallaba. Se pasan los servicios a 'MIXTO' y el CHECK admite DM, HTA y MIXTO (como en
--    desarrollo). Los cálculos de la NT y de Concertación ya tratan MIXTO y MIXTOS como lo mismo.
-- Es idempotente: se puede ejecutar más de una vez.
-- ============================================================================

BEGIN;

-- 1) Largos de nt_cv_base_susceptible (columna, largo nuevo)
DO $$
DECLARE
    c RECORD;
    actual INT;
BEGIN
    FOR c IN SELECT * FROM (VALUES
            ('nombre1', 250),               -- recibe nombre_completo (250)
            ('telefono', 30),
            ('nit', 20),
            ('codigo_habilitacion', 25),
            ('ips_primaria', 250),          -- recibe razon_social (250)
            ('departamento', 100),
            ('municipio', 100),
            ('direccion', 250),
            ('regimen', 30)) AS t(columna, largo)
    LOOP
        SELECT character_maximum_length INTO actual
          FROM information_schema.columns
         WHERE table_schema = 'public' AND table_name = 'nt_cv_base_susceptible'
           AND column_name = c.columna;
        IF actual IS NOT NULL AND actual < c.largo THEN
            EXECUTE format('ALTER TABLE nt_cv_base_susceptible ALTER COLUMN %I TYPE VARCHAR(%s)',
                           c.columna, c.largo);
            RAISE NOTICE 'nt_cv_base_susceptible.%: VARCHAR(%) → VARCHAR(%)', c.columna, actual, c.largo;
        END IF;
    END LOOP;
END $$;

-- 2) Patología del catálogo de servicios: MIXTOS → MIXTO
ALTER TABLE nt_cv_catalogo_servicios DROP CONSTRAINT IF EXISTS nt_cv_catalogo_servicios_patologia_check;

UPDATE nt_cv_catalogo_servicios SET patologia = 'MIXTO'
 WHERE UPPER(TRIM(patologia)) = 'MIXTOS';

ALTER TABLE nt_cv_catalogo_servicios ADD CONSTRAINT nt_cv_catalogo_servicios_patologia_check
    CHECK (patologia IN ('DM', 'HTA', 'MIXTO'));

COMMIT;

-- Verificación
SELECT column_name, character_maximum_length AS largo
  FROM information_schema.columns
 WHERE table_schema = 'public' AND table_name = 'nt_cv_base_susceptible'
   AND column_name IN ('nombre1', 'telefono', 'nit', 'codigo_habilitacion', 'ips_primaria',
                       'departamento', 'municipio', 'direccion', 'regimen')
 ORDER BY 1;

SELECT patologia, COUNT(*) FROM nt_cv_catalogo_servicios GROUP BY 1 ORDER BY 1;

SELECT pg_get_constraintdef(oid) AS check_patologia
  FROM pg_constraint WHERE conname = 'nt_cv_catalogo_servicios_patologia_check';
