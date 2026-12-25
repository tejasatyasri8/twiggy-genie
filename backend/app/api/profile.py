from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.geo import resolve_city_centroid
from app.core.security import get_current_user, parse_genie_headers
from app.db.models import User
from app.db.session import get_db
from app.schemas.auth import ProfileUpdateRequest, UserResponse
from app.schemas.preferences import PreferencesResponse
from app.services.cart_service import invalidate_unused_confirmations
from app.services.preference_service import get_user_preferences

router = APIRouter(prefix="/api/profile", tags=["profile"])


@router.patch("", response_model=UserResponse)
async def update_profile(
    payload: ProfileUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> UserResponse:
    safety_fields_changed = False

    if payload.full_name is not None:
        current_user.full_name = payload.full_name.strip()

    if payload.address is not None and payload.address.strip() != current_user.address:
        current_user.address = payload.address.strip()
        safety_fields_changed = True

    city_changed = False
    if payload.city is not None:
        new_city, default_lat, default_lng = resolve_city_centroid(payload.city)
        if new_city != current_user.city:
            current_user.city = new_city
            city_changed = True
            safety_fields_changed = True
            if payload.lat is None:
                current_user.lat = default_lat
            if payload.lng is None:
                current_user.lng = default_lng

    if payload.lat is not None:
        current_user.lat = payload.lat
    if payload.lng is not None:
        current_user.lng = payload.lng

    if payload.diet is not None and payload.diet != current_user.diet:
        current_user.diet = payload.diet
        safety_fields_changed = True

    if payload.allergens is not None and payload.allergens != list(current_user.allergens or []):
        current_user.allergens = payload.allergens
        safety_fields_changed = True

    if "default_budget" in payload.model_fields_set:
        current_user.default_budget = payload.default_budget

    # Safety invariant: invalidate all unused order confirmations on any safety/address/city change.
    if safety_fields_changed or city_changed:
        await invalidate_unused_confirmations(db, current_user.id)

    await db.commit()
    await db.refresh(current_user)
    return UserResponse.model_validate(current_user)


@router.get("/preferences", response_model=PreferencesResponse)
async def get_preferences(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> PreferencesResponse:
    genie_ctx = parse_genie_headers(request)
    return await get_user_preferences(
        db,
        current_user,
        session_diet=genie_ctx.session_diet,
        session_allergens=genie_ctx.session_allergens,
    )
