"""TMDB API client (httpx, async)."""

from __future__ import annotations

from datetime import date

import httpx

_GENRE_IDS: dict[int, str] = {
    28: "Acción",
    12: "Aventura",
    16: "Animación",
    35: "Comedia",
    80: "Crimen",
    99: "Documental",
    18: "Drama",
    10751: "Familia",
    14: "Fantasía",
    36: "Historia",
    27: "Terror",
    10402: "Música",
    9648: "Misterio",
    10749: "Romance",
    878: "Ciencia ficción",
    10770: "TV movie",
    53: "Suspense",
    10752: "Bélica",
    37: "Western",
    # TV only
    10759: "Acción y aventura",
    10762: "Infantil",
    10763: "Noticias",
    10764: "Reality",
    10765: "Ciencia ficción y fantasía",
    10766: "Telenovela",
    10767: "Entrevistas",
    10768: "Guerra y política",
}


class TMDbError(RuntimeError):
    """Raised when the TMDB API returns an error."""


class TMDbClient:
    """Thin async wrapper around the TMDB v3 API."""

    BASE_URL = "https://api.themoviedb.org/3"

    def __init__(self, api_key: str, base_url: str = BASE_URL) -> None:
        self._api_key = api_key
        self._base_url = base_url

    @property
    def configured(self) -> bool:
        """True when an API key is set, i.e. TMDB enrichment is usable."""
        return bool(self._api_key)

    async def search_movie(self, query: str, year: int | None = None) -> dict | None:
        """Search movies by title; return the best (first) result or None."""
        params: dict = {"query": query, "include_adult": False, "language": "es-ES"}
        if year:
            params["year"] = year
        results = await self._get("/search/movie", params)
        # Release names often carry a wrong year. A future one is part of the
        # title ("Blade Runner 2049"), and dropping it would pick another film.
        if not results and year and year <= date.today().year + 1:
            del params["year"]
            results = await self._get("/search/movie", params)
        if not results:
            return None
        return self._serialize(results[0])

    async def search_tv(self, query: str, year: int | None = None) -> dict | None:
        """Search TV shows by title; return the best (first) result or None."""
        params: dict = {"query": query, "include_adult": False, "language": "es-ES"}
        if year:
            params["first_air_date_year"] = year
        results = await self._get("/search/tv", params)
        if not results and year:
            del params["first_air_date_year"]
            results = await self._get("/search/tv", params)
        if not results:
            return None
        return self._serialize(results[0])

    async def movie_detail(self, tmdb_id: int) -> dict:
        """Fetch full details for a given TMDB movie id."""
        raw = await self._get(f"/movie/{tmdb_id}", {"language": "es-ES"})
        return self._serialize(raw)

    async def movie_videos(self, tmdb_id: int) -> str | None:
        """Return the YouTube trailer URL for a movie, or None."""
        return await self._trailer_url(f"/movie/{tmdb_id}/videos")

    async def tv_videos(self, tmdb_id: int) -> str | None:
        """Return the YouTube trailer URL for a TV show, or None."""
        return await self._trailer_url(f"/tv/{tmdb_id}/videos")

    async def _trailer_url(self, path: str) -> str | None:
        """Fetch videos for a media id and return the first YouTube trailer."""
        for params in ({"language": "es-ES"}, {}):  # Spanish first, then original
            for video in await self._get(path, params):
                if video.get("site") == "YouTube" and video.get("type") == "Trailer":
                    key = video.get("key")
                    if key:
                        return f"https://www.youtube.com/watch?v={key}"
        return None

    async def _get(self, path: str, params: dict | None = None) -> dict | list:
        """Perform a GET request; unwrap the ``results`` array when present."""
        url = f"{self._base_url}{path}"
        query = dict(params or {})
        query["api_key"] = self._api_key
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(url, params=query)
        resp.raise_for_status()
        data = resp.json()
        if isinstance(data, dict) and "results" in data:
            return data["results"]
        return data

    @staticmethod
    def _serialize(raw: dict) -> dict:
        """Map a TMDB payload to the normalized dict used by our catalog."""
        return {
            "tmdb_id": raw.get("id"),
            "title": raw.get("title") or raw.get("name"),
            "original_title": raw.get("original_title"),
            "overview": raw.get("overview"),
            "year": _extract_year(raw.get("release_date") or raw.get("first_air_date")),
            "poster_url": _image_url(raw.get("poster_path")),
            "backdrop_url": _image_url(raw.get("backdrop_path")),
            "genres": _genres(raw),
            "rating": raw.get("vote_average"),
        }


def _extract_year(release_date: str | None) -> int | None:
    if not release_date:
        return None
    try:
        return int(release_date[:4])
    except ValueError:
        return None


def _image_url(path: str | None) -> str | None:
    if not path:
        return None
    return f"https://image.tmdb.org/t/p/w500{path}"


def _genres(raw: dict) -> list[str]:
    """Genres come as names in detail responses or ids in search responses."""
    named = [g.get("name") for g in raw.get("genres", []) if g.get("name")]
    if named:
        return named
    return [_GENRE_IDS.get(gid, str(gid)) for gid in raw.get("genre_ids", [])]
