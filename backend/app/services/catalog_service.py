from __future__ import annotations

from collections.abc import Iterable

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.geo import (
    dish_eta_minutes,
    haversine_km,
    is_out_of_city,
    search_eta_minutes,
    travel_minutes,
)
from app.core.guardrails import (
    check_dish_safety,
    is_dish_diet_safe,
    merge_stricter_allergens,
    merge_stricter_diet,
    normalize_allergens,
    sanitize_untrusted_text,
)
from app.db.models import Dish, Restaurant, User
from app.schemas.restaurant import (
    DishDTO,
    MenuResponse,
    RestaurantSummaryDTO,
    SafeAlternativeDTO,
    SearchRestaurantsResponse,
    TopDishMatchDTO,
)


def _clean_text(value: str | None) -> str:
    clean, _, _ = sanitize_untrusted_text(value)
    return clean


def _dish_matches_filters(
    dish: Dish,
    *,
    veg_only: bool,
    jain_only: bool,
    excluded_allergens: set[str],
    min_spice: int | None,
    max_spice: int | None,
    max_price: int | None,
) -> bool:
    if veg_only and dish.veg_type != "veg":
        return False
    if jain_only and not (dish.veg_type == "veg" and dish.jain_friendly):
        return False
    if excluded_allergens:
        dish_allergens = set(normalize_allergens(dish.allergens))
        if dish_allergens.intersection(excluded_allergens):
            return False
    if min_spice is not None and dish.spice_level < min_spice:
        return False
    if max_spice is not None and dish.spice_level > max_spice:
        return False
    if max_price is not None and dish.price > max_price:
        return False
    return True


async def search_restaurants(
    db: AsyncSession,
    user: User,
    *,
    city: str | None = None,
    cuisine: str | None = None,
    query: str | None = None,
    veg_only: bool = False,
    jain_only: bool = False,
    exclude_allergens: Iterable[str] | None = None,
    min_spice: int | None = None,
    max_spice: int | None = None,
    max_price: int | None = None,
    min_rating: float | None = None,
    max_eta_minutes: int | None = None,
    only_open: bool = True,
    price_band: int | None = None,
    sort_by: str = "rating",
    limit: int = 8,
    session_diet: str | None = None,
    session_allergens: Iterable[str] | None = None,
) -> SearchRestaurantsResponse:
    target_city = (city or user.city).strip()
    effective_diet = merge_stricter_diet(user.diet, session_diet)
    effective_allergens = merge_stricter_allergens(user.allergens, session_allergens)
    excluded_set = set(merge_stricter_allergens(effective_allergens, exclude_allergens))

    stmt = (
        select(Restaurant)
        .options(selectinload(Restaurant.dishes))
        .where(func.lower(Restaurant.city) == target_city.lower())
    )
    # is_open is the sole open/closed authority (ENFORCE_OPEN_HOURS=false default).
    if only_open:
        stmt = stmt.where(Restaurant.is_open.is_(True))
    if cuisine and cuisine.strip():
        stmt = stmt.where(func.lower(Restaurant.cuisine) == cuisine.strip().lower())
    if min_rating is not None:
        stmt = stmt.where(Restaurant.rating >= min_rating)
    if price_band is not None:
        stmt = stmt.where(Restaurant.price_band == price_band)

    restaurants = (await db.execute(stmt)).scalars().all()
    q_lower = query.strip().lower() if query and query.strip() else None

    has_dish_filter = any(
        [
            veg_only,
            jain_only,
            bool(exclude_allergens),
            min_spice is not None,
            max_spice is not None,
            max_price is not None,
        ]
    )

    summaries: list[RestaurantSummaryDTO] = []
    for rest in restaurants:
        clean_name = _clean_text(rest.name)
        clean_desc = _clean_text(rest.description)

        rest_text_matches = True
        if q_lower:
            rest_text_matches = (
                q_lower in clean_name.lower()
                or q_lower in rest.name.lower()
                or q_lower in rest.cuisine.lower()
            )

        candidate_dishes: list[tuple[Dish, bool, list[str], bool]] = []
        for dish in rest.dishes:
            clean_dish_name = _clean_text(dish.name)
            dish_q_match = (
                q_lower is None
                or rest_text_matches
                or q_lower in clean_dish_name.lower()
                or q_lower in dish.name.lower()
            )
            if not dish_q_match:
                continue

            if not _dish_matches_filters(
                dish,
                veg_only=veg_only,
                jain_only=jain_only,
                excluded_allergens=excluded_set,
                min_spice=min_spice,
                max_spice=max_spice,
                max_price=max_price,
            ):
                continue

            safe, _, reasons = check_dish_safety(
                dish,
                rest,
                user,
                session_diet=session_diet,
                session_allergens=session_allergens,
            )
            # Treat diet check independently from closed status when only_open=False
            # so callers browsing closed restaurants still see accurate diet/allergen safety.
            if not rest.is_open:
                diet_ok = is_dish_diet_safe(dish.veg_type, dish.jain_friendly, effective_diet)
                dish_all = set(normalize_allergens(dish.allergens))
                offending = sorted(dish_all.intersection(effective_allergens))
                safe_for_prefs = diet_ok and not offending
            else:
                safe_for_prefs = safe

            candidate_dishes.append((dish, safe, reasons, safe_for_prefs))

        if q_lower and not rest_text_matches and not candidate_dishes:
            continue
        if has_dish_filter and not candidate_dishes:
            continue

        safe_dishes = [c for c in candidate_dishes if c[3]]
        # When dish-level query or filter was specified, require at least one matching dish.
        if (q_lower or has_dish_filter) and not safe_dishes and rest.is_open:
            # No safe matching dishes for user's diet/allergens
            continue

        eta_source = [c[0].prep_minutes for c in safe_dishes] if safe_dishes else [
            d.prep_minutes for d in rest.dishes
        ]
        d_km = round(haversine_km(user.lat, user.lng, rest.lat, rest.lng), 2)
        eta_min = search_eta_minutes(eta_source, d_km)
        if max_eta_minutes is not None and eta_min > max_eta_minutes:
            continue

        price_source = [c[0].price for c in safe_dishes] if safe_dishes else [
            c[0].price for c in candidate_dishes
        ]
        if not price_source:
            price_source = [d.price for d in rest.dishes]
        min_dish_price = min(price_source) if price_source else 0

        # Order top_matching_dishes by safety -> rating desc -> price asc
        ordered_candidates = sorted(
            candidate_dishes,
            key=lambda item: (0 if item[3] else 1, -item[0].rating, item[0].price),
        )
        top_matches = [
            TopDishMatchDTO(
                dish_id=d.id,
                name=_clean_text(d.name),
                price=d.price,
                veg_type=d.veg_type,
                jain_friendly=d.jain_friendly,
                spice_level=d.spice_level,
                prep_minutes=d.prep_minutes,
                rating=d.rating,
                allergens=normalize_allergens(d.allergens),
                safe_for_user=safe,
                safety_reasons=reasons,
            )
            for d, safe, reasons, _ in ordered_candidates[:3]
        ]

        summaries.append(
            RestaurantSummaryDTO(
                restaurant_id=rest.id,
                name=clean_name,
                city=rest.city,
                cuisine=rest.cuisine,
                description=clean_desc,
                rating=rest.rating,
                price_band=rest.price_band,
                open_hours=rest.open_hours,
                is_open=rest.is_open,
                distance_km=d_km,
                estimated_eta_minutes=eta_min,
                out_of_city=is_out_of_city(d_km),
                min_dish_price=min_dish_price,
                matching_safe_dish_count=len(safe_dishes),
                top_matching_dishes=top_matches,
            )
        )

    sort_key = (sort_by or "rating").strip().lower()
    if sort_key == "eta":
        summaries.sort(key=lambda r: (r.estimated_eta_minutes, -r.rating))
    elif sort_key == "price":
        summaries.sort(key=lambda r: (r.min_dish_price, -r.rating))
    elif sort_key == "distance":
        summaries.sort(key=lambda r: (r.distance_km, -r.rating))
    else:
        summaries.sort(key=lambda r: (-r.rating, r.estimated_eta_minutes))

    clamped_limit = max(1, min(20, limit))
    return SearchRestaurantsResponse(
        city=target_city,
        count=len(summaries[:clamped_limit]),
        effective_diet=effective_diet,
        effective_allergens=effective_allergens,
        restaurants=summaries[:clamped_limit],
    )


async def get_restaurant_detail(
    db: AsyncSession,
    user: User,
    restaurant_id: str,
    *,
    session_diet: str | None = None,
    session_allergens: Iterable[str] | None = None,
) -> RestaurantSummaryDTO | None:
    stmt = (
        select(Restaurant)
        .options(selectinload(Restaurant.dishes))
        .where(Restaurant.id == restaurant_id)
    )
    rest = (await db.execute(stmt)).scalar_one_or_none()
    if rest is None:
        return None

    d_km = round(haversine_km(user.lat, user.lng, rest.lat, rest.lng), 2)
    safe_dishes: list[tuple[Dish, bool, list[str]]] = []
    all_checked: list[tuple[Dish, bool, list[str]]] = []

    for dish in rest.dishes:
        safe, _, reasons = check_dish_safety(
            dish,
            rest,
            user,
            session_diet=session_diet,
            session_allergens=session_allergens,
        )
        all_checked.append((dish, safe, reasons))
        if safe:
            safe_dishes.append((dish, safe, reasons))

    eta_source = [d.prep_minutes for d, _, _ in safe_dishes] or [
        d.prep_minutes for d in rest.dishes
    ]
    price_source = [d.price for d, _, _ in safe_dishes] or [d.price for d in rest.dishes]
    ordered = sorted(
        all_checked,
        key=lambda item: (0 if item[1] else 1, -item[0].rating, item[0].price),
    )

    return RestaurantSummaryDTO(
        restaurant_id=rest.id,
        name=_clean_text(rest.name),
        city=rest.city,
        cuisine=rest.cuisine,
        description=_clean_text(rest.description),
        rating=rest.rating,
        price_band=rest.price_band,
        open_hours=rest.open_hours,
        is_open=rest.is_open,
        distance_km=d_km,
        estimated_eta_minutes=search_eta_minutes(eta_source, d_km),
        out_of_city=is_out_of_city(d_km),
        min_dish_price=min(price_source) if price_source else 0,
        matching_safe_dish_count=len(safe_dishes),
        top_matching_dishes=[
            TopDishMatchDTO(
                dish_id=d.id,
                name=_clean_text(d.name),
                price=d.price,
                veg_type=d.veg_type,
                jain_friendly=d.jain_friendly,
                spice_level=d.spice_level,
                prep_minutes=d.prep_minutes,
                rating=d.rating,
                allergens=normalize_allergens(d.allergens),
                safe_for_user=safe,
                safety_reasons=reasons,
            )
            for d, safe, reasons in ordered[:3]
        ],
    )


async def get_menu(
    db: AsyncSession,
    user: User,
    restaurant_id: str,
    *,
    query: str | None = None,
    max_price: int | None = None,
    min_spice: int | None = None,
    max_spice: int | None = None,
    only_safe: bool = False,
    limit: int = 25,
    session_diet: str | None = None,
    session_allergens: Iterable[str] | None = None,
) -> MenuResponse | None:
    stmt = (
        select(Restaurant)
        .options(selectinload(Restaurant.dishes))
        .where(Restaurant.id == restaurant_id)
    )
    rest = (await db.execute(stmt)).scalar_one_or_none()
    if rest is None:
        return None

    effective_diet = merge_stricter_diet(user.diet, session_diet)
    effective_allergens = merge_stricter_allergens(user.allergens, session_allergens)
    d_km = round(haversine_km(user.lat, user.lng, rest.lat, rest.lng), 2)
    t_min = travel_minutes(d_km)
    q_lower = query.strip().lower() if query and query.strip() else None

    dtos: list[DishDTO] = []
    for dish in sorted(rest.dishes, key=lambda d: d.id):
        clean_dish_name = _clean_text(dish.name)
        if q_lower and q_lower not in clean_dish_name.lower() and q_lower not in dish.name.lower():
            continue
        if max_price is not None and dish.price > max_price:
            continue
        if min_spice is not None and dish.spice_level < min_spice:
            continue
        if max_spice is not None and dish.spice_level > max_spice:
            continue

        safe, _, reasons = check_dish_safety(
            dish,
            rest,
            user,
            session_diet=session_diet,
            session_allergens=session_allergens,
        )
        if only_safe and not safe:
            continue

        dtos.append(
            DishDTO(
                dish_id=dish.id,
                restaurant_id=rest.id,
                name=clean_dish_name,
                veg_type=dish.veg_type,
                jain_friendly=dish.jain_friendly,
                spice_level=dish.spice_level,
                allergens=normalize_allergens(dish.allergens),
                price=dish.price,
                prep_minutes=dish.prep_minutes,
                rating=dish.rating,
                dish_eta_minutes=dish_eta_minutes(dish.prep_minutes, d_km),
                safe_for_user=safe,
                safety_reasons=reasons,
            )
        )

    clamped_limit = max(1, min(30, limit))
    return MenuResponse(
        restaurant_id=rest.id,
        name=_clean_text(rest.name),
        city=rest.city,
        cuisine=rest.cuisine,
        description=_clean_text(rest.description),
        rating=rest.rating,
        price_band=rest.price_band,
        open_hours=rest.open_hours,
        is_open=rest.is_open,
        distance_km=d_km,
        travel_minutes=t_min,
        out_of_city=is_out_of_city(d_km),
        effective_diet=effective_diet,
        effective_allergens=effective_allergens,
        total_dishes=len(dtos),
        dishes=dtos[:clamped_limit],
    )


async def find_safe_alternatives(
    db: AsyncSession,
    user: User,
    *,
    restaurant: Restaurant,
    target_dish: Dish | None = None,
    session_diet: str | None = None,
    session_allergens: Iterable[str] | None = None,
    limit: int = 3,
) -> list[SafeAlternativeDTO]:
    """Find up to `limit` safe alternative dishes (preferring same open restaurant, then same city)."""
    alternatives: list[SafeAlternativeDTO] = []

    if restaurant.is_open:
        same_stmt = select(Dish).where(Dish.restaurant_id == restaurant.id)
        same_dishes = (await db.execute(same_stmt)).scalars().all()
        candidates: list[tuple[tuple[int, int, float], Dish]] = []
        for dish in same_dishes:
            if target_dish is not None and dish.id == target_dish.id:
                continue
            safe, _, _ = check_dish_safety(
                dish,
                restaurant,
                user,
                session_diet=session_diet,
                session_allergens=session_allergens,
            )
            if not safe:
                continue
            spice_diff = abs(dish.spice_level - target_dish.spice_level) if target_dish else 0
            price_diff = abs(dish.price - target_dish.price) if target_dish else dish.price
            candidates.append(((spice_diff, price_diff, -dish.rating), dish))

        candidates.sort(key=lambda item: item[0])
        for _, dish in candidates[:limit]:
            alternatives.append(
                SafeAlternativeDTO(
                    dish_id=dish.id,
                    restaurant_id=restaurant.id,
                    restaurant_name=_clean_text(restaurant.name),
                    name=_clean_text(dish.name),
                    price=dish.price,
                    veg_type=dish.veg_type,
                    jain_friendly=dish.jain_friendly,
                    spice_level=dish.spice_level,
                    prep_minutes=dish.prep_minutes,
                    rating=dish.rating,
                    allergens=normalize_allergens(dish.allergens),
                    same_restaurant=True,
                )
            )

    if len(alternatives) < limit:
        city_stmt = (
            select(Dish, Restaurant)
            .join(Restaurant, Dish.restaurant_id == Restaurant.id)
            .where(
                func.lower(Restaurant.city) == restaurant.city.lower(),
                Restaurant.is_open.is_(True),
                Restaurant.id != restaurant.id,
            )
            .order_by(Dish.rating.desc(), Dish.price.asc())
            .limit(60)
        )
        rows = (await db.execute(city_stmt)).all()
        for dish, rest in rows:
            if len(alternatives) >= limit:
                break
            safe, _, _ = check_dish_safety(
                dish,
                rest,
                user,
                session_diet=session_diet,
                session_allergens=session_allergens,
            )
            if not safe:
                continue
            alternatives.append(
                SafeAlternativeDTO(
                    dish_id=dish.id,
                    restaurant_id=rest.id,
                    restaurant_name=_clean_text(rest.name),
                    name=_clean_text(dish.name),
                    price=dish.price,
                    veg_type=dish.veg_type,
                    jain_friendly=dish.jain_friendly,
                    spice_level=dish.spice_level,
                    prep_minutes=dish.prep_minutes,
                    rating=dish.rating,
                    allergens=normalize_allergens(dish.allergens),
                    same_restaurant=False,
                )
            )

    return alternatives[:limit]
