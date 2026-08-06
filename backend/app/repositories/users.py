"""User account data access layer (SQLAlchemy)."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.user import User


def get_by_id(db: Session, user_id: int) -> User | None:
    """Return a user by primary key, or None."""
    return db.get(User, user_id)


def get_by_username(db: Session, username: str) -> User | None:
    """Return a user by username (case-sensitive), or None."""
    stmt = select(User).where(User.username == username)
    return db.scalar(stmt)


def create(db: Session, username: str, password_hash: str) -> User:
    """Persist a new user and return it."""
    user = User(username=username, password_hash=password_hash)
    db.add(user)
    db.commit()
    db.refresh(user)
    return user
