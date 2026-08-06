"""Authentication endpoints (register, login, me)."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from app.api.deps import CurrentUser, DbSession
from app.core.config import get_settings
from app.core.security import create_access_token, hash_password, verify_password
from app.repositories import users as repo
from app.schemas.auth import AuthResponse, LoginRequest, RegisterRequest, UserOut

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register", response_model=AuthResponse, status_code=201)
def register(body: RegisterRequest, db: DbSession) -> AuthResponse:
    """Create an account and return a JWT for immediate use."""
    if repo.get_by_username(db, body.username) is not None:
        raise HTTPException(status_code=409, detail="Username already taken")
    user = repo.create(db, body.username, hash_password(body.password))
    token = create_access_token(user.id, get_settings().secret_key)
    return AuthResponse(token=token, user=user)


@router.post("/login", response_model=AuthResponse)
def login(body: LoginRequest, db: DbSession) -> AuthResponse:
    """Authenticate with username/password and return a JWT."""
    user = repo.get_by_username(db, body.username)
    if user is None or not verify_password(body.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid credentials")
    token = create_access_token(user.id, get_settings().secret_key)
    return AuthResponse(token=token, user=user)


@router.get("/me", response_model=UserOut)
def me(user: CurrentUser):
    """Return the authenticated user."""
    return user
