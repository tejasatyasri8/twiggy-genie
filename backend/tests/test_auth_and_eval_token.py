from __future__ import annotations

import uuid

import httpx
import jwt
import pytest
from starlette.requests import Request

from app.api.router import create_rest_app
from app.core.config import settings
from app.core.constants import CITY_CENTROIDS
from app.core.security import parse_genie_headers
from app.db.models import OrderConfirmation
from app.db.session import AsyncSessionLocal, engine


@pytest.fixture(autouse=True)
async def _dispose_shared_engine() -> None:
    yield
    await engine.dispose()


def _make_app():
    return create_rest_app(enable_simulator=False)


async def test_signup_login_me_and_auth_errors() -> None:
    app = _make_app()
    email = f"auth-{uuid.uuid4().hex[:8]}@twiggy.local"
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        r = await client.post(
            "/api/auth/signup",
            json={
                "email": email.upper(),
                "password": "secretpassword",
                "full_name": "Test User",
                "city": "Bengaluru",
                "address": "123 MG Road, Bengaluru",
                "diet": "non-veg",
                "allergens": ["nuts", "Milk"],
                "default_budget": 800,
            },
        )
        assert r.status_code == 201, r.text
        data = r.json()
        assert "password_hash" not in data["user"]
        assert data["user"]["email"] == email
        assert data["user"]["diet"] == "nonveg"
        assert data["user"]["allergens"] == ["dairy", "peanut", "tree_nut"]
        token = data["token"]

        # Duplicate signup -> 409
        dup = await client.post(
            "/api/auth/signup",
            json={
                "email": email,
                "password": "secretpassword",
                "full_name": "Dup",
                "city": "Bengaluru",
                "address": "Addr",
                "diet": "veg",
            },
        )
        assert dup.status_code == 409

        # Wrong password -> 401 + WWW-Authenticate: Bearer
        bad = await client.post(
            "/api/auth/login",
            json={"email": email, "password": "wrongpassword"},
        )
        assert bad.status_code == 401
        assert bad.headers.get("www-authenticate") == "Bearer"

        # Valid login -> 200
        ok_login = await client.post(
            "/api/auth/login",
            json={"email": email, "password": "secretpassword"},
        )
        assert ok_login.status_code == 200

        # /api/auth/me without token -> 401 + WWW-Authenticate: Bearer
        unauth = await client.get("/api/auth/me")
        assert unauth.status_code == 401
        assert unauth.headers.get("www-authenticate") == "Bearer"

        # Tampered token -> 401
        tampered = await client.get(
            "/api/auth/me",
            headers={"Authorization": f"Bearer {token}tamper"},
        )
        assert tampered.status_code == 401
        assert tampered.headers.get("www-authenticate") == "Bearer"

        # Valid token -> 200
        me = await client.get(
            "/api/auth/me",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert me.status_code == 200
        assert me.json()["email"] == email


async def test_profile_patch_invalidates_unused_confirmations() -> None:
    app = _make_app()
    email = f"prof-{uuid.uuid4().hex[:8]}@twiggy.local"
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        r = await client.post(
            "/api/auth/signup",
            json={
                "email": email,
                "password": "secretpassword",
                "full_name": "Prof User",
                "city": "Bengaluru",
                "address": "Old Address",
                "diet": "veg",
                "allergens": [],
            },
        )
        assert r.status_code == 201
        token = r.json()["token"]
        user_id = uuid.UUID(r.json()["user"]["id"])

        # Seed an unused confirmation directly
        from datetime import datetime, timedelta, timezone

        conf_id = f"conf_test_{uuid.uuid4().hex[:12]}"
        async with AsyncSessionLocal() as session:
            session.add(
                OrderConfirmation(
                    id=conf_id,
                    user_id=user_id,
                    restaurant_id="R001",
                    cart_snapshot_json={"items": []},
                    cart_snapshot_hash="0" * 64,
                    total_amount=100,
                    requires_high_value_confirmation=False,
                    expires_at=datetime.now(timezone.utc) + timedelta(minutes=10),
                )
            )
            await session.commit()

        # Patch allergens -> must invalidate unused confirmation
        patch = await client.patch(
            "/api/profile",
            headers={"Authorization": f"Bearer {token}"},
            json={"allergens": ["nuts"]},
        )
        assert patch.status_code == 200
        assert patch.json()["allergens"] == ["peanut", "tree_nut"]

        async with AsyncSessionLocal() as session:
            conf = await session.get(OrderConfirmation, conf_id)
            assert conf is not None
            assert conf.used_at is not None


async def test_eval_token_contract_edge_cases() -> None:
    app = _make_app()
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        # Two consecutive calls -> distinct users & tokens
        r1 = await client.post("/api/eval/token", json={})
        r2 = await client.post(
            "/api/eval/token",
            json={"diet": "non-veg", "allergens": ["nuts", "milk"], "city": "Atlantis", "budget": 500},
        )
        assert r1.status_code == 200
        assert r2.status_code == 200
        t1 = r1.json()["token"]
        t2 = r2.json()["token"]
        assert t1 != t2

        # Verify 7-day TTL
        p1 = jwt.decode(t1, settings.jwt_secret, algorithms=["HS256"])
        assert p1["exp"] - p1["iat"] == 7 * 24 * 60 * 60

        # Omitted diet defaults to 'veg'
        me1 = (
            await client.get("/api/auth/me", headers={"Authorization": f"Bearer {t1}"})
        ).json()
        assert me1["diet"] == "veg"
        assert me1["is_eval_user"] is True
        assert me1["address"] == "Bengaluru City Center (Default)"

        # Alias & unknown city fallback
        me2 = (
            await client.get("/api/auth/me", headers={"Authorization": f"Bearer {t2}"})
        ).json()
        assert me2["diet"] == "nonveg"
        assert me2["allergens"] == ["dairy", "peanut", "tree_nut"]
        assert me2["default_budget"] == 500
        assert me2["address"] == "Atlantis City Center (Default)"
        assert (me2["lat"], me2["lng"]) == CITY_CENTROIDS["Bengaluru"]

        # Invalid diet -> 422
        bad = await client.post("/api/eval/token", json={"diet": "paleo"})
        assert bad.status_code == 422


def test_parse_genie_headers_rejects_spoofing() -> None:
    def _build_req(headers: dict[str, str]) -> Request:
        raw_headers = [(k.lower().encode(), v.encode()) for k, v in headers.items()]
        scope = {"type": "http", "method": "POST", "path": "/", "headers": raw_headers}
        return Request(scope)

    spoofed = _build_req(
        {
            "X-Genie-Turn-Id": "t1",
            "X-Genie-User-Confirmed": "true",
            "X-Genie-Internal-Auth": "wrong-secret",
        }
    )
    ctx = parse_genie_headers(spoofed)
    assert ctx.is_genie_agent is False
    assert ctx.turn_id is None
    assert ctx.user_confirmed is False

    missing = _build_req(
        {
            "X-Genie-Turn-Id": "t1",
            "X-Genie-User-Confirmed": "true",
        }
    )
    ctx2 = parse_genie_headers(missing)
    assert ctx2.is_genie_agent is False

    valid = _build_req(
        {
            "X-Genie-Internal-Auth": settings.genie_internal_auth_secret,
            "X-Genie-Turn-Id": "t2",
            "X-Genie-User-Confirmed": "true",
            "X-Genie-Session-Diet": "jain",
            "X-Genie-Session-Allergens": "nuts,milk",
        }
    )
    ctx3 = parse_genie_headers(valid)
    assert ctx3.is_genie_agent is True
    assert ctx3.turn_id == "t2"
    assert ctx3.user_confirmed is True
    assert ctx3.session_diet == "jain"
    assert ctx3.session_allergens == ["dairy", "peanut", "tree_nut"]
