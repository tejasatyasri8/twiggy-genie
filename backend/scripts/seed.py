from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import sys
import uuid
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

# Allow running directly as `python scripts/seed.py` from `backend/`.
BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import settings
from app.db.models import (
    Dish,
    Order,
    OrderConfirmation,
    OrderItem,
    OrderStatusEvent,
    Restaurant,
    User,
)
from app.db.session import build_engine

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
logger = logging.getLogger("twiggy.seed")

DEMO_USER_EMAIL = "demo@twiggy.local"
DEMO_USER_PASSWORD = "demo-password-123"


def _sanitize_description(raw_text: str) -> str:
    """Use MOD-02's sanitize_untrusted_text once available; otherwise keep raw copy."""
    try:
        from app.core.guardrails import sanitize_untrusted_text
    except ImportError:
        return raw_text

    result = sanitize_untrusted_text(raw_text)
    if isinstance(result, tuple):
        return str(result[0])
    return str(result)


def _hash_demo_password(password: str) -> str:
    """Hash demo user password with Argon2 (matching MOD-03 security.py)."""
    try:
        from argon2 import PasswordHasher

        return PasswordHasher().hash(password)
    except ImportError:
        return f"sha256${hashlib.sha256(password.encode('utf-8')).hexdigest()}"


def _canonical_cart_hash(restaurant_id: str, items: list[dict[str, Any]]) -> str:
    payload = [
        {
            "dish_id": item["dish_id"],
            "quantity": item["quantity"],
            "unit_price": item["unit_price"],
            "restaurant_id": restaurant_id,
        }
        for item in sorted(items, key=lambda x: x["dish_id"])
    ]
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode("utf-8")).hexdigest()


def load_dataset(data_dir: Path | None = None) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    base = data_dir or settings.resolved_data_dir
    restaurants_path = base / "restaurants.json"
    dishes_path = base / "dishes.json"

    if not restaurants_path.exists() or not dishes_path.exists():
        raise FileNotFoundError(
            f"Dataset files not found in {base}. Expected restaurants.json and dishes.json."
        )

    restaurants = json.loads(restaurants_path.read_text(encoding="utf-8"))
    dishes = json.loads(dishes_path.read_text(encoding="utf-8"))
    return restaurants, dishes


def compute_city_centroids(restaurants: list[dict[str, Any]]) -> dict[str, tuple[float, float]]:
    coords: dict[str, list[tuple[float, float]]] = defaultdict(list)
    for row in restaurants:
        coords[row["city"]].append((float(row["lat"]), float(row["lng"])))
    centroids: dict[str, tuple[float, float]] = {}
    for city, points in sorted(coords.items()):
        avg_lat = sum(p[0] for p in points) / len(points)
        avg_lng = sum(p[1] for p in points) / len(points)
        centroids[city] = (round(avg_lat, 6), round(avg_lng, 6))
    return centroids


async def seed_restaurants(session: AsyncSession, restaurants: list[dict[str, Any]]) -> int:
    sanitized_used = False
    try:
        from app.core.guardrails import sanitize_untrusted_text  # noqa: F401

        sanitized_used = True
    except ImportError:
        pass

    records = [
        {
            "id": str(r["id"]),
            "name": str(r["name"]),
            "city": str(r["city"]),
            "cuisine": str(r["cuisine"]),
            "description": _sanitize_description(str(r["description"])),
            "description_raw": str(r["description"]),
            "lat": float(r["lat"]),
            "lng": float(r["lng"]),
            "rating": float(r["rating"]),
            "open_hours": str(r["open_hours"]),
            "is_open": bool(r["is_open"]),
            "price_band": int(r["price_band"]),
        }
        for r in restaurants
    ]

    stmt = pg_insert(Restaurant).values(records)
    upsert = stmt.on_conflict_do_update(
        index_elements=[Restaurant.id],
        set_={
            "name": stmt.excluded.name,
            "city": stmt.excluded.city,
            "cuisine": stmt.excluded.cuisine,
            "description": stmt.excluded.description,
            "description_raw": stmt.excluded.description_raw,
            "lat": stmt.excluded.lat,
            "lng": stmt.excluded.lng,
            "rating": stmt.excluded.rating,
            "open_hours": stmt.excluded.open_hours,
            "is_open": stmt.excluded.is_open,
            "price_band": stmt.excluded.price_band,
        },
    )
    await session.execute(upsert)
    if sanitized_used:
        logger.info("Applied sanitize_untrusted_text to restaurants.description.")
    else:
        logger.warning(
            "MOD-02 sanitize_untrusted_text not yet available; "
            "populated restaurants.description from raw text (re-run seed.py after MOD-02)."
        )
    return len(records)


async def seed_dishes(session: AsyncSession, dishes: list[dict[str, Any]]) -> int:
    records = [
        {
            "id": str(d["id"]),
            "restaurant_id": str(d["restaurant_id"]),
            "name": str(d["name"]),
            "veg_type": str(d["veg_type"]),
            "jain_friendly": bool(d["jain_friendly"]),
            "spice_level": int(d["spice_level"]),
            "allergens": [str(a).strip().lower() for a in (d.get("allergens") or [])],
            "price": int(d["price"]),
            "prep_minutes": int(d["prep_minutes"]),
            "rating": float(d["rating"]),
        }
        for d in dishes
    ]

    chunk_size = 500
    for idx in range(0, len(records), chunk_size):
        chunk = records[idx : idx + chunk_size]
        stmt = pg_insert(Dish).values(chunk)
        upsert = stmt.on_conflict_do_update(
            index_elements=[Dish.id],
            set_={
                "restaurant_id": stmt.excluded.restaurant_id,
                "name": stmt.excluded.name,
                "veg_type": stmt.excluded.veg_type,
                "jain_friendly": stmt.excluded.jain_friendly,
                "spice_level": stmt.excluded.spice_level,
                "allergens": stmt.excluded.allergens,
                "price": stmt.excluded.price,
                "prep_minutes": stmt.excluded.prep_minutes,
                "rating": stmt.excluded.rating,
            },
        )
        await session.execute(upsert)
    return len(records)


async def seed_demo_user(
    session: AsyncSession,
    centroids: dict[str, tuple[float, float]],
) -> None:
    """Idempotently seed 1 demo user with 3 historical DELIVERED veg orders for G2."""
    demo_city = "Bengaluru"
    demo_lat, demo_lng = centroids.get(demo_city, (12.9716, 77.5946))
    demo_address = "42 Indiranagar 100ft Rd, Bengaluru"

    existing_user = (
        await session.execute(select(User).where(User.email == DEMO_USER_EMAIL))
    ).scalar_one_or_none()

    if existing_user is None:
        user = User(
            id=uuid.uuid4(),
            email=DEMO_USER_EMAIL,
            password_hash=_hash_demo_password(DEMO_USER_PASSWORD),
            full_name="Demo Foodie",
            city=demo_city,
            address=demo_address,
            lat=demo_lat,
            lng=demo_lng,
            diet="veg",
            allergens=["peanut"],
            default_budget=600,
            is_eval_user=False,
        )
        session.add(user)
        await session.flush()
    else:
        user = existing_user

    # Pick open Bengaluru restaurants that have veg, peanut-free dishes.
    veg_safe_rows = (
        await session.execute(
            select(Dish, Restaurant)
            .join(Restaurant, Dish.restaurant_id == Restaurant.id)
            .where(
                Restaurant.city == demo_city,
                Restaurant.is_open.is_(True),
                Dish.veg_type == "veg",
                ~Dish.allergens.any("peanut"),
            )
            .order_by(Restaurant.id, Dish.id)
        )
    ).all()

    by_restaurant: dict[str, tuple[Restaurant, list[Dish]]] = {}
    for dish, restaurant in veg_safe_rows:
        entry = by_restaurant.setdefault(restaurant.id, (restaurant, []))
        if len(entry[1]) < 2:
            entry[1].append(dish)

    selected = list(by_restaurant.values())[:2]
    if not selected:
        logger.warning("No safe veg peanut-free dishes found in %s for demo orders.", demo_city)
        return

    now = datetime.now(timezone.utc)
    demo_specs = [
        ("ORD-DEM0000001", "conf_demo_000001", selected[0][0], selected[0][1][:1], 5),
        ("ORD-DEM0000002", "conf_demo_000002", selected[0][0], selected[0][1][:1], 2),
        (
            "ORD-DEM0000003",
            "conf_demo_000003",
            selected[-1][0],
            selected[-1][1][:2] if len(selected[-1][1]) >= 2 else selected[-1][1][:1],
            1,
        ),
    ]

    for order_id, conf_id, restaurant, chosen_dishes, days_ago in demo_specs:
        existing_order = await session.get(Order, order_id)
        if existing_order is not None:
            continue

        placed_at = now - timedelta(days=days_ago)
        items_payload = [
            {
                "dish_id": d.id,
                "name": d.name,
                "quantity": 1,
                "unit_price": d.price,
                "line_total": d.price,
            }
            for d in chosen_dishes
        ]
        subtotal = sum(item["line_total"] for item in items_payload)
        eta_minutes = max(d.prep_minutes for d in chosen_dishes) + 10

        confirmation = OrderConfirmation(
            id=conf_id,
            user_id=user.id,
            restaurant_id=restaurant.id,
            cart_snapshot_json={
                "restaurant_id": restaurant.id,
                "items": items_payload,
                "subtotal": subtotal,
                "delivery_fee": 0,
                "tax": 0,
                "total": subtotal,
                "eta_minutes": eta_minutes,
            },
            cart_snapshot_hash=_canonical_cart_hash(restaurant.id, items_payload),
            total_amount=subtotal,
            requires_high_value_confirmation=subtotal > settings.high_value_threshold_inr,
            preview_turn_id=None,
            high_value_ack_turn_id=None,
            expires_at=placed_at + timedelta(minutes=10),
            used_at=placed_at,
            created_at=placed_at,
        )
        session.add(confirmation)
        await session.flush()

        order = Order(
            id=order_id,
            user_id=user.id,
            restaurant_id=restaurant.id,
            confirmation_id=conf_id,
            status="DELIVERED",
            delivery_address=demo_address,
            subtotal_amount=subtotal,
            delivery_fee=0,
            tax_amount=0,
            total_amount=subtotal,
            eta_minutes=eta_minutes,
            placed_at=placed_at,
            next_transition_at=None,
            created_at=placed_at,
            updated_at=placed_at + timedelta(minutes=30),
        )
        session.add(order)
        await session.flush()

        for item in items_payload:
            session.add(
                OrderItem(
                    order_id=order_id,
                    dish_id=item["dish_id"],
                    dish_name_snapshot=item["name"],
                    quantity=item["quantity"],
                    unit_price=item["unit_price"],
                    line_total=item["line_total"],
                )
            )

        for idx, (status_val, msg) in enumerate(
            [
                ("PLACED", "Order placed."),
                ("ACCEPTED", "Restaurant accepted your order."),
                ("PREPARING", "Chef is preparing your meal."),
                ("OUT_FOR_DELIVERY", "Rider is on the way."),
                ("DELIVERED", "Order delivered."),
            ]
        ):
            session.add(
                OrderStatusEvent(
                    order_id=order_id,
                    status=status_val,
                    message=msg,
                    created_at=placed_at + timedelta(minutes=idx * 6),
                )
            )

    logger.info("Seeded demo user (%s) with historical DELIVERED orders.", DEMO_USER_EMAIL)


async def seed_all(
    data_dir: Path | None = None,
    include_demo_user: bool | None = None,
) -> dict[str, Any]:
    restaurants, dishes = load_dataset(data_dir)
    centroids = compute_city_centroids(restaurants)
    should_seed_demo = settings.seed_demo_user if include_demo_user is None else include_demo_user

    direct_engine = build_engine(pool_mode="direct")
    direct_session_factory = async_sessionmaker(
        bind=direct_engine,
        class_=AsyncSession,
        expire_on_commit=False,
    )
    try:
        async with direct_session_factory() as session:
            async with session.begin():
                r_count = await seed_restaurants(session, restaurants)
                d_count = await seed_dishes(session, dishes)
                if should_seed_demo:
                    await seed_demo_user(session, centroids)
    finally:
        await direct_engine.dispose()

    logger.info("Seed complete: %d restaurants, %d dishes.", r_count, d_count)
    for city, (lat, lng) in centroids.items():
        logger.info("Centroid %-10s -> (%.6f, %.6f)", city, lat, lng)

    return {
        "restaurants": r_count,
        "dishes": d_count,
        "centroids": centroids,
    }


def main() -> None:
    asyncio.run(seed_all())


if __name__ == "__main__":
    main()
