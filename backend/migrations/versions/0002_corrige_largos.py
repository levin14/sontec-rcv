"""Corrige columnas demasiado cortas que provocan errores 500.

1) prestadores.zona VARCHAR(5) → VARCHAR(20): «Urbano» (6 letras) no se podía guardar.
   Es lo que hacía database/13_prestador_zona.sql, que no quedó aplicado.
2) nt_cv_base_susceptible (foto de la población de cada NT): sus columnas eran más cortas que
   las de base_pob_suceptible, de donde se copian sin recortar. Un teléfono como
   «3122725752 3207267191» (21) hacía fallar «Generar NT». Se igualan a las de origen.

Ampliar un VARCHAR en PostgreSQL solo cambia el catálogo (no reescribe la tabla): es rápido y
no pierde datos.

Revision ID: 0002_corrige_largos
Revises: 0001_base
"""
from alembic import op

revision = "0002_corrige_largos"
down_revision = "0001_base"
branch_labels = None
depends_on = None

# (columna, largo nuevo, largo anterior) de nt_cv_base_susceptible
FOTO = [
    ("nombre1", 250, 150),              # recibe nombre_completo (250)
    ("telefono", 30, 20),
    ("nit", 20, 15),
    ("codigo_habilitacion", 25, 15),
    ("ips_primaria", 250, 150),         # recibe razon_social (250)
    ("departamento", 100, 80),
    ("municipio", 100, 80),
    ("direccion", 250, 120),
    ("regimen", 30, 20),
]


def upgrade() -> None:
    op.execute("ALTER TABLE prestadores ALTER COLUMN zona TYPE VARCHAR(20)")
    for col, nuevo, _ in FOTO:
        op.execute(f"ALTER TABLE nt_cv_base_susceptible ALTER COLUMN {col} TYPE VARCHAR({nuevo})")


def downgrade() -> None:
    # Fallará si ya hay datos más largos que el límite anterior (a propósito: no se recortan datos)
    op.execute("ALTER TABLE prestadores ALTER COLUMN zona TYPE VARCHAR(5)")
    for col, _, anterior in FOTO:
        op.execute(f"ALTER TABLE nt_cv_base_susceptible ALTER COLUMN {col} TYPE VARCHAR({anterior})")
