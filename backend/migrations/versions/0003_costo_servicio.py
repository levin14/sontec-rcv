"""Costo de servicios con las fórmulas de la plantilla NT_RCV (función única calculo_servicio).

Antes: nt_cv_servicios_nt.costo_total era una columna GENERADA por la base
(población × frecuencia anual de 12 meses × tarifa), sin servicios habilitados ni período.
Ahora: es una columna normal que calcula la aplicación con app/services/calculo_servicio.py:
  frec_anual_cache  = H = PERIODO / meses del ciclo (ANUAL → 1)
  frec_mensual_cache = I = H / PERIODO
  costo_total        = N = TARIFA × CUMPLIMIENTO MENSUAL × SERVICIOS HABILITADOS (mensual)
y el valor de la NT = Σ N × PERIODO + medicamentos del período.

Datos existentes (decisión del usuario):
  · Las filas de servicios de TODAS las NT se recalculan con la fórmula nueva (columna N).
  · Los TOTALES (valor de servicios, medicamentos y valor de la NT) se recalculan SOLO en las NT
    editables (En proyección, Devuelta, Concertación). Las NT con contrato (Concertada, En
    evaluación, Evaluada) conservan sus valores.

Revision ID: 0003_costo_servicio
Revises: 0002_corrige_largos
"""
from alembic import op
from sqlalchemy import text
from sqlalchemy.orm import Session

revision = "0003_costo_servicio"
down_revision = "0002_corrige_largos"
branch_labels = None
depends_on = None

EDITABLES = ("EN_CREACION", "DEVUELTA", "REVISION_PSS")


def upgrade() -> None:
    from app.repositories.nota_items_repository import NotaItemsRepository

    # La columna deja de ser GENERADA (conserva sus valores actuales como columna normal)
    op.execute("ALTER TABLE nt_cv_servicios_nt ALTER COLUMN costo_total DROP EXPRESSION IF EXISTS")

    sesion = Session(bind=op.get_bind())
    repo = NotaItemsRepository(sesion)
    for id_nt, estado in sesion.execute(text("SELECT id, estado FROM notas_tecnicas ORDER BY id")).all():
        if estado in EDITABLES:
            repo.recalcular_totales(id_nt)        # filas + valor de la NT
        else:
            repo.recalcular_servicios(id_nt)      # solo filas; los totales del contrato no cambian
    sesion.flush()


def downgrade() -> None:
    # Vuelve a la columna GENERADA de antes con las frecuencias de referencia del catálogo (12 meses)
    op.execute("""UPDATE nt_cv_servicios_nt s SET frec_anual_cache = c.frec_anual, frec_mensual_cache = c.frec_mensual
                  FROM nt_cv_catalogo_servicios c WHERE c.id = s.id_catalogo""")
    op.execute("ALTER TABLE nt_cv_servicios_nt DROP COLUMN costo_total")
    op.execute("""ALTER TABLE nt_cv_servicios_nt ADD COLUMN costo_total BIGINT GENERATED ALWAYS AS
                  (ROUND(poblacion_esperada::numeric * frec_anual_cache * tarifa::numeric)) STORED""")
    # Totales de las NT editables con la regla anterior (anual × período / 12)
    op.execute(f"""
        UPDATE notas_tecnicas nt SET valor_total_servicios = x.svc
        FROM (SELECT id_nota_tecnica, COALESCE(SUM(costo_total), 0) AS svc FROM nt_cv_servicios_nt GROUP BY 1) x
        WHERE x.id_nota_tecnica = nt.id AND nt.estado IN {EDITABLES}""")
    op.execute(f"""
        UPDATE notas_tecnicas nt SET valor_total_medicamentos = COALESCE(
            (SELECT SUM(costo_anual) FROM nt_cv_medicamentos_nt m WHERE m.id_nota_tecnica = nt.id), 0)
        WHERE nt.estado IN {EDITABLES}""")
    op.execute(f"""
        UPDATE nt_cv_datos_basicos d SET valor_nota_tecnica =
            ROUND((nt.valor_total_servicios + nt.valor_total_medicamentos) * d.periodo_meses / 12.0)
        FROM notas_tecnicas nt WHERE nt.id = d.id_nota_tecnica AND nt.estado IN {EDITABLES}""")
