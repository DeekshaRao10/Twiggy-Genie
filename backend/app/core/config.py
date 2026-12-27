from pathlib import Path

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


PROJECT_ROOT = Path(__file__).resolve().parents[3]
ROOT_ENV_FILE = PROJECT_ROOT / ".env"


class Settings(BaseSettings):
    APP_NAME: str = "Twiggy Genie"
    DEBUG: bool = False
    DATABASE_URL: str

    GEMINI_API_KEY: str
    GEMINI_MODEL: str = "gemini-helium"
    GEMINI_FALLBACK_MODEL: str = "gemini-2.5-flash"

    JWT_SECRET_KEY: str
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60
    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173"
    MCP_ALLOWED_HOSTS: str = "localhost:*,127.0.0.1:*,[::1]:*"
    MCP_SERVER_URL: str = "http://localhost:8000/mcp"
    MCP_REQUEST_TIMEOUT_SECONDS: float = 30.0
    ORDER_SIMULATOR_STEP_SECONDS: float = 5.0
    ORDER_SIMULATOR_POLL_SECONDS: float = 1.0

    @field_validator("DATABASE_URL", mode="before")
    @classmethod
    def normalize_database_url(cls, value: str) -> str:
        if not isinstance(value, str):
            return value
        trimmed = value.strip()
        if trimmed.startswith("postgres://"):
            return "postgresql+psycopg://" + trimmed[len("postgres://"):]
        if trimmed.startswith("postgresql://"):
            return "postgresql+psycopg://" + trimmed[len("postgresql://"):]
        return trimmed

    @property
    def cors_origins_list(self) -> list[str]:
        return [
            origin.strip().rstrip("/")
            for origin in self.CORS_ORIGINS.split(",")
            if origin.strip()
        ]

    model_config = SettingsConfigDict(
        env_file=ROOT_ENV_FILE,
        extra="ignore"
    )


settings = Settings()