"""Shared pytest fixtures."""

from __future__ import annotations

from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.database import Base, get_db
from app.main import app


@pytest.fixture(autouse=True)
def _no_background_worker(monkeypatch: pytest.MonkeyPatch) -> None:
    """Never run the real background workers during tests (they'd use Postgres)."""
    from app import main

    monkeypatch.setattr(main, "start_worker", lambda: None)
    monkeypatch.setattr(main, "stop_worker", lambda: None)
    monkeypatch.setattr(main, "start_youtube_worker", lambda: None)
    monkeypatch.setattr(main, "stop_youtube_worker", lambda: None)
    monkeypatch.setattr(main, "start_conversion_worker", lambda: None)
    monkeypatch.setattr(main, "stop_conversion_worker", lambda: None)


@pytest.fixture()
def db_session() -> Generator[Session, None, None]:
    """In-memory SQLite session (JSON variant works on both engines)."""
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    # SQLite disables FK enforcement by default; enable it so ON DELETE
    # SET NULL (and other referential actions) behave like PostgreSQL.
    event.listen(
        engine,
        "connect",
        lambda dbapi_conn, _record: dbapi_conn.execute("PRAGMA foreign_keys=ON"),
    )
    Base.metadata.create_all(engine)
    session_factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    session = session_factory()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(engine)
        engine.dispose()


@pytest.fixture()
def client(db_session: Session) -> Generator[TestClient, None, None]:
    """FastAPI TestClient with the DB session overridden."""

    def override_get_db() -> Generator[Session, None, None]:
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture()
def auth_headers(client: TestClient) -> dict[str, str]:
    """Register a fresh user and return the Bearer auth headers."""
    resp = client.post(
        "/api/auth/register",
        json={"username": "tester", "password": "supersecret123"},
    )
    assert resp.status_code == 201, resp.text
    token = resp.json()["token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture()
def other_auth_headers(client: TestClient) -> dict[str, str]:
    """Register a second user (for per-user isolation checks)."""
    resp = client.post(
        "/api/auth/register",
        json={"username": "tester2", "password": "supersecret123"},
    )
    assert resp.status_code == 201, resp.text
    token = resp.json()["token"]
    return {"Authorization": f"Bearer {token}"}
