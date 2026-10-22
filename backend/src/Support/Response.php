<?php
declare(strict_types=1);

namespace App\Support;

use Psr\Http\Message\ResponseInterface;

/**
 * Estandariza TODAS las respuestas de la API con la estructura:
 *   { success, data, message, code }
 */
final class Response
{
    public static function ok(ResponseInterface $res, $data = null, string $message = '', int $code = 200): ResponseInterface
    {
        return self::emit($res, true, $data, $message, $code);
    }

    public static function fail(ResponseInterface $res, string $message, int $code = 400, $data = null): ResponseInterface
    {
        return self::emit($res, false, $data, $message, $code);
    }

    private static function emit(ResponseInterface $res, bool $success, $data, string $message, int $code): ResponseInterface
    {
        $payload = [
            'success' => $success,
            'data'    => $data,
            'message' => $message,
            'code'    => $code,
        ];
        $res->getBody()->write(json_encode($payload, JSON_UNESCAPED_UNICODE));
        return $res->withHeader('Content-Type', 'application/json; charset=utf-8')
                   ->withStatus($code);
    }
}
