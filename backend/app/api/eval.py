from __future__ import annotations

import secrets
import uuid

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.geo import resolve_city_centroid
from app.core.security import create_access_token, hash_password
from app.db.models import User
from app.db.session import get_db
from app.schemas.auth import EvalTokenRequest, TokenResponse

router = APIRouter(prefix="/api/eval", tags=["eval"])


@router.post("/token", response_model=TokenResponse)
async def create_eval_token(
    payload: EvalTokenRequest | None = None,
    db: AsyncSession = Depends(get_db),
) -> TokenResponse:
    req = payload or EvalTokenRequest()

    # Safe defaults: omitted diet -> 'veg', omitted allergens -> []
    diet = req.diet if req.diet is not None else "veg"
    allergens = req.allergens if req.allergens is not None else []
    city_name, lat, lng = resolve_city_centroid(req.city)
    address = f"{city_name} City Center (Default)"

    user = User(
        email=f"eval-{uuid.uuid4()}@twiggy.local",
        password_hash=hash_password(secrets.token_urlsafe(32)),
        full_name=f"Eval User ({city_name})",
        city=city_name,
        address=address,
        lat=lat,
        lng=lng,
        diet=diet,
        allergens=allergens,
        default_budget=req.budget,
        is_eval_user=True,
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)

    ttl_seconds = settings.eval_token_ttl_days * 24 * 60 * 60
    token = create_access_token(user.id, ttl_seconds=ttl_seconds)
    return TokenResponse(token=token)
