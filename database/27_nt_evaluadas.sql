-- ============================================================================
-- SONTEC · Evaluación NT dividido en dos submódulos (menú desplegable «Evaluación NT»)
-- ----------------------------------------------------------------------------
--   · «Evaluación NT»  (evaluacion_nt, ya existe): REALIZAR la evaluación de las NT
--     «En evaluación» (programado vs ejecutado según RIPS). Rol: Evaluación + Administrador.
--   · «NT Evaluadas»   (nt_evaluadas, NUEVO): CONSULTAR, en solo lectura, las NT ya
--     «Evaluadas». Rol: Supervisión (NUEVO) + Administrador.
-- Orden del menú según el ciclo de vida: Evaluación NT (35) → NT Evaluadas (36) →
-- Seguimiento NT (37). Los permisos se pueden ajustar luego en Usuarios y Roles.
-- Es idempotente: se puede ejecutar más de una vez.
-- ============================================================================
BEGIN;

-- 1) Módulo «NT Evaluadas» (solo consulta) en el grupo «Evaluación NT»
SELECT setval(pg_get_serial_sequence('modulos', 'id'), (SELECT MAX(id) FROM modulos));
INSERT INTO modulos (codigo, nombre, icono, grupo, orden, acciones)
VALUES ('nt_evaluadas', 'NT Evaluadas', 'fa-clipboard-list', 'Evaluación NT', 36, 'ver')
ON CONFLICT (codigo) DO UPDATE
  SET nombre = EXCLUDED.nombre, icono = EXCLUDED.icono, grupo = EXCLUDED.grupo,
      orden = EXCLUDED.orden, acciones = EXCLUDED.acciones;

-- «Evaluación NT» (realizar la evaluación) conserva el orden 35; Seguimiento NT pasa a 37
UPDATE modulos SET icono = 'fa-clipboard-check' WHERE codigo = 'evaluacion_nt';
UPDATE modulos SET orden = 37 WHERE codigo = 'seguimiento_nt';

-- 2) Rol de consulta/supervisión (distinto del rol que evalúa)
SELECT setval(pg_get_serial_sequence('roles', 'id'), (SELECT MAX(id) FROM roles));
INSERT INTO roles (nombre, descripcion, activo)
SELECT 'Supervisión', 'Consulta de las notas técnicas evaluadas (NT Evaluadas, solo lectura)', TRUE
WHERE NOT EXISTS (SELECT 1 FROM roles WHERE nombre = 'Supervisión');

-- 3) Permisos de «NT Evaluadas»: Administrador y Supervisión → ver (solo consulta)
INSERT INTO permisos (id_rol, id_modulo, ver, crear, editar, eliminar)
SELECT r.id, m.id, TRUE, FALSE, FALSE, FALSE
FROM roles r CROSS JOIN modulos m
WHERE m.codigo = 'nt_evaluadas' AND r.nombre IN ('Administrador', 'Supervisión')
ON CONFLICT (id_rol, id_modulo) DO UPDATE SET ver = TRUE, crear = FALSE, editar = FALSE, eliminar = FALSE;

-- El rol que evalúa NO consulta NT Evaluadas (lo maneja un rol diferente)
INSERT INTO permisos (id_rol, id_modulo, ver, crear, editar, eliminar)
SELECT r.id, m.id, FALSE, FALSE, FALSE, FALSE
FROM roles r CROSS JOIN modulos m
WHERE m.codigo = 'nt_evaluadas' AND r.nombre IN ('Evaluación', 'Seguimiento', 'Evaluacion')
ON CONFLICT (id_rol, id_modulo) DO NOTHING;

-- Supervisión NO realiza evaluaciones
INSERT INTO permisos (id_rol, id_modulo, ver, crear, editar, eliminar)
SELECT r.id, m.id, FALSE, FALSE, FALSE, FALSE
FROM roles r CROSS JOIN modulos m
WHERE m.codigo = 'evaluacion_nt' AND r.nombre = 'Supervisión'
ON CONFLICT (id_rol, id_modulo) DO NOTHING;

COMMIT;
