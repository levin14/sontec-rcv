"""DIRECCION en la población susceptible (plantilla_susceptible.xlsx).

La plantilla de cargue de población susceptible trae la columna DIRECCION a la derecha de
MUNICIPIO, igual que la de población objeto. base_pob_suceptible no la tenía:
  · direccion VARCHAR(250), opcional (mismo largo que base_pob_objeto.direccion).
La columna se agrega vacía (NULL): no afecta los datos existentes. Idempotente (IF NOT EXISTS).
Equivale a database/30_pob_susceptible_direccion.sql.

Revision ID: 0010_pob_susceptible_direccion
Revises: 0009_nt_concertacion_v2
"""
from alembic import op

revision = "0010_pob_susceptible_direccion"
down_revision = "0009_nt_concertacion_v2"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE base_pob_suceptible ADD COLUMN IF NOT EXISTS direccion VARCHAR(250)")
    op.execute("COMMENT ON COLUMN base_pob_suceptible.direccion IS 'Dirección de residencia (opcional)'")


def downgrade() -> None:
    op.execute("ALTER TABLE base_pob_suceptible DROP COLUMN IF EXISTS direccion")
