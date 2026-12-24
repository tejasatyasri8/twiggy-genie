from __future__ import annotations

from collections.abc import Iterable
from datetime import datetime, timedelta, timezone

from sqlalchemy import delete, func, select, text
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import settings
from app.core.constants import (
    ORDER_STATUS_MESSAGES,
)
from app.core.guardrails import (
    check_dish_safety,
    compute_cart_snapshot_hash,
    generate_confirmation_id,
    generate_order_id,
    sanitize_untrusted_text,
)
from app.core.security import GenieRequestContext
from app.db.models import (
    CartItem,
    Order,
    OrderConfirmation,
    OrderItem,
    OrderStatusEvent,
    Restaurant,
    User,
)
from app.schemas.order import (
    CancelOrderResponse,
    OrderDTO,
    OrderItemDTO,
    OrderListResponse,
    OrderPreviewResponse,
    OrderStatusEventDTO,
    PlaceOrderResponse,
)
from app.services import order_events
from app.services.cart_service import (
    _load_cart,
    build_cart_response,
    invalidate_unused_confirmations,
)
from app.services.simulator import compute_effective_status


def _clean(value: str | None) -> str:
    clean, _, _ = sanitize_untrusted_text(value)
    return clean


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _order_to_dto(order: Order) -> OrderDTO:
    effective_status = compute_effective_status(
        order.placed_at,
        order.status,
        step_seconds=settings.simulator_step_seconds,
    )
    rest_name = (
        _clean(order.restaurant.name) if order.restaurant is not None else order.restaurant_id
    )
    return OrderDTO(
        order_id=order.id,
        restaurant_id=order.restaurant_id,
        restaurant_name=rest_name,
        status=effective_status,
        persisted_status=order.status,
        delivery_address=order.delivery_address,
        subtotal=order.subtotal_amount,
        delivery_fee=order.delivery_fee,
        tax=order.tax_amount,
        total=order.total_amount,
        eta_minutes=order.eta_minutes,
        placed_at=_ensure_utc(order.placed_at),
        items=[
            OrderItemDTO(
                dish_id=oi.dish_id,
                name=_clean(oi.dish_name_snapshot),
                quantity=oi.quantity,
                unit_price=oi.unit_price,
                line_total=oi.line_total,
            )
            for oi in sorted(order.items, key=lambda x: x.dish_id)
        ],
        status_events=[
            OrderStatusEventDTO(
                status=ev.status,
                message=ev.message,
                created_at=_ensure_utc(ev.created_at),
            )
            for ev in sorted(order.status_events, key=lambda e: e.created_at)
        ],
    )


async def _load_user_order(
    db: AsyncSession,
    user_id,
    order_id: str,
) -> Order | None:
    stmt = (
        select(Order)
        .options(
            selectinload(Order.restaurant),
            selectinload(Order.items),
            selectinload(Order.status_events),
        )
        .where(Order.id == order_id, Order.user_id == user_id)
        .execution_options(populate_existing=True)
    )
    return (await db.execute(stmt)).scalar_one_or_none()


async def preview_order(
    db: AsyncSession,
    user: User,
    *,
    genie_ctx: GenieRequestContext | None = None,
    session_diet: str | None = None,
    session_allergens: Iterable[str] | None = None,
) -> OrderPreviewResponse:
    ctx = genie_ctx or GenieRequestContext()
    eff_session_diet = session_diet if session_diet is not None else ctx.session_diet
    eff_session_allergens = (
        session_allergens if session_allergens is not None else ctx.session_allergens
    )

    cart = await _load_cart(db, user.id)
    if cart is None or not cart.items or cart.restaurant_id is None:
        return OrderPreviewResponse(
            ok=False,
            error_code="CART_EMPTY",
            message="Your cart is empty. Add items before previewing an order.",
        )

    restaurant = cart.restaurant
    if restaurant is None:
        restaurant = await db.get(Restaurant, cart.restaurant_id)
    if restaurant is None or restaurant.is_open is not True:
        return OrderPreviewResponse(
            ok=False,
            error_code="RESTAURANT_CLOSED",
            message="The restaurant in your cart is currently closed.",
        )

    # Re-validate every dish in cart against profile + stricter session constraints.
    for ci in cart.items:
        safe, error_code, reasons = check_dish_safety(
            ci.dish,
            restaurant,
            user,
            session_diet=eff_session_diet,
            session_allergens=eff_session_allergens,
        )
        if not safe:
            return OrderPreviewResponse(
                ok=False,
                error_code=error_code or "SAFETY_VIOLATION",
                message=reasons[0] if reasons else "Cart contains an unsafe item.",
            )

    cart_resp = build_cart_response(cart, user)
    snapshot_items = [
        {
            "dish_id": ci.dish_id,
            "quantity": ci.quantity,
            "unit_price": ci.unit_price,
        }
        for ci in cart.items
    ]
    snapshot_hash = compute_cart_snapshot_hash(restaurant.id, snapshot_items)
    requires_hv = cart_resp.total > settings.high_value_threshold_inr
    expires_at = datetime.now(timezone.utc) + timedelta(
        seconds=settings.confirmation_ttl_seconds
    )

    # Always invalidate prior unused confirmations before issuing a new one.
    await invalidate_unused_confirmations(db, user.id)

    conf_id = generate_confirmation_id()
    confirmation = OrderConfirmation(
        id=conf_id,
        user_id=user.id,
        restaurant_id=restaurant.id,
        cart_snapshot_json={
            "restaurant_id": restaurant.id,
            "items": sorted(snapshot_items, key=lambda x: x["dish_id"]),
            "subtotal": cart_resp.subtotal,
            "total": cart_resp.total,
            "delivery_address": user.address,
        },
        cart_snapshot_hash=snapshot_hash,
        total_amount=cart_resp.total,
        requires_high_value_confirmation=requires_hv,
        preview_turn_id=ctx.turn_id if ctx.is_genie_agent else None,
        high_value_ack_turn_id=None,
        expires_at=expires_at,
        used_at=None,
    )
    db.add(confirmation)
    await db.commit()

    return OrderPreviewResponse(
        ok=True,
        confirmation_id=conf_id,
        restaurant_id=restaurant.id,
        restaurant_name=_clean(restaurant.name),
        delivery_address=user.address,
        items=cart_resp.items,
        subtotal=cart_resp.subtotal,
        delivery_fee=0,
        tax=0,
        total=cart_resp.total,
        eta_minutes=cart_resp.eta_minutes,
        within_default_budget=cart_resp.within_default_budget,
        default_budget=user.default_budget,
        requires_high_value_confirmation=requires_hv,
        expires_at=expires_at,
    )


async def place_order(
    db: AsyncSession,
    user: User,
    *,
    confirmation_id: str,
    high_value_confirmed: bool = False,
    genie_ctx: GenieRequestContext | None = None,
    session_diet: str | None = None,
    session_allergens: Iterable[str] | None = None,
) -> PlaceOrderResponse:
    ctx = genie_ctx or GenieRequestContext()
    eff_session_diet = session_diet if session_diet is not None else ctx.session_diet
    eff_session_allergens = (
        session_allergens if session_allergens is not None else ctx.session_allergens
    )

    if not confirmation_id or not confirmation_id.strip():
        return PlaceOrderResponse(
            ok=False,
            error_code="INVALID_OR_EXPIRED_CONFIRMATION",
            message="A valid confirmation_id from preview_order is required.",
        )

    conf = await db.scalar(
        select(OrderConfirmation).where(
            OrderConfirmation.id == confirmation_id.strip(),
            OrderConfirmation.user_id == user.id,
        )
    )
    if conf is None or conf.used_at is not None or _ensure_utc(conf.expires_at) <= datetime.now(timezone.utc):
        return PlaceOrderResponse(
            ok=False,
            error_code="INVALID_OR_EXPIRED_CONFIRMATION",
            message="Confirmation ID is invalid, already used, or expired. Please preview the order again.",
        )

    cart = await _load_cart(db, user.id)
    if cart is None or not cart.items or cart.restaurant_id is None:
        return PlaceOrderResponse(
            ok=False,
            error_code="CART_EMPTY",
            message="Your cart is empty.",
        )

    snapshot_items = [
        {
            "dish_id": ci.dish_id,
            "quantity": ci.quantity,
            "unit_price": ci.unit_price,
        }
        for ci in cart.items
    ]
    current_hash = compute_cart_snapshot_hash(cart.restaurant_id, snapshot_items)
    if current_hash != conf.cart_snapshot_hash.strip():
        return PlaceOrderResponse(
            ok=False,
            error_code="CART_CHANGED",
            message="Your cart changed after preview. Please run preview_order again.",
        )

    restaurant = cart.restaurant or await db.get(Restaurant, cart.restaurant_id)
    if restaurant is None or restaurant.is_open is not True:
        return PlaceOrderResponse(
            ok=False,
            error_code="RESTAURANT_CLOSED",
            message="This restaurant is currently closed.",
        )

    # Re-run full safety check on every item at placement time.
    for ci in cart.items:
        safe, error_code, reasons = check_dish_safety(
            ci.dish,
            restaurant,
            user,
            session_diet=eff_session_diet,
            session_allergens=eff_session_allergens,
        )
        if not safe:
            return PlaceOrderResponse(
                ok=False,
                error_code=error_code or "SAFETY_VIOLATION",
                message=reasons[0] if reasons else "Order contains an unsafe dish.",
            )

    # Turn-lock & high-value confirmation gates
    if ctx.is_genie_agent:
        if not ctx.turn_id or (conf.preview_turn_id and ctx.turn_id == conf.preview_turn_id):
            return PlaceOrderResponse(
                ok=False,
                error_code="CONFIRMATION_SAME_TURN",
                message="Please show the order preview and wait for explicit user confirmation on the next turn.",
            )
        if ctx.user_confirmed is not True:
            return PlaceOrderResponse(
                ok=False,
                error_code="USER_CONFIRMATION_REQUIRED",
                message="Explicit affirmative confirmation from the user is required before placing the order.",
            )
        if conf.requires_high_value_confirmation:
            if conf.high_value_ack_turn_id is None:
                # Persist high_value_ack_turn_id BEFORE returning so Turn 3 can succeed!
                conf.high_value_ack_turn_id = ctx.turn_id
                await db.commit()
                return PlaceOrderResponse(
                    ok=False,
                    error_code="HIGH_VALUE_CONFIRMATION_REQUIRED",
                    message=(
                        f"This order exceeds ₹{settings.high_value_threshold_inr:,} "
                        f"(total ₹{conf.total_amount:,}). Please confirm once more to place it."
                    ),
                )
            if ctx.turn_id == conf.high_value_ack_turn_id:
                return PlaceOrderResponse(
                    ok=False,
                    error_code="HIGH_VALUE_CONFIRMATION_REQUIRED",
                    message=(
                        f"Please wait for the user's second confirmation on the next turn "
                        f"for this high-value order (₹{conf.total_amount:,})."
                    ),
                )
    else:
        # External MCP / direct REST caller: require explicit high_value_confirmed=True
        if conf.requires_high_value_confirmation and high_value_confirmed is not True:
            return PlaceOrderResponse(
                ok=False,
                error_code="HIGH_VALUE_CONFIRMATION_REQUIRED",
                message=(
                    f"Orders above ₹{settings.high_value_threshold_inr:,} "
                    f"require high_value_confirmed=true."
                ),
            )

    # Atomic single-use redemption: exactly one concurrent caller can win.
    redeem_stmt = text(
        """
        UPDATE order_confirmations
        SET used_at = NOW()
        WHERE id = :conf_id
          AND user_id = :user_id
          AND used_at IS NULL
          AND expires_at > NOW()
        RETURNING id
        """
    )
    redeemed = (
        await db.execute(
            redeem_stmt,
            {"conf_id": conf.id, "user_id": user.id},
        )
    ).first()
    if redeemed is None:
        await db.rollback()
        return PlaceOrderResponse(
            ok=False,
            error_code="INVALID_OR_EXPIRED_CONFIRMATION",
            message="Confirmation ID was already used or has expired.",
        )

    cart_resp = build_cart_response(cart, user)
    now = datetime.now(timezone.utc)
    next_transition = now + timedelta(seconds=max(1, settings.simulator_step_seconds))
    order_id = generate_order_id()

    # Immutable delivery address always comes from authenticated user's DB profile.
    order = Order(
        id=order_id,
        user_id=user.id,
        restaurant_id=restaurant.id,
        confirmation_id=conf.id,
        status="PLACED",
        delivery_address=user.address,
        subtotal_amount=cart_resp.subtotal,
        delivery_fee=0,
        tax_amount=0,
        total_amount=cart_resp.total,
        eta_minutes=cart_resp.eta_minutes or 0,
        placed_at=now,
        next_transition_at=next_transition,
    )
    db.add(order)
    await db.flush()

    for ci in cart.items:
        db.add(
            OrderItem(
                order_id=order.id,
                dish_id=ci.dish_id,
                dish_name_snapshot=_clean(ci.dish.name),
                quantity=ci.quantity,
                unit_price=ci.unit_price,
                line_total=ci.quantity * ci.unit_price,
            )
        )

    placed_msg = ORDER_STATUS_MESSAGES["PLACED"]
    event = OrderStatusEvent(
        order_id=order.id,
        status="PLACED",
        message=placed_msg,
    )
    db.add(event)

    # Clear cart atomically in the same transaction.
    await db.execute(delete(CartItem).where(CartItem.cart_id == cart.id))
    cart.restaurant_id = None

    await db.commit()

    # Publish initial PLACED event AFTER commit.
    order_events.publish(
        order.id,
        {
            "order_id": order.id,
            "status": "PLACED",
            "message": placed_msg,
            "created_at": _ensure_utc(event.created_at).isoformat(),
        },
    )

    loaded = await _load_user_order(db, user.id, order.id)
    assert loaded is not None
    return PlaceOrderResponse(
        ok=True,
        message=f"Order {order.id} placed successfully.",
        order=_order_to_dto(loaded),
    )


async def list_orders(
    db: AsyncSession,
    user: User,
    *,
    limit: int = 20,
) -> OrderListResponse:
    clamped = max(1, min(100, limit))
    stmt = (
        select(Order)
        .options(
            selectinload(Order.restaurant),
            selectinload(Order.items),
            selectinload(Order.status_events),
        )
        .where(Order.user_id == user.id)
        .order_by(Order.placed_at.desc())
        .limit(clamped)
    )
    orders = (await db.execute(stmt)).scalars().all()
    dtos = [_order_to_dto(o) for o in orders]
    return OrderListResponse(count=len(dtos), orders=dtos)


async def get_order(
    db: AsyncSession,
    user: User,
    order_id: str,
) -> OrderDTO | None:
    order = await _load_user_order(db, user.id, order_id)
    if order is None:
        return None
    return _order_to_dto(order)


async def cancel_order(
    db: AsyncSession,
    user: User,
    order_id: str,
) -> tuple[str, CancelOrderResponse]:
    """Cancel an order if owned by user and in PLACED or ACCEPTED status.

    Returns (outcome, response) where outcome is 'not_found', 'cannot_cancel', or 'cancelled'.
    """
    user_id = user.id
    existing = await _load_user_order(db, user_id, order_id)
    if existing is None:
        return "not_found", CancelOrderResponse(
            ok=False,
            error_code="ORDER_NOT_FOUND",
            message=f"Order '{order_id}' not found.",
        )

    # Atomic conditional update prevents race with simulator advancing status.
    upd = text(
        """
        UPDATE orders
        SET status = 'CANCELLED',
            next_transition_at = NULL,
            updated_at = NOW()
        WHERE id = :order_id
          AND user_id = :user_id
          AND status IN ('PLACED', 'ACCEPTED')
        RETURNING id
        """
    )
    row = (
        await db.execute(
            upd,
            {"order_id": order_id, "user_id": user_id},
        )
    ).first()
    if row is None:
        await db.rollback()
        refreshed = await _load_user_order(db, user_id, order_id)
        dto = _order_to_dto(refreshed) if refreshed is not None else None
        return "cannot_cancel", CancelOrderResponse(
            ok=False,
            error_code="ORDER_CANNOT_CANCEL",
            message=(
                f"Order '{order_id}' cannot be cancelled in status "
                f"'{refreshed.status if refreshed else 'UNKNOWN'}'."
            ),
            order=dto,
        )

    msg = ORDER_STATUS_MESSAGES["CANCELLED"]
    event = OrderStatusEvent(
        order_id=order_id,
        status="CANCELLED",
        message=msg,
    )
    db.add(event)
    await db.commit()

    order_events.publish(
        order_id,
        {
            "order_id": order_id,
            "status": "CANCELLED",
            "message": msg,
            "created_at": _ensure_utc(event.created_at).isoformat(),
        },
    )

    loaded = await _load_user_order(db, user.id, order_id)
    assert loaded is not None
    return "cancelled", CancelOrderResponse(
        ok=True,
        message=f"Order '{order_id}' has been cancelled.",
        order=_order_to_dto(loaded),
    )
