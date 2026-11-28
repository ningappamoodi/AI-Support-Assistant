"""Application configuration loaded from environment variables."""

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

_REPO_ROOT = Path(__file__).resolve().parents[2]
_DEFAULT_DATA_DIR = (
    str(_REPO_ROOT / "data" / "sample_docs")
    if (_REPO_ROOT / "data").exists()
    else "data/sample_docs"
)


class Settings(BaseSettings):
    """Application settings for the AI Support Assistant."""

    app_name: str = "AI Support Assistant"
    app_env: str = "development"
    debug: bool = True
    log_level: str = "INFO"

    cors_origins: list[str] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:3000",
    ]

    llm_provider: str = "openai"
    llm_model: str = "gpt-4o-mini"
    embedding_model: str = "text-embedding-3-small"
    openai_api_key: str = ""

    chunk_size: int = 500
    chunk_overlap: int = 50
    top_k: int = 5

    data_dir: str = _DEFAULT_DATA_DIR

    # Document ingestion settings
    max_upload_size_bytes: int = 10 * 1024 * 1024  # 10 MB
    upload_read_chunk_size: int = 64 * 1024  # 64 KB
    allowed_extensions: tuple[str, ...] = (".pdf", ".txt")
    allowed_content_types: tuple[str, ...] = (
        "application/pdf",
        "text/plain",
        "application/octet-stream",
    )

    model_config = SettingsConfigDict(
        env_file=("../.env", ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )


@lru_cache
def get_settings() -> Settings:
    """Return a cached Settings instance."""
    return Settings()


settings = get_settings()
