"""TV genres come as ids in search results; they must never reach the screen."""

from app.core.tmdb import _genres


def test_tv_genre_ids_have_names() -> None:
    ids = [10759, 10762, 10763, 10764, 10765, 10766, 10767, 10768]

    names = _genres({"genre_ids": ids})

    assert not [n for n in names if n.isdigit()]
    assert names[4] == "Ciencia ficción y fantasía"
