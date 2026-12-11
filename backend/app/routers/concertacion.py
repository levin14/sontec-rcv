"""Endpoints del flujo de concertación y de revisión del prestador (IPS)."""
from datetime import date

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.core.deps import require_permiso, get_current_claims
from app.core.responses import ok
from app.core.responses import ErrorNegocio
from app.services.concertacion_service import ConcertacionService
from app.repositories.usuario_repository import UsuarioRepository

router = APIRouter(prefix="/api", tags=["Concertación"])


class ContratoIn(BaseModel):
    numero_contrato: str


class DevolverIn(BaseModel):
    observaciones: str


class AjustesConcertacionIn(BaseModel):
    periodo_meses: int                      # meses a contratar (1 a 12)
    fase_atencion: str | None = None
    # Exclusiones LOCALES a Concertación (no tocan la versión de Proyección; se restauran al devolver)
    excluir_servicios: list[int] = []
    excluir_medicamentos: list[int] = []
    restaurar_servicios: list[int] = []
    restaurar_medicamentos: list[int] = []


class AsignarContratoIn(BaseModel):
    numero_contrato: str | None = None
    # Vigencia del contrato (formato AAAA-MM-DD)
    fecha_inicio: date | None = None
    fecha_fin: date | None = None


# ── Transiciones de estado (EPS) ──
# Detalle de la NT para el modal de confirmación del envío (solo lectura)
# Detalle de la NT para los modales «Enviar a concertación» (Notas Técnicas RCV) y «Contrato»
# (Concertación): basta con ver nt_cv o concertacion.
@router.get("/notas/{id_nt}/resumen-envio",
            dependencies=[Depends(require_permiso("nt_cv", "ver", tambien=("concertacion",)))])
def resumen_envio(id_nt: int, db: Session = Depends(get_db)):
    return ok(ConcertacionService(db).resumen_envio(id_nt), "Resumen de la NT a enviar.")


@router.post("/notas/{id_nt}/enviar-concertacion",
             dependencies=[Depends(require_permiso("nt_cv", "editar"))])
def enviar_concertacion(id_nt: int, claims: dict = Depends(get_current_claims), db: Session = Depends(get_db)):
    return ok(ConcertacionService(db).enviar_a_concertacion(id_nt, int(claims["sub"])),
              "NT enviada a Concertación.")


# (Se eliminó POST /notas/{id}/concertar: la NT queda «Concertada» solo al asignar el contrato.)

@router.post("/notas/{id_nt}/contrato",
             dependencies=[Depends(require_permiso("concertacion", "crear"))])
def guardar_contrato(id_nt: int, body: ContratoIn,
                     claims: dict = Depends(get_current_claims), db: Session = Depends(get_db)):
    data = ConcertacionService(db).guardar_contrato(id_nt, body.numero_contrato, int(claims["sub"]))
    return ok(data, f"Contrato guardado; {data['poblacion_marcada']} registros asignados.")


# (Se eliminó POST /notas/{id}/enviar-ips: flujo IPS anterior; la NT «Concertada» pasa a Evaluación NT.)


# ── Ajustes de Contrataciones sobre la NT (vista de la NT en Concertación) ──
@router.put("/notas/{id_nt}/ajustes-concertacion",
            dependencies=[Depends(require_permiso("concertacion", "editar"))])
def guardar_ajustes(id_nt: int, body: AjustesConcertacionIn,
                    claims: dict = Depends(get_current_claims), db: Session = Depends(get_db)):
    data = ConcertacionService(db).guardar_ajustes(
        id_nt, body.periodo_meses, body.fase_atencion, int(claims["sub"]),
        excluir={"svc": body.excluir_servicios, "med": body.excluir_medicamentos},
        restaurar={"svc": body.restaurar_servicios, "med": body.restaurar_medicamentos})
    return ok(data, f"Ajustes de la NT {data['codigo_nt']} guardados.")


# ── Acciones de la bandeja de Concertación ──
@router.post("/notas/{id_nt}/devolver",
             dependencies=[Depends(require_permiso("concertacion", "editar"))])
def devolver(id_nt: int, body: DevolverIn,
             claims: dict = Depends(get_current_claims), db: Session = Depends(get_db)):
    return ok(ConcertacionService(db).devolver(id_nt, body.observaciones, int(claims["sub"])),
              "NT devuelta a Notas Técnicas.")


@router.post("/notas/{id_nt}/enviar-evaluacion",
             dependencies=[Depends(require_permiso("concertacion", "editar"))])
def enviar_evaluacion(id_nt: int, claims: dict = Depends(get_current_claims), db: Session = Depends(get_db)):
    """Ciclo ② → ③: la NT «Concertada» (con contrato) pasa a Evaluación NT (estado EN_EVALUACION)."""
    data = ConcertacionService(db).enviar_a_evaluacion(id_nt, int(claims["sub"]))
    return ok(data, f"NT {data['codigo_nt']} enviada a Evaluación NT.")


@router.post("/notas/{id_nt}/asignar-contrato",
             dependencies=[Depends(require_permiso("concertacion", "crear"))])
def asignar_contrato(id_nt: int, body: AsignarContratoIn,
                     claims: dict = Depends(get_current_claims), db: Session = Depends(get_db)):
    data = ConcertacionService(db).asignar_contrato(id_nt, body.numero_contrato, int(claims["sub"]),
                                                    body.fecha_inicio, body.fecha_fin)
    return ok(data, f"Contrato asignado; {data['poblacion_marcada']} registros marcados.")


# ── Bandeja de Concertación (EPS) con filtros ──
@router.get("/concertacion", dependencies=[Depends(require_permiso("concertacion", "ver"))])
def listar_concertacion(estado: str | None = None, desde: str | None = None,
                        hasta: str | None = None, codigo: str | None = None,
                        anio: int | None = None, depto: str | None = None,
                        mun: str | None = None, db: Session = Depends(get_db)):
    # estado: valor real de la lista canónica (REVISION_PSS, DEVUELTA, CONCERTADA…); vacío = todos
    # codigo: búsqueda parcial por código de NT (ej. "0002" → NT-RCCVM-20260002)
    # anio: año de la NT según su código (sin anio = todos los años)
    # depto / mun: departamento y municipio del prestador de la NT
    f = {"estado": estado, "desde": desde, "hasta": hasta, "codigo": codigo, "anio": anio,
         "depto": depto, "mun": mun}
    return ok(ConcertacionService(db).listar_concertacion(f), "Bandeja de concertación.")


# ── Listado para el prestador (IPS): NTs enviadas a su institución ──
@router.get("/prestador/notas", dependencies=[Depends(require_permiso("evaluacion", "ver"))])
def listar_ips(claims: dict = Depends(get_current_claims), db: Session = Depends(get_db)):
    usuario = UsuarioRepository(db).por_id(int(claims["sub"]))
    if usuario is None or usuario.tipo_usuario != "IPS" or not usuario.id_prestador:
        raise ErrorNegocio("Solo disponible para usuarios IPS con prestador vinculado.", 403)
    # Código de habilitación del prestador del usuario
    from sqlalchemy import text
    cod = db.execute(text("SELECT codigo_habilitacion FROM prestadores WHERE id = :id"),
                     {"id": usuario.id_prestador}).scalar()
    return ok(ConcertacionService(db).listar_ips(cod), "NTs enviadas a su institución.")
