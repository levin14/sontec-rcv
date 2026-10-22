<?php
declare(strict_types=1);

namespace App\Middleware;

use App\Repositories\UsuarioRepository;
use App\Support\Response;
use Psr\Http\Message\ServerRequestInterface as Request;
use Psr\Http\Server\RequestHandlerInterface as Handler;
use Slim\Psr7\Response as SlimResponse;

/**
 * Autorización por rol y módulo (RBAC). Se construye con el módulo y la
 * acción requeridos; verifica contra las tablas roles/permisos.
 * Debe ejecutarse DESPUÉS de AuthMiddleware (usa el atributo 'auth').
 */
final class RbacMiddleware
{
    public function __construct(
        private UsuarioRepository $usuarios,
        private string $modulo,
        private string $accion = 'ver'
    ) {}

    public function __invoke(Request $request, Handler $handler)
    {
        $claims = $request->getAttribute('auth');
        $idRol  = (int) ($claims['rol'] ?? 0);

        if (!$this->usuarios->puede($idRol, $this->modulo, $this->accion)) {
            return Response::fail(
                new SlimResponse(),
                "No tiene permiso para '{$this->accion}' en el módulo '{$this->modulo}'.",
                403
            );
        }
        return $handler->handle($request);
    }
}
