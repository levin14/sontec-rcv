"""Índices: quita los duplicados y agrega los que usan los filtros frecuentes.

Hoy los datos son pocos (cientos de filas) y todo responde en milisegundos; estos índices son
para cuando la población crezca (decenas de miles de registros por departamento).

QUITAR (duplican a otro índice que ya cubre la misma búsqueda):
  · idx_prestadores_codhab  = prestadores_codigo_habilitacion_key (UNIQUE de la misma columna)
  · idx_ntbase_nt           ⊂ UNIQUE (id_nota_tecnica, identificacion)
  · idx_permisos_rol        ⊂ UNIQUE (id_rol, id_modulo)

AGREGAR:
  · Departamento / municipio NORMALIZADOS: los filtros comparan sin tildes ni mayúsculas con
    UPPER(TRANSLATE(TRIM(col), …)) (geo_catalogo.sql_norm). Un índice sobre la columna «cruda»
    no sirve para esa comparación; se crea sobre la MISMA expresión.
  · TRIM(cod_habilitacion): población por prestador (Nueva NT, Excel, conteos) compara con TRIM.
  · id_carga: el borrado en cascada de una carga y la consulta por carga lo necesitan (el índice
    compuesto existente empieza por cod_habilitacion y no sirve para esto).
  · nt_concertacion (id_nota_tecnica, fecha_accion): devoluciones, última devolución del listado
    de NT y línea de tiempo de Seguimiento (llave foránea sin índice).

Revision ID: 0005_indices
Revises: 0004_estados_nt
"""
from alembic import op

from app.services.geo_catalogo import sql_norm

revision = "0005_indices"
down_revision = "0004_estados_nt"
branch_labels = None
depends_on = None

DUPLICADOS = {
    "idx_prestadores_codhab": "CREATE INDEX idx_prestadores_codhab ON prestadores (codigo_habilitacion)",
    "idx_ntbase_nt": "CREATE INDEX idx_ntbase_nt ON nt_cv_base_susceptible (id_nota_tecnica)",
    "idx_permisos_rol": "CREATE INDEX idx_permisos_rol ON permisos (id_rol)",
}

NUEVOS = {
    # misma expresión que usan los repositorios (sql_norm) para que PostgreSQL use el índice
    "idx_pobsus_geo_norm": f"base_pob_suceptible (({sql_norm('departamento')}), ({sql_norm('municipio')}))",
    "idx_pobobj_geo_norm": f"base_pob_objeto (({sql_norm('departamento')}), ({sql_norm('municipio')}))",
    "idx_prestadores_geo_norm": f"prestadores (({sql_norm('departamento')}), ({sql_norm('municipio')}))",
    "idx_pobsus_codhab_trim": "base_pob_suceptible ((TRIM(cod_habilitacion)))",
    "idx_pobobj_codhab_trim": "base_pob_objeto ((TRIM(cod_habilitacion)))",
    "idx_pobsus_carga": "base_pob_suceptible (id_carga)",
    "idx_pobobj_carga": "base_pob_objeto (id_carga)",
    "idx_ntconc_nt_fecha": "nt_concertacion (id_nota_tecnica, fecha_accion)",
}


def upgrade() -> None:
    for nombre in DUPLICADOS:
        op.execute(f"DROP INDEX IF EXISTS {nombre}")
    for nombre, definicion in NUEVOS.items():
        op.execute(f"CREATE INDEX IF NOT EXISTS {nombre} ON {definicion}")


def downgrade() -> None:
    for nombre in NUEVOS:
        op.execute(f"DROP INDEX IF EXISTS {nombre}")
    for nombre, sql in DUPLICADOS.items():
        op.execute(sql.replace("CREATE INDEX", "CREATE INDEX IF NOT EXISTS"))
