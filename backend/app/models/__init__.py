"""ORM models package.

Import all models here so Alembic autogenerate sees them.
"""

from app.models.favorite import UserFavorite
from app.models.movie import Movie
from app.models.series import Episode, Series
from app.models.settings import LibrarySettings
from app.models.user import User
from app.models.user_progress import UserProgress

__all__ = [
    "Episode",
    "LibrarySettings",
    "Movie",
    "Series",
    "User",
    "UserFavorite",
    "UserProgress",
]
