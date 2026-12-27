"""The "Mis webs" bookmarks."""

from __future__ import annotations

import base64

import pytest


def test_add_list_and_delete(client, auth_headers) -> None:
    assert client.get("/api/weblinks", headers=auth_headers).json() == []
    created = client.post(
        "/api/weblinks",
        json={"name": " Archivo ", "url": "https://archive.org/details/movies"},
        headers=auth_headers,
    )
    assert created.status_code == 201
    [link] = client.get("/api/weblinks", headers=auth_headers).json()
    assert (link["name"], link["url"]) == ("Archivo", "https://archive.org/details/movies")
    assert client.delete(f"/api/weblinks/{link['id']}", headers=auth_headers).status_code == 204
    assert client.get("/api/weblinks", headers=auth_headers).json() == []


@pytest.mark.parametrize(
    "body",
    [
        {"name": "x", "url": "javascript:alert(1)"},
        {"name": "x", "url": "data:text/html,hola"},
        {"name": "x", "url": "archive.org"},
        {"name": "x", "url": "https://archive .org"},
        {"name": "   ", "url": "https://archive.org"},
    ],
)
def test_rejects_unsafe_or_incomplete_links(client, auth_headers, body) -> None:
    assert client.post("/api/weblinks", json=body, headers=auth_headers).status_code == 422


JPEG = "data:image/jpeg;base64," + base64.b64encode(b"\xff\xd8\xff\xe0 una captura").decode()


def test_put_a_screenshot_on_a_link(client, auth_headers) -> None:
    link = client.post(
        "/api/weblinks", json={"name": "a", "url": "https://a.org"}, headers=auth_headers
    ).json()
    assert link["thumbnail"] is None
    url = f"/api/weblinks/{link['id']}/thumbnail"

    assert client.put(url, json={"image": JPEG}, headers=auth_headers).json()["thumbnail"] == JPEG
    assert client.get("/api/weblinks", headers=auth_headers).json()[0]["thumbnail"] == JPEG


@pytest.mark.parametrize(
    "image",
    [
        "https://a.org/foto.jpg",
        "data:text/html;base64,PGI+",
        "data:image/jpeg;base64," + base64.b64encode(b"<svg>").decode(),
        "data:image/jpeg;base64,no-es-base64!!",
        "data:image/jpeg;base64," + "A" * 400_000,
    ],
)
def test_only_small_jpegs_are_stored(client, auth_headers, image) -> None:
    link = client.post(
        "/api/weblinks", json={"name": "a", "url": "https://a.org"}, headers=auth_headers
    ).json()
    url = f"/api/weblinks/{link['id']}/thumbnail"

    assert client.put(url, json={"image": image}, headers=auth_headers).status_code == 422


def test_requires_authentication(client) -> None:
    assert client.put("/api/weblinks/1/thumbnail", json={"image": JPEG}).status_code == 401
    assert client.get("/api/weblinks").status_code == 401
    assert client.post("/api/weblinks", json={"name": "a", "url": "https://a.org"}).status_code == 401
    assert client.delete("/api/weblinks/1").status_code == 401
