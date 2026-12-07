"""Zona del prestador: «AMBAS» pasa a llamarse «TODAS».

prestadores.zona guarda TODAS / RURAL / URBANA (services/zona.py). Los registros con AMBAS
(o AMBOS) se actualizan a TODAS; RURAL y URBANA no se tocan. No hay CHECK ni ENUM sobre la zona.
Idempotente. Equivale a database/31_zona_todas.sql.

Revision ID: 0011_zona_todas
Revises: 0010_pob_susceptible_direccion
"""
from alembic import op

revision = "0011_zona_todas"
down_revision = "0010_pob_susceptible_direccion"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("UPDATE prestadores SET zona = 'TODAS' WHERE UPPER(TRIM(zona)) IN ('AMBAS', 'AMBOS')")


def downgrade() -> None:
    op.execute("UPDATE prestadores SET zona = 'AMBAS' WHERE zona = 'TODAS'")
