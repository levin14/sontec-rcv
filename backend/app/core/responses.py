"""Respuestas estandarizadas { success, data, message, code } y
excepción de negocio para el manejo centralizado de errores."""
import json

from fastapi.responses import JSONResponse
from fastapi.encoders import jsonable_encoder


def ok(data=None, message: str = "", code: int = 200) -> JSONResponse:
    return JSONResponse(
        status_code=code,
        content={"success": True, "data": jsonable_encoder(data), "message": message, "code": code},
    )


def fail(message: str, code: int = 400, data=None) -> JSONResponse:
    return JSONResponse(
        status_code=code,
        content={"success": False, "data": jsonable_encoder(data), "message": message, "code": code},
    )


def linea_ndjson(data, message: str = "", success: bool = True, code: int = 200) -> str:
    """Una línea NDJSON con la respuesta estándar { success, data, message, code } (respuestas en
    streaming que informan el avance: Carga de Bases y Actualizar tarifas)."""
    return json.dumps({"success": success, "data": jsonable_encoder(data), "message": message, "code": code},
                      ensure_ascii=False) + "\n"


class ErrorNegocio(Exception):
    """Excepción controlada de negocio; se traduce a respuesta fail()."""
    def __init__(self, message: str, code: int = 400):
        self.message = message
        self.code = code
        super().__init__(message)
