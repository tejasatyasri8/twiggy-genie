from __future__ import annotations

import uuid
from collections.abc import Iterable

from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.constants import HIGH_VALUE_THRESHOLD_INR
from app.core.geo import cart_eta_minutes, haversine_km
from app.core.guardrails import (
    check_dish_safety,
    normalize_allergens,
    sanitize_untrusted_text,
)
from app.db.models import Cart, CartItem, Dish, OrderConfirmation, Restaurant, User
from app.schemas.cart import (
    CartConflictInfo,
    CartItemDTO,
    CartMutationResponse,
    CartResponse,
)
from app.services.catalog_service import find_safe_alternatives


def _clean(value: str | None) -> str:
    clean, _, _ = sanitize_untrusted_text(value)
    return clean


async def invalidate_unused_confirmations(db: AsyncSession, user_id: uuid.UUID) -> None:
    """Invalidate all unused order confirmations for a user."""
    await db.execute(
        update(OrderConfirmation)
        .where(
            OrderConfirmation.user_id == user_id,
            OrderConfirmation.used_at.is_(None),
        )
        .values(used_at=func_now_sql())
    )


def func_now_sql():
    from sqlalchemy import func

    return func.now()


async def _load_cart(db: AsyncSession, user_id: uuid.UUID) -> Cart | None:
    stmt = (
        select(Cart)
        .options(
            selectinload(Cart.restaurant),
            selectinload(Cart.items).selectinload(CartItem.dish),
        )
        .where(Cart.user_id == user_id)
        .execution_options(populate_existing=True)
    )
    return (await db.execute(stmt)).scalar_one_or_none()


async def _get_or_create_cart(db: AsyncSession, user_id: uuid.UUID) -> Cart:
    cart = await _load_cart(db, user_id)
    if cart is not None:
        return cart
    cart = Cart(user_id=user_id, restaurant_id=None)
    db.add(cart)
    await db.flush()
    reloaded = await _load_cart(db, user_id)
    assert reloaded is not None
    return reloaded


def build_cart_response(cart: Cart | None, user: User) -> CartResponse:
    if cart is None or not cart.items:
        return CartResponse(
            restaurant_id=None,
            restaurant_name=None,
            restaurant_is_open=None,
            items=[],
            item_count=0,
            subtotal=0,
            delivery_fee=0,
            tax=0,
            total=0,
            eta_minutes=None,
            exceeds_high_value_threshold=False,
            within_default_budget=True,
        )

    items_dto: list[CartItemDTO] = []
    subtotal = 0
    item_count = 0
    prep_times: list[int] = []

    for ci in sorted(cart.items, key=lambda item: item.dish_id):
        dish = ci.dish
        line_total = ci.quantity * ci.unit_price
        subtotal += line_total
        item_count += ci.quantity
        prep_times.append(dish.prep_minutes)
        items_dto.append(
            CartItemDTO(
                dish_id=dish.id,
                name=_clean(dish.name),
                quantity=ci.quantity,
                unit_price=ci.unit_price,
                line_total=line_total,
                prep_minutes=dish.prep_minutes,
                veg_type=dish.veg_type,
                jain_friendly=dish.jain_friendly,
                spice_level=dish.spice_level,
                allergens=normalize_allergens(dish.allergens),
            )
        )

    rest = cart.restaurant
    eta: int | None = None
    if rest is not None:
        d_km = haversine_km(user.lat, user.lng, rest.lat, rest.lng)
        eta = cart_eta_minutes(prep_times, d_km)

    # Policy: delivery_fee = 0, tax = 0 -> total == subtotal
    total = subtotal
    within_budget = True
    if user.default_budget is not None:
        within_budget = total <= user.default_budget

    return CartResponse(
        restaurant_id=cart.restaurant_id,
        restaurant_name=_clean(rest.name) if rest is not None else None,
        restaurant_is_open=rest.is_open if rest is not None else None,
        items=items_dto,
        item_count=item_count,
        subtotal=subtotal,
        delivery_fee=0,
        tax=0,
        total=total,
        eta_minutes=eta,
        exceeds_high_value_threshold=total > HIGH_VALUE_THRESHOLD_INR,
        within_default_budget=within_budget,
    )


async def view_cart(db: AsyncSession, user: User) -> CartResponse:
    cart = await _load_cart(db, user.id)
    return build_cart_response(cart, user)


async def add_to_cart(
    db: AsyncSession,
    user: User,
    *,
    dish_id: str,
    quantity: int = 1,
    replace_cart: bool = False,
    session_diet: str | None = None,
    session_allergens: Iterable[str] | None = None,
) -> CartMutationResponse:
    if quantity <= 0:
        return CartMutationResponse(
            ok=False,
            error_code="INVALID_QUANTITY",
            message="Quantity must be at least 1.",
        )

    stmt = (
        select(Dish)
        .options(selectinload(Dish.restaurant))
        .where(Dish.id == dish_id)
    )
    dish = (await db.execute(stmt)).scalar_one_or_none()
    if dish is None:
        return CartMutationResponse(
            ok=False,
            error_code="DISH_NOT_FOUND",
            message=f"Dish '{dish_id}' not found.",
        )

    restaurant = dish.restaurant
    safe, error_code, reasons = check_dish_safety(
        dish,
        restaurant,
        user,
        session_diet=session_diet,
        session_allergens=session_allergens,
    )
    if not safe:
        alts = await find_safe_alternatives(
            db,
            user,
            restaurant=restaurant,
            target_dish=dish,
            session_diet=session_diet,
            session_allergens=session_allergens,
            limit=3,
        )
        return CartMutationResponse(
            ok=False,
            error_code=error_code,
            message=reasons[0] if reasons else "Dish is not safe for your profile.",
            reasons=reasons,
            alternatives=alts,
        )

    cart = await _get_or_create_cart(db, user.id)
    if cart.items and cart.restaurant_id and cart.restaurant_id != restaurant.id:
        if not replace_cart:
            existing_rest_name = (
                _clean(cart.restaurant.name) if cart.restaurant is not None else cart.restaurant_id
            )
            existing_count = sum(ci.quantity for ci in cart.items)
            existing_subtotal = sum(ci.quantity * ci.unit_price for ci in cart.items)
            return CartMutationResponse(
                ok=False,
                error_code="CART_CONFLICT",
                message=(
                    f"Your cart currently has items from {existing_rest_name}. "
                    "Pass replace_cart=true to replace it."
                ),
                conflict=CartConflictInfo(
                    existing_restaurant_id=cart.restaurant_id,
                    existing_restaurant_name=existing_rest_name,
                    existing_item_count=existing_count,
                    existing_subtotal=existing_subtotal,
                ),
                cart=build_cart_response(cart, user),
            )
        await db.execute(delete(CartItem).where(CartItem.cart_id == cart.id))
        cart.restaurant_id = restaurant.id
        await db.flush()
    else:
        cart.restaurant_id = restaurant.id

    existing_item = await db.scalar(
        select(CartItem).where(CartItem.cart_id == cart.id, CartItem.dish_id == dish.id)
    )
    if existing_item is not None:
        existing_item.quantity += quantity
        existing_item.unit_price = dish.price
    else:
        db.add(
            CartItem(
                cart_id=cart.id,
                dish_id=dish.id,
                quantity=quantity,
                unit_price=dish.price,
            )
        )

    await invalidate_unused_confirmations(db, user.id)
    await db.commit()

    refreshed = await _load_cart(db, user.id)
    return CartMutationResponse(
        ok=True,
        message=f"Added {quantity} x {_clean(dish.name)} to cart.",
        cart=build_cart_response(refreshed, user),
    )


async def update_cart_item(
    db: AsyncSession,
    user: User,
    *,
    dish_id: str,
    quantity: int,
    session_diet: str | None = None,
    session_allergens: Iterable[str] | None = None,
) -> CartMutationResponse:
    if quantity < 0:
        return CartMutationResponse(
            ok=False,
            error_code="INVALID_QUANTITY",
            message="Quantity cannot be negative.",
        )

    cart = await _load_cart(db, user.id)
    if cart is None or not cart.items:
        return CartMutationResponse(
            ok=False,
            error_code="ITEM_NOT_IN_CART",
            message=f"Dish '{dish_id}' is not in your cart.",
            cart=build_cart_response(cart, user),
        )

    target = next((ci for ci in cart.items if ci.dish_id == dish_id), None)
    if target is None:
        return CartMutationResponse(
            ok=False,
            error_code="ITEM_NOT_IN_CART",
            message=f"Dish '{dish_id}' is not in your cart.",
            cart=build_cart_response(cart, user),
        )

    if quantity == 0:
        await db.delete(target)
        await db.flush()
        remaining = [ci for ci in cart.items if ci.dish_id != dish_id]
        if not remaining:
            cart.restaurant_id = None
        await invalidate_unused_confirmations(db, user.id)
        await db.commit()
        refreshed = await _load_cart(db, user.id)
        return CartMutationResponse(
            ok=True,
            message=f"Removed dish '{dish_id}' from cart.",
            cart=build_cart_response(refreshed, user),
        )

    # Re-verify guardrails when setting positive quantity (especially increases).
    dish = await db.scalar(
        select(Dish).options(selectinload(Dish.restaurant)).where(Dish.id == dish_id)
    )
    if dish is None:
        return CartMutationResponse(
            ok=False,
            error_code="DISH_NOT_FOUND",
            message=f"Dish '{dish_id}' not found.",
        )
    safe, error_code, reasons = check_dish_safety(
        dish,
        dish.restaurant,
        user,
        session_diet=session_diet,
        session_allergens=session_allergens,
    )
    if not safe:
        alts = await find_safe_alternatives(
            db,
            user,
            restaurant=dish.restaurant,
            target_dish=dish,
            session_diet=session_diet,
            session_allergens=session_allergens,
            limit=3,
        )
        return CartMutationResponse(
            ok=False,
            error_code=error_code,
            message=reasons[0] if reasons else "Dish is not safe for your profile.",
            reasons=reasons,
            cart=build_cart_response(cart, user),
            alternatives=alts,
        )

    target.quantity = quantity
    target.unit_price = dish.price
    await invalidate_unused_confirmations(db, user.id)
    await db.commit()

    refreshed = await _load_cart(db, user.id)
    return CartMutationResponse(
        ok=True,
        message=f"Updated {_clean(dish.name)} quantity to {quantity}.",
        cart=build_cart_response(refreshed, user),
    )


async def remove_from_cart(
    db: AsyncSession,
    user: User,
    *,
    dish_id: str,
) -> CartMutationResponse:
    return await update_cart_item(db, user, dish_id=dish_id, quantity=0)


async def clear_cart(db: AsyncSession, user: User) -> CartMutationResponse:
    cart = await _load_cart(db, user.id)
    if cart is not None:
        await db.execute(delete(CartItem).where(CartItem.cart_id == cart.id))
        cart.restaurant_id = None
        await invalidate_unused_confirmations(db, user.id)
        await db.commit()
    refreshed = await _load_cart(db, user.id)
    return CartMutationResponse(
        ok=True,
        message="Cart cleared.",
        cart=build_cart_response(refreshed, user),
    )
