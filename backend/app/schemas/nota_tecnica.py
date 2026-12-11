"""Esquemas Pydantic para NT-RCCVM."""
from pydantic import BaseModel


class FiltrosPoblacion(BaseModel):
    cod: str | None = None            # código de habilitación
    depto: str | None = None
    mun: str | None = None
    regimen: str | None = None
    modalidad_pago: str | None = None  # 'Cápita' | 'PGP' (filtro por ModalidadPago)
    zona: str | None = None            # 'RURAL' (R1, R2) | 'URBANA' (U1, U2) | vacío = todas
    id_carga: int | None = None
    identificacion: str | None = None


class PreviewIn(BaseModel):
    filtros: FiltrosPoblacion
    periodo_meses: int = 12


class ServicioEdit(BaseModel):
    id_catalogo: int
    poblacion: int | None = None
    tarifa: int | None = None


class GenerarIn(BaseModel):
    filtros: FiltrosPoblacion
    periodo_meses: int = 12
    modalidad_pago: str | None = None
    # Valores ajustados por el usuario en el formulario (opcionales)
    servicios: list[ServicioEdit] = []
    # Sin «medicamentos»: la población (Base de Medicamentos) y el costo unitario (catálogo) no se
    # reciben del navegador; si llegan, se ignoran


class ActualizarIn(BaseModel):
    confirmar: bool = False
