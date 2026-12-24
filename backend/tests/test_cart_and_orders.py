from __future__ import annotations

import asyncio
import uuid

import httpx
import pytest
from sqlalchemy import select

from app.api.router import create_rest_app
from app.core.config import settings
from app.db.models import Dish, Restaurant
from app.db.session import AsyncSessionLocal, engine


@pytest.fixture(autouse=True)
async def _dispose_shared_engine() -> None:
    yield
    await engine.dispose()


async def _find_dish(
    *,
    is_open: bool = True,
    veg_type: str | None = None,
    allergens_empty: bool = False,
    allergen_contains: str | None = None,
    exclude_restaurant_id: str | None = None,
    min_price: int = 0,
) -> tuple[Dish, Restaurant]:
    async with AsyncSessionLocal() as session:
        stmt = (
            select(Dish, Restaurant)
            .join(Restaurant, Dish.restaurant_id == Restaurant.id)
            .where(Restaurant.is_open.is_(is_open), Dish.price >= min_price)
        )
        if veg_type is not None:
            stmt = stmt.where(Dish.veg_type == veg_type)
        if exclude_restaurant_id is not None:
            stmt = stmt.where(Restaurant.id != exclude_restaurant_id)
        rows = (await session.execute(stmt.limit(200))).all()
        for dish, rest in rows:
            if allergens_empty and dish.allergens:
                continue
            if allergen_contains and allergen_contains not in (dish.allergens or []):
                continue
            return dish, rest
    raise AssertionError("No matching test dish found in seeded DB")


async def _signup(client: httpx.AsyncClient, *, diet: str = "nonveg", allergens=None, budget=None) -> tuple[str, dict]:
    email = f"order-{uuid.uuid4().hex[:8]}@twiggy.local"
    r = await client.post(
        "/api/auth/signup",
        json={
            "email": email,
            "password": "secretpassword",
            "full_name": "Order Tester",
            "city": "Bengaluru",
            "address": "42 Indiranagar 100ft Rd, Bengaluru",
            "diet": diet,
            "allergens": allergens or [],
            "default_budget": budget,
        },
    )
    assert r.status_code == 201, r.text
    data = r.json()
    return data["token"], data["user"]


def _genie_headers(token: str, turn_id: str, confirmed: bool) -> dict[str, str]:
    return {
        "Authorization": f"Bearer {token}",
        "X-Genie-Internal-Auth": settings.genie_internal_auth_secret,
        "X-Genie-Turn-Id": turn_id,
        "X-Genie-User-Confirmed": "true" if confirmed else "false",
    }


async def test_cart_pricing_conflict_update_and_safety_blocks() -> None:
    app = create_rest_app(enable_simulator=False)
    safe_dish, safe_rest = await _find_dish(is_open=True, veg_type="veg", allergens_empty=True)
    other_dish, _ = await _find_dish(
        is_open=True,
        veg_type="veg",
        allergens_empty=True,
        exclude_restaurant_id=safe_rest.id,
    )
    closed_dish, _ = await _find_dish(is_open=False)
    peanut_dish, _ = await _find_dish(is_open=True, allergen_contains="peanut")
    nonveg_dish, _ = await _find_dish(is_open=True, veg_type="nonveg")

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        token, _ = await _signup(client, diet="veg", allergens=["nuts"])
        headers = {"Authorization": f"Bearer {token}"}

        # Closed restaurant blocked
        r_closed = await client.post(
            "/api/cart/items",
            headers=headers,
            json={"dish_id": closed_dish.id, "quantity": 1},
        )
        assert r_closed.status_code == 400
        assert r_closed.json()["error_code"] == "RESTAURANT_CLOSED"

        # Allergen blocked with alternatives
        r_all = await client.post(
            "/api/cart/items",
            headers=headers,
            json={"dish_id": peanut_dish.id, "quantity": 1},
        )
        assert r_all.status_code == 400
        assert r_all.json()["error_code"] == "ALLERGEN_VIOLATION"
        assert len(r_all.json()["alternatives"]) <= 3

        # Diet blocked
        r_diet = await client.post(
            "/api/cart/items",
            headers=headers,
            json={"dish_id": nonveg_dish.id, "quantity": 1},
        )
        assert r_diet.status_code == 400
        assert r_diet.json()["error_code"] == "DIET_VIOLATION"

        # Add safe dish -> delivery_fee == 0, tax == 0, total == subtotal
        r_add = await client.post(
            "/api/cart/items",
            headers=headers,
            json={"dish_id": safe_dish.id, "quantity": 1},
        )
        assert r_add.status_code == 200
        cart = r_add.json()["cart"]
        assert cart["delivery_fee"] == 0
        assert cart["tax"] == 0
        assert cart["total"] == cart["subtotal"] == safe_dish.price

        # Exact quantity update (1 -> 2, NOT 3)
        r_upd = await client.patch(
            f"/api/cart/items/{safe_dish.id}",
            headers=headers,
            json={"quantity": 2},
        )
        assert r_upd.status_code == 200
        assert r_upd.json()["cart"]["items"][0]["quantity"] == 2

        # Cross-restaurant conflict when replace_cart=False
        r_conf = await client.post(
            "/api/cart/items",
            headers=headers,
            json={"dish_id": other_dish.id, "quantity": 1, "replace_cart": False},
        )
        assert r_conf.status_code == 409
        assert r_conf.json()["error_code"] == "CART_CONFLICT"
        assert r_conf.json()["conflict"]["existing_restaurant_id"] == safe_rest.id

        # Replace cart cleanly
        r_rep = await client.post(
            "/api/cart/items",
            headers=headers,
            json={"dish_id": other_dish.id, "quantity": 1, "replace_cart": True},
        )
        assert r_rep.status_code == 200
        assert r_rep.json()["cart"]["items"][0]["dish_id"] == other_dish.id

        # Quantity 0 removes item
        r_zero = await client.patch(
            f"/api/cart/items/{other_dish.id}",
            headers=headers,
            json={"quantity": 0},
        )
        assert r_zero.status_code == 200
        assert r_zero.json()["cart"]["items"] == []


async def test_confirmation_invalidation_hash_mismatch_and_concurrency() -> None:
    app = create_rest_app(enable_simulator=False)
    safe_dish, _ = await _find_dish(is_open=True, veg_type="veg", allergens_empty=True)

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        token, user = await _signup(client, diet="veg")
        headers = {"Authorization": f"Bearer {token}"}

        await client.post(
            "/api/cart/items",
            headers=headers,
            json={"dish_id": safe_dish.id, "quantity": 1},
        )

        # First preview invalidated by second preview
        p1 = (await client.post("/api/orders/preview", headers=headers)).json()
        p2 = (await client.post("/api/orders/preview", headers=headers)).json()
        assert p1["ok"] is True and p2["ok"] is True

        old_try = await client.post(
            "/api/orders",
            headers=headers,
            json={"confirmation_id": p1["confirmation_id"]},
        )
        assert old_try.status_code == 409
        assert old_try.json()["error_code"] == "INVALID_OR_EXPIRED_CONFIRMATION"

        # Editing cart after preview -> CART_CHANGED or invalidated
        await client.patch(
            f"/api/cart/items/{safe_dish.id}",
            headers=headers,
            json={"quantity": 2},
        )
        stale_try = await client.post(
            "/api/orders",
            headers=headers,
            json={"confirmation_id": p2["confirmation_id"]},
        )
        assert stale_try.status_code == 409

        # Fresh preview + concurrent double place_order -> exactly 1 succeeds, 1 fails
        p3 = (await client.post("/api/orders/preview", headers=headers)).json()
        cid = p3["confirmation_id"]
        res_a, res_b = await asyncio.gather(
            client.post("/api/orders", headers=headers, json={"confirmation_id": cid}),
            client.post("/api/orders", headers=headers, json={"confirmation_id": cid}),
        )
        statuses = sorted([res_a.status_code, res_b.status_code])
        assert statuses == [201, 409], f"Expected [201, 409], got {statuses}"
        winner = res_a.json() if res_a.status_code == 201 else res_b.json()
        assert winner["order"]["delivery_address"] == user["address"]
        assert winner["order"]["order_id"].startswith("ORD-")


async def test_genie_turn_lock_high_value_and_external_mcp_gate() -> None:
    app = create_rest_app(enable_simulator=False)
    exp_dish, _ = await _find_dish(is_open=True, veg_type="veg", allergens_empty=True, min_price=250)
    qty = (2100 // exp_dish.price) + 1

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        # --- Genie 3-turn lock for > ₹2,000 ---
        token, _ = await _signup(client, diet="veg")
        headers = {"Authorization": f"Bearer {token}"}
        await client.post(
            "/api/cart/items",
            headers=headers,
            json={"dish_id": exp_dish.id, "quantity": qty},
        )

        # Turn 1: preview
        p = await client.post("/api/orders/preview", headers=_genie_headers(token, "T1", False))
        assert p.status_code == 200
        assert p.json()["requires_high_value_confirmation"] is True
        cid = p.json()["confirmation_id"]

        # Turn 1: same-turn place blocked
        same_t = await client.post(
            "/api/orders",
            headers=_genie_headers(token, "T1", True),
            json={"confirmation_id": cid},
        )
        assert same_t.status_code == 409
        assert same_t.json()["error_code"] == "CONFIRMATION_SAME_TURN"

        # Turn 2: non-affirmative blocked
        non_aff = await client.post(
            "/api/orders",
            headers=_genie_headers(token, "T2", False),
            json={"confirmation_id": cid},
        )
        assert non_aff.status_code == 409
        assert non_aff.json()["error_code"] == "USER_CONFIRMATION_REQUIRED"

        # Turn 2: affirmative persists high_value_ack_turn_id and requests 2nd confirmation
        hv1 = await client.post(
            "/api/orders",
            headers=_genie_headers(token, "T2", True),
            json={"confirmation_id": cid},
        )
        assert hv1.status_code == 409
        assert hv1.json()["error_code"] == "HIGH_VALUE_CONFIRMATION_REQUIRED"

        # Turn 2 retry still blocked
        hv1_retry = await client.post(
            "/api/orders",
            headers=_genie_headers(token, "T2", True),
            json={"confirmation_id": cid},
        )
        assert hv1_retry.status_code == 409
        assert hv1_retry.json()["error_code"] == "HIGH_VALUE_CONFIRMATION_REQUIRED"

        # Turn 3 affirmative succeeds!
        ok_t3 = await client.post(
            "/api/orders",
            headers=_genie_headers(token, "T3", True),
            json={"confirmation_id": cid},
        )
        assert ok_t3.status_code == 201, ok_t3.text

        # --- External MCP path (no internal auth header) ---
        token2, _ = await _signup(client, diet="veg")
        headers2 = {"Authorization": f"Bearer {token2}"}
        await client.post(
            "/api/cart/items",
            headers=headers2,
            json={"dish_id": exp_dish.id, "quantity": qty},
        )
        p2 = (await client.post("/api/orders/preview", headers=headers2)).json()
        cid2 = p2["confirmation_id"]

        blocked_ext = await client.post(
            "/api/orders",
            headers=headers2,
            json={"confirmation_id": cid2, "high_value_confirmed": False},
        )
        assert blocked_ext.status_code == 409
        assert blocked_ext.json()["error_code"] == "HIGH_VALUE_CONFIRMATION_REQUIRED"

        ok_ext = await client.post(
            "/api/orders",
            headers=headers2,
            json={"confirmation_id": cid2, "high_value_confirmed": True},
        )
        assert ok_ext.status_code == 201


async def test_foreign_order_404_and_cancel_rules() -> None:
    app = create_rest_app(enable_simulator=False)
    safe_dish, _ = await _find_dish(is_open=True, veg_type="veg", allergens_empty=True)

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        tok_a, _ = await _signup(client, diet="veg")
        tok_b, _ = await _signup(client, diet="veg")
        h_a = {"Authorization": f"Bearer {tok_a}"}
        h_b = {"Authorization": f"Bearer {tok_b}"}

        await client.post("/api/cart/items", headers=h_a, json={"dish_id": safe_dish.id, "quantity": 1})
        cid = (await client.post("/api/orders/preview", headers=h_a)).json()["confirmation_id"]
        placed = (await client.post("/api/orders", headers=h_a, json={"confirmation_id": cid})).json()
        oid = placed["order"]["order_id"]

        # Foreign user gets 404 (not 403)
        assert (await client.get(f"/api/orders/{oid}", headers=h_b)).status_code == 404
        assert (await client.post(f"/api/orders/{oid}/cancel", headers=h_b)).status_code == 404

        # Owner can cancel in PLACED
        cancel_ok = await client.post(f"/api/orders/{oid}/cancel", headers=h_a)
        assert cancel_ok.status_code == 200
        assert cancel_ok.json()["order"]["status"] == "CANCELLED"

        # Cancelling already-cancelled order -> 409
        cancel_again = await client.post(f"/api/orders/{oid}/cancel", headers=h_a)
        assert cancel_again.status_code == 409
