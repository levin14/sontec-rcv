"""Zona horaria de la base: America/Bogota.

Las fechas se guardan con NOW() en columnas TIMESTAMP (sin zona). La base local ya usa
America/Bogota, pero una base nueva en la nube (Render) arranca en UTC: las fechas de creación,
devolución, contrato o evaluación quedarían 5 horas adelantadas y los «días transcurridos» de
Seguimiento podrían correrse un día. Se fija la zona horaria a nivel de base de datos.
(Afecta a las conexiones nuevas; en la base local no cambia nada.)

Revision ID: 0006_zona_horaria
Revises: 0005_indices
"""
from alembic import op

revision = "0006_zona_horaria"
down_revision = "0005_indices"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("DO $$ BEGIN EXECUTE format('ALTER DATABASE %I SET timezone = %L', "
               "current_database(), 'America/Bogota'); END $$")


def downgrade() -> None:
    op.execute("DO $$ BEGIN EXECUTE format('ALTER DATABASE %I RESET timezone', current_database()); END $$")
