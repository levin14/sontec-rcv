"""Configuración central: carga variables de entorno desde .env."""
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # Base de datos
    DB_HOST: str = "127.0.0.1"
    DB_PORT: int = 5432
    DB_NAME: str = "sontec_rcv"
    DB_USER: str = "postgres"
    DB_PASS: str = "postgres"

    # JWT
    JWT_SECRET: str = "dev-secret-cambiar"
    JWT_ALG: str = "HS256"
    JWT_EXPIRA_HORAS: int = 8

    # CORS
    CORS_ORIGIN: str = "http://localhost:5173"

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    @property
    def database_url(self) -> str:
        """URL de conexión SQLAlchemy a PostgreSQL."""
        return (
            f"postgresql+psycopg2://{self.DB_USER}:{self.DB_PASS}"
            f"@{self.DB_HOST}:{self.DB_PORT}/{self.DB_NAME}"
        )


settings = Settings()
