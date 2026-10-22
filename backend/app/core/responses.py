"""Respuestas estandarizadas { success, data, message, code } y
excepción de negocio para el manejo centralizado de errores."""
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


class ErrorNegocio(Exception):
    """Excepción controlada de negocio; se traduce a respuesta fail()."""
    def __init__(self, message: str, code: int = 400):
        self.message = message
        self.code = code
        super().__init__(message)
