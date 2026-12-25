from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.geo import resolve_city_centroid
from app.core.security import (
    STANDARD_TOKEN_TTL_SECONDS,
    create_access_token,
    get_current_user,
    hash_password,
    verify_password,
)
from app.db.models import User
from app.db.session import get_db
from app.schemas.auth import AuthResponse, LoginRequest, SignupRequest, UserResponse

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/signup", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
async def signup(
    payload: SignupRequest,
    db: AsyncSession = Depends(get_db),
) -> AuthResponse:
    existing = await db.scalar(select(User).where(User.email == payload.email))
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        )

    city_name, default_lat, default_lng = resolve_city_centroid(payload.city)
    lat = payload.lat if payload.lat is not None else default_lat
    lng = payload.lng if payload.lng is not None else default_lng
    full_name = payload.full_name.strip() or payload.email.split("@", 1)[0].strip() or "Twiggy User"
    address = payload.address.strip() or f"{city_name} City Center (Default)"

    user = User(
        email=payload.email,
        password_hash=hash_password(payload.password),
        full_name=full_name,
        city=city_name,
        address=address,
        lat=lat,
        lng=lng,
        diet=payload.diet,
        allergens=payload.allergens,
        default_budget=payload.default_budget,
        is_eval_user=False,
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)

    token = create_access_token(user.id, ttl_seconds=STANDARD_TOKEN_TTL_SECONDS)
    return AuthResponse(token=token, user=UserResponse.model_validate(user))


@router.post("/login", response_model=AuthResponse)
async def login(
    payload: LoginRequest,
    db: AsyncSession = Depends(get_db),
) -> AuthResponse:
    user = await db.scalar(select(User).where(User.email == payload.email))
    if user is None or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    token = create_access_token(user.id, ttl_seconds=STANDARD_TOKEN_TTL_SECONDS)
    return AuthResponse(token=token, user=UserResponse.model_validate(user))


@router.get("/me", response_model=UserResponse)
async def get_me(
    current_user: User = Depends(get_current_user),
) -> UserResponse:
    return UserResponse.model_validate(current_user)
