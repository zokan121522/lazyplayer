"""Movie catalog, streaming and progress endpoints."""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.streaming import stream_video
from app.repositories import movies as repo
from app.schemas.movie import MovieOut, ProgressUpdate

router = APIRouter(prefix="/movies", tags=["movies"])


@router.get("/continue-watching", response_model=list[MovieOut])
def continue_watching(db: Session = Depends(get_db)) -> list:
    """Movies in progress, for the 'Continue watching' row."""
    return repo.list_in_progress(db)


@router.get("", response_model=list[MovieOut])
def list_movies(db: Session = Depends(get_db)) -> list:
    """Full catalog, newest first."""
    return repo.list_movies(db)


@router.get("/{movie_id}", response_model=MovieOut)
def get_movie(movie_id: int, db: Session = Depends(get_db)):
    """Single movie by id."""
    movie = repo.get_by_id(db, movie_id)
    if movie is None:
        raise HTTPException(status_code=404, detail="Movie not found")
    return movie


@router.get("/{movie_id}/stream")
def stream_movie(movie_id: int, db: Session = Depends(get_db)):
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
    movie_id: int, body: ProgressUpdate, db: Session = Depends(get_db)
):
    """Persist watch progress (and optionally the media duration)."""
    movie = repo.get_by_id(db, movie_id)
    if movie is None:
        raise HTTPException(status_code=404, detail="Movie not found")
    fields: dict = {"progress_sec": body.progress_sec}
    if body.duration_sec is not None:
        fields["duration_sec"] = body.duration_sec
    return repo.update(db, movie, **fields)
