"""Estados de la NT: quita del CHECK los estados que ya no existen en el ciclo de vida.

El ciclo de vida (app/core/ciclo_nt.py) usa 6 estados: EN_CREACION, DEVUELTA, REVISION_PSS,
CONCERTADA, EN_EVALUACION y EVALUADA. El CHECK aún admite ENVIADO_IPS, LIQUIDADA y ANULADA
(heredados), que ningún código usa: una NT podría quedar en un estado que la aplicación no sabe
mostrar ni mover. Si alguna NT estuviera en esos estados, la migración se DETIENE sin cambiar nada.

Revision ID: 0003_estados_nt
Revises: 0002_corrige_largos
"""
from alembic import op

revision = "0003_estados_nt"
down_revision = "0002_corrige_largos"
branch_labels = None
depends_on = None

VIGENTES = ("EN_CREACION", "DEVUELTA", "REVISION_PSS", "CONCERTADA", "EN_EVALUACION", "EVALUADA")
OBSOLETOS = ("ENVIADO_IPS", "LIQUIDADA", "ANULADA")


def _lista(estados):
    return ", ".join(f"'{e}'" for e in estados)


def upgrade() -> None:
    op.execute(f"""
        DO $$ BEGIN
          IF EXISTS (SELECT 1 FROM notas_tecnicas WHERE estado IN ({_lista(OBSOLETOS)})) THEN
            RAISE EXCEPTION 'Hay NT en estados obsoletos ({", ".join(OBSOLETOS)}): revíselas antes de migrar.';
          END IF;
        END $$""")
    op.execute("ALTER TABLE notas_tecnicas DROP CONSTRAINT IF EXISTS notas_tecnicas_estado_check")
    op.execute(f"ALTER TABLE notas_tecnicas ADD CONSTRAINT notas_tecnicas_estado_check "
               f"CHECK (estado IN ({_lista(VIGENTES)}))")


def downgrade() -> None:
    op.execute("ALTER TABLE notas_tecnicas DROP CONSTRAINT IF EXISTS notas_tecnicas_estado_check")
    op.execute(f"ALTER TABLE notas_tecnicas ADD CONSTRAINT notas_tecnicas_estado_check "
               f"CHECK (estado IN ({_lista(VIGENTES + OBSOLETOS)}))")
