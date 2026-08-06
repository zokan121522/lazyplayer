"""ORM models package.

Import all models here so Alembic autogenerate sees them.
"""

from app.models.movie import Movie

__all__ = ["Movie"]
