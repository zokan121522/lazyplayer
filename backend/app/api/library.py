"""Library management endpoints (scan)."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.services import metadata, scanner

router = APIRouter(prefix="/library", tags=["library"])


@router.post("/scan")
async def scan_library(db: Session = Depends(get_db)) -> dict:
    """Scan the media folder, enrich new files with TMDB, report counts."""
    paths = scanner.scan_library()
    created, updated = await metadata.scan_and_enrich(db, paths)
    return {"scanned": len(paths), "created": created, "updated": updated}
