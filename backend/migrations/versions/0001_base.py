"""Línea base: el esquema que dejan los scripts database/01 … 28.

No cambia nada. Sirve para que Alembic tome el control a partir del esquema actual:
  · Base EXISTENTE (desarrollo o la copiada a Render):  alembic stamp 0001_base
  · Base NUEVA: ejecutar primero database/01_schema.sql … 28_plantilla_prestador.sql (en orden;
    04 y 08 son de reinicio de datos: NO se ejecutan) y luego  alembic stamp 0001_base
Desde aquí, los cambios de esquema van como revisiones de Alembic (no más scripts sueltos).

Revision ID: 0001_base
Revises:
Create Date: 2026-11-28
"""

revision = "0001_base"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
