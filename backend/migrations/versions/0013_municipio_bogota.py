"""Municipio de Bogotá alineado con el catálogo único («BOGOTA D.C.», sin coma).

El catálogo de departamentos y municipios trae BOGOTA → «BOGOTA D.C.». La comparación normalizada
no quita la coma, así que «BOGOTA, D.C.» no coincidiría. Se unifica en prestadores y en las bases de
población. Idempotente. Equivale a database/33_municipio_bogota.sql.

Revision ID: 0013_municipio_bogota
Revises: 0012_tipo_poblacion_no_indigena
"""
from alembic import op

revision = "0013_municipio_bogota"
down_revision = "0012_tipo_poblacion_no_indigena"
branch_labels = None
depends_on = None

TABLAS = ("prestadores", "base_pob_suceptible", "base_pob_objeto")


def upgrade() -> None:
    for tabla in TABLAS:
        op.execute(f"UPDATE {tabla} SET municipio = 'BOGOTA D.C.' "
                   "WHERE UPPER(TRIM(municipio)) IN ('BOGOTA, D.C.', 'BOGOTÁ, D.C.', 'BOGOTÁ D.C.')")


def downgrade() -> None:
    # La escritura anterior no se restaura (era una variante del mismo municipio)
    pass
