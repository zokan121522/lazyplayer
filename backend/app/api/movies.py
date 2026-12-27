"""Movie catalog, streaming and per-user progress endpoints."""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, HTTPException, Request, Response, status
from fastapi.responses import FileResponse

from app.api import library
from app.api.deps import CurrentUser, DbSession, StreamUser
from app.core import hls
from app.core.streaming import stream_video
from app.repositories import favorites as fav_repo
from app.repositories import movies as repo
from app.schemas.movie import MovieOut, ProgressUpdate, movie_payload
from app.services import converter, deletion

router = APIRouter(prefix="/movies", tags=["movies"])


def _or_http(action, db: DbSession, movie_id: int):
    """Run a deletion step for an existing movie, turning its errors into HTTP."""
    movie = repo.get_by_id(db, movie_id)
    if movie is None:
        raise HTTPException(status_code=404, detail="Movie not found")
    try:
        return action(db, movie)
    except deletion.DeletionError as exc:
        raise HTTPException(status_code=exc.status, detail=str(exc)) from exc


@router.get("/{movie_id}/deletion")
def deletion_preview(movie_id: int, db: DbSession, user: CurrentUser) -> dict:
    """What deleting this movie would free."""
    return _or_http(deletion.sizes, db, movie_id)


@router.delete("/{movie_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_movie(movie_id: int, db: DbSession, user: CurrentUser) -> Response:
    """Delete the movie and everything it owns. There is no undo."""
    # A running scan could write the ficha back while we remove it.
    if library._scan_lock.locked():
        raise HTTPException(status_code=409, detail="Hay un escaneo en marcha: prueba después")
    async with library._scan_lock:
        _or_http(deletion.delete_movie, db, movie_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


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


@router.get("/{movie_id}/stream/hls/index.m3u8")
def stream_movie_hls(
    movie_id: int,
    request: Request,
    db: DbSession,
    user: StreamUser,
):
    """HLS manifest for the movie (seekable playback of transcoded media).

    Returns 503 (with Retry-After) while the cache is being generated for the
    first time; the client polls until ready and falls back to the live
    transcode stream if generation takes too long.
    """
    movie = repo.get_by_id(db, movie_id)
    if movie is None:
        raise HTTPException(status_code=404, detail="Movie not found")
    path = Path(movie.file_path)
    if not path.exists():
        raise HTTPException(status_code=404, detail="Media file missing")
    manifest = hls.ensure_hls_manifest(path)
    if manifest is None:
        raise HTTPException(
            status_code=503,
            detail="HLS manifest is being generated",
            headers={"Retry-After": "3"},
        )
    token = request.query_params.get("token")
    body = hls.render_manifest(
        manifest, f"/api/movies/{movie_id}/stream/hls", token
    )
    return Response(
        content=body,
        media_type="application/vnd.apple.mpegurl",
        headers={"Cache-Control": "no-cache"},
    )


@router.get("/{movie_id}/stream/hls/{segment}")
def stream_movie_hls_segment(
    movie_id: int,
    segment: str,
    db: DbSession,
    user: StreamUser,
):
    """Serve one cached HLS segment/init file (supports HTTP Range)."""
    movie = repo.get_by_id(db, movie_id)
    if movie is None:
        raise HTTPException(status_code=404, detail="Movie not found")
    path = Path(movie.file_path)
    if not path.exists():
        raise HTTPException(status_code=404, detail="Media file missing")
    seg = hls.segment_path(path, segment)
    if seg is None or not seg.is_file():
        raise HTTPException(status_code=404, detail="Segment not found")
    return FileResponse(seg, media_type="video/mp4")


@router.post("/{movie_id}/convert")
def convert_movie(movie_id: int, db: DbSession, user: CurrentUser) -> dict:
    """Convert a movie to MP4 in the background.

    Destructive: the original file is deleted on success. The client must
    confirm before calling this endpoint.
    """
    movie = repo.get_by_id(db, movie_id)
    if movie is None:
        raise HTTPException(status_code=404, detail="Movie not found")
    path = Path(movie.file_path)
    if not path.exists():
        raise HTTPException(status_code=404, detail="Media file missing")
    if not converter.needs_conversion(path):
        raise HTTPException(status_code=400, detail="Movie is already MP4")
    queued = converter.enqueue_conversion(movie_id)
    return {
        "movie_id": movie_id,
        "queued": queued,
        "status": converter.conversion_status(movie_id),
        "progress": converter.conversion_progress(movie_id),
    }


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
