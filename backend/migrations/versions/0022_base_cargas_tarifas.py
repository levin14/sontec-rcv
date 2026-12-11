"""Actualizar tarifas: base_cargas admite tipo_base TARIFAS_CUPS y TARIFAS_CUMS.

Reemplaza la restricción base_cargas_tipo_base_check (PRESTADORES, POB_SUCEPTIBLE, POB_OBJETO,
MEDICAMENTOS) por una que admite también los dos tipos de «Actualizar tarifas» (Modificar Tecnologías).
Idempotente. Equivale a database/48_base_cargas_tarifas.sql.

Revision ID: 0022_base_cargas_tarifas
Revises: 0021_codigo_dane_prestadores
"""
from alembic import op

revision = "0022_base_cargas_tarifas"
down_revision = "0021_codigo_dane_prestadores"
branch_labels = None
depends_on = None

TIPOS_ANTES = "'PRESTADORES', 'POB_SUCEPTIBLE', 'POB_OBJETO', 'MEDICAMENTOS'"
TIPOS_AHORA = TIPOS_ANTES + ", 'TARIFAS_CUPS', 'TARIFAS_CUMS'"


def _restriccion(tipos: str) -> None:
    op.execute("ALTER TABLE base_cargas DROP CONSTRAINT IF EXISTS base_cargas_tipo_base_check")
    op.execute(f"ALTER TABLE base_cargas ADD CONSTRAINT base_cargas_tipo_base_check CHECK (tipo_base IN ({tipos}))")


def upgrade() -> None:
    _restriccion(TIPOS_AHORA)


def downgrade() -> None:
    # Solo es posible si no hay cargas de tarifas registradas
    _restriccion(TIPOS_ANTES)
