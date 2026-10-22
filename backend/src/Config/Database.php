<?php
declare(strict_types=1);

namespace App\Config;

use PDO;

/**
 * Conexión única (Singleton) a PostgreSQL mediante PDO.
 * Reemplaza la clase Database de MySQL del sistema original,
 * manteniendo la misma filosofía de métodos estáticos de ayuda.
 */
final class Database
{
    private static ?PDO $pdo = null;

    /** Devuelve la instancia PDO, creándola la primera vez. */
    public static function pdo(): PDO
    {
        if (self::$pdo === null) {
            $host = $_ENV['DB_HOST'] ?? '127.0.0.1';
            $port = $_ENV['DB_PORT'] ?? '5432';
            $name = $_ENV['DB_NAME'] ?? 'sontec_rcv';
            $user = $_ENV['DB_USER'] ?? 'postgres';
            $pass = $_ENV['DB_PASS'] ?? '';

            $dsn = "pgsql:host={$host};port={$port};dbname={$name}";
            self::$pdo = new PDO($dsn, $user, $pass, [
                PDO::ATTR_ERRMODE            => PDO::ERRMODE_EXCEPTION,
                PDO::ATTR_DEFAULT_FETCH_MODE => PDO::FETCH_ASSOC,
                PDO::ATTR_EMULATE_PREPARES   => false,
            ]);
        }
        return self::$pdo;
    }

    /** Ejecuta una consulta preparada y devuelve el statement. */
    public static function query(string $sql, array $params = []): \PDOStatement
    {
        $st = self::pdo()->prepare($sql);
        $st->execute($params);
        return $st;
    }

    /** Devuelve una sola fila (o null). */
    public static function fetchOne(string $sql, array $params = []): ?array
    {
        $row = self::query($sql, $params)->fetch();
        return $row === false ? null : $row;
    }

    /** Devuelve todas las filas. */
    public static function fetchAll(string $sql, array $params = []): array
    {
        return self::query($sql, $params)->fetchAll();
    }

    /** INSERT con RETURNING id (patrón PostgreSQL). */
    public static function insertReturningId(string $sql, array $params = []): int
    {
        return (int) self::query($sql, $params)->fetchColumn();
    }
}
