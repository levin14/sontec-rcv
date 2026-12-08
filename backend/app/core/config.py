"""Configuración central: carga variables de entorno desde .env."""
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

# Carpeta backend/ (las rutas relativas de .env se toman desde aquí, no desde donde se arranca)
BACKEND_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    # Base de datos
    DB_HOST: str = "127.0.0.1"
    DB_PORT: int = 5432
    DB_NAME: str = "sontec"
    DB_USER: str = "postgres"
    DB_PASS: str = "postgres"

    # JWT
    JWT_SECRET: str = "dev-secret-cambiar"
    JWT_ALG: str = "HS256"
    JWT_EXPIRA_HORAS: int = 8

    # CORS
    CORS_ORIGIN: str = "http://localhost:5173"

    # Carpeta de las plantillas Excel de NT cargadas en «Control plantillas». Debe estar FUERA de
    # Git (un git pull no la borra ni la pisa). Ruta absoluta o relativa a la carpeta backend/.
    PLANTILLAS_DIR: str = "storage/plantillas_nt"

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    @property
    def database_url(self) -> str:
        """URL de conexión SQLAlchemy a PostgreSQL."""
        return (
            f"postgresql+psycopg2://{self.DB_USER}:{self.DB_PASS}"
            f"@{self.DB_HOST}:{self.DB_PORT}/{self.DB_NAME}"
        )

    @property
    def plantillas_dir(self) -> Path:
        """Carpeta de plantillas como ruta absoluta (relativa → desde backend/)."""
        ruta = Path(self.PLANTILLAS_DIR).expanduser()
        return ruta if ruta.is_absolute() else BACKEND_DIR / ruta


settings = Settings()
