<?php
declare(strict_types=1);

namespace App\Services;

use App\Repositories\UsuarioRepository;
use Firebase\JWT\JWT;
use Firebase\JWT\Key;

/**
 * Lógica de negocio de autenticación: login, emisión y validación de JWT.
 */
final class AuthService
{
    public function __construct(private UsuarioRepository $usuarios) {}

    /**
     * Valida credenciales y devuelve [usuario, token] o null si son inválidas.
     * Las contraseñas usan bcrypt (password_verify acepta hashes $2b$/$2y$).
     */
    public function login(string $nombreUsuario, string $password): ?array
    {
        $u = $this->usuarios->porNombreUsuario($nombreUsuario);
        if ($u === null || !password_verify($password, $u['password_hash'])) {
            return null;
        }
        $this->usuarios->marcarAcceso((int) $u['id']);

        $token = $this->emitirToken($u);
        return [
            'usuario' => $this->publico($u),
            'token'   => $token,
        ];
    }

    /** Genera un JWT firmado con los datos mínimos del usuario. */
    private function emitirToken(array $u): string
    {
        $horas  = (int) ($_ENV['JWT_EXPIRA_HORAS'] ?? 8);
        $ahora  = time();
        $claims = [
            'iat' => $ahora,
            'exp' => $ahora + $horas * 3600,
            'sub' => (int) $u['id'],
            'rol' => (int) $u['id_rol'],
            'tipo' => $u['tipo_usuario'],
        ];
        return JWT::encode($claims, $this->secret(), 'HS256');
    }

    /** Decodifica y valida el token; devuelve los claims o null. */
    public function validarToken(string $jwt): ?array
    {
        try {
            $decoded = JWT::decode($jwt, new Key($this->secret(), 'HS256'));
            return (array) $decoded;
        } catch (\Throwable $e) {
            return null;
        }
    }

    /** Devuelve el usuario en sesión (datos públicos) a partir de su id. */
    public function usuarioEnSesion(int $id): ?array
    {
        $u = $this->usuarios->porId($id);
        return $u ? $this->publico($u) : null;
    }

    private function secret(): string
    {
        return (string) ($_ENV['JWT_SECRET'] ?? 'dev-secret-cambiar');
    }

    /** Proyección pública del usuario (sin hash de contraseña). */
    private function publico(array $u): array
    {
        return [
            'id'             => (int) $u['id'],
            'nombre_usuario' => $u['nombre_usuario'],
            'nombre'         => $u['nombre'],
            'apellido'       => $u['apellido'],
            'email'          => $u['email'],
            'id_rol'         => (int) $u['id_rol'],
            'rol_nombre'     => $u['rol_nombre'] ?? null,
            'tipo_usuario'   => $u['tipo_usuario'],
            'id_prestador'   => $u['id_prestador'] !== null ? (int) $u['id_prestador'] : null,
            'cargo'          => $u['cargo'] ?? null,
        ];
    }
}
