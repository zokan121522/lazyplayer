"""Shared FastAPI dependencies (DB session + authenticated user)."""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends, HTTPException, Query
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import decode_token
from app.models.user import User
from app.repositories import users as repo_users

DbSession = Annotated[Session, Depends(get_db)]

_bearer = HTTPBearer(auto_error=False)


def _resolve_user(db: Session, token: str | None) -> User:
    """Turn a raw JWT into a User, or raise 401."""
    if token is None:
        raise HTTPException(status_code=401, detail="Not authenticated")
    user_id = decode_token(token, get_settings().secret_key)
    if user_id is None:
        raise HTTPException(status_code=401, detail="Invalid or expired token")
    user = repo_users.get_by_id(db, user_id)
    if user is None:
        raise HTTPException(status_code=401, detail="User no longer exists")
    return user


def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
    db: DbSession,
) -> User:
    """Resolve the authenticated user from the Bearer token, or 401."""
    return _resolve_user(
        db, credentials.credentials if credentials is not None else None
    )


def get_stream_user(
    db: DbSession,
    credentials: Annotated[
        HTTPAuthorizationCredentials | None, Depends(_bearer)
    ] = None,
    token: Annotated[str | None, Query()] = None,
) -> User:
    """Resolve the user for streaming endpoints.

    The HTML ``<video>`` element cannot send Authorization headers, so the
    JWT may also be passed as a ``?token=`` query parameter (the de-facto
    standard for media + JWT). Falls back to the Bearer header when present.
    """
    raw = credentials.credentials if credentials is not None else None
    return _resolve_user(db, raw or token)


CurrentUser = Annotated[User, Depends(get_current_user)]
StreamUser = Annotated[User, Depends(get_stream_user)]
