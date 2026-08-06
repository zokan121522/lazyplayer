"""Library settings endpoints (authenticated)."""

from __future__ import annotations

from fastapi import APIRouter

from app.api.deps import CurrentUser, DbSession
from app.repositories import settings as repo
from app.schemas.settings import SettingsOut, SettingsUpdate

router = APIRouter(prefix="/settings", tags=["settings"])


@router.get("", response_model=SettingsOut)
def get_settings(user: CurrentUser, db: DbSession) -> SettingsOut:
    """Return the library configuration (TMDB key never echoed)."""
    s = repo.get(db)
    return SettingsOut(
        movies_dir=s.movies_dir,
        series_dir=s.series_dir,
        language=s.language,
        tmdb_key_set=bool(s.tmdb_api_key),
    )


@router.put("", response_model=SettingsOut)
def update_settings(
    body: SettingsUpdate, user: CurrentUser, db: DbSession
) -> SettingsOut:
    """Update the library configuration. An empty TMDB key keeps the current one."""
    fields: dict = {
        "movies_dir": body.movies_dir,
        "series_dir": body.series_dir,
        "language": body.language,
    }
    if body.tmdb_api_key:
        fields["tmdb_api_key"] = body.tmdb_api_key
    s = repo.update(db, **fields)
    return SettingsOut(
        movies_dir=s.movies_dir,
        series_dir=s.series_dir,
        language=s.language,
        tmdb_key_set=bool(s.tmdb_api_key),
    )
