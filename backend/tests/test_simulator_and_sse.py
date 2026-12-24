from __future__ import annotations

import asyncio
import json
import uuid
from datetime import datetime, timedelta, timezone

import httpx
import pytest
from sqlalchemy import func, select

from app.api.router import create_rest_app
from app.core.config import settings
from app.db.models import Dish, Order, OrderStatusEvent, Restaurant
from app.db.session import AsyncSessionLocal, engine
from app.services.simulator import advance_due_orders, compute_effective_status


@pytest.fixture(autouse=True)
async def _dispose_shared_engine() -> None:
    yield
    await engine.dispose()


def test_compute_effective_status_and_cancelled_invariant() -> None:
    t0 = datetime(2026, 1, 1, 12, 0, 0, tzinfo=timezone.utc)
    assert compute_effective_status(t0, "PLACED", step_seconds=8, now=t0) == "PLACED"
    assert compute_effective_status(t0, "PLACED", step_seconds=8, now=t0 + timedelta(seconds=8)) == "ACCEPTED"
    assert compute_effective_status(t0, "PLACED", step_seconds=8, now=t0 + timedelta(seconds=16)) == "PREPARING"
    assert compute_effective_status(t0, "PLACED", step_seconds=8, now=t0 + timedelta(seconds=24)) == "OUT_FOR_DELIVERY"
    assert compute_effective_status(t0, "PLACED", step_seconds=8, now=t0 + timedelta(seconds=40)) == "DELIVERED"
    # Cancelled orders are NEVER resurrected
    assert compute_effective_status(t0, "CANCELLED", step_seconds=8, now=t0 + timedelta(hours=2)) == "CANCELLED"
    assert compute_effective_status(t0, "DELIVERED", step_seconds=8, now=t0 + timedelta(hours=2)) == "DELIVERED"


async def _place_quick_order(client: httpx.AsyncClient, token: str) -> str:
    async with AsyncSessionLocal() as session:
        row = (
            await session.execute(
                select(Dish)
                .join(Restaurant, Dish.restaurant_id == Restaurant.id)
                .where(Restaurant.is_open.is_(True), Dish.veg_type == "veg")
                .limit(1)
            )
        ).scalar_one()
    headers = {"Authorization": f"Bearer {token}"}
    assert (
        await client.post("/api/cart/items", headers=headers, json={"dish_id": row.id, "quantity": 1})
    ).status_code == 200
    cid = (await client.post("/api/orders/preview", headers=headers)).json()["confirmation_id"]
    res = await client.post(
        "/api/orders",
        headers=headers,
        json={"confirmation_id": cid, "high_value_confirmed": True},
    )
    assert res.status_code == 201
    return res.json()["order"]["order_id"]


async def _new_token(client: httpx.AsyncClient) -> str:
    r = await client.post(
        "/api/auth/signup",
        json={
            "email": f"sse-{uuid.uuid4().hex[:8]}@twiggy.local",
            "password": "secretpassword",
            "full_name": "SSE Tester",
            "city": "Bengaluru",
            "address": "1 MG Rd",
            "diet": "veg",
        },
    )
    assert r.status_code == 201
    return r.json()["token"]


async def test_health_and_sse_auth_and_foreign_404() -> None:
    app = create_rest_app(enable_simulator=False)
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        health = await client.get("/health")
        assert health.status_code == 200
        assert health.json() == {"status": "ok"}

        tok_a = await _new_token(client)
        tok_b = await _new_token(client)
        oid = await _place_quick_order(client, tok_a)

        # Unauthenticated SSE -> 401 + WWW-Authenticate: Bearer
        unauth = await client.get(f"/api/orders/{oid}/stream")
        assert unauth.status_code == 401
        assert unauth.headers.get("www-authenticate") == "Bearer"

        # Foreign user SSE -> 404 (not 403)
        foreign = await client.get(
            f"/api/orders/{oid}/stream",
            headers={"Authorization": f"Bearer {tok_b}"},
        )
        assert foreign.status_code == 404


async def test_simulator_no_duplicates_and_cancel_race_safe(monkeypatch) -> None:
    monkeypatch.setattr(settings, "simulator_step_seconds", 1)
    app = create_rest_app(enable_simulator=False)
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        tok = await _new_token(client)
        oid = await _place_quick_order(client, tok)

        # Make order immediately due
        async with AsyncSessionLocal() as session:
            order = await session.get(Order, oid)
            assert order is not None
            order.next_transition_at = datetime.now(timezone.utc) - timedelta(seconds=5)
            await session.commit()

        # Concurrent advance_due_orders() produces zero duplicate ACCEPTED events
        await asyncio.gather(
            advance_due_orders(step_seconds=1),
            advance_due_orders(step_seconds=1),
        )
        async with AsyncSessionLocal() as session:
            accepted_count = await session.scalar(
                select(func.count())
                .select_from(OrderStatusEvent)
                .where(
                    OrderStatusEvent.order_id == oid,
                    OrderStatusEvent.status == "ACCEPTED",
                )
            )
            order = await session.get(Order, oid)
            assert accepted_count == 1
            assert order is not None and order.status == "ACCEPTED"

        # Cancel race: cancel succeeds in ACCEPTED; simulator never resurrects it
        c_res = await client.post(
            f"/api/orders/{oid}/cancel",
            headers={"Authorization": f"Bearer {tok}"},
        )
        assert c_res.status_code == 200
        assert c_res.json()["order"]["status"] == "CANCELLED"

        await advance_due_orders(step_seconds=1)
        async with AsyncSessionLocal() as session:
            order = await session.get(Order, oid)
            assert order is not None and order.status == "CANCELLED"


async def test_sse_full_lifecycle_progression(monkeypatch) -> None:
    monkeypatch.setattr(settings, "simulator_step_seconds", 1)
    app = create_rest_app(enable_simulator=False)
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        tok = await _new_token(client)
        oid = await _place_quick_order(client, tok)

        async def _drive_transitions():
            for _ in range(4):
                await asyncio.sleep(0.15)
                async with AsyncSessionLocal() as session:
                    o = await session.get(Order, oid)
                    if o and o.status != "DELIVERED":
                        o.next_transition_at = datetime.now(timezone.utc) - timedelta(seconds=1)
                        await session.commit()
                await advance_due_orders(step_seconds=1)

        driver = asyncio.create_task(_drive_transitions())
        received_statuses: list[str] = []
        async with client.stream(
            "GET",
            f"/api/orders/{oid}/stream",
            headers={"Authorization": f"Bearer {tok}"},
            timeout=10.0,
        ) as resp:
            assert resp.status_code == 200
            assert "text/event-stream" in resp.headers.get("content-type", "")
            assert resp.headers.get("x-accel-buffering") == "no"
            async for line in resp.aiter_lines():
                if line.startswith("data: "):
                    data = json.loads(line[len("data: ") :])
                    received_statuses.append(data["status"])
                    if data["status"] == "DELIVERED":
                        break
        await driver

        assert received_statuses == [
            "PLACED",
            "ACCEPTED",
            "PREPARING",
            "OUT_FOR_DELIVERY",
            "DELIVERED",
        ]
