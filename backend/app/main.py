"""Punto de entrada de la API FastAPI de SONTEC (Fase 1)."""
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.exceptions import RequestValidationError

from app.core.config import settings
from app.core.responses import fail, ErrorNegocio
import app.models  # noqa: F401  (registra el mapeo de todos los modelos)
from app.routers import (auth, health, poblacion, notas, nota_items,
                          concertacion, catalogos, dashboard, admin, evaluacion_nt, periodo_nt,
                          seguimiento_nt, nt_evaluadas, control_plantillas)

app = FastAPI(
    title="SONTEC API",
    description="API REST para la Nota Técnica NT-RCCVM (Riesgo Cerebro Cardiovascular).",
    version="1.12.0",
)

# ── CORS: permite que el frontend React consuma la API ──
app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.CORS_ORIGIN],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    # El frontend lee el nombre del archivo descargado (p. ej. la plantilla oficial de NT)
    expose_headers=["Content-Disposition", "X-Sin-Codigo-Dane"],   # nombre y aviso de las descargas Excel
)

# ── Middleware que garantiza cabeceras CORS incluso en errores 500 ──
# (FastAPI no adjunta CORS a los 500 no controlados; esto evita que el
#  navegador los reporte como "CORS error" y oculte el mensaje real.)
@app.middleware("http")
async def asegurar_cors_en_errores(request: Request, call_next):
    try:
        return await call_next(request)
    except Exception as exc:  # noqa: BLE001
        resp = fail(f"Error interno: {exc}", 500)
        origin = request.headers.get("origin")
        if origin and (settings.CORS_ORIGIN in ("*", origin)):
            resp.headers["Access-Control-Allow-Origin"] = origin
            resp.headers["Access-Control-Allow-Credentials"] = "true"
        return resp


# ── Manejo de errores centralizado → respuesta estándar ──
@app.exception_handler(ErrorNegocio)
async def _error_negocio(_: Request, exc: ErrorNegocio):
    return fail(exc.message, exc.code)


@app.exception_handler(RequestValidationError)
async def _error_validacion(_: Request, exc: RequestValidationError):
    return fail("Datos de entrada inválidos.", 422, data=exc.errors())


@app.exception_handler(Exception)
async def _error_general(_: Request, exc: Exception):
    return fail(f"Error interno: {exc}", 500)


# ── Rutas ──
app.include_router(health.router)
app.include_router(auth.router)
app.include_router(poblacion.router)
app.include_router(notas.router)
app.include_router(nota_items.router)
app.include_router(concertacion.router)
app.include_router(catalogos.router)
app.include_router(dashboard.router)
app.include_router(admin.router)
app.include_router(evaluacion_nt.router)   # Evaluación NT: realizar la evaluación (programado vs ejecutado RIPS)
app.include_router(nt_evaluadas.router)    # NT Evaluadas: consulta (solo lectura) de las NT ya evaluadas
app.include_router(periodo_nt.router)      # Fijar período NT (año del Código NT)
app.include_router(control_plantillas.router)  # Control plantillas (plantillas Excel de NT)
app.include_router(seguimiento_nt.router)  # Seguimiento NT (línea de tiempo del ciclo de vida)
