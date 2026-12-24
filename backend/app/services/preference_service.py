from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Iterable

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.guardrails import check_dish_safety, sanitize_untrusted_text
from app.db.models import Dish, Order, OrderItem, Restaurant, User
from app.schemas.preferences import (
    FavoriteDishDTO,
    FavoriteRestaurantDTO,
    PreferencesResponse,
    UsualComboDTO,
)


def _clean(value: str | None) -> str:
    clean, _, _ = sanitize_untrusted_text(value)
    return clean


async def get_user_preferences(
    db: AsyncSession,
    user: User,
    *,
    session_diet: str | None = None,
    session_allergens: Iterable[str] | None = None,
) -> PreferencesResponse:
    """Aggregate G2 preference memory from non-cancelled past orders.

    Every recommended dish is re-verified against the user's CURRENT diet/allergens.
    """
    stmt = (
        select(Order)
        .options(
            selectinload(Order.restaurant),
            selectinload(Order.items).selectinload(OrderItem.dish).selectinload(Dish.restaurant),
        )
        .where(
            Order.user_id == user.id,
            Order.status != "CANCELLED",
        )
        .order_by(Order.placed_at.desc())
    )
    orders = (await db.execute(stmt)).scalars().all()
    if not orders:
        return PreferencesResponse()

    total_spend = sum(o.total_amount for o in orders)
    avg_spend = round(total_spend / len(orders))

    rest_counts: Counter[str] = Counter()
    rest_last_ordered: dict[str, str] = {}
    rest_map: dict[str, Restaurant] = {}

    dish_order_counts: Counter[str] = Counter()
    dish_quantities: Counter[str] = Counter()
    dish_map: dict[str, Dish] = {}
    spice_levels: list[int] = []
    rest_to_safe_dishes: dict[str, list[str]] = defaultdict(list)

    for order in orders:
        rid = order.restaurant_id
        rest_counts[rid] += 1
        if rid not in rest_last_ordered:
            rest_last_ordered[rid] = order.placed_at.isoformat()
        if order.restaurant is not None:
            rest_map[rid] = order.restaurant

        seen_in_order: set[str] = set()
        for item in order.items:
            dish = item.dish
            if dish is None:
                continue
            rest = dish.restaurant or order.restaurant
            if rest is None:
                continue
            spice_levels.append(dish.spice_level)

            # Re-verify current safety rules (diet & allergens).
            # For historical favorites, treat a temporarily closed restaurant separately
            # only by checking diet/allergens? Plan says re-filter via guardrails.py
            # against current user.diet / user.allergens. If restaurant is open, full check;
            # either way block unsafe diet/allergens strictly.
            safe, error_code, _ = check_dish_safety(
                dish,
                rest,
                user,
                session_diet=session_diet,
                session_allergens=session_allergens,
            )
            if not safe and error_code in ("ALLERGEN_VIOLATION", "DIET_VIOLATION"):
                continue
            if not safe and error_code == "RESTAURANT_CLOSED":
                continue

            dish_map[dish.id] = dish
            rest_map[rest.id] = rest
            dish_quantities[dish.id] += item.quantity
            if dish.id not in seen_in_order:
                dish_order_counts[dish.id] += 1
                seen_in_order.add(dish.id)
            if dish.id not in rest_to_safe_dishes[rest.id]:
                rest_to_safe_dishes[rest.id].append(dish.id)

    fav_restaurants = [
        FavoriteRestaurantDTO(
            restaurant_id=rid,
            name=_clean(rest_map[rid].name) if rid in rest_map else rid,
            cuisine=rest_map[rid].cuisine if rid in rest_map else "",
            order_count=count,
            last_ordered_at=rest_last_ordered[rid],
        )
        for rid, count in rest_counts.most_common(3)
    ]

    sorted_dishes = sorted(
        dish_order_counts.keys(),
        key=lambda did: (-dish_order_counts[did], -dish_quantities[did], did),
    )
    fav_dishes = [
        FavoriteDishDTO(
            dish_id=did,
            restaurant_id=dish_map[did].restaurant_id,
            restaurant_name=_clean(rest_map[dish_map[did].restaurant_id].name),
            name=_clean(dish_map[did].name),
            price=dish_map[did].price,
            veg_type=dish_map[did].veg_type,
            jain_friendly=dish_map[did].jain_friendly,
            spice_level=dish_map[did].spice_level,
            order_count=dish_order_counts[did],
            total_quantity=dish_quantities[did],
        )
        for did in sorted_dishes[:5]
    ]

    preferred_spice: int | None = None
    if spice_levels:
        preferred_spice = Counter(spice_levels).most_common(1)[0][0]

    usual_combo: UsualComboDTO | None = None
    for rid, _ in rest_counts.most_common(3):
        safe_dids = rest_to_safe_dishes.get(rid) or []
        if not safe_dids:
            continue
        top_safe = sorted(
            safe_dids,
            key=lambda did: (-dish_order_counts[did], -dish_quantities[did], did),
        )[:2]
        combo_items = [
            FavoriteDishDTO(
                dish_id=did,
                restaurant_id=rid,
                restaurant_name=_clean(rest_map[rid].name),
                name=_clean(dish_map[did].name),
                price=dish_map[did].price,
                veg_type=dish_map[did].veg_type,
                jain_friendly=dish_map[did].jain_friendly,
                spice_level=dish_map[did].spice_level,
                order_count=dish_order_counts[did],
                total_quantity=dish_quantities[did],
            )
            for did in top_safe
        ]
        rest_name = _clean(rest_map[rid].name)
        est_total = sum(d.price for d in combo_items)
        usual_combo = UsualComboDTO(
            restaurant_id=rid,
            restaurant_name=rest_name,
            items=combo_items,
            estimated_total=est_total,
            label=f"Your usual from {rest_name}?",
        )
        break

    return PreferencesResponse(
        total_orders=len(orders),
        favorite_restaurants=fav_restaurants,
        favorite_dishes=fav_dishes,
        preferred_spice_level=preferred_spice,
        average_spend=avg_spend,
        usual_combo=usual_combo,
    )
