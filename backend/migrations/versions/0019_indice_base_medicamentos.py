"""Índice para la POBLACION de medicamentos de la NT (Base de Medicamentos).

La POBLACION de cada medicamento de la NT = registros de base_medicamentos con su CUMS que coinciden
con la NT en código de habilitación, departamento, municipio y ModalidadPago (comparación normalizada,
geo_catalogo.sql_norm). Índice de expresiones con EXACTAMENTE esas expresiones.
Idempotente. Equivale a database/43_indice_base_medicamentos.sql.

Revision ID: 0019_indice_base_medicamentos
Revises: 0018_base_medicamentos
"""
from alembic import op

from app.services.geo_catalogo import sql_norm

revision = "0019_indice_base_medicamentos"
down_revision = "0018_base_medicamentos"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(f"""
        CREATE INDEX IF NOT EXISTS ix_basemed_cruce_nt
            ON base_medicamentos (
                (TRIM(cod_habilitacion)),
                ({sql_norm('departamento')}),
                ({sql_norm('municipio')}),
                ({sql_norm('"ModalidadPago"')})
            )""")


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ix_basemed_cruce_nt")
