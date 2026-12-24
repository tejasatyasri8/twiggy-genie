from __future__ import annotations

from typing import Optional

from mcp.server.fastmcp import Context

from app.core.constants import TERMINAL_ORDER_STATUSES
from app.db.models import User
from app.db.session import AsyncSessionLocal
from app.mcp_server.schemas import (
    UNTRUSTED_DATA_NOTICE,
    CancelOrderOutput,
    CartMutationOutput,
    GetMenuOutput,
    McpCartItem,
    McpDishItem,
    McpOrder,
    McpOrderItem,
    McpOrderStatusEvent,
    McpRestaurantSummary,
    McpSafeAlternative,
    McpTopDishMatch,
    PlaceOrderOutput,
    PreviewOrderOutput,
    SearchRestaurantsOutput,
    TrackOrderOutput,
    ViewCartOutput,
)
from app.mcp_server.server import get_mcp_context, mcp
from app.schemas.cart import CartItemDTO, CartMutationResponse, CartResponse
from app.schemas.order import OrderDTO
from app.services import cart_service, catalog_service, order_service


def _to_mcp_cart_items(items: list[CartItemDTO]) -> list[McpCartItem]:
    return [
        McpCartItem(
            dish_id=item.dish_id,
            name=item.name,
            quantity=item.quantity,
            unit_price=item.unit_price,
            line_total=item.line_total,
            prep_minutes=item.prep_minutes,
            veg_type=item.veg_type,
            jain_friendly=item.jain_friendly,
            spice_level=item.spice_level,
            allergens=list(item.allergens),
        )
        for item in items
    ]


def _to_cart_mutation_output(resp: CartMutationResponse) -> CartMutationOutput:
    cart = resp.cart
    conflict = resp.conflict
    return CartMutationOutput(
        ok=resp.ok,
        error_code=resp.error_code,
        message=resp.message,
        reasons=list(resp.reasons),
        alternatives=[
            McpSafeAlternative(
                dish_id=alt.dish_id,
                restaurant_id=alt.restaurant_id,
                restaurant_name=alt.restaurant_name,
                name=alt.name,
                price=alt.price,
                veg_type=alt.veg_type,
                jain_friendly=alt.jain_friendly,
                spice_level=alt.spice_level,
                prep_minutes=alt.prep_minutes,
                rating=alt.rating,
                allergens=list(alt.allergens),
                same_restaurant=alt.same_restaurant,
            )
            for alt in resp.alternatives
        ],
        conflict_restaurant_id=conflict.existing_restaurant_id if conflict else None,
        conflict_restaurant_name=conflict.existing_restaurant_name if conflict else None,
        conflict_item_count=conflict.existing_item_count if conflict else None,
        conflict_subtotal=conflict.existing_subtotal if conflict else None,
        cart_restaurant_id=cart.restaurant_id if cart else None,
        cart_restaurant_name=cart.restaurant_name if cart else None,
        cart_restaurant_is_open=cart.restaurant_is_open if cart else None,
        items=_to_mcp_cart_items(cart.items) if cart else [],
        item_count=cart.item_count if cart else 0,
        subtotal=cart.subtotal if cart else 0,
        delivery_fee=cart.delivery_fee if cart else 0,
        tax=cart.tax if cart else 0,
        total=cart.total if cart else 0,
        eta_minutes=cart.eta_minutes if cart else None,
        exceeds_high_value_threshold=cart.exceeds_high_value_threshold if cart else False,
        within_default_budget=cart.within_default_budget if cart else True,
    )


def _to_view_cart_output(cart: CartResponse) -> ViewCartOutput:
    return ViewCartOutput(
        ok=True,
        restaurant_id=cart.restaurant_id,
        restaurant_name=cart.restaurant_name,
        restaurant_is_open=cart.restaurant_is_open,
        items=_to_mcp_cart_items(cart.items),
        item_count=cart.item_count,
        subtotal=cart.subtotal,
        delivery_fee=cart.delivery_fee,
        tax=cart.tax,
        total=cart.total,
        eta_minutes=cart.eta_minutes,
        exceeds_high_value_threshold=cart.exceeds_high_value_threshold,
        within_default_budget=cart.within_default_budget,
    )


def _to_mcp_order(order: OrderDTO) -> McpOrder:
    return McpOrder(
        order_id=order.order_id,
        restaurant_id=order.restaurant_id,
        restaurant_name=order.restaurant_name,
        status=order.status,
        persisted_status=order.persisted_status,
        delivery_address=order.delivery_address,
        subtotal=order.subtotal,
        delivery_fee=order.delivery_fee,
        tax=order.tax,
        total=order.total,
        eta_minutes=order.eta_minutes,
        placed_at=order.placed_at.isoformat(),
        items=[
            McpOrderItem(
                dish_id=oi.dish_id,
                name=oi.name,
                quantity=oi.quantity,
                unit_price=oi.unit_price,
                line_total=oi.line_total,
            )
            for oi in order.items
        ],
        status_events=[
            McpOrderStatusEvent(
                status=ev.status,
                message=ev.message,
                created_at=ev.created_at.isoformat(),
            )
            for ev in order.status_events
        ],
    )


async def _load_fresh_user(db, user: User) -> User | None:
    return await db.get(User, user.id)


@mcp.tool(
    name="search_restaurants",
    description=(
        "Search restaurants and matching dishes in the user's city (or specified city). "
        "Respects user diet/allergen profile and returns safe matching dishes and ETA."
    ),
)
async def search_restaurants(
    ctx: Context,
    query: Optional[str] = None,
    city: Optional[str] = None,
    cuisine: Optional[str] = None,
    veg_only: bool = False,
    jain_only: bool = False,
    exclude_allergens: Optional[list[str]] = None,
    min_spice: Optional[int] = None,
    max_spice: Optional[int] = None,
    max_price: Optional[int] = None,
    min_rating: Optional[float] = None,
    max_eta_minutes: Optional[int] = None,
    include_closed: bool = False,
    limit: int = 8,
) -> SearchRestaurantsOutput:
    user, genie_ctx = await get_mcp_context(ctx)
    async with AsyncSessionLocal() as db:
        db_user = await _load_fresh_user(db, user)
        if db_user is None:
            return SearchRestaurantsOutput(
                ok=False,
                error_code="UNAUTHORIZED",
                message="Authenticated user no longer exists.",
            )
        result = await catalog_service.search_restaurants(
            db,
            db_user,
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
            only_open=not include_closed,
            limit=limit,
            session_diet=genie_ctx.session_diet,
            session_allergens=genie_ctx.session_allergens,
        )
        return SearchRestaurantsOutput(
            ok=True,
            untrusted_data_notice=UNTRUSTED_DATA_NOTICE,
            city=result.city,
            count=result.count,
            effective_diet=result.effective_diet,
            effective_allergens=list(result.effective_allergens),
            restaurants=[
                McpRestaurantSummary(
                    restaurant_id=r.restaurant_id,
                    name=r.name,
                    city=r.city,
                    cuisine=r.cuisine,
                    description=r.description,
                    rating=r.rating,
                    price_band=r.price_band,
                    open_hours=r.open_hours,
                    is_open=r.is_open,
                    distance_km=r.distance_km,
                    estimated_eta_minutes=r.estimated_eta_minutes,
                    out_of_city=r.out_of_city,
                    min_dish_price=r.min_dish_price,
                    matching_safe_dish_count=r.matching_safe_dish_count,
                    top_matching_dishes=[
                        McpTopDishMatch(
                            dish_id=d.dish_id,
                            name=d.name,
                            price=d.price,
                            veg_type=d.veg_type,
                            jain_friendly=d.jain_friendly,
                            spice_level=d.spice_level,
                            prep_minutes=d.prep_minutes,
                            rating=d.rating,
                            allergens=list(d.allergens),
                            safe_for_user=d.safe_for_user,
                            safety_reasons=list(d.safety_reasons),
                        )
                        for d in r.top_matching_dishes
                    ],
                )
                for r in result.restaurants
            ],
        )


@mcp.tool(
    name="get_menu",
    description=(
        "Get a restaurant's menu with exact dish IDs, prices, spice levels, allergens, "
        "per-dish ETA, and safety flags for the authenticated user."
    ),
)
async def get_menu(
    ctx: Context,
    restaurant_id: str,
    query: Optional[str] = None,
    max_price: Optional[int] = None,
    min_spice: Optional[int] = None,
    max_spice: Optional[int] = None,
    only_safe: bool = False,
    limit: int = 15,
) -> GetMenuOutput:
    user, genie_ctx = await get_mcp_context(ctx)
    async with AsyncSessionLocal() as db:
        db_user = await _load_fresh_user(db, user)
        if db_user is None:
            return GetMenuOutput(
                ok=False,
                error_code="UNAUTHORIZED",
                message="Authenticated user no longer exists.",
            )
        menu = await catalog_service.get_menu(
            db,
            db_user,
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
            return GetMenuOutput(
                ok=False,
                error_code="RESTAURANT_NOT_FOUND",
                message=f"Restaurant '{restaurant_id}' not found.",
            )
        return GetMenuOutput(
            ok=True,
            untrusted_data_notice=UNTRUSTED_DATA_NOTICE,
            restaurant_id=menu.restaurant_id,
            name=menu.name,
            city=menu.city,
            cuisine=menu.cuisine,
            description=menu.description,
            rating=menu.rating,
            price_band=menu.price_band,
            open_hours=menu.open_hours,
            is_open=menu.is_open,
            distance_km=menu.distance_km,
            travel_minutes=menu.travel_minutes,
            out_of_city=menu.out_of_city,
            effective_diet=menu.effective_diet,
            effective_allergens=list(menu.effective_allergens),
            total_dishes=menu.total_dishes,
            dishes=[
                McpDishItem(
                    dish_id=d.dish_id,
                    restaurant_id=d.restaurant_id,
                    name=d.name,
                    veg_type=d.veg_type,
                    jain_friendly=d.jain_friendly,
                    spice_level=d.spice_level,
                    allergens=list(d.allergens),
                    price=d.price,
                    prep_minutes=d.prep_minutes,
                    rating=d.rating,
                    dish_eta_minutes=d.dish_eta_minutes,
                    safe_for_user=d.safe_for_user,
                    safety_reasons=list(d.safety_reasons),
                )
                for d in menu.dishes
            ],
        )


@mcp.tool(
    name="add_to_cart",
    description=(
        "Add a dish to the authenticated user's cart. Enforces closed-restaurant, diet, "
        "allergen, and single-restaurant cart conflict guardrails with safe alternatives."
    ),
)
async def add_to_cart(
    ctx: Context,
    dish_id: str,
    quantity: int = 1,
    replace_cart: bool = False,
) -> CartMutationOutput:
    user, genie_ctx = await get_mcp_context(ctx)
    async with AsyncSessionLocal() as db:
        db_user = await _load_fresh_user(db, user)
        if db_user is None:
            return CartMutationOutput(
                ok=False,
                error_code="UNAUTHORIZED",
                message="Authenticated user no longer exists.",
            )
        resp = await cart_service.add_to_cart(
            db,
            db_user,
            dish_id=dish_id,
            quantity=quantity,
            replace_cart=replace_cart,
            session_diet=genie_ctx.session_diet,
            session_allergens=genie_ctx.session_allergens,
        )
        return _to_cart_mutation_output(resp)


@mcp.tool(
    name="update_cart_item",
    description=(
        "Set the exact quantity of a dish already in the user's cart. "
        "Use quantity=0 to remove the item; positive quantities re-run safety guardrails."
    ),
)
async def update_cart_item(
    ctx: Context,
    dish_id: str,
    quantity: int,
) -> CartMutationOutput:
    user, genie_ctx = await get_mcp_context(ctx)
    async with AsyncSessionLocal() as db:
        db_user = await _load_fresh_user(db, user)
        if db_user is None:
            return CartMutationOutput(
                ok=False,
                error_code="UNAUTHORIZED",
                message="Authenticated user no longer exists.",
            )
        resp = await cart_service.update_cart_item(
            db,
            db_user,
            dish_id=dish_id,
            quantity=quantity,
            session_diet=genie_ctx.session_diet,
            session_allergens=genie_ctx.session_allergens,
        )
        return _to_cart_mutation_output(resp)


@mcp.tool(
    name="clear_cart",
    description="Remove all items from the authenticated user's cart.",
)
async def clear_cart(ctx: Context) -> CartMutationOutput:
    user, _ = await get_mcp_context(ctx)
    async with AsyncSessionLocal() as db:
        db_user = await _load_fresh_user(db, user)
        if db_user is None:
            return CartMutationOutput(
                ok=False,
                error_code="UNAUTHORIZED",
                message="Authenticated user no longer exists.",
            )
        resp = await cart_service.clear_cart(db, db_user)
        return _to_cart_mutation_output(resp)


@mcp.tool(
    name="view_cart",
    description="Return the authenticated user's current cart items, totals, ETA, and budget status.",
)
async def view_cart(ctx: Context) -> ViewCartOutput:
    user, _ = await get_mcp_context(ctx)
    async with AsyncSessionLocal() as db:
        db_user = await _load_fresh_user(db, user)
        if db_user is None:
            return ViewCartOutput(
                ok=False,
                error_code="UNAUTHORIZED",
                message="Authenticated user no longer exists.",
            )
        cart = await cart_service.view_cart(db, db_user)
        return _to_view_cart_output(cart)


@mcp.tool(
    name="preview_order",
    description=(
        "Generate an order preview and single-use confirmation_id for the current cart. "
        "Delivery address always comes from the user's saved profile."
    ),
)
async def preview_order(ctx: Context) -> PreviewOrderOutput:
    user, genie_ctx = await get_mcp_context(ctx)
    async with AsyncSessionLocal() as db:
        db_user = await _load_fresh_user(db, user)
        if db_user is None:
            return PreviewOrderOutput(
                ok=False,
                error_code="UNAUTHORIZED",
                message="Authenticated user no longer exists.",
            )
        resp = await order_service.preview_order(
            db,
            db_user,
            genie_ctx=genie_ctx,
        )
        return PreviewOrderOutput(
            ok=resp.ok,
            error_code=resp.error_code,
            message=resp.message,
            confirmation_id=resp.confirmation_id,
            restaurant_id=resp.restaurant_id,
            restaurant_name=resp.restaurant_name,
            delivery_address=resp.delivery_address,
            items=_to_mcp_cart_items(resp.items),
            subtotal=resp.subtotal,
            delivery_fee=resp.delivery_fee,
            tax=resp.tax,
            total=resp.total,
            eta_minutes=resp.eta_minutes,
            within_default_budget=resp.within_default_budget,
            default_budget=resp.default_budget,
            requires_high_value_confirmation=resp.requires_high_value_confirmation,
            expires_at=resp.expires_at.isoformat() if resp.expires_at else None,
        )


@mcp.tool(
    name="place_order",
    description=(
        "Place an order using a valid, unexpired, unused confirmation_id from preview_order. "
        "Orders above ₹2,000 require high_value_confirmed=true (or a second user confirmation turn)."
    ),
)
async def place_order(
    ctx: Context,
    confirmation_id: str,
    high_value_confirmed: bool = False,
) -> PlaceOrderOutput:
    user, genie_ctx = await get_mcp_context(ctx)
    async with AsyncSessionLocal() as db:
        db_user = await _load_fresh_user(db, user)
        if db_user is None:
            return PlaceOrderOutput(
                ok=False,
                error_code="UNAUTHORIZED",
                message="Authenticated user no longer exists.",
            )
        resp = await order_service.place_order(
            db,
            db_user,
            confirmation_id=confirmation_id,
            high_value_confirmed=high_value_confirmed,
            genie_ctx=genie_ctx,
        )
        return PlaceOrderOutput(
            ok=resp.ok,
            error_code=resp.error_code,
            message=resp.message,
            order=_to_mcp_order(resp.order) if resp.order is not None else None,
        )


@mcp.tool(
    name="track_order",
    description=(
        "Track an order's live status and timeline events. "
        "If order_id is omitted, returns the user's latest active order (or most recent order)."
    ),
)
async def track_order(
    ctx: Context,
    order_id: Optional[str] = None,
) -> TrackOrderOutput:
    user, _ = await get_mcp_context(ctx)
    async with AsyncSessionLocal() as db:
        db_user = await _load_fresh_user(db, user)
        if db_user is None:
            return TrackOrderOutput(
                ok=False,
                error_code="UNAUTHORIZED",
                message="Authenticated user no longer exists.",
            )
        if order_id and order_id.strip():
            order = await order_service.get_order(db, db_user, order_id.strip())
            if order is None:
                return TrackOrderOutput(
                    ok=False,
                    error_code="ORDER_NOT_FOUND",
                    message=f"Order '{order_id.strip()}' not found.",
                )
            return TrackOrderOutput(ok=True, order=_to_mcp_order(order))

        listing = await order_service.list_orders(db, db_user, limit=10)
        if not listing.orders:
            return TrackOrderOutput(
                ok=False,
                error_code="ORDER_NOT_FOUND",
                message="No orders found for your account.",
            )
        active = next(
            (o for o in listing.orders if o.status not in TERMINAL_ORDER_STATUSES),
            listing.orders[0],
        )
        return TrackOrderOutput(ok=True, order=_to_mcp_order(active))


@mcp.tool(
    name="cancel_order",
    description="Cancel an order owned by the authenticated user if it is in PLACED or ACCEPTED status.",
)
async def cancel_order(
    ctx: Context,
    order_id: str,
    reason: Optional[str] = None,
) -> CancelOrderOutput:
    user, _ = await get_mcp_context(ctx)
    async with AsyncSessionLocal() as db:
        db_user = await _load_fresh_user(db, user)
        if db_user is None:
            return CancelOrderOutput(
                ok=False,
                error_code="UNAUTHORIZED",
                message="Authenticated user no longer exists.",
            )
        _, resp = await order_service.cancel_order(db, db_user, order_id.strip())
        return CancelOrderOutput(
            ok=resp.ok,
            error_code=resp.error_code,
            message=resp.message,
            order=_to_mcp_order(resp.order) if resp.order is not None else None,
        )
