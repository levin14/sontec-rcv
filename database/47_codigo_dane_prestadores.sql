-- ============================================================================
-- SONTEC · Código DANE del municipio del prestador
-- ----------------------------------------------------------------------------
-- Agrega prestadores.codigo_dane: el código DANE del MUNICIPIO del prestador, 5 dígitos guardados
-- como TEXTO (conserva los ceros a la izquierda: «05001»). Se usa en el NOMBRE de los Excel
-- descargados de la NT: NT-RCCVM-20270001-52356.xlsx. El Código NT NO cambia (ni en la base, ni en
-- las pantallas, ni dentro del Excel, ni en user_asignado).
--
-- Llenado inicial: en el REPS los 5 primeros dígitos del código de habilitación son el código DANE
-- del municipio. Se copian SOLO cuando:
--   · el código de habilitación empieza con 5 dígitos, y
--   · sus 2 primeros dígitos son el código DANE del departamento registrado del prestador
--     (52 Nariño, 86 Putumayo, 76 Valle del Cauca, 19 Cauca, 41 Huila, 91 Amazonas, 17 Caldas,
--      11 Bogotá D.C.…; tabla completa de los 33 departamentos más abajo).
-- Los demás quedan VACÍOS (NULL) para registrarlos a mano en Administración → Prestadores.
--
-- Es idempotente: no sobrescribe un codigo_dane que ya tenga valor; se puede ejecutar más de una vez.
-- Equivale a la migración Alembic 0021_codigo_dane_prestadores.
-- ============================================================================
SET client_encoding = 'UTF8';

BEGIN;

-- ── 1) Columna y restricción: exactamente 5 dígitos (vacío = NULL, permitido por ahora) ──
ALTER TABLE prestadores ADD COLUMN IF NOT EXISTS codigo_dane VARCHAR(5);

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_constraint
                    WHERE conname = 'ck_prestadores_codigo_dane' AND conrelid = 'prestadores'::regclass) THEN
        ALTER TABLE prestadores
            ADD CONSTRAINT ck_prestadores_codigo_dane CHECK (codigo_dane ~ '^[0-9]{5}$');
    END IF;
END $$;

COMMENT ON COLUMN prestadores.codigo_dane IS
    'Código DANE del municipio del prestador (5 dígitos, texto: conserva el cero). Va en el nombre de los Excel de la NT (script 47).';

-- ── 2) Código DANE de 2 dígitos de cada departamento (nombre normalizado: sin tildes, Ñ → N) ──
DROP TABLE IF EXISTS tmp_dane_departamento;
CREATE TEMP TABLE tmp_dane_departamento (nombre TEXT PRIMARY KEY, codigo CHAR(2) NOT NULL);
INSERT INTO tmp_dane_departamento (nombre, codigo) VALUES
    ('ANTIOQUIA', '05'), ('ATLANTICO', '08'),
    ('BOGOTA', '11'), ('BOGOTA D.C.', '11'), ('BOGOTA DC', '11'), ('BOGOTA, D.C.', '11'),
    ('BOLIVAR', '13'), ('BOYACA', '15'), ('CALDAS', '17'), ('CAQUETA', '18'), ('CAUCA', '19'),
    ('CESAR', '20'), ('CORDOBA', '23'), ('CUNDINAMARCA', '25'), ('CHOCO', '27'), ('HUILA', '41'),
    ('LA GUAJIRA', '44'), ('GUAJIRA', '44'), ('MAGDALENA', '47'), ('META', '50'), ('NARINO', '52'),
    ('NORTE DE SANTANDER', '54'), ('QUINDIO', '63'), ('RISARALDA', '66'), ('SANTANDER', '68'),
    ('SUCRE', '70'), ('TOLIMA', '73'), ('VALLE DEL CAUCA', '76'), ('VALLE', '76'), ('ARAUCA', '81'),
    ('CASANARE', '85'), ('PUTUMAYO', '86'),
    ('SAN ANDRES', '88'), ('SAN ANDRES Y PROVIDENCIA', '88'),
    ('ARCHIPIELAGO DE SAN ANDRES, PROVIDENCIA Y SANTA CATALINA', '88'),
    ('AMAZONAS', '91'), ('GUAINIA', '94'), ('GUAVIARE', '95'), ('VAUPES', '97'), ('VICHADA', '99');

-- ── 3) Llenado inicial (solo los que no tienen código) ─────────────────────
UPDATE prestadores p
   SET codigo_dane = LEFT(TRIM(p.codigo_habilitacion), 5)
  FROM tmp_dane_departamento d
 WHERE p.codigo_dane IS NULL
   AND TRIM(p.codigo_habilitacion) ~ '^[0-9]{5}'
   AND d.nombre = UPPER(TRANSLATE(TRIM(p.departamento), 'ÁÉÍÓÚÜÑáéíóúüñ', 'AEIOUUNaeiouun'))
   AND d.codigo = LEFT(TRIM(p.codigo_habilitacion), 2);

-- ── 4) Registro en scripts_aplicados (solo si esa tabla existe) ─────────────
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
            USING '47_codigo_dane_prestadores.sql';
        END IF;
    END IF;
END $$;

COMMIT;

-- ── Verificación ────────────────────────────────────────────────────────────
-- a) Prestadores con su código DANE asignado
SELECT id, razon_social, codigo_habilitacion, departamento, municipio, codigo_dane
FROM prestadores
WHERE codigo_dane IS NOT NULL
ORDER BY departamento, municipio, razon_social;

-- b) Prestadores SIN código DANE: registrarlo a mano en Administración → Prestadores
SELECT p.id, p.razon_social, p.codigo_habilitacion, p.departamento, p.municipio,
       CASE
           WHEN TRIM(COALESCE(p.codigo_habilitacion, '')) !~ '^[0-9]{5}'
               THEN 'El código de habilitación no empieza con 5 dígitos'
           WHEN d.codigo IS NULL
               THEN 'Departamento sin código DANE conocido: «' || COALESCE(p.departamento, '(vacío)') || '»'
           ELSE 'Los 2 primeros dígitos (' || LEFT(TRIM(p.codigo_habilitacion), 2)
                || ') no corresponden al departamento (' || d.codigo || ')'
       END AS revisar
FROM prestadores p
LEFT JOIN tmp_dane_departamento d
       ON d.nombre = UPPER(TRANSLATE(TRIM(p.departamento), 'ÁÉÍÓÚÜÑáéíóúüñ', 'AEIOUUNaeiouun'))
WHERE p.codigo_dane IS NULL
ORDER BY p.departamento, p.municipio, p.razon_social;

DROP TABLE IF EXISTS tmp_dane_departamento;
