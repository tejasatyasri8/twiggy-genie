from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import get_current_user, parse_genie_headers
from app.db.models import User
from app.db.session import get_db
from app.schemas.restaurant import (
    MenuResponse,
    RestaurantSummaryDTO,
    SearchRestaurantsResponse,
)
from app.services.catalog_service import (
    get_menu,
    get_restaurant_detail,
    search_restaurants,
)

router = APIRouter(prefix="/api/restaurants", tags=["restaurants"])


@router.get("", response_model=SearchRestaurantsResponse)
async def list_restaurants(
    request: Request,
    city: str | None = Query(default=None),
    cuisine: str | None = Query(default=None),
    query: str | None = Query(default=None),
    veg_only: bool = Query(default=False),
    jain_only: bool = Query(default=False),
    exclude_allergens: list[str] | None = Query(default=None),
    min_spice: int | None = Query(default=None, ge=0, le=5),
    max_spice: int | None = Query(default=None, ge=0, le=5),
    max_price: int | None = Query(default=None, ge=0),
    min_rating: float | None = Query(default=None, ge=0.0, le=5.0),
    max_eta_minutes: int | None = Query(default=None, ge=0),
    only_open: bool = Query(default=True),
    include_closed: bool = Query(default=False),
    price_band: int | None = Query(default=None, ge=1, le=4),
    sort_by: str = Query(default="rating"),
    limit: int = Query(default=8, ge=1, le=20),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> SearchRestaurantsResponse:
    genie_ctx = parse_genie_headers(request)
    effective_only_open = False if include_closed else only_open
    return await search_restaurants(
        db,
        current_user,
        city=city,
        cuisine=cuisine,
        query=query,
        veg_only=veg_only,
        jain_only=jain_only,
        exclude_allergens=exclude_allergens,
        min_spice=min_spice,
        max_spice=max_spice,
        max_price=max_price,
        min_rating=min_rating,
        max_eta_minutes=max_eta_minutes,
        only_open=effective_only_open,
        price_band=price_band,
        sort_by=sort_by,
        limit=limit,
        session_diet=genie_ctx.session_diet,
        session_allergens=genie_ctx.session_allergens,
    )


@router.get("/{restaurant_id}", response_model=RestaurantSummaryDTO)
async def get_restaurant(
    restaurant_id: str,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> RestaurantSummaryDTO:
    genie_ctx = parse_genie_headers(request)
    detail = await get_restaurant_detail(
        db,
        current_user,
        restaurant_id,
        session_diet=genie_ctx.session_diet,
        session_allergens=genie_ctx.session_allergens,
    )
    if detail is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Restaurant '{restaurant_id}' not found.",
        )
    return detail


@router.get("/{restaurant_id}/menu", response_model=MenuResponse)
async def get_restaurant_menu(
    restaurant_id: str,
    request: Request,
    query: str | None = Query(default=None),
    max_price: int | None = Query(default=None, ge=0),
    min_spice: int | None = Query(default=None, ge=0, le=5),
    max_spice: int | None = Query(default=None, ge=0, le=5),
    only_safe: bool = Query(default=False),
    limit: int = Query(default=25, ge=1, le=30),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> MenuResponse:
    genie_ctx = parse_genie_headers(request)
    menu = await get_menu(
        db,
        current_user,
        restaurant_id,
        query=query,
        max_price=max_price,
        min_spice=min_spice,
        max_spice=max_spice,
        only_safe=only_safe,
        limit=limit,
        session_diet=genie_ctx.session_diet,
        session_allergens=genie_ctx.session_allergens,
    )
    if menu is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Restaurant '{restaurant_id}' not found.",
        )
    return menu
