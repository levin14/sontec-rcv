"""NT en Concertación («Concertación», REVISION_PSS) llevadas a la Plantilla_Nota_Tecnica_2027_V2.

La 0008 actualizó solo las NT editables en Proyección (En proyección / Devuelta). Las que ya
estaban en Concertación conservaban las tarifas anteriores (casi todas en $0) y el valor guardado
con la fórmula anterior, así que «Calcular» y el listado de Concertación no cuadraban.

Para cada NT en Concertación:
  · Servicios SIN ajuste de tarifa en Concertación (tarifa_enviada vacía o igual a la tarifa):
      tarifa = tarifa_enviada = VALOR UNITARIO del catálogo por CUPS (el de la V2).
      Al quedar tarifa_enviada = tarifa, un «Asignar tarifa» posterior se puede deshacer al devolver.
  · Servicios CON tarifa ajustada en Concertación («Asignar tarifa»): se respetan (no se tocan).
  · Se recalculan costos y totales con la función ÚNICA (O = N × L; sin las filas excluidas).
  · Queda en auditoria_log (RECALCULO_V2) el valor antes y después de cada NT.
No cambia: período, exclusiones, población, medicamentos, estado ni la versión enviada guardada
(snapshot_enviado, histórico de lo que se envió).

Idempotente: una segunda ejecución no cambia tarifas y deja los mismos totales.
El recálculo usa app.services.calculo_servicio (no se repite la fórmula en SQL); en modo «--sql»
(sin conexión) no hace nada.

Revision ID: 0009_nt_concertacion_v2
Revises: 0008_nt_plantilla_v2
"""
from alembic import context, op
from sqlalchemy import text

revision = "0009_nt_concertacion_v2"
down_revision = "0008_nt_plantilla_v2"
branch_labels = None
depends_on = None

ESTADOS_CONCERTACION = ("REVISION_PSS",)      # app.core.ciclo_nt.EDITABLE_EN[CONCERTACION]


def recalcular(conexion) -> dict:
    """Aplica las tarifas del catálogo y recalcula las NT en Concertación.
    Devuelve {id_nt: {"antes": valor, "despues": valor, "tarifas": filas actualizadas}}."""
    from sqlalchemy.orm import Session

    from app.repositories.nota_items_repository import NotaItemsRepository
    from app.services import auditoria_service

    nts = conexion.execute(text("""
        SELECT id, codigo_nt, COALESCE(valor_total_servicios, 0) AS svc, COALESCE(valor_total_medicamentos, 0) AS med
          FROM notas_tecnicas WHERE estado = ANY(:e) ORDER BY id"""), {"e": list(ESTADOS_CONCERTACION)}).mappings().all()
    # Punto de guardado dentro de la transacción de quien llama (la migración, o la prueba): al
    # confirmar la sesión se libera el savepoint y los cambios quedan en esa transacción
    sesion = Session(bind=conexion, join_transaction_mode="create_savepoint")
    resultado = {}
    try:
        repo = NotaItemsRepository(sesion)
        for nt in nts:
            # Tarifa del catálogo por CUPS solo en filas SIN ajuste de Concertación
            tarifas = sesion.execute(text("""
                UPDATE nt_cv_servicios_nt s
                   SET tarifa = c.tarifa_referencia, tarifa_enviada = c.tarifa_referencia
                  FROM nt_cv_catalogo_servicios c
                 WHERE c.id = s.id_catalogo AND s.id_nota_tecnica = :id
                   AND (s.tarifa_enviada IS NULL OR s.tarifa_enviada = s.tarifa)
                   AND (s.tarifa IS DISTINCT FROM c.tarifa_referencia
                        OR s.tarifa_enviada IS DISTINCT FROM c.tarifa_referencia)"""), {"id": nt["id"]}).rowcount
            antes = int(nt["svc"]) + int(nt["med"])
            despues = repo.recalcular_totales(nt["id"])["valor_total"]
            if tarifas or antes != despues:
                auditoria_service.registrar(
                    sesion, None, "notas_tecnicas", nt["id"], "RECALCULO_V2",
                    antes={"valor_nota_tecnica": antes},
                    despues={"codigo_nt": nt["codigo_nt"], "valor_nota_tecnica": despues,
                             "tarifas_catalogo": tarifas, "migracion": revision})
            resultado[nt["id"]] = {"antes": antes, "despues": despues, "tarifas": tarifas}
        sesion.commit()
    finally:
        sesion.close()
    return resultado


def upgrade() -> None:
    if not context.is_offline_mode():
        recalcular(op.get_bind())


def downgrade() -> None:
    # Las tarifas y los valores anteriores no se restauran (quedan en auditoria_log: RECALCULO_V2)
    pass
