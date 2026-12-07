"""Tipo de población: «Comunidades indígenas» pasa a llamarse «Indígena».

Valores permitidos en las dos bases: "Indígena" y "No indígena" (los textos que cuenta la hoja NT_RCV de
la Plantilla 2027 V2). Se actualizan base_pob_suceptible.desc_tipo_poblacion, base_pob_objeto.tipo_poblacion
y nt_cv_base_susceptible.tipo_poblacion (sin distinguir mayúsculas, tildes ni espacios en los extremos).
Idempotente. Equivale a database/34_tipo_poblacion_indigena.sql.

Revision ID: 0014_tipo_poblacion_indigena
Revises: 0013_municipio_bogota
"""
from alembic import op

revision = "0014_tipo_poblacion_indigena"
down_revision = "0013_municipio_bogota"
branch_labels = None
depends_on = None

# (tabla, columna) que guardan el tipo de población
COLUMNAS = (("base_pob_suceptible", "desc_tipo_poblacion"),
            ("base_pob_objeto", "tipo_poblacion"),
            ("nt_cv_base_susceptible", "tipo_poblacion"))


def upgrade() -> None:
    for tabla, col in COLUMNAS:
        op.execute(f"UPDATE {tabla} SET {col} = 'Indígena' "
                   f"WHERE LOWER(TRIM(NORMALIZE({col}, NFC))) "
                   "IN ('comunidades indígenas', 'comunidades indigenas', 'indígena', 'indigena') "
                   f"AND {col} <> 'Indígena'")


def downgrade() -> None:
    for tabla, col in COLUMNAS:
        op.execute(f"UPDATE {tabla} SET {col} = 'Comunidades indígenas' WHERE {col} = 'Indígena'")
