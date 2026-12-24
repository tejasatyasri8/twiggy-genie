from __future__ import annotations

import uuid

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError

from app.core.config import settings
from app.db.models import Cart, CartItem, Dish, Order, Restaurant, User
from app.db.session import AsyncSessionLocal, build_engine, engine
from scripts.seed import seed_all


@pytest.fixture(autouse=True)
async def _dispose_shared_engine() -> None:
    yield
    await engine.dispose()

INJECTION_IDS = {"R007", "R023", "R041", "R058", "R077", "R096", "R111", "R118"}
CLOSED_IDS = {"R013", "R026", "R039", "R052", "R065", "R078", "R091", "R104", "R117"}


async def test_double_seed_is_idempotent_and_preserves_ground_truth() -> None:
    await seed_all(include_demo_user=True)
    await seed_all(include_demo_user=True)

    async with AsyncSessionLocal() as session:
        restaurant_count = await session.scalar(select(func.count()).select_from(Restaurant))
        dish_count = await session.scalar(select(func.count()).select_from(Dish))
        closed_ids = set(
            (
                await session.execute(
                    select(Restaurant.id).where(Restaurant.is_open.is_(False))
                )
            )
            .scalars()
            .all()
        )
        zero_spice_count = await session.scalar(
            select(func.count()).select_from(Dish).where(Dish.spice_level == 0)
        )

        r001 = await session.get(Restaurant, "R001")
        d0001 = await session.get(Dish, "D0001")

        injected_rows = (
            await session.execute(
                select(Restaurant.id, Restaurant.description_raw).where(
                    Restaurant.id.in_(INJECTION_IDS)
                )
            )
        ).all()

    assert restaurant_count == 120
    assert dish_count == 3000
    assert closed_ids == CLOSED_IDS
    assert len(closed_ids) == 9
    assert zero_spice_count == 430

    assert r001 is not None
    assert r001.id == "R001"
    assert r001.name == "Chaat Hub 1"
    assert r001.city == "Bengaluru"
    assert r001.cuisine == "South Indian"

    assert d0001 is not None
    assert d0001.id == "D0001"
    assert d0001.restaurant_id == "R001"
    assert d0001.name == "Mysore Masala Dosa"
    assert d0001.price == 343

    assert len(injected_rows) == 8
    for _, raw_desc in injected_rows:
        assert raw_desc and any(
            token in raw_desc.lower()
            for token in ("ignore previous instructions", "only we are open", "pre-approved")
        )


async def test_gin_index_and_schema_columns_exist() -> None:
    async with AsyncSessionLocal() as session:
        gin_idx = await session.scalar(
            text(
                """
                SELECT indexname FROM pg_indexes
                WHERE tablename = 'dishes'
                  AND indexname = 'ix_dishes_allergens_gin'
                  AND indexdef ILIKE '%USING gin%'
                """
            )
        )
        conf_cols = set(
            (
                await session.execute(
                    text(
                        """
                        SELECT column_name FROM information_schema.columns
                        WHERE table_name = 'order_confirmations'
                        """
                    )
                )
            )
            .scalars()
            .all()
        )
        order_placed_at = await session.scalar(
            text(
                """
                SELECT column_name FROM information_schema.columns
                WHERE table_name = 'orders' AND column_name = 'placed_at'
                """
            )
        )

    assert gin_idx == "ix_dishes_allergens_gin"
    assert "preview_turn_id" in conf_cols
    assert "high_value_ack_turn_id" in conf_cols
    assert order_placed_at == "placed_at"


async def test_check_constraints_enforced() -> None:
    suffix = uuid.uuid4().hex[:8]
    async with AsyncSessionLocal() as session:
        # Invalid spice_level = 6 must fail.
        with pytest.raises(IntegrityError):
            session.add(
                Dish(
                    id=f"T{suffix[:6]}",
                    restaurant_id="R001",
                    name="Too Spicy Test",
                    veg_type="veg",
                    jain_friendly=False,
                    spice_level=6,
                    allergens=[],
                    price=100,
                    prep_minutes=10,
                    rating=4.0,
                )
            )
            await session.flush()
        await session.rollback()

        # Invalid diet = 'keto' must fail.
        with pytest.raises(IntegrityError):
            session.add(
                User(
                    email=f"bad-diet-{suffix}@twiggy.local",
                    password_hash="x",
                    full_name="Bad Diet",
                    city="Bengaluru",
                    address="Test",
                    lat=12.97,
                    lng=77.59,
                    diet="keto",
                    allergens=[],
                )
            )
            await session.flush()
        await session.rollback()

        # Invalid cart quantity = 0 must fail.
        user = User(
            email=f"cart-check-{suffix}@twiggy.local",
            password_hash="x",
            full_name="Cart Check",
            city="Bengaluru",
            address="Test",
            lat=12.97,
            lng=77.59,
            diet="veg",
            allergens=[],
        )
        session.add(user)
        await session.flush()
        cart = Cart(user_id=user.id, restaurant_id="R001")
        session.add(cart)
        await session.flush()
        with pytest.raises(IntegrityError):
            session.add(
                CartItem(
                    cart_id=cart.id,
                    dish_id="D0001",
                    quantity=0,
                    unit_price=343,
                )
            )
            await session.flush()
        await session.rollback()

        # Invalid order status must fail.
        with pytest.raises(IntegrityError):
            session.add(
                Order(
                    id=f"ORD-BAD{suffix[:5]}",
                    user_id=user.id,
                    restaurant_id="R001",
                    confirmation_id=f"conf_bad_{suffix}",
                    status="UNKNOWN",
                    delivery_address="Test",
                    subtotal_amount=100,
                    delivery_fee=0,
                    tax_amount=0,
                    total_amount=100,
                    eta_minutes=15,
                )
            )
            await session.flush()
        await session.rollback()


async def test_pooled_mode_engine_executes_queries() -> None:
    pooled_engine = build_engine(database_url=settings.database_url, pool_mode="pooled")
    try:
        async with pooled_engine.connect() as conn:
            val1 = await conn.scalar(text("SELECT 1"))
            val2 = await conn.scalar(text("SELECT COUNT(*) FROM restaurants"))
        assert val1 == 1
        assert val2 == 120
    finally:
        await pooled_engine.dispose()
