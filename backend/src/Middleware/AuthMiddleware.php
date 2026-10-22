<?php
declare(strict_types=1);

namespace App\Middleware;

use App\Services\AuthService;
use App\Support\Response;
use Psr\Http\Message\ServerRequestInterface as Request;
use Psr\Http\Server\RequestHandlerInterface as Handler;
use Slim\Psr7\Response as SlimResponse;

/**
 * Protege rutas verificando el JWT en el header Authorization: Bearer <token>.
 * Si es válido, inyecta los claims en el atributo 'auth' del request.
 */
final class AuthMiddleware
{
    public function __construct(private AuthService $auth) {}

    public function __invoke(Request $request, Handler $handler)
    {
        $header = $request->getHeaderLine('Authorization');
        if (!preg_match('/Bearer\s+(.+)/i', $header, $m)) {
            return Response::fail(new SlimResponse(), 'Token no proporcionado.', 401);
        }
        $claims = $this->auth->validarToken($m[1]);
        if ($claims === null) {
            return Response::fail(new SlimResponse(), 'Token inválido o expirado.', 401);
        }
        // Propaga los claims a los siguientes handlers
        $request = $request->withAttribute('auth', $claims);
        return $handler->handle($request);
    }
}
