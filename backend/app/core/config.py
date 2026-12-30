from functools import lru_cache
from pathlib import Path
from typing import Annotated, List

from pydantic import field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    """Application settings loaded from environment variables and optional .env file."""

    model_config = SettingsConfigDict(
        env_file=str(REPO_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    APP_NAME: str = "PaperReady AI"
    APP_VERSION: str = "0.7.0"
    ANALYSIS_VERSION: str = "phase3-v1"
    COMPLIANCE_RULE_VERSION: str = "phase5-v1"
    APP_ENV: str = "development"
    DEBUG: bool = True
    LOG_LEVEL: str = "INFO"
    API_V1_PREFIX: str = "/api/v1"

    BACKEND_HOST: str = "127.0.0.1"
    BACKEND_PORT: int = 8000

    CORS_ORIGINS: Annotated[List[str], NoDecode] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ]

    DATABASE_URL: str = "postgresql+psycopg://postgres:postgres@localhost:5432/paperready_ai"
    DB_ECHO: bool = False
    DB_POOL_SIZE: int = 5
    DB_MAX_OVERFLOW: int = 10
    DB_POOL_TIMEOUT: int = 30

    STORAGE_ROOT: str = str(REPO_ROOT / "storage")
    MAX_UPLOAD_SIZE_MB: int = 25
    MAX_DOCX_UNCOMPRESSED_SIZE_MB: int = 100
    MAX_DOCX_ARCHIVE_FILES: int = 500

    CROSSREF_ENABLED: bool = True
    CROSSREF_BASE_URL: str = "https://api.crossref.org"
    CROSSREF_MAILTO: str | None = None
    CROSSREF_TIMEOUT_SECONDS: float = 6.0

    OPENALEX_ENABLED: bool = True
    OPENALEX_BASE_URL: str = "https://api.openalex.org"
    SEMANTIC_SCHOLAR_ENABLED: bool = True
    SEMANTIC_SCHOLAR_BASE_URL: str = "https://api.semanticscholar.org/graph/v1"
    SEMANTIC_SCHOLAR_API_KEY: str | None = None
    DOI_RESOLVER_ENABLED: bool = True
    DOI_RESOLVER_BASE_URL: str = "https://doi.org"
    REFERENCE_VERIFY_TIMEOUT_SECONDS: float = 6.0
    REFERENCE_VERIFY_MAX_RETRIES: int = 2
    REFERENCE_VERIFY_RATE_LIMIT_RPS: float = 5.0
    REFERENCE_VERIFY_CACHE_TTL_SECONDS: int = 86400

    CONFERENCE_FETCH_TIMEOUT_SECONDS: float = 10.0
    CONFERENCE_MAX_RESPONSE_BYTES: int = 2 * 1024 * 1024
    CONFERENCE_MAX_REDIRECTS: int = 3
    CONFERENCE_MAX_PAGES_PER_RUN: int = 6

    @field_validator("CORS_ORIGINS", mode="before")
    @classmethod
    def parse_cors_origins(cls, value: str | List[str]) -> List[str]:
        if isinstance(value, str):
            return [origin.strip() for origin in value.split(",") if origin.strip()]
        return value


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()


settings = get_settings()
