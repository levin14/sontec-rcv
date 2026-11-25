-- ============================================================================
-- SONTEC · «Fijar período NT»: año con el que se genera el Código NT
-- ----------------------------------------------------------------------------
-- El Código NT es NT-RCV-{año}{consecutivo de 4 dígitos}. Antes el año salía de
-- la fecha del servidor; ahora sale del parámetro 'anio_codigo_nt' (2026–2035),
-- que se fija desde Administración → Fijar período NT.
-- El consecutivo ya es POR AÑO (MAX del año + 1): al fijar 2027 empieza en 0001
-- y los códigos de 2026 no cambian.
--
-- 1) Tabla nueva parametros_sistema (clave/valor), con anio_codigo_nt = año actual
--    (así no cambia nada hasta que se fije otro año).
-- 2) Módulo de permisos 'periodo_nt' (Administración, debajo de Carga de Bases):
--    solo Administrador; asignable a otros roles desde Roles y permisos.
-- Es idempotente: se puede ejecutar más de una vez.
-- ============================================================================
BEGIN;

CREATE TABLE IF NOT EXISTS parametros_sistema (
    clave        VARCHAR(60)  PRIMARY KEY,
    valor        VARCHAR(200) NOT NULL,
    descripcion  VARCHAR(250),
    updated_by   INT          REFERENCES usuarios(id),
    updated_at   TIMESTAMP    NOT NULL DEFAULT NOW()
);
COMMENT ON TABLE parametros_sistema IS 'Parámetros de configuración del sistema (clave/valor)';

INSERT INTO parametros_sistema (clave, valor, descripcion)
VALUES ('anio_codigo_nt', EXTRACT(YEAR FROM CURRENT_DATE)::text,
        'Año con el que se genera el Código NT (NT-RCV-{año}{consecutivo}). Rango 2026–2035.')
ON CONFLICT (clave) DO NOTHING;

-- Módulo de permisos: Administración, orden 64 (debajo de Carga de Bases, 63)
SELECT setval(pg_get_serial_sequence('modulos', 'id'), (SELECT MAX(id) FROM modulos));
INSERT INTO modulos (codigo, nombre, icono, grupo, orden, acciones)
VALUES ('periodo_nt', 'Fijar período NT', 'fa-calendar-check', 'Administración', 64, 'ver,editar')
ON CONFLICT (codigo) DO UPDATE
  SET nombre = EXCLUDED.nombre, icono = EXCLUDED.icono, grupo = EXCLUDED.grupo,
      orden = EXCLUDED.orden, acciones = EXCLUDED.acciones;

INSERT INTO permisos (id_rol, id_modulo, ver, crear, editar, eliminar)
SELECT r.id, m.id, TRUE, FALSE, TRUE, FALSE
FROM roles r CROSS JOIN modulos m
WHERE m.codigo = 'periodo_nt' AND r.nombre = 'Administrador'
ON CONFLICT (id_rol, id_modulo) DO UPDATE SET ver = TRUE, editar = TRUE;

COMMIT;

-- Verificación
SELECT clave, valor FROM parametros_sistema;
SELECT r.nombre AS rol, m.nombre AS modulo, p.ver, p.editar
FROM permisos p JOIN roles r ON r.id = p.id_rol JOIN modulos m ON m.id = p.id_modulo
WHERE m.codigo = 'periodo_nt';
