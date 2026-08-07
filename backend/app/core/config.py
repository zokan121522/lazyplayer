from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables / .env."""

    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore"
    )

    app_name: str = "LazyPlayer"
    database_url: str = (
        "postgresql+psycopg://lazyplayer:lazyplayer@localhost:5432/lazyplayer"
    )
    secret_key: str = "change-me-in-prod"
    tmdb_api_key: str = ""
    tmdb_base_url: str = "https://api.themoviedb.org/3"
    media_path: str = "/media"
    hls_cache_dir: str = "/media/.hls_cache"
    data_dir: str = "/data"
    cors_origins: list[str] = [
        "http://localhost:3000",
        "http://localhost:5173",
    ]


@lru_cache
def get_settings() -> Settings:
    """Return a cached Settings instance (fast, avoids re-parsing env)."""
    return Settings()
