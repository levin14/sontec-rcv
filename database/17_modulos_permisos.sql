-- ============================================================================
-- SONTEC · Módulos de permisos alineados con el menú
-- ----------------------------------------------------------------------------
-- Cada opción del menú tiene su propio módulo de permisos, asignable desde
-- Administración → Usuarios y Roles → Roles y permisos.
--
--   Nuevos módulos: plantillas_nt (Descargar plantilla), consulta_poblacion,
--   graficas_poblacion, admin_prestadores (Prestadores) y evaluacion (IPS).
--   Columnas nuevas en modulos:
--     grupo    → agrupa los módulos en la pantalla de permisos (igual que el menú)
--     orden    → orden de presentación
--     acciones → acciones que aplican al módulo (ej. 'ver' o 'ver,crear,editar')
--
-- Parte A es estructural e idempotente. Parte B deja los roles Proyeccion,
-- Concertacion y Evaluacion con la configuración acordada (se puede cambiar
-- después desde la pantalla de Roles y permisos).
-- ============================================================================

BEGIN;

-- ── PARTE A · Estructura de módulos ─────────────────────────────────────────
ALTER TABLE modulos ADD COLUMN IF NOT EXISTS grupo    VARCHAR(60);
ALTER TABLE modulos ADD COLUMN IF NOT EXISTS orden    INT;
ALTER TABLE modulos ADD COLUMN IF NOT EXISTS acciones VARCHAR(60) NOT NULL DEFAULT 'ver,crear,editar,eliminar';

-- La identidad quedó atrás porque el seed insertó ids explícitos
SELECT setval(pg_get_serial_sequence('modulos', 'id'), (SELECT MAX(id) FROM modulos));

INSERT INTO modulos (codigo, nombre, icono) VALUES
  ('plantillas_nt',      'Descargar plantilla',    'fa-file-excel'),
  ('consulta_poblacion', 'Consulta Población',     'fa-users'),
  ('graficas_poblacion', 'Gráficas de población',  'fa-chart-column'),
  ('admin_prestadores',  'Prestadores',            'fa-hospital'),
  ('evaluacion',         'Evaluación (IPS)',       'fa-clipboard-check')
ON CONFLICT (codigo) DO NOTHING;

UPDATE modulos m SET nombre = v.nombre, grupo = v.grupo, orden = v.orden, acciones = v.acciones
FROM (VALUES
  ('dashboard',             'Dashboard',              'General',            10, 'ver'),
  ('nt_cv',                 'Notas Técnicas RCV',     'Notas Técnicas',     20, 'ver,crear,editar,eliminar'),
  ('plantillas_nt',         'Descargar plantilla',    'Notas Técnicas',     21, 'ver'),
  ('concertacion',          'Concertación',           'Concertación',       30, 'ver,crear,editar'),
  ('consulta_poblacion',    'Consulta Población',     'Consulta Población', 40, 'ver'),
  ('graficas_poblacion',    'Gráficas de población',  'Consulta Población', 41, 'ver'),
  ('modificar_tecnologias', 'Modificar Tecnologías',  'Tecnologías',        50, 'ver,crear,editar,eliminar'),
  ('admin_usuarios',        'Usuarios y Roles',       'Administración',     60, 'ver,crear,editar'),
  ('admin_prestadores',     'Prestadores',            'Administración',     61, 'ver,crear,editar'),
  ('admin_bases',           'Carga de Bases',         'Administración',     62, 'ver,crear'),
  ('evaluacion',            'Evaluación (IPS)',       'Evaluación',         70, 'ver')
) AS v(codigo, nombre, grupo, orden, acciones)
WHERE m.codigo = v.codigo;

-- Conservar el acceso que ya existía (antes estos se controlaban con otro módulo):
--   plantillas / consulta / gráficas ← quien veía Notas Técnicas (nt_cv)
--   prestadores                      ← quien veía Usuarios y Roles
INSERT INTO permisos (id_rol, id_modulo, ver, crear, editar, eliminar)
SELECT p.id_rol, nuevo.id, p.ver,
       CASE WHEN nuevo.codigo = 'admin_prestadores' THEN p.crear  ELSE FALSE END,
       CASE WHEN nuevo.codigo = 'admin_prestadores' THEN p.editar ELSE FALSE END,
       FALSE
FROM permisos p
JOIN modulos origen ON origen.id = p.id_modulo
JOIN modulos nuevo  ON (origen.codigo = 'nt_cv' AND nuevo.codigo IN ('plantillas_nt', 'consulta_poblacion', 'graficas_poblacion'))
                    OR (origen.codigo = 'admin_usuarios' AND nuevo.codigo = 'admin_prestadores')
WHERE p.ver
ON CONFLICT (id_rol, id_modulo) DO NOTHING;

-- Quitar acciones que no aplican a cada módulo (ej. "eliminar" en Concertación)
UPDATE permisos p SET
  crear    = p.crear    AND m.acciones LIKE '%crear%',
  editar   = p.editar   AND m.acciones LIKE '%editar%',
  eliminar = p.eliminar AND m.acciones LIKE '%eliminar%'
FROM modulos m WHERE m.id = p.id_modulo;

-- Administrador (id 1): fila completa en los módulos nuevos (tiene acceso total igualmente)
INSERT INTO permisos (id_rol, id_modulo, ver, crear, editar, eliminar)
SELECT 1, m.id, TRUE, m.acciones LIKE '%crear%', m.acciones LIKE '%editar%', m.acciones LIKE '%eliminar%'
FROM modulos m
ON CONFLICT (id_rol, id_modulo) DO NOTHING;

-- ── PARTE B · Configuración de roles ────────────────────────────────────────
-- Cada rol queda SOLO con los módulos indicados; el resto, sin acceso.
CREATE TEMP TABLE cfg_permisos (rol TEXT, modulo TEXT, ver BOOL, crear BOOL, editar BOOL, eliminar BOOL) ON COMMIT DROP;
INSERT INTO cfg_permisos VALUES
  -- Proyeccion: Notas Técnicas RCV (completo), Descargar plantilla, Consulta y Gráficas de población
  ('Proyeccion',   'nt_cv',              TRUE, TRUE,  TRUE,  TRUE),
  ('Proyeccion',   'plantillas_nt',      TRUE, FALSE, FALSE, FALSE),
  ('Proyeccion',   'consulta_poblacion', TRUE, FALSE, FALSE, FALSE),
  ('Proyeccion',   'graficas_poblacion', TRUE, FALSE, FALSE, FALSE),
  -- Concertacion: solo Concertación (ver la bandeja, asignar contrato y devolver/concertar)
  ('Concertacion', 'concertacion',       TRUE, TRUE,  TRUE,  FALSE),
  -- Evaluacion: solo el módulo Evaluación (IPS), aún en desarrollo
  ('Evaluacion',   'evaluacion',         TRUE, FALSE, FALSE, FALSE);

-- 1) Todo en FALSE para esos roles…
UPDATE permisos SET ver = FALSE, crear = FALSE, editar = FALSE, eliminar = FALSE
WHERE id_rol IN (SELECT r.id FROM roles r WHERE r.nombre IN (SELECT rol FROM cfg_permisos));

-- 2) …y se encienden solo los módulos de la configuración
INSERT INTO permisos (id_rol, id_modulo, ver, crear, editar, eliminar)
SELECT r.id, m.id, c.ver, c.crear, c.editar, c.eliminar
FROM cfg_permisos c JOIN roles r ON r.nombre = c.rol JOIN modulos m ON m.codigo = c.modulo
ON CONFLICT (id_rol, id_modulo) DO UPDATE
  SET ver = EXCLUDED.ver, crear = EXCLUDED.crear, editar = EXCLUDED.editar, eliminar = EXCLUDED.eliminar;

COMMIT;

-- Verificación: módulos con acceso por rol
SELECT r.nombre AS rol, m.grupo, m.nombre AS modulo, p.ver, p.crear, p.editar, p.eliminar
FROM permisos p JOIN roles r ON r.id = p.id_rol JOIN modulos m ON m.id = p.id_modulo
WHERE p.ver AND r.id <> 1
ORDER BY r.id, m.orden;
