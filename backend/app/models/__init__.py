"""ORM models package.

Import all models here so Alembic autogenerate sees them.
"""

from app.models.download_category import DownloadCategory
from app.models.favorite import UserFavorite
from app.models.movie import Movie
from app.models.series import Episode, Series
from app.models.settings import LibrarySettings
from app.models.user import User
from app.models.user_progress import UserProgress
from app.models.web_link import WebLink
from app.models.youtube_download import YoutubeDownload

__all__ = [
    "DownloadCategory",
    "Episode",
    "LibrarySettings",
    "Movie",
    "Series",
    "User",
    "UserFavorite",
    "UserProgress",
    "WebLink",
    "YoutubeDownload",
]
