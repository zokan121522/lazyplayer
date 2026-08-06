"""Tests for authentication (register, login, me, token enforcement)."""

from __future__ import annotations

from fastapi.testclient import TestClient


def test_register_returns_token(client: TestClient) -> None:
    resp = client.post(
        "/api/auth/register",
        json={"username": "alice", "password": "password123"},
    )

    assert resp.status_code == 201
    data = resp.json()
    assert data["token"]
    assert data["user"]["username"] == "alice"
    assert data["user"]["id"] > 0


def test_register_rejects_duplicate_username(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    resp = client.post(
        "/api/auth/register",
        json={"username": "tester", "password": "password123"},
    )

    assert resp.status_code == 409


def test_register_rejects_short_password(client: TestClient) -> None:
    resp = client.post(
        "/api/auth/register",
        json={"username": "bob", "password": "short"},
    )

    assert resp.status_code == 422


def test_login_returns_token(client: TestClient) -> None:
    client.post(
        "/api/auth/register",
        json={"username": "carol", "password": "password123"},
    )
    resp = client.post(
        "/api/auth/login",
        json={"username": "carol", "password": "password123"},
    )

    assert resp.status_code == 200
    data = resp.json()
    assert data["token"]
    assert data["user"]["username"] == "carol"


def test_login_rejects_wrong_password(client: TestClient) -> None:
    client.post(
        "/api/auth/register",
        json={"username": "dave", "password": "password123"},
    )
    resp = client.post(
        "/api/auth/login",
        json={"username": "dave", "password": "wrong-password"},
    )

    assert resp.status_code == 401


def test_login_rejects_unknown_user(client: TestClient) -> None:
    resp = client.post(
        "/api/auth/login",
        json={"username": "ghost", "password": "password123"},
    )

    assert resp.status_code == 401


def test_me_returns_authenticated_user(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    resp = client.get("/api/auth/me", headers=auth_headers)

    assert resp.status_code == 200
    assert resp.json()["username"] == "tester"


def test_me_requires_token(client: TestClient) -> None:
    resp = client.get("/api/auth/me")

    assert resp.status_code == 401


def test_protected_endpoints_require_token(client: TestClient) -> None:
    for path in ["/api/movies", "/api/series", "/api/settings"]:
        resp = client.get(path)
        assert resp.status_code == 401, path


def test_invalid_token_is_rejected(client: TestClient) -> None:
    resp = client.get(
        "/api/movies", headers={"Authorization": "Bearer not-a-real-token"}
    )

    assert resp.status_code == 401
