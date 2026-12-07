"""Versión de Concertación separada de la de Proyección (eliminaciones LOCALES a Concertación).

Proyección y Concertación comparten las mismas filas de servicios y medicamentos de la NT. Para que
lo que Concertación quita NO toque la versión de Proyección:

  · nt_cv_servicios_nt / nt_cv_medicamentos_nt
      excluido_concertacion  BOOLEAN   — la fila se EXCLUYE en Concertación (no se borra)
      excluido_por / excluido_en       — quién y cuándo la excluyó (trazabilidad)
  · nt_cv_servicios_nt.tarifa_enviada  — tarifa con que la NT se ENVIÓ a concertación
  · nt_cv_datos_basicos.periodo_meses_enviado — período con que se envió

Reglas (app/services/concertacion_service.py):
  · Enviar a concertación → guarda tarifa_enviada y periodo_meses_enviado.
  · Excluir en Concertación → marca la fila; el valor de la NT se calcula sin las excluidas.
  · Devolver → quita TODAS las marcas y restaura tarifas y período enviados (564 → 564).
  · Asignar contrato → conserva las marcas: la versión contratada queda sin esas filas.

Idempotente (IF NOT EXISTS): se puede aplicar sola mientras 0004–0006 esperan aprobación.

Revision ID: 0007_version_concertacion
Revises: 0006_zona_horaria
"""
from alembic import op

revision = "0007_version_concertacion"
down_revision = "0006_zona_horaria"
branch_labels = None
depends_on = None

SQL_UPGRADE = """
ALTER TABLE nt_cv_servicios_nt
    ADD COLUMN IF NOT EXISTS excluido_concertacion BOOLEAN NOT NULL DEFAULT FALSE,
    ADD COLUMN IF NOT EXISTS excluido_por INT REFERENCES usuarios(id) ON DELETE SET NULL,
    ADD COLUMN IF NOT EXISTS excluido_en TIMESTAMP,
    ADD COLUMN IF NOT EXISTS tarifa_enviada INTEGER;
ALTER TABLE nt_cv_medicamentos_nt
    ADD COLUMN IF NOT EXISTS excluido_concertacion BOOLEAN NOT NULL DEFAULT FALSE,
    ADD COLUMN IF NOT EXISTS excluido_por INT REFERENCES usuarios(id) ON DELETE SET NULL,
    ADD COLUMN IF NOT EXISTS excluido_en TIMESTAMP;
ALTER TABLE nt_cv_datos_basicos
    ADD COLUMN IF NOT EXISTS periodo_meses_enviado SMALLINT;
"""

SQL_DOWNGRADE = """
ALTER TABLE nt_cv_datos_basicos DROP COLUMN IF EXISTS periodo_meses_enviado;
ALTER TABLE nt_cv_medicamentos_nt
    DROP COLUMN IF EXISTS excluido_en, DROP COLUMN IF EXISTS excluido_por,
    DROP COLUMN IF EXISTS excluido_concertacion;
ALTER TABLE nt_cv_servicios_nt
    DROP COLUMN IF EXISTS tarifa_enviada, DROP COLUMN IF EXISTS excluido_en,
    DROP COLUMN IF EXISTS excluido_por, DROP COLUMN IF EXISTS excluido_concertacion;
"""


def upgrade() -> None:
    op.execute(SQL_UPGRADE)


def downgrade() -> None:
    op.execute(SQL_DOWNGRADE)
