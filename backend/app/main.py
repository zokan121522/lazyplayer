from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.artwork import router as artwork_router
from app.api.auth import router as auth_router
from app.api.cast import router as cast_router
from app.api.episodes import router as episodes_router
from app.api.favorites import router as favorites_router
from app.api.health import router as health_router
from app.api.library import router as library_router
from app.api.movies import router as movies_router
from app.api.search import router as search_router
from app.api.series import router as series_router
from app.api.settings import router as settings_router
from app.api.trailers import router_movies as trailers_movies_router
from app.api.trailers import router_series as trailers_series_router
from app.api.youtube import router as youtube_router
from app.core.config import get_settings
from app.core.hls import start_warmup_worker, stop_warmup_worker
from app.services.converter import (
    start_conversion_worker,
    stop_conversion_worker,
)
from app.services.downloader import start_worker, stop_worker
from app.services.youtube_downloader import (
    start_youtube_worker,
    stop_youtube_worker,
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Schema is owned by Alembic migrations (run in the Docker entrypoint).
    start_worker()
    start_youtube_worker()
    start_warmup_worker()
    start_conversion_worker()
    try:
        yield
    finally:
        stop_worker()
        stop_youtube_worker()
        stop_warmup_worker()
        stop_conversion_worker()


settings = get_settings()

app = FastAPI(title=settings.app_name, version="0.2.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health_router, prefix="/api")
app.include_router(auth_router, prefix="/api")
app.include_router(movies_router, prefix="/api")
app.include_router(series_router, prefix="/api")
app.include_router(search_router, prefix="/api")
app.include_router(episodes_router, prefix="/api")
app.include_router(library_router, prefix="/api")
app.include_router(settings_router, prefix="/api")
app.include_router(favorites_router, prefix="/api")
app.include_router(artwork_router, prefix="/api")
app.include_router(trailers_movies_router, prefix="/api")
app.include_router(trailers_series_router, prefix="/api")
app.include_router(youtube_router, prefix="/api")
app.include_router(cast_router, prefix="/api")
