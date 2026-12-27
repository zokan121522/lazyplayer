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
    #: The same folder as seen on the Mac; only used to show it in Settings.
    host_media_path: str = ""
    hls_cache_dir: str = "/media/.hls_cache"
    data_dir: str = "/data"
    #: Where YouTube downloads land. Defaults to the Docker volume (/data);
    #: override with YOUTUBE_DIR to keep videos on the SSD (e.g. /media/youtube).
    youtube_dir: str = "/data/youtube"
    #: qBittorrent Web API, only reachable inside the Docker network.
    qbittorrent_url: str = "http://qbittorrent:8080"
    lan_ip: str = ""
    #: Public port network players (Chromecast) must use to reach this
    #: backend. Docker Compose publishes the API on ${BACKEND_PORT:-8000}.
    cast_public_port: int = 8000
    cors_origins: list[str] = [
        "http://localhost:3000",
        "http://localhost:5173",
    ]


@lru_cache
def get_settings() -> Settings:
    """Return a cached Settings instance (fast, avoids re-parsing env)."""
    return Settings()
