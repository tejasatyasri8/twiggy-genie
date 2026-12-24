from __future__ import annotations

import uuid

import httpx
import pytest
from sqlalchemy import select

from app.api.router import create_rest_app
from app.db.models import Dish, Restaurant
from app.db.session import AsyncSessionLocal, engine


@pytest.fixture(autouse=True)
async def _dispose_shared_engine() -> None:
    yield
    await engine.dispose()


async def test_preferences_re_filters_after_diet_and_allergen_change() -> None:
    # Find one open restaurant with both a safe veg allergen-free dish and a peanut dish.
    async with AsyncSessionLocal() as session:
        rests = (
            await session.execute(select(Restaurant).where(Restaurant.is_open.is_(True)).limit(40))
        ).scalars().all()
        safe_dish = None
        peanut_dish = None
        for r in rests:
            dishes = (
                await session.execute(select(Dish).where(Dish.restaurant_id == r.id))
            ).scalars().all()
            s = next((d for d in dishes if d.veg_type == "veg" and not d.allergens), None)
            p = next((d for d in dishes if "peanut" in (d.allergens or [])), None)
            if s and p:
                safe_dish, peanut_dish = s, p
                break
    assert safe_dish is not None and peanut_dish is not None

    app = create_rest_app(enable_simulator=False)
    email = f"pref-{uuid.uuid4().hex[:8]}@twiggy.local"
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        reg = await client.post(
            "/api/auth/signup",
            json={
                "email": email,
                "password": "secretpassword",
                "full_name": "Pref User",
                "city": "Bengaluru",
                "address": "10 Koramangala",
                "diet": "nonveg",
                "allergens": [],
            },
        )
        assert reg.status_code == 201
        headers = {"Authorization": f"Bearer {reg.json()['token']}"}

        # Order both dishes from same restaurant
        assert (
            await client.post(
                "/api/cart/items",
                headers=headers,
                json={"dish_id": safe_dish.id, "quantity": 1},
            )
        ).status_code == 200
        assert (
            await client.post(
                "/api/cart/items",
                headers=headers,
                json={"dish_id": peanut_dish.id, "quantity": 1},
            )
        ).status_code == 200

        prev = (await client.post("/api/orders/preview", headers=headers)).json()
        placed = await client.post(
            "/api/orders",
            headers=headers,
            json={"confirmation_id": prev["confirmation_id"], "high_value_confirmed": True},
        )
        assert placed.status_code == 201

        # Before allergen change, both dishes appear
        prefs_before = (await client.get("/api/profile/preferences", headers=headers)).json()
        dish_ids_before = {d["dish_id"] for d in prefs_before["favorite_dishes"]}
        assert safe_dish.id in dish_ids_before
        assert peanut_dish.id in dish_ids_before
        assert prefs_before["usual_combo"] is not None

        # Add peanut allergy -> peanut_dish must disappear from favorites & usual_combo
        patch = await client.patch(
            "/api/profile",
            headers=headers,
            json={"allergens": ["nuts"]},
        )
        assert patch.status_code == 200

        prefs_after = (await client.get("/api/profile/preferences", headers=headers)).json()
        dish_ids_after = {d["dish_id"] for d in prefs_after["favorite_dishes"]}
        assert safe_dish.id in dish_ids_after
        assert peanut_dish.id not in dish_ids_after
        if prefs_after["usual_combo"] is not None:
            combo_ids = {d["dish_id"] for d in prefs_after["usual_combo"]["items"]}
            assert peanut_dish.id not in combo_ids
