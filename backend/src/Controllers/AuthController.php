<?php
declare(strict_types=1);

namespace App\Controllers;

use App\Services\AuthService;
use App\Support\Response;
use Psr\Http\Message\ServerRequestInterface as Request;
use Psr\Http\Message\ResponseInterface;

/**
 * Endpoints de autenticación.
 */
final class AuthController
{
    public function __construct(private AuthService $auth) {}

    /** POST /api/auth/login  { nombre_usuario, password } */
    public function login(Request $request, ResponseInterface $response): ResponseInterface
    {
        $body = (array) $request->getParsedBody();
        $nombreUsuario = trim($body['nombre_usuario'] ?? '');
        $password      = (string) ($body['password'] ?? '');

        if ($nombreUsuario === '' || $password === '') {
            return Response::fail($response, 'Ingrese usuario y contraseña.', 422);
        }

        $resultado = $this->auth->login($nombreUsuario, $password);
        if ($resultado === null) {
            return Response::fail($response, 'Usuario o contraseña incorrectos.', 401);
        }

        // Ruta de destino según tipo de usuario (EPS → dashboard, IPS → prestador)
        $resultado['destino'] = $resultado['usuario']['tipo_usuario'] === 'IPS'
            ? '/prestador'
            : '/dashboard';

        return Response::ok($response, $resultado, 'Autenticación exitosa.');
    }

    /** GET /api/auth/me  (protegido) → usuario en sesión */
    public function me(Request $request, ResponseInterface $response): ResponseInterface
    {
        $claims = $request->getAttribute('auth');
        $id     = (int) ($claims['sub'] ?? 0);
        $usuario = $this->auth->usuarioEnSesion($id);

        if ($usuario === null) {
            return Response::fail($response, 'Usuario no encontrado.', 404);
        }
        return Response::ok($response, $usuario, 'Sesión válida.');
    }
}
