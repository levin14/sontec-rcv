<?php
declare(strict_types=1);

namespace App\Repositories;

use App\Config\Database;

/**
 * Acceso a datos de usuarios, roles y permisos.
 * Toda consulta SQL relacionada con autenticación/RBAC vive aquí.
 */
final class UsuarioRepository
{
    /** Busca un usuario activo por nombre_usuario (login insensible a mayúsculas). */
    public function porNombreUsuario(string $nombreUsuario): ?array
    {
        return Database::fetchOne(
            "SELECT u.*, r.nombre AS rol_nombre
             FROM usuarios u
             JOIN roles r ON r.id = u.id_rol
             WHERE LOWER(u.nombre_usuario) = LOWER(:nu) AND u.activo = TRUE
             LIMIT 1",
            [':nu' => $nombreUsuario]
        );
    }

    /** Devuelve el usuario por id, con su rol. */
    public function porId(int $id): ?array
    {
        return Database::fetchOne(
            "SELECT u.id, u.nombre_usuario, u.nombre, u.apellido, u.email,
                    u.id_rol, u.tipo_usuario, u.id_prestador, u.cargo,
                    r.nombre AS rol_nombre
             FROM usuarios u
             JOIN roles r ON r.id = u.id_rol
             WHERE u.id = :id AND u.activo = TRUE
             LIMIT 1",
            [':id' => $id]
        );
    }

    /** Actualiza marca de último acceso y resetea intentos. */
    public function marcarAcceso(int $id): void
    {
        Database::query(
            "UPDATE usuarios
             SET ultimo_acceso = NOW(), intentos_fallidos = 0, bloqueado_hasta = NULL
             WHERE id = :id",
            [':id' => $id]
        );
    }

    /**
     * Permiso por rol y módulo — replica la función puede() del sistema original.
     * El rol 1 (Administrador) siempre puede todo.
     */
    public function puede(int $idRol, string $moduloCodigo, string $accion = 'ver'): bool
    {
        if ($idRol === 1) {
            return true;
        }
        $accionesValidas = ['ver', 'crear', 'editar', 'eliminar'];
        if (!in_array($accion, $accionesValidas, true)) {
            return false;
        }
        $row = Database::fetchOne(
            "SELECT p.$accion AS permitido
             FROM permisos p
             JOIN modulos m ON m.id = p.id_modulo
             WHERE p.id_rol = :rol AND m.codigo = :mod
             LIMIT 1",
            [':rol' => $idRol, ':mod' => $moduloCodigo]
        );
        return $row !== null && (bool) $row['permitido'];
    }
}
