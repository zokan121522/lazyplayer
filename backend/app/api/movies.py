"""Movie catalog, streaming and progress endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.database import get_db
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


@router.post("/{movie_id}/progress", response_model=MovieOut)
def save_progress(
    movie_id: int, body: ProgressUpdate, db: Session = Depends(get_db)
):
    """Persist watch progress for a movie."""
    movie = repo.get_by_id(db, movie_id)
    if movie is None:
        raise HTTPException(status_code=404, detail="Movie not found")
    return repo.update(db, movie, progress_sec=body.progress_sec)
