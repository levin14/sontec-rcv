"""Tipo de población: «Otro grupo poblacional» pasa a llamarse «No indígena».

Valores permitidos: "Comunidades indígenas" y "No indígena" (el texto que cuenta la hoja NT_RCV de la
Plantilla 2027 V2). Se actualizan los registros con el texto anterior en base_pob_suceptible
(desc_tipo_poblacion), base_pob_objeto (tipo_poblacion) y nt_cv_base_susceptible (tipo_poblacion).
Los conteos de las NT (pob_otro_grupo) no cambian. No hay CHECK ni ENUM sobre estos campos.
Idempotente. Equivale a database/32_tipo_poblacion_no_indigena.sql.

Revision ID: 0012_tipo_poblacion_no_indigena
Revises: 0011_zona_todas
"""
from alembic import op

revision = "0012_tipo_poblacion_no_indigena"
down_revision = "0011_zona_todas"
branch_labels = None
depends_on = None

# (tabla, columna) que guardan el tipo de población en texto
COLUMNAS = [
    ("base_pob_suceptible", "desc_tipo_poblacion"),
    ("base_pob_objeto", "tipo_poblacion"),
    ("nt_cv_base_susceptible", "tipo_poblacion"),
]


def upgrade() -> None:
    for tabla, col in COLUMNAS:
        op.execute(f"UPDATE {tabla} SET {col} = 'No indígena' "
                   f"WHERE LOWER(TRIM({col})) = 'otro grupo poblacional'")


def downgrade() -> None:
    for tabla, col in COLUMNAS:
        op.execute(f"UPDATE {tabla} SET {col} = 'Otro grupo poblacional' WHERE {col} = 'No indígena'")
