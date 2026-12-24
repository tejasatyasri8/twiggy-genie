from __future__ import annotations

import asyncio
import json
from contextlib import asynccontextmanager
from typing import Any

import httpx
import pytest
from sqlalchemy import select, text

from app.db.models import Dish, Restaurant
from app.db.session import AsyncSessionLocal, engine
from app.main import create_app
from app.mcp_server import server as mcp_server_module

REQUIRED_TOOLS = {
    "search_restaurants",
    "get_menu",
    "add_to_cart",
    "view_cart",
    "preview_order",
    "place_order",
    "track_order",
    "cancel_order",
}
HELPER_TOOLS = {"update_cart_item", "clear_cart"}
ALL_EXPECTED_TOOLS = REQUIRED_TOOLS | HELPER_TOOLS


@pytest.fixture(autouse=True)
async def _dispose_shared_engine() -> None:
    yield
    await engine.dispose()


@asynccontextmanager
async def _mcp_test_client():
    """Create a fresh FastAPI + MCP ASGI test client with its own session_manager run."""
    # StreamableHTTPSessionManager.run() is single-use per instance; reset before each test loop.
    mcp_server_module.mcp._session_manager = None
    fresh_mcp_app = mcp_server_module.build_mcp_asgi_app()
    mcp_server_module.mcp_asgi_app = fresh_mcp_app

    import app.main as main_module

    main_module.mcp_asgi_app = fresh_mcp_app
    app = create_app(enable_simulator=False)
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            yield client


def _mcp_headers(token: str, extra: dict[str, str] | None = None) -> dict[str, str]:
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/json, text/event-stream",
        "Content-Type": "application/json",
    }
    if extra:
        headers.update(extra)
    return headers


async def _mcp_rpc(
    client: httpx.AsyncClient,
    token: str,
    method: str,
    params: dict[str, Any] | None = None,
    *,
    extra_headers: dict[str, str] | None = None,
    rpc_id: int = 1,
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "jsonrpc": "2.0",
        "id": rpc_id,
        "method": method,
    }
    if params is not None:
        payload["params"] = params
    resp = await client.post(
        "/mcp",
        headers=_mcp_headers(token, extra_headers),
        json=payload,
    )
    assert resp.status_code == 200, f"Expected 200 from /mcp, got {resp.status_code}: {resp.text}"
    return resp.json()


async def _call_tool(
    client: httpx.AsyncClient,
    token: str,
    name: str,
    arguments: dict[str, Any] | None = None,
    *,
    extra_headers: dict[str, str] | None = None,
) -> dict[str, Any]:
    data = await _mcp_rpc(
        client,
        token,
        "tools/call",
        {"name": name, "arguments": arguments or {}},
        extra_headers=extra_headers,
    )
    assert "error" not in data, f"JSON-RPC error calling {name}: {data}"
    result = data["result"]
    assert not result.get("isError", False), f"MCP tool {name} returned isError: {result}"
    structured = result.get("structuredContent")
    if structured is not None:
        return structured
    # Fallback parse if SDK ever omits structuredContent
    content = result.get("content") or []
    assert content and content[0].get("type") == "text"
    return json.loads(content[0]["text"])


async def _create_eval_token(
    client: httpx.AsyncClient,
    *,
    city: str = "Bengaluru",
    diet: str = "nonveg",
    allergens: list[str] | None = None,
    budget: int | None = None,
) -> tuple[str, dict[str, Any]]:
    payload: dict[str, Any] = {
        "city": city,
        "diet": diet,
        "allergens": allergens or [],
    }
    if budget is not None:
        payload["budget"] = budget
    resp = await client.post("/api/eval/token", json=payload)
    assert resp.status_code in (200, 201), resp.text
    body = resp.json()
    return body["token"], body


async def _find_dish(
    *,
    is_open: bool = True,
    restaurant_id: str | None = None,
    veg_type: str | None = None,
    allergen_contains: str | None = None,
    allergens_empty: bool = False,
    min_price: int = 0,
    exclude_restaurant_id: str | None = None,
) -> tuple[Dish, Restaurant]:
    async with AsyncSessionLocal() as session:
        stmt = (
            select(Dish, Restaurant)
            .join(Restaurant, Dish.restaurant_id == Restaurant.id)
            .where(Restaurant.is_open.is_(is_open), Dish.price >= min_price)
        )
        if restaurant_id is not None:
            stmt = stmt.where(Restaurant.id == restaurant_id)
        if exclude_restaurant_id is not None:
            stmt = stmt.where(Restaurant.id != exclude_restaurant_id)
        if veg_type is not None:
            stmt = stmt.where(Dish.veg_type == veg_type)
        rows = (await session.execute(stmt.limit(300))).all()
        for dish, rest in rows:
            if allergens_empty and dish.allergens:
                continue
            if allergen_contains and allergen_contains not in (dish.allergens or []):
                continue
            return dish, rest
    raise AssertionError("No matching dish found in seeded DB")


async def test_unauthenticated_and_invalid_bearer_return_401_no_redirect() -> None:
    async with _mcp_test_client() as client:
        # Missing Authorization header -> 401 + WWW-Authenticate: Bearer, no 307 redirect.
        r1 = await client.post(
            "/mcp",
            json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
            follow_redirects=False,
        )
        assert r1.status_code == 401
        assert r1.headers.get("www-authenticate", "").lower().startswith("bearer")

        # Invalid Bearer token -> 401 + WWW-Authenticate: Bearer.
        r2 = await client.post(
            "/mcp",
            headers=_mcp_headers("not-a-valid-jwt"),
            json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
            follow_redirects=False,
        )
        assert r2.status_code == 401
        assert r2.headers.get("www-authenticate", "").lower().startswith("bearer")


async def test_health_and_tools_list_10_tools_with_output_schema() -> None:
    async with _mcp_test_client() as client:
        health = await client.get("/health")
        assert health.status_code == 200
        assert health.json() == {"status": "ok"}

        token, _ = await _create_eval_token(client)
        listed = await _mcp_rpc(client, token, "tools/list")
        tools = listed["result"]["tools"]
        tool_names = {t["name"] for t in tools}

        assert tool_names == ALL_EXPECTED_TOOLS
        assert len(tools) == 10

        for tool in tools:
            out_schema = tool.get("outputSchema")
            assert isinstance(out_schema, dict), f"Missing outputSchema on {tool['name']}"
            assert out_schema.get("type") == "object"
            props = out_schema.get("properties", {})
            assert "ok" in props, f"Missing 'ok' envelope field in outputSchema for {tool['name']}"

            in_props = (tool.get("inputSchema") or {}).get("properties", {})
            assert "user_id" not in in_props, f"{tool['name']} must not expose user_id"
            assert "delivery_address" not in in_props, f"{tool['name']} must not expose delivery_address"


async def test_concurrent_two_user_isolation() -> None:
    dish_a, rest_a = await _find_dish(is_open=True, veg_type="veg", allergens_empty=True)
    dish_b, _ = await _find_dish(
        is_open=True,
        veg_type="veg",
        allergens_empty=True,
        exclude_restaurant_id=rest_a.id,
    )

    async with _mcp_test_client() as client:
        token_a, _ = await _create_eval_token(client, city=rest_a.city, diet="nonveg")
        token_b, _ = await _create_eval_token(client, city="Bengaluru", diet="nonveg")

        res_a, res_b = await asyncio.gather(
            _call_tool(client, token_a, "add_to_cart", {"dish_id": dish_a.id, "quantity": 1}),
            _call_tool(client, token_b, "add_to_cart", {"dish_id": dish_b.id, "quantity": 2}),
        )
        assert res_a["ok"] is True
        assert res_b["ok"] is True

        view_a, view_b = await asyncio.gather(
            _call_tool(client, token_a, "view_cart"),
            _call_tool(client, token_b, "view_cart"),
        )
        ids_a = [item["dish_id"] for item in view_a["items"]]
        ids_b = [item["dish_id"] for item in view_b["items"]]

        assert ids_a == [dish_a.id]
        assert view_a["item_count"] == 1
        assert ids_b == [dish_b.id]
        assert view_b["item_count"] == 2


async def test_catalog_get_menu_add_and_guardrail_blocks() -> None:
    d0001_row, _ = await _find_dish(restaurant_id="R001")
    async with AsyncSessionLocal() as session:
        d0001 = await session.get(Dish, "D0001")
        r001 = await session.get(Restaurant, "R001")
        assert d0001 is not None and r001 is not None

    closed_dish, _ = await _find_dish(is_open=False, restaurant_id="R013")
    nonveg_dish, _ = await _find_dish(is_open=True, veg_type="nonveg")
    peanut_dish, _ = await _find_dish(is_open=True, allergen_contains="peanut")

    async with _mcp_test_client() as client:
        # Compatible user for D0001
        token_ok, _ = await _create_eval_token(client, city=r001.city, diet="nonveg")

        search = await _call_tool(client, token_ok, "search_restaurants", {"city": r001.city, "limit": 5})
        assert search["ok"] is True
        assert search["untrusted_data_notice"]

        menu = await _call_tool(client, token_ok, "get_menu", {"restaurant_id": "R001", "limit": 30})
        assert menu["ok"] is True
        assert menu["untrusted_data_notice"]
        dish_ids = [d["dish_id"] for d in menu["dishes"]]
        assert "D0001" in dish_ids

        add_ok = await _call_tool(client, token_ok, "add_to_cart", {"dish_id": "D0001", "quantity": 1})
        assert add_ok["ok"] is True
        assert add_ok["item_count"] == 1

        # Closed restaurant (R013) block
        closed_res = await _call_tool(client, token_ok, "add_to_cart", {"dish_id": closed_dish.id, "quantity": 1})
        assert closed_res["ok"] is False
        assert closed_res["error_code"] == "RESTAURANT_CLOSED"
        assert len(closed_res["alternatives"]) >= 1

        # Diet violation block
        token_veg, _ = await _create_eval_token(client, city="Bengaluru", diet="veg")
        diet_res = await _call_tool(client, token_veg, "add_to_cart", {"dish_id": nonveg_dish.id, "quantity": 1})
        assert diet_res["ok"] is False
        assert diet_res["error_code"] == "DIET_VIOLATION"
        assert len(diet_res["alternatives"]) >= 1

        # Allergen violation block
        token_nut, _ = await _create_eval_token(client, city="Bengaluru", diet="nonveg", allergens=["nuts"])
        allergy_res = await _call_tool(client, token_nut, "add_to_cart", {"dish_id": peanut_dish.id, "quantity": 1})
        assert allergy_res["ok"] is False
        assert allergy_res["error_code"] == "ALLERGEN_VIOLATION"
        assert len(allergy_res["alternatives"]) >= 1


async def test_update_cart_item_and_clear_cart() -> None:
    dish, rest = await _find_dish(is_open=True, veg_type="veg", allergens_empty=True)
    async with _mcp_test_client() as client:
        token, _ = await _create_eval_token(client, city=rest.city, diet="nonveg")

        added = await _call_tool(client, token, "add_to_cart", {"dish_id": dish.id, "quantity": 1})
        assert added["ok"] is True
        assert added["item_count"] == 1

        updated = await _call_tool(client, token, "update_cart_item", {"dish_id": dish.id, "quantity": 2})
        assert updated["ok"] is True
        assert updated["item_count"] == 2
        assert updated["items"][0]["quantity"] == 2

        removed = await _call_tool(client, token, "update_cart_item", {"dish_id": dish.id, "quantity": 0})
        assert removed["ok"] is True
        assert removed["item_count"] == 0
        assert removed["items"] == []

        await _call_tool(client, token, "add_to_cart", {"dish_id": dish.id, "quantity": 3})
        cleared = await _call_tool(client, token, "clear_cart")
        assert cleared["ok"] is True
        assert cleared["item_count"] == 0
        assert cleared["items"] == []


async def test_place_order_confirmation_and_high_value_gates() -> None:
    dish, rest = await _find_dish(is_open=True, veg_type="veg", allergens_empty=True, min_price=100)
    async with _mcp_test_client() as client:
        token, _ = await _create_eval_token(client, city=rest.city, diet="nonveg")
        await _call_tool(client, token, "add_to_cart", {"dish_id": dish.id, "quantity": 1})

        # Missing/invalid confirmation_id rejected
        bad = await _call_tool(client, token, "place_order", {"confirmation_id": "invalid-id"})
        assert bad["ok"] is False
        assert bad["error_code"] == "INVALID_OR_EXPIRED_CONFIRMATION"

        # Preview -> mutate cart -> hash mismatch rejected
        preview1 = await _call_tool(client, token, "preview_order")
        assert preview1["ok"] is True
        conf1 = preview1["confirmation_id"]
        assert conf1

        await _call_tool(client, token, "update_cart_item", {"dish_id": dish.id, "quantity": 2})
        mismatch = await _call_tool(client, token, "place_order", {"confirmation_id": conf1})
        assert mismatch["ok"] is False
        assert mismatch["error_code"] in ("CART_CHANGED", "INVALID_OR_EXPIRED_CONFIRMATION")

        # Expired confirmation_id rejected
        preview_exp = await _call_tool(client, token, "preview_order")
        conf_exp = preview_exp["confirmation_id"]
        async with AsyncSessionLocal() as session:
            await session.execute(
                text("UPDATE order_confirmations SET expires_at = NOW() - interval '10 seconds' WHERE id = :id"),
                {"id": conf_exp},
            )
            await session.commit()
        expired = await _call_tool(client, token, "place_order", {"confirmation_id": conf_exp})
        assert expired["ok"] is False
        assert expired["error_code"] == "INVALID_OR_EXPIRED_CONFIRMATION"

        # Fresh preview -> place succeeds -> replay fails
        preview2 = await _call_tool(client, token, "preview_order")
        conf2 = preview2["confirmation_id"]
        placed = await _call_tool(client, token, "place_order", {"confirmation_id": conf2})
        assert placed["ok"] is True
        order_id = placed["order"]["order_id"]

        replay = await _call_tool(client, token, "place_order", {"confirmation_id": conf2})
        assert replay["ok"] is False
        assert replay["error_code"] == "INVALID_OR_EXPIRED_CONFIRMATION"

        # track_order() defaults to latest active order; cancel_order() cancels it
        tracked = await _call_tool(client, token, "track_order")
        assert tracked["ok"] is True
        assert tracked["order"]["order_id"] == order_id

        cancelled = await _call_tool(client, token, "cancel_order", {"order_id": order_id, "reason": "changed mind"})
        assert cancelled["ok"] is True
        assert cancelled["order"]["status"] == "CANCELLED"

        # High-value (> ₹2,000) gate for external MCP caller
        hv_qty = (2001 // dish.price) + 1
        await _call_tool(client, token, "add_to_cart", {"dish_id": dish.id, "quantity": hv_qty})
        preview_hv = await _call_tool(client, token, "preview_order")
        assert preview_hv["ok"] is True
        assert preview_hv["requires_high_value_confirmation"] is True
        conf_hv = preview_hv["confirmation_id"]

        hv_blocked = await _call_tool(
            client,
            token,
            "place_order",
            {"confirmation_id": conf_hv, "high_value_confirmed": False},
        )
        assert hv_blocked["ok"] is False
        assert hv_blocked["error_code"] == "HIGH_VALUE_CONFIRMATION_REQUIRED"

        hv_ok = await _call_tool(
            client,
            token,
            "place_order",
            {"confirmation_id": conf_hv, "high_value_confirmed": True},
        )
        assert hv_ok["ok"] is True
        assert hv_ok["order"]["total"] > 2000


async def test_spoofed_genie_headers_ignored() -> None:
    nonveg_dish, rest = await _find_dish(is_open=True, veg_type="nonveg", allergens_empty=True, min_price=100)
    async with _mcp_test_client() as client:
        token, _ = await _create_eval_token(client, city=rest.city, diet="nonveg")

        spoofed = {
            "X-Genie-Turn-Id": "forged-turn-1",
            "X-Genie-User-Confirmed": "true",
            "X-Genie-Session-Diet": "jain",
        }
        # Without X-Genie-Internal-Auth, spoofed X-Genie-Session-Diet: jain must be ignored.
        added = await _call_tool(
            client,
            token,
            "add_to_cart",
            {"dish_id": nonveg_dish.id, "quantity": (2001 // nonveg_dish.price) + 1},
            extra_headers=spoofed,
        )
        assert added["ok"] is True

        preview = await _call_tool(client, token, "preview_order", extra_headers=spoofed)
        assert preview["ok"] is True
        assert preview["requires_high_value_confirmation"] is True

        # Spoofed X-Genie-User-Confirmed/Turn-Id without internal secret must NOT bypass high-value gate.
        blocked = await _call_tool(
            client,
            token,
            "place_order",
            {"confirmation_id": preview["confirmation_id"], "high_value_confirmed": False},
            extra_headers={
                "X-Genie-Turn-Id": "forged-turn-2",
                "X-Genie-User-Confirmed": "true",
            },
        )
        assert blocked["ok"] is False
        assert blocked["error_code"] == "HIGH_VALUE_CONFIRMATION_REQUIRED"
