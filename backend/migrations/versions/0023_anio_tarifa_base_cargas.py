"""Actualizar tarifas: base_cargas.anio_tarifa (año de las tarifas cargadas; referencia, no filtra las NT).

Columna SMALLINT nula (las demás cargas no la usan) con la restricción 2000–2100.
Idempotente. Equivale a database/49_anio_tarifa_base_cargas.sql.

Revision ID: 0023_anio_tarifa_base_cargas
Revises: 0022_base_cargas_tarifas
"""
from alembic import op

revision = "0023_anio_tarifa_base_cargas"
down_revision = "0022_base_cargas_tarifas"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE base_cargas ADD COLUMN IF NOT EXISTS anio_tarifa SMALLINT")
    op.execute("ALTER TABLE base_cargas DROP CONSTRAINT IF EXISTS ck_base_cargas_anio_tarifa")
    op.execute("ALTER TABLE base_cargas ADD CONSTRAINT ck_base_cargas_anio_tarifa "
               "CHECK (anio_tarifa IS NULL OR anio_tarifa BETWEEN 2000 AND 2100)")


def downgrade() -> None:
    op.execute("ALTER TABLE base_cargas DROP CONSTRAINT IF EXISTS ck_base_cargas_anio_tarifa")
    op.execute("ALTER TABLE base_cargas DROP COLUMN IF EXISTS anio_tarifa")
