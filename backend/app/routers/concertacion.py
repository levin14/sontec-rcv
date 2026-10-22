"""Endpoints del flujo de concertación y de revisión del prestador (IPS)."""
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


# ── Transiciones de estado (EPS) ──
@router.post("/notas/{id_nt}/enviar-concertacion",
             dependencies=[Depends(require_permiso("nt_cv", "editar"))])
def enviar_concertacion(id_nt: int, claims: dict = Depends(get_current_claims), db: Session = Depends(get_db)):
    return ok(ConcertacionService(db).enviar_a_concertacion(id_nt, int(claims["sub"])),
              "NT enviada a concertación.")


@router.post("/notas/{id_nt}/concertar",
             dependencies=[Depends(require_permiso("concertacion", "editar"))])
def concertar(id_nt: int, claims: dict = Depends(get_current_claims), db: Session = Depends(get_db)):
    return ok(ConcertacionService(db).concertar(id_nt, int(claims["sub"])), "NT concertada.")


@router.post("/notas/{id_nt}/contrato",
             dependencies=[Depends(require_permiso("concertacion", "crear"))])
def guardar_contrato(id_nt: int, body: ContratoIn,
                     claims: dict = Depends(get_current_claims), db: Session = Depends(get_db)):
    data = ConcertacionService(db).guardar_contrato(id_nt, body.numero_contrato, int(claims["sub"]))
    return ok(data, f"Contrato guardado; {data['poblacion_marcada']} registros asignados.")


@router.post("/notas/{id_nt}/enviar-ips",
             dependencies=[Depends(require_permiso("concertacion", "editar"))])
def enviar_ips(id_nt: int, claims: dict = Depends(get_current_claims), db: Session = Depends(get_db)):
    return ok(ConcertacionService(db).enviar_a_ips(id_nt, int(claims["sub"])), "NT enviada a la IPS.")


# ── Listado panel Concertación (EPS) ──
@router.get("/concertacion", dependencies=[Depends(require_permiso("concertacion", "ver"))])
def listar_concertacion(db: Session = Depends(get_db)):
    return ok(ConcertacionService(db).listar_concertacion(), "NTs en concertación.")


# ── Listado para el prestador (IPS): NTs enviadas a su institución ──
@router.get("/prestador/notas")
def listar_ips(claims: dict = Depends(get_current_claims), db: Session = Depends(get_db)):
    usuario = UsuarioRepository(db).por_id(int(claims["sub"]))
    if usuario is None or usuario.tipo_usuario != "IPS" or not usuario.id_prestador:
        raise ErrorNegocio("Solo disponible para usuarios IPS con prestador vinculado.", 403)
    # Código de habilitación del prestador del usuario
    from sqlalchemy import text
    cod = db.execute(text("SELECT codigo_habilitacion FROM prestadores WHERE id = :id"),
                     {"id": usuario.id_prestador}).scalar()
    return ok(ConcertacionService(db).listar_ips(cod), "NTs enviadas a su institución.")
