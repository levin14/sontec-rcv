"""Entorno de Alembic para SONTEC.

La conexión sale de la MISMA configuración de la API (app.core.config → backend/.env o variables
de entorno DB_HOST, DB_NAME, DB_USER, DB_PASS…), así que alembic.ini no guarda credenciales.
Para migrar otra base (p. ej. la de Render) basta con definir esas variables antes del comando.

Las migraciones se escriben a mano (op.execute / op.alter_column): SONTEC no usa
autogenerate porque los modelos solo MAPEAN una base que ya existía (ver app/db/session.py).
"""
from logging.config import fileConfig

from alembic import context
from sqlalchemy import engine_from_config, pool

from app.core.config import settings

config = context.config
config.set_main_option("sqlalchemy.url", settings.database_url.replace("%", "%%"))

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = None


def run_migrations_offline() -> None:
    """Modo «--sql»: genera el SQL de las migraciones SIN conectarse ni ejecutar nada
    (útil para revisarlo antes de aplicarlo)."""
    context.configure(url=config.get_main_option("sqlalchemy.url"), target_metadata=target_metadata,
                      literal_binds=True, dialect_opts={"paramstyle": "named"})
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Aplica las migraciones contra la base configurada (cada una en su transacción)."""
    conectable = engine_from_config(config.get_section(config.config_ini_section, {}),
                                    prefix="sqlalchemy.", poolclass=pool.NullPool)
    with conectable.connect() as conexion:
        context.configure(connection=conexion, target_metadata=target_metadata, transaction_per_migration=True)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
