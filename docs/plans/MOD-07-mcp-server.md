# MOD-07 — Remote Twiggy MCP Server (`/mcp`, 10 Typed Tools) (M3)

| Field | Value |
|---|---|
| **Module ID** | `MOD-07` |
| **Wave / Phase** | Wave 4 — Phase 3 (**parallel with `MOD-08`**) |
| **Requirements Covered** | M3, Required MCP Endpoint & Tools Contract (`/mcp`, 8 required + 2 cart-editing helper tools) |
| **Upstream Dependencies** | `MOD-06` (services + `main.py` lifespan) |
| **Downstream Blocked** | `MOD-09`, `MOD-12` |
| **Relevant ADRs** | `ADR-002`, `ADR-003`, `ADR-004`, `ADR-008` |

---

## 1. Responsibilities & Boundaries

### In Scope
- Configure official MCP Python SDK (`mcp>=1.10.0`, `FastMCP`) with **`stateless_http=True`** and **`json_response=True`** mounted at exact path **`/mcp`** inside FastAPI (no `307` trailing-slash redirect).
- Manage `mcp.session_manager.run()` inside FastAPI `lifespan`.
- Authenticate every `/mcp` HTTP request via ASGI middleware setting **`request.state.user`** and returning `401` + `WWW-Authenticate: Bearer` when unauthenticated or invalid.
- Read authenticated user inside every tool handler via **`ctx: Context` → `ctx.request_context.request`** (NO `ContextVar` dependency).
- Honor `X-Genie-*` headers strictly when validated by `X-Genie-Internal-Auth`.
- Expose **8 required tools + 2 cart-editing helper tools** with flat typed Pydantic v2 input/output models using unified `ok`/`error_code`/`message` envelope so `FastMCP` emits valid `outputSchema` and `structuredContent`.

### Out of Scope
- Duplicating guardrail or cart business logic (must delegate exclusively to `MOD-02`–`MOD-06` services).
- LLM agent loop, system prompt, or UI components (`MOD-09`, `MOD-10`).

---

## 2. Dependencies & Contracts

### Upstream Consumed
- Shared services: `catalog_service.py` (`MOD-04`), `cart_service.py` & `order_service.py` (`MOD-05`), `simulator.py` (`MOD-06`).
- Security helpers: `authenticate_bearer_header`, `parse_genie_headers` (`MOD-03`).
- `app/main.py` lifespan (`MOD-06`).

### Downstream Exposed
- Public/local Streamable HTTP MCP endpoint at **`/mcp`**:
  - **Required (8):** `search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, `cancel_order`.
  - **Helpers for M4 (2):** `update_cart_item`, `clear_cart`.
- Explicit JSON `outputSchema` & `structuredContent` on every tool.
- Untrusted catalog notice (`untrusted_data_notice`) included in restaurant/menu tool responses.

---

## 3. Detailed Task Plan

- **`T-07.1` — Flat Typed MCP Schemas (`backend/app/mcp_server/schemas.py`)**
  - Base envelope fields: `ok: bool`, `error_code: Optional[str] = None`, `message: Optional[str] = None`.
  - Avoid deeply nested unions/`anyOf` for Groq tool-schema compatibility.
  - Define explicit Pydantic v2 output models for all 10 tools (`SearchRestaurantsOutput`, `GetMenuOutput`, `CartMutationOutput`, `ViewCartOutput`, `PreviewOrderOutput`, `PlaceOrderOutput`, `TrackOrderOutput`, `CancelOrderOutput`).
  - Include `untrusted_data_notice: str` on catalog outputs.
- **`T-07.2` — FastMCP Server & ASGI Auth Wrapper (`backend/app/mcp_server/server.py`)**
  - Instantiate `FastMCP("twiggy-genie", stateless_http=True, json_response=True)`.
  - Wrap Streamable HTTP ASGI app with Bearer auth middleware:
    - Validates `Authorization: Bearer <token>` against PostgreSQL (`authenticate_bearer_header`).
    - On failure, responds `401` JSON with header `WWW-Authenticate: Bearer`.
    - Attaches `User` onto `scope["state"]["user"]` (accessible via `request.state.user`).
  - Register exact `/mcp` route in FastAPI (no `/mcp` → `/mcp/` `307` redirect that strips Authorization headers or POST bodies).
- **`T-07.3` — Per-Request Context Extractor**
  - Implement `get_mcp_context(ctx: Context)` reading `ctx.request_context.request`:
    - Reads `request.state.user` (falling back to validating `Authorization` header directly if middleware state absent).
    - Reads `GenieRequestContext` via `parse_genie_headers(request)` (ignores `X-Genie-*` unless `X-Genie-Internal-Auth` matches).
- **`T-07.4` — Register All 10 MCP Tools (`backend/app/mcp_server/tools.py`)**
  - `search_restaurants(query?, city?, cuisine?, veg_only?, jain_only?, exclude_allergens?, min_spice?, max_spice?, max_price?, min_rating?, max_eta_minutes?, include_closed=False, limit=8)`
  - `get_menu(restaurant_id, query?, max_price?, min_spice?, max_spice?, only_safe=False, limit=15)`
  - `add_to_cart(dish_id, quantity=1, replace_cart=False)` (enforces closed/diet/allergen/`CART_CONFLICT`)
  - `update_cart_item(dish_id, quantity)` (`0` removes; `>0` sets exact qty with guardrail check)
  - `clear_cart()`
  - `view_cart()`
  - `preview_order()` (returns `confirmation_id`, `requires_high_value_confirmation`, `within_default_budget`, `delivery_address` from profile)
  - `place_order(confirmation_id, high_value_confirmed=False)` (atomic redemption + turn/high-value gates)
  - `track_order(order_id?)` (defaults to latest active order; elapsed-time aware)
  - `cancel_order(order_id, reason?)`
  - **No tool accepts `user_id` or `delivery_address`.**
- **`T-07.5` — FastAPI Lifespan Integration (`backend/app/main.py`)**
  - Nest `async with mcp.session_manager.run():` inside `lifespan` alongside the simulator task.

---

## 4. Deliverables

| Path | Purpose |
|---|---|
| `backend/app/mcp_server/schemas.py` | Flat typed Pydantic v2 MCP I/O schemas (`ok`/`error_code` envelope) |
| `backend/app/mcp_server/server.py` | `FastMCP` instance, `WWW-Authenticate` Bearer auth middleware, exact `/mcp` handler |
| `backend/app/mcp_server/tools.py` | 8 required + 2 helper MCP tools delegating to shared services |
| `backend/app/main.py` (update) | Mount exact `/mcp` and enter `mcp.session_manager.run()` in lifespan |
| `backend/tests/test_mcp_server.py` | Protocol, auth, `outputSchema`, guardrail, confirmation, and concurrency isolation tests |

---

## 5. Testing & Acceptance Criteria

### Automated Protocol & Security Tests (`pytest tests/test_mcp_server.py`)
- [ ] Unauthenticated `POST /mcp` returns **`401`** with **`WWW-Authenticate: Bearer`** (no `307` redirect).
- [ ] `tools/list` returns exactly **10 tools** (all 8 required names verbatim + `update_cart_item` + `clear_cart`) and **every tool includes a valid `outputSchema`**.
- [ ] **Concurrent Two-User Isolation Test:** Two distinct eval tokens concurrently calling `add_to_cart` (different dishes) and `view_cart` via `asyncio.gather` never observe each other's items or profiles.
- [ ] `get_menu(restaurant_id="R001")` returns `D0001` verbatim; `add_to_cart(dish_id="D0001", quantity=1)` succeeds for compatible user.
- [ ] `add_to_cart` blocks allergen, diet, and closed-restaurant (`R013`) dishes with `ok=false` and `error_code` + alternatives.
- [ ] `update_cart_item(dish_id, 2)` sets exact qty to `2`; `quantity=0` removes item; `clear_cart()` empties cart.
- [ ] `place_order` fails without valid, unexpired, unused, cart-hash-matching `confirmation_id`.
- [ ] External MCP `place_order` above `₹2,000` fails if `high_value_confirmed=false`, succeeds if `true`.
- [ ] Spoofed `X-Genie-Turn-Id` / `X-Genie-User-Confirmed` headers without `X-Genie-Internal-Auth` are ignored.

### Real Client Verification (Manual Gate)
- [ ] Connect **MCP Inspector** (`npx @modelcontextprotocol/inspector`) to `http://localhost:8000/mcp` (Streamable HTTP + `Authorization: Bearer <eval_token>`):
  - All 10 tools load with visible `outputSchema`.
  - Execute `search_restaurants` → `get_menu(R001)` → `add_to_cart(D0001)` → `preview_order` → `place_order` → `track_order` cleanly.

---

## 6. Module Risks & Mitigations

| Risk | Mitigation |
|---|---|
| `ContextVar` dropped under `FastMCP` `stateless_http=True` | Read strictly from `ctx.request_context.request` (`request.state.user` / header fallback) and verify via concurrent 2-user test. |
| FastAPI redirects `POST /mcp` to `/mcp/` (`307`), dropping body/headers | Register exact-path `/mcp` ASGI route rather than naive trailing-slash sub-mount. |
| `mcp` SDK version lacks structured output support | Pin `mcp>=1.10.0` in `backend/pyproject.toml` and assert `outputSchema` in tests. |
| Clients attempt OAuth discovery on bare `401` | Return `WWW-Authenticate: Bearer` header consistently. |
