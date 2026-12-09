"""Índice para el cruce de la carga de Población Objeto contra Población Susceptible.

  · ix_pobsus_documento sobre base_pob_suceptible (UPPER(TRIM(identificacion)), UPPER(TRIM(tipo_id))):
    la carga de población objeto rechaza los usuarios que ya están en la población susceptible,
    comparando tipo de documento + identificación normalizados, en una sola consulta.
Solo crea un índice (no modifica datos). Idempotente. Equivale a database/39_indice_pob_susceptible_documento.sql.

Revision ID: 0016_indice_pobsus_documento
Revises: 0015_control_plantillas_nt
"""
from alembic import op

revision = "0016_indice_pobsus_documento"
down_revision = "0015_control_plantillas_nt"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE INDEX IF NOT EXISTS ix_pobsus_documento
            ON base_pob_suceptible ((UPPER(TRIM(identificacion))), (UPPER(TRIM(tipo_id))))
    """)


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ix_pobsus_documento")
