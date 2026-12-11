<?php
declare(strict_types=1);

use App\Controllers\AuthController;
use App\Middleware\AuthMiddleware;
use App\Repositories\UsuarioRepository;
use App\Services\AuthService;
use App\Support\Response;
use Slim\App;

/**
 * Registro central de rutas de la API. En fases siguientes se añadirán
 * aquí los grupos de NT-RCCVM, concertación, catálogos, etc.
 */
return function (App $app): void {

    // Dependencias (inyección simple, sin contenedor externo)
    $usuarioRepo = new UsuarioRepository();
    $authService = new AuthService($usuarioRepo);
    $authCtrl    = new AuthController($authService);
    $authMw      = new AuthMiddleware($authService);

    // Healthcheck
    $app->get('/api/health', function ($req, $res) {
        return Response::ok($res, ['status' => 'up', 'ts' => date('c')], 'API operativa.');
    });

    // ── Autenticación ──
    $app->post('/api/auth/login', [$authCtrl, 'login']);
    $app->get('/api/auth/me',     [$authCtrl, 'me'])->add($authMw);

    /*
     * Plantilla para FASES SIGUIENTES (ejemplo de ruta protegida + RBAC):
     *
     * use App\Middleware\RbacMiddleware;
     * $app->get('/api/nt', [$ntCtrl, 'listar'])
     *     ->add(new RbacMiddleware($usuarioRepo, 'nt_cv', 'ver'))
     *     ->add($authMw);   // el orden importa: Auth se ejecuta primero
     */
};
