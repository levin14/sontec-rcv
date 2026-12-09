"""Esquemas Pydantic para NT-RCV."""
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


class MedicamentoEdit(BaseModel):
    id_catalogo: int
    poblacion: int | None = None
    costo_unitario: float | None = None      # con decimales, como la plantilla V2


class GenerarIn(BaseModel):
    filtros: FiltrosPoblacion
    periodo_meses: int = 12
    modalidad_pago: str | None = None
    # Valores ajustados por el usuario en el formulario (opcionales)
    servicios: list[ServicioEdit] = []
    medicamentos: list[MedicamentoEdit] = []


class ActualizarIn(BaseModel):
    confirmar: bool = False
