"""Movie catalog, streaming and per-user progress endpoints."""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, HTTPException, Response, status

from app.api.deps import CurrentUser, DbSession, StreamUser
from app.core.streaming import stream_video
from app.repositories import favorites as fav_repo
from app.repositories import movies as repo
from app.schemas.movie import MovieOut, ProgressUpdate, movie_payload

router = APIRouter(prefix="/movies", tags=["movies"])


@router.get("/continue-watching", response_model=list[MovieOut])
def continue_watching(db: DbSession, user: CurrentUser) -> list[dict]:
    """Movies in progress for the current user, for the 'Continue watching' row."""
    movies = repo.list_in_progress(db, user.id)
    progress = repo.get_progress_map(db, user.id, [m.id for m in movies])
    favs = fav_repo.favorite_movie_ids(db, user.id)
    return [
        movie_payload(m, progress.get(m.id, 0), m.id in favs) for m in movies
    ]


@router.get("", response_model=list[MovieOut])
def list_movies(db: DbSession, user: CurrentUser) -> list[dict]:
    """Full catalog, newest first, with the caller's watch progress."""
    movies = repo.list_movies(db)
    progress = repo.get_progress_map(db, user.id, [m.id for m in movies])
    favs = fav_repo.favorite_movie_ids(db, user.id)
    return [
        movie_payload(m, progress.get(m.id, 0), m.id in favs) for m in movies
    ]


@router.get("/{movie_id}", response_model=MovieOut)
def get_movie(movie_id: int, db: DbSession, user: CurrentUser) -> dict:
    """Single movie by id, with the caller's watch progress."""
    movie = repo.get_by_id(db, movie_id)
    if movie is None:
        raise HTTPException(status_code=404, detail="Movie not found")
    return movie_payload(
        movie,
        repo.get_progress(db, user.id, movie_id),
        fav_repo.is_movie_favorite(db, user.id, movie_id),
    )


@router.post("/{movie_id}/favorite", status_code=status.HTTP_204_NO_CONTENT)
def add_favorite(movie_id: int, db: DbSession, user: CurrentUser) -> Response:
    """Mark a movie as favorite for the caller."""
    if repo.get_by_id(db, movie_id) is None:
        raise HTTPException(status_code=404, detail="Movie not found")
    fav_repo.add_movie(db, user.id, movie_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/{movie_id}/favorite", status_code=status.HTTP_204_NO_CONTENT)
def remove_favorite(movie_id: int, db: DbSession, user: CurrentUser) -> Response:
    """Unmark a movie as favorite for the caller."""
    fav_repo.remove_movie(db, user.id, movie_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{movie_id}/stream")
def stream_movie(movie_id: int, db: DbSession, user: StreamUser):
    """Stream the movie file, honoring HTTP Range requests."""
    movie = repo.get_by_id(db, movie_id)
    if movie is None:
        raise HTTPException(status_code=404, detail="Movie not found")
    path = Path(movie.file_path)
    if not path.exists():
        raise HTTPException(status_code=404, detail="Media file missing")
    return stream_video(path)


@router.post("/{movie_id}/progress", response_model=MovieOut)
def save_progress(
    movie_id: int, body: ProgressUpdate, db: DbSession, user: CurrentUser
) -> dict:
    """Persist the caller's watch progress (and optionally media duration)."""
    movie = repo.get_by_id(db, movie_id)
    if movie is None:
        raise HTTPException(status_code=404, detail="Movie not found")
    repo.upsert_progress(db, user.id, movie_id, body.progress_sec, body.duration_sec)
    return movie_payload(
        movie,
        body.progress_sec,
        fav_repo.is_movie_favorite(db, user.id, movie_id),
    )
