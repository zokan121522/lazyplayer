"""Changing your own password."""

from __future__ import annotations

import pytest

OLD = "supersecret123"
NEW = "otraclave456"


def _change(client, headers, current: str, new: str):
    body = {"current_password": current, "new_password": new}
    return client.post("/api/auth/password", json=body, headers=headers)


def _login(client, password: str) -> int:
    body = {"username": "tester", "password": password}
    return client.post("/api/auth/login", json=body).status_code


def test_changes_only_your_password(client, auth_headers, other_auth_headers) -> None:
    assert _change(client, auth_headers, OLD, NEW).status_code == 204
    assert (_login(client, OLD), _login(client, NEW)) == (401, 200)
    assert client.get("/api/auth/me", headers=other_auth_headers).status_code == 200


def test_wrong_current_password_changes_nothing(client, auth_headers) -> None:
    resp = _change(client, auth_headers, "no-es-esta", NEW)
    # Not 401: the web app would take that as an expired session.
    assert resp.status_code == 400
    assert resp.json()["detail"] == "La contraseña actual no es correcta"
    assert _login(client, OLD) == 200


@pytest.mark.parametrize("new", ["corta", "ñ" * 40])
def test_rejects_passwords_that_are_too_short_or_too_long(client, auth_headers, new) -> None:
    assert _change(client, auth_headers, OLD, new).status_code == 422
    assert _login(client, OLD) == 200


def test_requires_authentication(client) -> None:
    assert _change(client, {}, OLD, NEW).status_code == 401
