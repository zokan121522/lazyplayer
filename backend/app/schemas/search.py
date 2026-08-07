"""Pydantic schemas for catalog search."""

from __future__ import annotations

from pydantic import BaseModel

from app.schemas.movie import MovieOut
from app.schemas.series import SeriesOut


class SearchOut(BaseModel):
    """Combined catalog search results."""

    movies: list[MovieOut] = []
    series: list[SeriesOut] = []
