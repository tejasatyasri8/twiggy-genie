from __future__ import annotations

import hmac
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.guardrails import normalize_allergens, normalize_diet
from app.db.models import User
from app.db.session import AsyncSessionLocal, get_db

ALGORITHM = "HS256"
STANDARD_TOKEN_TTL_SECONDS = 24 * 60 * 60
WWW_AUTHENTICATE_BEARER = {"WWW-Authenticate": "Bearer"}

_password_hasher = PasswordHasher()


@dataclass(frozen=True)
class GenieRequestContext:
    """Trusted internal context extracted from X-Genie-* headers after secret verification."""

    turn_id: str | None = None
    user_confirmed: bool = False
    session_diet: str | None = None
    session_allergens: list[str] = field(default_factory=list)
    is_genie_agent: bool = False


def hash_password(password: str) -> str:
    return _password_hasher.hash(password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    try:
        return _password_hasher.verify(hashed_password, plain_password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def create_access_token(
    user_id: uuid.UUID | str,
    ttl_seconds: int = STANDARD_TOKEN_TTL_SECONDS,
) -> str:
    now = datetime.now(timezone.utc)
    exp = now + timedelta(seconds=ttl_seconds)
    payload: dict[str, Any] = {
        "sub": str(user_id),
        "jti": str(uuid.uuid4()),
        "iat": int(now.timestamp()),
        "exp": int(exp.timestamp()),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm=ALGORITHM)


def decode_bearer_token(token: str) -> dict[str, Any]:
    """Decode and validate an HS256 JWT. Raises 401 on any failure."""
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret,
            algorithms=[ALGORITHM],
            options={"require": ["sub", "iat", "exp"]},
        )
    except jwt.PyJWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired bearer token.",
            headers=WWW_AUTHENTICATE_BEARER,
        ) from exc
    return payload


def extract_bearer_token(authorization_header: str | None) -> str:
    if not authorization_header:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing Authorization Bearer header.",
            headers=WWW_AUTHENTICATE_BEARER,
        )
    parts = authorization_header.strip().split()
    if len(parts) != 2 or parts[0].lower() != "bearer" or not parts[1]:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Malformed Authorization Bearer header.",
            headers=WWW_AUTHENTICATE_BEARER,
        )
    return parts[1]


async def authenticate_bearer_header(
    authorization_header: str | None,
    db: AsyncSession | None = None,
) -> User:
    """Validate Authorization Bearer header and return fresh User row from PostgreSQL."""
    token = extract_bearer_token(authorization_header)
    payload = decode_bearer_token(token)
    sub = payload.get("sub")
    try:
        user_id = uuid.UUID(str(sub))
    except (ValueError, TypeError) as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token subject.",
            headers=WWW_AUTHENTICATE_BEARER,
        ) from exc

    if db is not None:
        user = await db.get(User, user_id)
    else:
        async with AsyncSessionLocal() as session:
            user = await session.get(User, user_id)

    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authenticated user no longer exists.",
            headers=WWW_AUTHENTICATE_BEARER,
        )
    return user


async def get_current_user(
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> User:
    """FastAPI dependency verifying Bearer token and storing User on request.state.user."""
    user = await authenticate_bearer_header(
        request.headers.get("authorization"),
        db=db,
    )
    request.state.user = user
    return user


def _parse_bool_header(raw: str | None) -> bool:
    if not raw:
        return False
    return raw.strip().lower() in {"1", "true", "yes"}


def parse_genie_headers(request: Request | None) -> GenieRequestContext:
    """Verify X-Genie-Internal-Auth via constant-time compare before trusting X-Genie-* headers."""
    if request is None:
        return GenieRequestContext()

    provided = request.headers.get("x-genie-internal-auth")
    expected = settings.genie_internal_auth_secret
    if not provided or not expected:
        return GenieRequestContext()

    if not hmac.compare_digest(provided.encode("utf-8"), expected.encode("utf-8")):
        return GenieRequestContext()

    turn_id_raw = request.headers.get("x-genie-turn-id")
    turn_id = turn_id_raw.strip() if turn_id_raw and turn_id_raw.strip() else None

    user_confirmed = _parse_bool_header(request.headers.get("x-genie-user-confirmed"))

    session_diet: str | None = None
    raw_session_diet = request.headers.get("x-genie-session-diet")
    if raw_session_diet and raw_session_diet.strip():
        try:
            session_diet = normalize_diet(raw_session_diet)
        except ValueError:
            session_diet = None

    session_allergens: list[str] = []
    raw_session_allergens = request.headers.get("x-genie-session-allergens")
    if raw_session_allergens and raw_session_allergens.strip():
        parts = [p.strip() for p in raw_session_allergens.split(",") if p.strip()]
        session_allergens = normalize_allergens(parts)

    return GenieRequestContext(
        turn_id=turn_id,
        user_confirmed=user_confirmed,
        session_diet=session_diet,
        session_allergens=session_allergens,
        is_genie_agent=True,
    )
