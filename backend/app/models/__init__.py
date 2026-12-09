"""Importa todos los modelos para que SQLAlchemy registre el mapeo."""
from app.models.seguridad import Rol, Modulo, Permiso, Usuario            # noqa: F401
from app.models.prestador import Prestador                                 # noqa: F401
from app.models.nota_tecnica import (                                      # noqa: F401
    NotaTecnica, NtCvDatosBasicos, NtCvCursoVida, NtCvEstadios,
    NtCvServicioNt, NtCvMedicamentoNt, NtCvBaseSusceptible, NtConcertacion,
)
from app.models.catalogos import (                                         # noqa: F401
    CupsCatalogo, CumIumCatalogo, NtCvCatalogoServicio, NtCvCatalogoMedicamento,
)
from app.models.poblacion import BaseCarga, BasePobSusceptible, BasePobObjeto, BaseMedicamento  # noqa: F401
from app.models.auditoria import AuditoriaLog                              # noqa: F401
