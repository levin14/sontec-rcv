-- ============================================================================
-- SONTEC · Módulo nuevo «Seguimiento NT»
-- ----------------------------------------------------------------------------
-- Opción del menú a la DERECHA de «Evaluación NT» (orden 36). Su desarrollo
-- interno es aparte; por ahora la pantalla queda en construcción.
-- Permisos: Administrador (completo) y rol Seguimiento (ver). Se pueden ajustar
-- desde Administración → Usuarios y Roles → Roles y permisos.
-- Es idempotente: se puede ejecutar más de una vez.
-- ============================================================================
BEGIN;

SELECT setval(pg_get_serial_sequence('modulos', 'id'), (SELECT MAX(id) FROM modulos));
INSERT INTO modulos (codigo, nombre, icono, grupo, orden, acciones)
VALUES ('seguimiento_nt', 'Seguimiento NT', 'fa-chart-line', 'Seguimiento NT', 36, 'ver,crear,editar')
ON CONFLICT (codigo) DO UPDATE
  SET nombre = EXCLUDED.nombre, icono = EXCLUDED.icono, grupo = EXCLUDED.grupo,
      orden = EXCLUDED.orden, acciones = EXCLUDED.acciones;

-- Administrador: completo
INSERT INTO permisos (id_rol, id_modulo, ver, crear, editar, eliminar)
SELECT r.id, m.id, TRUE, TRUE, TRUE, FALSE
FROM roles r CROSS JOIN modulos m
WHERE m.codigo = 'seguimiento_nt' AND r.nombre = 'Administrador'
ON CONFLICT (id_rol, id_modulo) DO UPDATE SET ver = TRUE, crear = TRUE, editar = TRUE;

-- Rol Seguimiento: solo ver (por ahora)
INSERT INTO permisos (id_rol, id_modulo, ver, crear, editar, eliminar)
SELECT r.id, m.id, TRUE, FALSE, FALSE, FALSE
FROM roles r CROSS JOIN modulos m
WHERE m.codigo = 'seguimiento_nt' AND r.nombre = 'Seguimiento'
ON CONFLICT (id_rol, id_modulo) DO NOTHING;

COMMIT;

-- Verificación
SELECT r.nombre AS rol, m.nombre AS modulo, p.ver, p.crear, p.editar
FROM permisos p JOIN roles r ON r.id = p.id_rol JOIN modulos m ON m.id = p.id_modulo
WHERE m.codigo = 'seguimiento_nt';
