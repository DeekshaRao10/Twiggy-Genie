from pathlib import Path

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
    MCP_ALLOWED_HOSTS: str = "localhost:*,127.0.0.1:*,[::1]:*"

    model_config = SettingsConfigDict(
        env_file=ROOT_ENV_FILE,
        extra="ignore"
    )


settings = Settings()