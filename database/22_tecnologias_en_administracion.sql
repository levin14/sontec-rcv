-- ============================================================================
-- SONTEC · «Tecnologías» pasa al menú Administración (debajo de Prestadores)
--          y el módulo «Evaluación de Nota Técnica» se renombra «Evaluación NT»
-- ----------------------------------------------------------------------------
-- Solo cambia cómo se AGRUPA y ORDENA el módulo en la pantalla Roles y permisos
-- (que sigue el mismo orden del menú). Los permisos de cada rol no cambian.
-- Es idempotente: se puede ejecutar más de una vez.
-- ============================================================================
BEGIN;

UPDATE modulos m SET grupo = v.grupo, orden = v.orden
FROM (VALUES
  ('admin_usuarios',        'Administración', 60),
  ('admin_prestadores',     'Administración', 61),
  ('modificar_tecnologias', 'Administración', 62),   -- antes: grupo «Tecnologías», orden 50
  ('admin_bases',           'Administración', 63)    -- antes: 62
) AS v(codigo, grupo, orden)
WHERE m.codigo = v.codigo;

-- Nombre corto del módulo de evaluación (igual que en el menú): «Evaluación NT»
UPDATE modulos SET nombre = 'Evaluación NT', grupo = 'Evaluación NT' WHERE codigo = 'evaluacion_nt';

COMMIT;

-- Verificación
SELECT codigo, nombre, grupo, orden FROM modulos WHERE grupo = 'Administración' ORDER BY orden;
