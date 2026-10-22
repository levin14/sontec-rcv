"""Conexión y sesión de SQLAlchemy contra la BD PostgreSQL EXISTENTE.

Importante: aquí NO se crean tablas. Los modelos solo MAPEAN las tablas
que ya existen. Base se usa como declarative base para el mapeo.
"""
from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker

from app.core.config import settings

# echo=False en producción; pool_pre_ping evita conexiones muertas.
engine = create_engine(settings.database_url, pool_pre_ping=True, future=True)

SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)

# Base declarativa para los modelos (solo mapeo, sin create_all)
Base = declarative_base()


def get_db():
    """Dependencia FastAPI: entrega una sesión y la cierra al terminar."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
