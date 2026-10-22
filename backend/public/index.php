<?php
declare(strict_types=1);

use Dotenv\Dotenv;
use Slim\Factory\AppFactory;
use App\Support\Response;
use Slim\Psr7\Response as SlimResponse;

require __DIR__ . '/../vendor/autoload.php';

// Variables de entorno
$dotenv = Dotenv::createImmutable(__DIR__ . '/..');
$dotenv->safeLoad();

$app = AppFactory::create();

// Parseo de JSON del body
$app->addBodyParsingMiddleware();

// ── CORS: permite que el frontend React consuma la API ──
$corsOrigin = $_ENV['CORS_ORIGIN'] ?? '*';
$app->add(function ($request, $handler) use ($corsOrigin) {
    // Respuesta a preflight OPTIONS
    if ($request->getMethod() === 'OPTIONS') {
        $response = new SlimResponse();
    } else {
        $response = $handler->handle($request);
    }
    return $response
        ->withHeader('Access-Control-Allow-Origin', $corsOrigin)
        ->withHeader('Access-Control-Allow-Headers', 'Content-Type, Authorization')
        ->withHeader('Access-Control-Allow-Methods', 'GET, POST, PUT, PATCH, DELETE, OPTIONS');
});

// ── Manejo de errores centralizado → respuesta JSON estándar ──
$errorMw = $app->addErrorMiddleware(
    filter_var($_ENV['APP_DEBUG'] ?? false, FILTER_VALIDATE_BOOL),
    true,
    true
);
$errorMw->setDefaultErrorHandler(function ($request, \Throwable $e) {
    $res = new SlimResponse();
    $code = $e instanceof \Slim\Exception\HttpException ? $e->getCode() : 500;
    if ($code < 400 || $code > 599) { $code = 500; }
    return Response::fail($res, $e->getMessage() ?: 'Error interno del servidor.', $code);
});

// Registro de rutas
(require __DIR__ . '/../src/Routes/api.php')($app);

$app->run();
