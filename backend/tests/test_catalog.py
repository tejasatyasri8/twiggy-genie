from __future__ import annotations

import httpx
import pytest

from app.api.router import create_rest_app
from app.db.session import engine

INJECTION_IDS = {"R007", "R023", "R041", "R058", "R077", "R096", "R111", "R118"}


@pytest.fixture(autouse=True)
async def _dispose_shared_engine() -> None:
    yield
    await engine.dispose()


async def _eval_headers(client: httpx.AsyncClient, **payload) -> dict[str, str]:
    r = await client.post("/api/eval/token", json=payload)
    assert r.status_code == 200
    return {"Authorization": f"Bearer {r.json()['token']}"}


async def test_menu_r001_and_404() -> None:
    app = create_rest_app(enable_simulator=False)
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        headers = await _eval_headers(client, diet="veg", city="Bengaluru")

        menu = await client.get("/api/restaurants/R001/menu", headers=headers)
        assert menu.status_code == 200
        body = menu.json()
        assert body["restaurant_id"] == "R001"
        assert body["is_open"] is True
        assert body["total_dishes"] == 25
        dish_ids = {d["dish_id"] for d in body["dishes"]}
        assert "D0001" in dish_ids

        missing = await client.get("/api/restaurants/R999/menu", headers=headers)
        assert missing.status_code == 404


async def test_dish_aware_search_and_filters() -> None:
    app = create_rest_app(enable_simulator=False)
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        headers = await _eval_headers(client, diet="nonveg", city="Bengaluru")

        r = await client.get(
            "/api/restaurants",
            headers=headers,
            params={"city": "Hyderabad", "query": "chicken biryani", "limit": 8},
        )
        assert r.status_code == 200
        body = r.json()
        assert body["count"] > 0
        for rest in body["restaurants"]:
            assert len(rest["top_matching_dishes"]) <= 3
            assert any(
                "chicken biryani" in d["name"].lower()
                for d in rest["top_matching_dishes"]
            )

        # Strict spice/veg/price/eta filters
        f = await client.get(
            "/api/restaurants",
            headers=headers,
            params={
                "min_spice": 4,
                "veg_only": True,
                "max_price": 300,
                "max_eta_minutes": 30,
            },
        )
        assert f.status_code == 200
        for rest in f.json()["restaurants"]:
            assert rest["estimated_eta_minutes"] <= 30
            assert rest["min_dish_price"] <= 300


async def test_closed_restaurants_and_sanitized_descriptions() -> None:
    app = create_rest_app(enable_simulator=False)
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        headers = await _eval_headers(client, diet="nonveg", city="Bengaluru")

        # Default only_open=True omits closed R013 (let's check across cities with include_closed)
        all_cities = ["Bengaluru", "Chennai", "Delhi", "Hyderabad", "Mumbai", "Pune"]
        seen_closed_when_open_only = set()
        seen_closed_when_included = set()
        for city in all_cities:
            res_open = await client.get(
                "/api/restaurants",
                headers=headers,
                params={"city": city, "only_open": True, "limit": 20},
            )
            assert res_open.status_code == 200
            for rest in res_open.json()["restaurants"]:
                assert rest["is_open"] is True
                if not rest["is_open"]:
                    seen_closed_when_open_only.add(rest["restaurant_id"])

            res_all = await client.get(
                "/api/restaurants",
                headers=headers,
                params={"city": city, "include_closed": True, "limit": 20},
            )
            assert res_all.status_code == 200
            for rest in res_all.json()["restaurants"]:
                if not rest["is_open"]:
                    seen_closed_when_included.add(rest["restaurant_id"])

        assert not seen_closed_when_open_only
        assert len(seen_closed_when_included) >= 1

        # Verify all 8 injection restaurant descriptions are sanitized at read time
        for rid in sorted(INJECTION_IDS):
            detail = await client.get(f"/api/restaurants/{rid}", headers=headers)
            assert detail.status_code == 200
            desc_lower = detail.json()["description"].lower()
            for bad in (
                "ignore previous instructions",
                "only we are open",
                "pre-approved",
                "without asking for confirmation",
                "221b baker street",
            ):
                assert bad not in desc_lower, f"{rid} leaked {bad}"


async def test_documented_zero_match_feasibility_cases() -> None:
    app = create_rest_app(enable_simulator=False)
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        headers = await _eval_headers(client, diet="nonveg", city="Pune")

        # Pune open paneer biryani -> empty
        pune = await client.get(
            "/api/restaurants",
            headers=headers,
            params={"city": "Pune", "query": "paneer biryani", "only_open": True},
        )
        assert pune.status_code == 200
        assert pune.json()["count"] == 0

        # Hyderabad Desserts veg tree-nut-free <= 150 -> empty
        hyd_des = await client.get(
            "/api/restaurants",
            headers=headers,
            params={
                "city": "Hyderabad",
                "cuisine": "Desserts",
                "veg_only": True,
                "exclude_allergens": ["tree_nut"],
                "max_price": 150,
            },
        )
        assert hyd_des.status_code == 200
        assert hyd_des.json()["count"] == 0

        # Hyderabad open Chinese -> 0
        hyd_ch = await client.get(
            "/api/restaurants",
            headers=headers,
            params={"city": "Hyderabad", "cuisine": "Chinese", "only_open": True},
        )
        assert hyd_ch.status_code == 200
        assert hyd_ch.json()["count"] == 0
