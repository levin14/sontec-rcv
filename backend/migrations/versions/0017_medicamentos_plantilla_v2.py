"""Medicamentos con las columnas y fórmulas de la Plantilla Nota Tecnica 2027 V2.

  · nt_cv_catalogo_medicamentos: nueva columna codigo_atc (CODIGO ATC) y frecuencias / costo unitario
    de referencia en NUMERIC (la plantilla trae costos con decimales).
  · nt_cv_medicamentos_nt: frec_mensual_cache y costo_unitario en NUMERIC; la columna GENERADA
    costo_anual se recrea con la MISMA fórmula (población × frecuencia mensual × 12 × costo unitario)
    calculada en NUMERIC, sin el desborde de enteros de la anterior. No se pierden datos.
Idempotente. Equivale a database/40_medicamentos_plantilla_v2.sql.

Revision ID: 0017_medicamentos_plantilla_v2
Revises: 0016_indice_pobsus_documento
"""
from alembic import op

revision = "0017_medicamentos_plantilla_v2"
down_revision = "0016_indice_pobsus_documento"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE nt_cv_catalogo_medicamentos ADD COLUMN IF NOT EXISTS codigo_atc VARCHAR(10)")
    op.execute("""
        ALTER TABLE nt_cv_catalogo_medicamentos
            ALTER COLUMN frec_diaria               TYPE NUMERIC(10,4),
            ALTER COLUMN frec_mensual              TYPE NUMERIC(10,4),
            ALTER COLUMN costo_unitario_referencia TYPE NUMERIC(14,4)""")
    # costo_anual (GENERADA) depende de las columnas que cambian de tipo: se quita y se recrea
    op.execute("""
        DO $$
        BEGIN
            IF (SELECT data_type FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'nt_cv_medicamentos_nt'
                   AND column_name = 'costo_unitario') <> 'numeric' THEN
                ALTER TABLE nt_cv_medicamentos_nt DROP COLUMN IF EXISTS costo_anual;
                ALTER TABLE nt_cv_medicamentos_nt
                    ALTER COLUMN frec_mensual_cache TYPE NUMERIC(10,4),
                    ALTER COLUMN costo_unitario     TYPE NUMERIC(14,4);
            END IF;
        END $$""")
    op.execute("""
        ALTER TABLE nt_cv_medicamentos_nt ADD COLUMN IF NOT EXISTS costo_anual NUMERIC(20,4)
            GENERATED ALWAYS AS (poblacion::NUMERIC * frec_mensual_cache * 12 * costo_unitario) STORED""")


def downgrade() -> None:
    # Vuelve a los tipos enteros (los decimales se redondean) y a la columna generada anterior
    op.execute("ALTER TABLE nt_cv_medicamentos_nt DROP COLUMN IF EXISTS costo_anual")
    op.execute("""
        ALTER TABLE nt_cv_medicamentos_nt
            ALTER COLUMN frec_mensual_cache TYPE SMALLINT USING ROUND(frec_mensual_cache),
            ALTER COLUMN costo_unitario     TYPE INTEGER  USING ROUND(costo_unitario)""")
    op.execute("""
        ALTER TABLE nt_cv_medicamentos_nt ADD COLUMN costo_anual BIGINT
            GENERATED ALWAYS AS (poblacion * frec_mensual_cache * 12 * costo_unitario) STORED""")
    op.execute("""
        ALTER TABLE nt_cv_catalogo_medicamentos
            ALTER COLUMN frec_diaria               TYPE SMALLINT USING ROUND(frec_diaria),
            ALTER COLUMN frec_mensual              TYPE SMALLINT USING ROUND(frec_mensual),
            ALTER COLUMN costo_unitario_referencia TYPE INTEGER  USING ROUND(costo_unitario_referencia)""")
    op.execute("ALTER TABLE nt_cv_catalogo_medicamentos DROP COLUMN IF EXISTS codigo_atc")
