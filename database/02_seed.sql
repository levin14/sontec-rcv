-- ============================================================
-- SONTEC — Datos semilla (Fase 1)
-- Roles, módulos, permisos y un usuario administrador de prueba.
-- Credenciales de prueba:
--   usuario: admin    contraseña: Admin123   (hash bcrypt incluido)
--   usuario: ips_demo contraseña: Admin123   (tipo IPS)
-- ============================================================

-- ── Roles ──
INSERT INTO roles (id, nombre, descripcion) VALUES
  (1, 'Administrador', 'Acceso total al sistema'),
  (2, 'Gestor EPS',    'Crea y gestiona Notas Técnicas'),
  (3, 'Prestador IPS', 'Revisa las NT enviadas a su institución');

-- ── Módulos (base para RBAC) ──
INSERT INTO modulos (id, codigo, nombre, icono) VALUES
  (1, 'dashboard',        'Dashboard',              'fa-gauge-high'),
  (2, 'nt_cv',            'NT Riesgo Cardiovascular','fa-heart-pulse'),
  (3, 'concertacion',     'Concertación',           'fa-handshake'),
  (4, 'admin_bases',      'Carga de Bases',         'fa-database'),
  (5, 'admin_usuarios',   'Usuarios y Roles',       'fa-users-gear'),
  (6, 'modificar_tecnologias', 'Modificar Tecnologías','fa-screwdriver-wrench');

-- ── Permisos ──
-- Administrador: todo en todos los módulos
INSERT INTO permisos (id_rol, id_modulo, ver, crear, editar, eliminar)
SELECT 1, m.id, TRUE, TRUE, TRUE, TRUE FROM modulos m;

-- Gestor EPS: dashboard, nt_cv, concertacion, admin_bases, modificar_tecnologias
INSERT INTO permisos (id_rol, id_modulo, ver, crear, editar, eliminar) VALUES
  (2, 1, TRUE, FALSE, FALSE, FALSE),
  (2, 2, TRUE, TRUE,  TRUE,  TRUE),
  (2, 3, TRUE, TRUE,  TRUE,  FALSE),
  (2, 4, TRUE, TRUE,  TRUE,  FALSE),
  (2, 6, TRUE, TRUE,  TRUE,  TRUE);

-- Prestador IPS: solo ver su módulo de revisión (se modela sobre nt_cv en ver)
INSERT INTO permisos (id_rol, id_modulo, ver, crear, editar, eliminar) VALUES
  (3, 2, TRUE, FALSE, FALSE, FALSE);

-- ── Prestador de ejemplo ──
INSERT INTO prestadores (id, codigo_habilitacion, nit, razon_social, nivel_atencion,
                         departamento, municipio, activo)
VALUES (1, '523560150301', '800000000', 'IPS MUNICIPAL DE IPIALES E.S.E.', '1',
        'Nariño', 'IPIALES', TRUE);

-- ── Usuarios de prueba (contraseña: Admin123) ──
-- Hash bcrypt generado para 'Admin123'
INSERT INTO usuarios (id, id_rol, tipo_usuario, id_prestador, nombre_usuario,
                      nombre, apellido, email, password_hash, cargo, activo)
VALUES
  (1, 1, 'EPS', NULL, 'admin',
   'Administrador', '', 'admin@sontec.local',   -- sin apellido: se muestra solo "Administrador"
   '$2b$10$yab8w2hujFw5g/tVpboyVu0AUZXPkbat244aXWhurANs1sRWnHE4u',
   'Administrador del sistema', TRUE),
  (2, 3, 'IPS', 1, 'ips_demo',
   'Usuario', 'Prestador', 'ips@sontec.local',
   '$2b$10$yab8w2hujFw5g/tVpboyVu0AUZXPkbat244aXWhurANs1sRWnHE4u',
   'Revisor IPS', TRUE);

-- Vincular el usuario IPS con su prestador
UPDATE prestadores SET id_usuario = 2 WHERE id = 1;

-- Reajustar las secuencias IDENTITY tras insertar ids explícitos
SELECT setval(pg_get_serial_sequence('roles','id'),       (SELECT MAX(id) FROM roles));
SELECT setval(pg_get_serial_sequence('modulos','id'),     (SELECT MAX(id) FROM modulos));
SELECT setval(pg_get_serial_sequence('prestadores','id'), (SELECT MAX(id) FROM prestadores));
SELECT setval(pg_get_serial_sequence('usuarios','id'),    (SELECT MAX(id) FROM usuarios));
