"""Modalidad de pago en la Población Objeto.

«Generar NT» filtra la Población Objeto con el mismo filtro de la Población Susceptible, incluida la
modalidad de pago (services/filtro_prestador.py). Agrega base_pob_objeto."ModalidadPago" ('Cápita' o
'PGP'), igual que en base_pob_suceptible y base_medicamentos. Los registros ya cargados quedan en NULL
hasta volver a cargar el Excel de Población Objeto.
Idempotente. Equivale a database/44_modalidad_pago_pob_objeto.sql.

Revision ID: 0020_modalidad_pago_pob_objeto
Revises: 0019_indice_base_medicamentos
"""
from alembic import op

revision = "0020_modalidad_pago_pob_objeto"
down_revision = "0019_indice_base_medicamentos"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute('ALTER TABLE base_pob_objeto ADD COLUMN IF NOT EXISTS "ModalidadPago" VARCHAR(20)')
    op.execute("""COMMENT ON COLUMN base_pob_objeto."ModalidadPago" IS
        'Modalidad de pago del registro (Cápita o PGP). Filtra la Población Objeto de la NT; NULL = cargado antes del script 44'""")


def downgrade() -> None:
    op.execute('ALTER TABLE base_pob_objeto DROP COLUMN IF EXISTS "ModalidadPago"')
