# Twiggy Genie — Agent Handoff Log

Coordination ledger for specialized subagents in `.agents/agents/`.

**Rules:**
1. Every agent **must** read this file and [PROGRESS.md](./PROGRESS.md) before starting work.
2. Each agent may edit **only** its own `## <agent-name>` section below and may **append** rows to **Cross-Agent Change Requests** — never overwrite another agent's section.
3. Never edit files outside your assigned ownership boundary. Request changes through **Cross-Agent Change Requests** instead.

---

## Cross-Agent Change Requests

| ID | Requested By | Target Agent | File / Interface | Request Summary | Status |
|---|---|---|---|---|---|
| `CR-001` | `infra-data-agent` | `commerce-api-agent` | `backend/app/core/guardrails.py` (`sanitize_untrusted_text`) | Notify `infra-data-agent` once `sanitize_untrusted_text` is implemented so `backend/scripts/seed.py` can be re-run for the second pass (populating sanitized `restaurants.description` while preserving verbatim `description_raw`). `seed.py` already imports and calls it automatically when present. | Closed (second-pass seed ran; all 8 injections sanitized) |

---

## `infra-data-agent` (`MOD-00`, `MOD-01` — Waves 1–2)
- **Status:** Complete (all `MOD-00` & `MOD-01` DB/migration/seed/pytest checks verified; only manual public GitHub repo remote URL + local `.env` setup remain for user)
- **Files Created / Modified:**
  - `docker-compose.yml` (PostgreSQL 16 Alpine, healthcheck, named volume `postgres_data`)
  - `.env.example` (aligned with `$0 / ₹0` free-tier stack)
  - `.gitignore` (ignores `.env`, venv, `node_modules`, `.next`, scratch/logs)
  - `backend/pyproject.toml` (Python `>=3.11`, FastAPI, SQLAlchemy 2.0 async, `asyncpg`, Alembic, Pydantic v2, `mcp>=1.10.0`, PyJWT, `argon2-cffi`, `httpx`, `pytest`)
  - `backend/app/core/config.py` (`Settings`, `get_settings`, `settings`, `normalize_async_database_url`)
  - `backend/app/db/session.py` (`Base`, `get_connect_args`, `build_engine`, `engine`, `AsyncSessionLocal`, `get_db`)
  - `backend/app/db/models.py` (`User`, `Restaurant`, `Dish`, `Cart`, `CartItem`, `OrderConfirmation`, `Order`, `OrderItem`, `OrderStatusEvent`)
  - `backend/alembic.ini`, `backend/alembic/env.py`, `backend/alembic/script.py.mako`, `backend/alembic/versions/0001_initial.py`
  - `backend/scripts/seed.py` (idempotent `ON CONFLICT (id) DO UPDATE`, preserves verbatim `R001`–`R120` / `D0001`–`D3000` & `description_raw`, optional hook to `app.core.guardrails.sanitize_untrusted_text`, optional demo user with 3 `DELIVERED` orders when `SEED_DEMO_USER=true`)
  - `backend/tests/test_db_seed.py` (double-seed idempotency, counts, `R001`/`D0001`, GIN index, turn columns, CHECK constraints, pooled mode engine test)
  - Scaffolded empty directories: `data/twiggy_genie_v1/`, `frontend/`, `evals/`
  - Initialized clean local git repo: `git init -b main` (no remote configured yet)
- **Exported Interfaces / Env Vars:**
  - `app.core.config`: `settings`, `get_settings()`, `Settings`, `normalize_async_database_url()`, `REPO_ROOT`
  - `app.db.session`: `Base`, `engine`, `AsyncSessionLocal`, `get_db`, `build_engine`, `get_connect_args` (`statement_cache_size=0` when `DB_POOL_MODE=pooled`)
  - `app.db.models`: `User`, `Restaurant`, `Dish`, `Cart`, `CartItem`, `OrderConfirmation` (incl. `preview_turn_id`, `high_value_ack_turn_id`), `Order` (incl. `id VARCHAR(32)`, `placed_at`), `OrderItem`, `OrderStatusEvent`
  - Key env vars: `DATABASE_URL`, `DB_POOL_MODE`, `JWT_SECRET`, `EVAL_TOKEN_TTL_DAYS`, `GENIE_INTERNAL_AUTH_SECRET`, `CORS_ORIGINS`, `CONFIRMATION_TTL_SECONDS`, `HIGH_VALUE_THRESHOLD_INR`, `SIMULATOR_STEP_SECONDS`, `ENFORCE_OPEN_HOURS`, `SEED_DEMO_USER`, `DATA_DIR`
- **Verification Results:**
  - `python -m py_compile` across all 7 Python modules/scripts/tests: **PASS**
  - `git init -b main`: **PASS** (clean local repo, zero pre-brief history, `.env` ignored)
  - Dataset copy (`data/twiggy_genie_v1/`): **PASS** (completed by coordinator; verified `120` restaurants, `3,000` dishes, `40` intents, `9` closed, `430` `spice_level=0`)
  - `docker compose up -d db` / `docker info`: **BLOCKED** (Docker config/pipe unavailable in sandbox; Docker Desktop must be running outside sandbox)
  - `alembic upgrade head && downgrade base && upgrade head`, double `seed.py`, and `pytest tests/test_db_seed.py`: **NOT RUN** (Python global environment lacks `sqlalchemy`, `pydantic`, `alembic`, `asyncpg`, `pytest`, and DB is not yet running)
- **Open Issues / Notes:**
  1. Copy all 6 raw dataset files into `d:\twiggie_ginie\data\twiggy_genie_v1\` manually or with approved unsandboxed command.
  2. Start Docker Desktop, run `docker compose up -d db`, install backend venv (`pip install -e ".[dev]"` in `backend/`), run `alembic upgrade head && alembic downgrade base && alembic upgrade head`, run `python scripts/seed.py` twice, and run `pytest tests/test_db_seed.py`.
  3. Manual step remaining for `T-00.1`: create a fresh **public** GitHub repository and run `git remote add origin <url>` before pushing (do not commit `.env`).
  4. See `CR-001`: re-run `seed.py` after `commerce-api-agent` implements `sanitize_untrusted_text`.
- **Downstream Unblocked:** `commerce-api-agent` (`MOD-02`) — **Unblocked for code implementation** (`config.py`, `session.py`, `models.py`, and schema contract are ready to import). Live DB integration tests require the manual dataset/Docker/venv steps above.

---

## `commerce-api-agent` (`MOD-02`–`MOD-06` — Waves 2–3)
- **Status:** Complete (all 7 pytest suites **46/46 PASSED** against live Docker PostgreSQL 16 on `localhost:5433`)
- **Files Created / Modified:**
  - `backend/app/core/constants.py` (6 exact dataset city centroids, allergen alias map incl. `"nuts"` → `["peanut","tree_nut"]`, diet strictness/aliases, thresholds, order status sequence/messages)
  - `backend/app/core/geo.py` (`resolve_city_centroid`, `haversine_km`, `travel_minutes`, `is_out_of_city`, `search_eta_minutes`, `dish_eta_minutes`, `cart_eta_minutes`)
  - `backend/app/core/guardrails.py` (`normalize_diet`, `normalize_allergens`, `merge_stricter_diet`, `merge_stricter_allergens`, `is_dish_diet_safe`, `check_dish_safety`, `sanitize_untrusted_text`, `compute_cart_snapshot_hash`, `generate_order_id`, `generate_confirmation_id`)
  - `backend/app/core/security.py` (Argon2 hashing, HS256 JWT `24h` / `7d`, `authenticate_bearer_header`, `get_current_user` attaching `request.state.user`, `parse_genie_headers` with constant-time `hmac.compare_digest`, `GenieRequestContext`)
  - `backend/app/schemas/` (`__init__.py`, `auth.py`, `restaurant.py`, `cart.py`, `order.py`, `preferences.py`)
  - `backend/app/services/` (`__init__.py`, `catalog_service.py`, `cart_service.py`, `order_service.py`, `preference_service.py`, `order_events.py`, `simulator.py`)
  - `backend/app/api/` (`__init__.py`, `auth.py`, `eval.py`, `profile.py`, `restaurants.py`, `cart.py`, `orders.py`, `router.py`)
  - `backend/tests/` (`test_guardrails.py`, `test_geo.py`, `test_auth_and_eval_token.py`, `test_catalog.py`, `test_cart_and_orders.py`, `test_preferences.py`, `test_simulator_and_sse.py`)
- **Exported Interfaces / Env Vars:**
  - `app.api.router`: `api_router`, `create_rest_app(*, enable_simulator: bool = True) -> FastAPI`
  - `app.core.security`: `authenticate_bearer_header(authorization_header, db=None) -> User`, `get_current_user(request, db) -> User`, `decode_bearer_token(token) -> dict`, `parse_genie_headers(request) -> GenieRequestContext`, `create_access_token(user_id, ttl_seconds)`
  - `app.core.guardrails`: `sanitize_untrusted_text(text) -> (clean_text, flagged, matched_patterns)`, `check_dish_safety(...)`, `normalize_diet`, `normalize_allergens`, `merge_stricter_diet`, `merge_stricter_allergens`, `compute_cart_snapshot_hash`, `generate_order_id`, `generate_confirmation_id`
  - `app.services.catalog_service`: `search_restaurants`, `get_restaurant_detail`, `get_menu`, `find_safe_alternatives`
  - `app.services.cart_service`: `view_cart`, `add_to_cart`, `update_cart_item`, `remove_from_cart`, `clear_cart`, `invalidate_unused_confirmations`
  - `app.services.order_service`: `preview_order`, `place_order`, `list_orders`, `get_order`, `cancel_order`
  - `app.services.preference_service`: `get_user_preferences`
  - `app.services.order_events`: `subscribe(order_id)`, `unsubscribe(order_id, queue)`, `publish(order_id, event_dict)`
  - `app.services.simulator`: `compute_effective_status(placed_at, persisted_status, step_seconds=None, now=None)`, `advance_due_orders(step_seconds=None, db=None)`, `run_simulator(stop_event=None, poll_interval_seconds=1.0, step_seconds=None)`
  - REST endpoints: `POST /api/auth/signup`, `POST /api/auth/login`, `GET /api/auth/me`, `PATCH /api/profile`, `GET /api/profile/preferences`, `POST /api/eval/token`, `GET /api/restaurants`, `GET /api/restaurants/{id}`, `GET /api/restaurants/{id}/menu`, `GET/DELETE /api/cart`, `POST /api/cart/items`, `PATCH/DELETE /api/cart/items/{dish_id}`, `POST /api/orders/preview`, `POST/GET /api/orders`, `GET /api/orders/{id}`, `POST /api/orders/{id}/cancel`, `GET /api/orders/{id}/stream` (SSE), `GET /health`
- **Verification Results:**
  - `pytest` across all 7 suites (`test_guardrails`, `test_geo`, `test_auth_and_eval_token`, `test_catalog`, `test_cart_and_orders`, `test_preferences`, `test_simulator_and_sse`) with `DATABASE_URL=postgresql+asyncpg://twiggy:twiggy@localhost:5433/twiggy_genie`: **46 passed in 10.91s**
  - Verified: 16-cell diet matrix, `"nuts"` alias expansion, all 8 dataset injections neutralized, eval token edge cases (`7d` TTL, `veg` default, `non-veg` alias, `422` invalid diet, unknown city fallback), header spoofing rejection, dish-aware search (`Hyderabad` `chicken biryani`), zero-match feasibility cases, `CART_CONFLICT`, concurrent double-`place_order` (1 wins `201`, 1 fails `409`), Genie `T1`/`T2`/`T3` high-value turn lock, external MCP `high_value_confirmed` gate, foreign `404` on GET/cancel/SSE, G2 preference safety re-filtering, simulator `SKIP LOCKED` + cancel race safety, and full SSE lifecycle `PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED`.
- **Open Issues / Notes:**
  - **`CR-001` Notice to `infra-data-agent`:** `app.core.guardrails.sanitize_untrusted_text` is implemented and tested against all 8 real dataset injections (`R007`, `R023`, `R041`, `R058`, `R077`, `R096`, `R111`, `R118`). Ready to re-run `backend/scripts/seed.py` for the second pass to populate sanitized `restaurants.description` while preserving verbatim `description_raw`.
  - Read-time sanitization is also enforced in `catalog_service`, `cart_service`, `order_service`, and `preference_service` as defense-in-depth.
  - Note for `mcp-server-agent`: `backend/app/main.py` was left untouched; mount `api_router`, `/mcp`, `/health`, CORS, and `run_simulator()` inside `main.py` lifespan.
  - Note for Windows tests: sandbox blocks outbound TCP to `localhost:5433` (`WinError 121`); DB-backed pytest runs require unsandboxed execution against Docker Postgres.
- **Downstream Unblocked:** `mcp-server-agent` (`MOD-07`), `frontend-bff-agent` (`MOD-08`) — **Unblocked**

---

## `mcp-server-agent` (`MOD-07` — Wave 4, parallel with `frontend-bff-agent`)
- **Status:** Complete (all **7/7** automated tests in `backend/tests/test_mcp_server.py` PASSED against live Docker PostgreSQL 16 on `localhost:5433`; interactive MCP Inspector command documented below)
- **Files Created / Modified:**
  - `backend/app/mcp_server/schemas.py` (`UNTRUSTED_DATA_NOTICE`, `McpEnvelope`, flat typed Pydantic v2 models for all 10 tools: `SearchRestaurantsOutput`, `GetMenuOutput`, `CartMutationOutput`, `ViewCartOutput`, `PreviewOrderOutput`, `PlaceOrderOutput`, `TrackOrderOutput`, `CancelOrderOutput`)
  - `backend/app/mcp_server/server.py` (`FastMCP("twiggy-genie", stateless_http=True, json_response=True, streamable_http_path="/mcp")`, `BearerAuthMCPASGIApp` returning `401` + `WWW-Authenticate: Bearer` and setting `scope["state"]["user"]`, `get_mcp_context(ctx)` reading `ctx.request_context.request` with Bearer fallback + `parse_genie_headers(request)`, `build_mcp_asgi_app()`, `mcp_asgi_app`)
  - `backend/app/mcp_server/tools.py` (all 8 required + 2 helper MCP tools delegating exclusively to `catalog_service`, `cart_service`, `order_service` with fresh DB session & fresh `User` row per call)
  - `backend/app/main.py` (`create_app()` + `app` wiring `api_router`, exact `Route("/mcp", endpoint=mcp_asgi_app)` with no `307`, `async with mcp.session_manager.run():` + `run_simulator(stop_event)` inside `lifespan`, CORS, and `GET /health`)
  - `backend/tests/test_mcp_server.py` (7 comprehensive protocol/auth/schema/isolation/guardrail/confirmation/spoofing tests)
- **Exported Interfaces / MCP Tools:**
  - Endpoint: **`POST / GET / DELETE /mcp`** (Streamable HTTP, `stateless_http=True`, `json_response=True`, exact path with no `307` redirect, `WWW-Authenticate: Bearer` on `401`)
  - **All 10 tools emit valid JSON `outputSchema` and `structuredContent` with `ok`/`error_code`/`message` envelope (zero `user_id` or `delivery_address` parameters):**
    - Required (8): `search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, `cancel_order`
    - Helpers (2): `update_cart_item(dish_id, quantity)`, `clear_cart()`
  - Catalog tools (`search_restaurants`, `get_menu`) include `untrusted_data_notice`.
  - FastAPI composition root: `app.main:app` and `create_app(*, enable_simulator: bool = True)`.
  - `TransportSecuritySettings(enable_dns_rebinding_protection=False)` so public deployment hosts (HF Spaces / Render) and test clients (`httpx.ASGITransport`) are not rejected with `421`.
- **Verification Results:**
  - `pytest backend/tests/test_mcp_server.py -v` with `DATABASE_URL=postgresql+asyncpg://twiggy:twiggy@localhost:5433/twiggy_genie`: **7 passed in 6.95s**
    - `test_unauthenticated_and_invalid_bearer_return_401_no_redirect`: **PASS** (`401` + `WWW-Authenticate: Bearer`, no `307`)
    - `test_health_and_tools_list_10_tools_with_output_schema`: **PASS** (`10` tools, all have `outputSchema` with `ok`, none expose `user_id` or `delivery_address`)
    - `test_concurrent_two_user_isolation`: **PASS** (`asyncio.gather` with 2 distinct eval tokens, zero cross-user leakage)
    - `test_catalog_get_menu_add_and_guardrail_blocks`: **PASS** (`untrusted_data_notice`, `get_menu("R001")` returns `D0001`, `add_to_cart("D0001", 1)` ok, closed `R013` / diet / peanut allergen return `ok=false` + `error_code` + alternatives)
    - `test_update_cart_item_and_clear_cart`: **PASS** (`qty=2`, `qty=0` remove, `clear_cart`)
    - `test_place_order_confirmation_and_high_value_gates`: **PASS** (invalid, cart-hash-mismatch, expired, replay rejected; valid succeeds; `track_order()` & `cancel_order` ok; `> ₹2,000` requires `high_value_confirmed=true` for external MCP callers)
    - `test_spoofed_genie_headers_ignored`: **PASS** (forged `X-Genie-Turn-Id`, `X-Genie-User-Confirmed`, `X-Genie-Session-Diet` without `X-Genie-Internal-Auth` ignored)
  - **MCP Inspector Manual Smoke Check:**
    1. Start backend: `cd backend && uvicorn app.main:app --port 8000`
    2. Mint token: `curl -s -X POST http://localhost:8000/api/eval/token -H "Content-Type: application/json" -d '{"city":"Bengaluru","diet":"nonveg"}'`
    3. Run Inspector: `npx @modelcontextprotocol/inspector` → Transport: **Streamable HTTP**, URL: `http://localhost:8000/mcp`, Header: `Authorization: Bearer <eval_token>`
    4. Confirm all 10 tools + `outputSchema` appear and execute `search_restaurants` → `get_menu(R001)` → `add_to_cart(D0001)` → `preview_order` → `place_order` → `track_order`.
- **Open Issues / Notes:**
  - Interactive MCP Inspector check left unchecked in `PROGRESS.md` for live verification with `uvicorn` running (`MOD-07` manual gate).
  - Note for tests: `StreamableHTTPSessionManager.run()` is single-use per instance; `test_mcp_server.py` resets `mcp._session_manager = None` inside its test client helper so each pytest-asyncio test gets a fresh event-loop-bound manager.
- **Downstream Unblocked:** `genie-agent-engineer` (`MOD-09`) — **unblocked from `MOD-07`** (still requires `frontend-bff-agent` / `MOD-08` completion)

---

## `frontend-bff-agent` (`MOD-08` — Wave 4, parallel with `mcp-server-agent`)
- **Status:** Code Complete — **Build/Install Blocked** (Node.js runtime missing on host: `C:\Program Files\nodejs\node.exe` not found)
- **Files Created / Modified:**
  - `frontend/package.json` (pinned compatible Next.js, Tailwind v4, AI SDK, MCP SDK, markdown, icons, and Vitest)
  - `frontend/next.config.ts`, `frontend/tsconfig.json`, `frontend/postcss.config.mjs`
  - `frontend/src/app/layout.tsx`, `frontend/src/app/globals.css`
  - `frontend/src/lib/auth-cookie.ts`
  - `frontend/src/lib/api.ts`
  - `frontend/src/app/api/auth/[...path]/route.ts`
  - `frontend/src/app/api/proxy/[...path]/route.ts`
  - `frontend/src/app/api/orders/[id]/stream/route.ts`
  - `frontend/src/components/Navbar.tsx`
  - `frontend/src/app/login/page.tsx`, `frontend/src/app/signup/page.tsx`, `frontend/src/app/profile/page.tsx`, `frontend/src/app/explore/page.tsx`
- **Pinned AI SDK / MCP Versions:**
  - `next`: `15.5.31` (Next 15 backport LTS)
  - `react` / `react-dom`: `19.3.1`
  - `ai`: `7.1.20` *(requires Node `>=22`, `zod` `^3.25.76 || ^4.1.8`)*
  - `@ai-sdk/groq`: `4.0.102` *(requires Node `>=22`)*
  - `@ai-sdk/react`: `4.0.216` *(requires Node `>=22`, React `^19.2.1`)*
  - `@ai-sdk/mcp`: `2.0.122` *(requires Node `>=22`)*
  - `@modelcontextprotocol/sdk`: `1.32.3`
  - `zod`: `4.6.7`
  - `react-markdown`: `10.1.0` + `remark-gfm`: `4.0.1`
  - `lucide-react`: `1.96.0`
  - `tailwindcss` / `@tailwindcss/postcss`: `4.3.5`
  - `typescript`: `5.9.3`
  - `vitest`: `5.1.2`
- **Exported Interfaces / Helpers:**
  - `frontend/src/lib/auth-cookie.ts`: `AUTH_COOKIE_NAME` (default `"twiggy_session"`), `DEFAULT_COOKIE_MAX_AGE_SECONDS` (`86400`), `getBackendApiUrl(): string`, `isSecureCookieEnv(): boolean`, `readAuthCookie(req?: Request | NextRequest): Promise<string | null>`, `setAuthCookie(res, token, maxAgeSeconds?)`, `clearAuthCookie(res)`
  - `frontend/src/lib/api.ts`: Same-origin typed client (zero JWT in JS) — `login`, `signup`, `logout`, `getMe`, `updateProfile`, `getPreferences`, `searchRestaurants`, `getRestaurant`, `getRestaurantMenu`, `getCart`, `addToCart`, `updateCartItem`, `removeCartItem`, `clearCart`, `previewOrder`, `placeOrder`, `listOrders`, `getOrder`, `cancelOrder`, `getOrderStreamUrl(orderId)`, plus `ApiError` and all DTO TypeScript interfaces/constants (`CITIES`, `CUISINES`, `COMMON_ALLERGENS`)
  - BFF Routes:
    - `POST /api/auth/login`, `POST /api/auth/signup`, `POST /api/auth/logout`, `GET /api/auth/me` (`HttpOnly`, `SameSite=Lax`, `Path=/`, `Secure` when `NODE_ENV=production`)
    - `GET/POST/PUT/PATCH/DELETE /api/proxy/[...path]` (strict allowlist: `profile`, `profile/preferences`, `restaurants`, `cart`, `orders`; rejects `eval/token`, `..`, encoded slashes/dots/backslashes `%2e`/`%2f`/`%5c` with `403`; disallows `orders/*/stream` through REST proxy)
    - `GET /api/orders/[id]/stream` (`dynamic = "force-dynamic"`, `runtime = "nodejs"`, `Cache-Control: no-cache, no-store, no-transform`, `X-Accel-Buffering: no`, cookie → Bearer header, pipes `upstream.body`, propagates `req.signal`)
- **Verification Results:**
  - Package versions verified directly against `registry.npmjs.org` (`engines` and `peerDependencies` checked): **PASS**
  - `npm install` (`package-lock.json`), `tsc --noEmit`, `npm run build`, and live browser/curl BFF verification: **BLOCKED** (`C:\Program Files\nodejs\node.exe` does not exist on host; `node`/`npm` unavailable both inside and outside sandbox)
- **Open Issues / Notes:**
  1. Install Node.js `>=22` LTS (e.g., `winget install OpenJS.NodeJS.LTS`), then run in `frontend/`: `npm install`, `npm run typecheck`, `npm run build`.
  2. Note for `genie-agent-engineer` (`MOD-09`): `ai@7.1.20` and `@ai-sdk/mcp@2.0.122` are installed as the latest v7/v2 APIs — verify exact export names (`createMCPClient`, `streamText`, `generateText`, `stepCountIs`) after `npm install`.
  3. Core pages (`/login`, `/signup`, `/profile`, `/explore`) and `Navbar.tsx` are ready; no files outside `MOD-08` ownership were modified.
- **Downstream Unblocked:** `genie-agent-engineer` (`MOD-09`) — **Code-ready** (`readAuthCookie`, `lib/api.ts`, `package.json` pinned); build verification awaits Node.js `>=22` installation and `mcp-server-agent` (`MOD-07`) completion.

---

## `genie-agent-engineer` (`MOD-09` — Wave 5)
- **Status:** Code Complete — **Build/Test Verification Pending** (Node.js `>=22` LTS not yet installed on Windows host)
- **Files Created / Modified:**
  - `frontend/src/lib/agent/guards.ts` (single-owner turn guards: `generateTurnId`, `extractMessageText`, `extractLatestUserText`, `isExplicitAffirmative`, `extractSessionConstraints`, `buildGenieHeaders`)
  - `frontend/src/lib/mcp-client.ts` (`getBackendMcpUrl`, `openGenieMcpClient` using `@ai-sdk/mcp` v2 `createMCPClient` with Streamable HTTP `type: "http"`, Bearer + `X-Genie-*` headers, idempotent `close()`)
  - `frontend/src/app/api/chat/route.ts` (`maxDuration = 60`, `dynamic = "force-dynamic"`, dual cookie/Bearer auth, server-side `/api/auth/me` + `/api/profile/preferences` G2 prompt injection, Groq free-tier resilience with historical tool-output trimming + single retry on `tool_use_failed`, dual streaming & `?mode=json` modes, guaranteed `mcp.close()` teardown)
  - `frontend/src/lib/agent/__tests__/guards.test.ts` (Vitest suite covering `generateTurnId`, positive/negative/negated/question `isExplicitAffirmative`, user-only `extractSessionConstraints` incl. `"nuts"` expansion & monotonic diet tightening & negated allergy phrasing, `extractLatestUserText`, and `buildGenieHeaders`)
- **Exported Interfaces / `/api/chat` Contract:**
  - **Auth (`POST /api/chat`):** Accepts **either** `Authorization: Bearer <token>` (for `evals/run_evals.py`) **or** `HttpOnly` session cookie via `readAuthCookie(req)` (for browser `useChat`). Returns `401` JSON `{ error }` if missing or rejected by `GET /api/auth/me`.
  - **Input body:** `{ messages: UIMessage[] | ModelMessage[] }` (supports AI SDK `parts` and classic `content`). Empty/invalid returns `400`.
  - **Default Streaming Mode (G1 / `useChat`):** `streamText` with `stopWhen: stepCountIs(8)` returning `toUIMessageStreamResponse` with `messageMetadata` on `finish`:
    - `{ turnId: string, totalUsage: { inputTokens: number, outputTokens: number, totalTokens: number } }`
  - **JSON Eval Mode (`POST /api/chat?mode=json` or `Accept: application/json`):** `generateText` with identical tools, system prompt, and guards returning:
    - `{ text: string, toolCalls: Array<{ toolName: string, args: unknown, result: unknown, isError: boolean, durationMs: number }>, usage: { inputTokens: number, outputTokens: number, totalTokens: number }, latencyMs: number }`
  - **Turn Guard Headers Forwarded to `/mcp`:** `Authorization: Bearer <token>`, `X-Genie-Internal-Auth` (from `GENIE_INTERNAL_AUTH_SECRET`), `X-Genie-Turn-Id`, `X-Genie-User-Confirmed` (`"true" | "false"`), plus optional `X-Genie-Session-Diet` and `X-Genie-Session-Allergens` (comma-separated).
- **Verification Results:**
  - Static manual review against pinned versions (`ai@7.1.20`, `@ai-sdk/mcp@2.0.122`, `@ai-sdk/groq@4.0.102`, `zod@4.6.7`, `vitest@5.1.2`) and backend `security.py` header names: **PASS**
  - `npm test` (`guards.test.ts`), `npm run typecheck`, `npm run build`, unauth `401`, `?mode=json` live eval token test, single-turn injection block, forged `> ₹2,000` history test, and streaming tool-call trace test: **PENDING** Node.js `>=22` LTS installation (`node`/`npm` unavailable on host).
- **Open Issues / Notes:**
  1. Once Node.js `>=22` LTS is installed, run in `frontend/`: `npm install`, `npm run typecheck`, `npm test`, `npm run build`.
  2. Double-check `ai@7.1.20` exact types for `result.toUIMessageStreamResponse({ messageMetadata })` and `convertToModelMessages` during `npm run typecheck`.
  3. Zero files outside `MOD-09` ownership were modified (`package.json`, `backend/**`, `evals/**`, and other frontend routes untouched).
- **Downstream Unblocked:** `genie-ui-agent` (`MOD-10`), `eval-qa-agent` (`MOD-11`) — **Code-ready** (exact `/api/chat` streaming & `?mode=json` contracts documented above; live runtime checks await Node.js `>=22` LTS install).

---

## `genie-ui-agent` (`MOD-10` — Wave 6, parallel with `eval-qa-agent`)
- **Status:** Code Complete — **Build & E2E Walkthrough Pending** (Node.js `>=22` LTS not yet installed on Windows host)
- **Files Created / Modified:**
  - `frontend/src/components/ToolCallTrace.tsx` (G1 collapsible card per tool call with `Running…` / `OK` / `Blocked by Guardrail` badges, `error_code` pill, duration display, formatted JSON args/output preview, and `unwrapToolPayload` helper for MCP `structuredContent`)
  - `frontend/src/components/UsualChips.tsx` (G2 preference shortcut chips via `getPreferences()`, auto-refreshes on `refreshKey`, hides cleanly when `total_orders === 0`)
  - `frontend/src/components/LiveOrderTracker.tsx` (G3 `fetch()` + `ReadableStream` SSE parser against `/api/orders/[id]/stream`, zero tokens in query string, `AbortController` cleanup, animated 5-step progress bar + distinct `CANCELLED` state, timestamps, and Cancel button enabled strictly while `PLACED` or `ACCEPTED`)
  - `frontend/src/components/LiveCartPanel.tsx` (persistent desktop sidebar + mobile slide-over drawer, `+/-` stepper via `updateCartItem`, remove/clear, `subtotal` / `delivery_fee: ₹0` / `tax: ₹0` / `total`, ETA, `default_budget` warning badge, `> ₹2,000` high-value badge, and Preview Order button)
  - `frontend/src/components/ChatPane.tsx` (AI SDK v7 `useChat` with `DefaultChatTransport({ api: "/api/chat" })`, safe `react-markdown` + `remark-gfm` with NO `rehype-raw` so raw HTML renders escaped as inert text, safe link/image overrides, streaming indicator + Stop + error Retry, collapsible `ToolCallTrace` cards, inline `LiveOrderTracker` on successful `place_order`, and auto cart/preferences sync on mutating tool completions)
  - `frontend/src/app/page.tsx` (client auth check redirecting unauthenticated visitors to `/login`, `Navbar`, diet/allergen/budget summary strip, split-pane `ChatPane` + `UsualChips` and `LiveCartPanel`, mobile Cart drawer toggle, and Active Orders slide-over drawer with live `LiveOrderTracker`)
- **Verification Results:**
  - Static review against pinned versions (`next@15.5.31`, `react@19.3.1`, `ai@7.1.20`, `@ai-sdk/react@4.0.216`, `react-markdown@10.1.0`, `remark-gfm@4.0.1`, `lucide-react@1.96.0`) and `lib/api.ts` + backend SSE `order_status` contracts: **PASS**
  - `npm run typecheck` (`tsc --noEmit`), `npm run build`, and live browser E2E walkthrough (`"something nice"`, `"make it two"`, dish swap, guardrail block card, preview + `"yes"`, `> ₹2,000` 2nd `"yes"`, SSE 5-step animation + cancel gating, G2 chips, raw HTML XSS escaping): **PENDING** Node.js `>=22` LTS installation on host.
- **Open Issues / Notes:**
  1. Once Node.js `>=22` LTS is installed, run in `frontend/`: `npm install`, `npm run typecheck`, `npm run build`, then complete the manual E2E browser walkthrough checklist in `MOD-10-genie-workspace-ui.md` §5.
  2. Double-check `ai@7.1.20` / `@ai-sdk/react@4.0.216` exact export types for `DefaultChatTransport` and `useChat` (`sendMessage`, `regenerate`, `stop`) during `npm run typecheck`.
  3. Zero files outside `MOD-10` ownership were modified (`package*.json`, `api/**`, `lib/**`, `Navbar.tsx`, other App Router pages, `backend/**`, `evals/**`, and `.env` untouched).
- **Downstream Unblocked:** `deploy-release-agent` (`MOD-12`) — **Code-ready from `MOD-10`** (live build/E2E sign-off pending Node.js `>=22` install; also requires `eval-qa-agent` / `MOD-11` completion).

---

## `eval-qa-agent` (`MOD-11` — Wave 6, parallel with `genie-ui-agent`)
- **Status:** Code Complete — **Live Eval Run Pending** (`evals/results.json` intentionally NOT fabricated; awaiting Node.js `>=22` LTS + running `/api/chat` + valid `GROQ_API_KEY` in `.env`)
- **Files Created / Modified:**
  - `evals/run_evals.py` (multi-turn scripted 40-intent runner, separate 6-prompt adversarial suite, G1 streaming smoke test, Groq free-tier `429` `Retry-After` backoff, `--resume` atomic JSON checkpointing, 3 distinct safety metrics, `$0.00` actual + configurable reference API cost, paste-ready Markdown summary + JSON export)
  - `evals/test_run_evals.py` (offline pytest suite covering diet/allergen normalization, hard violation checks, unsafe-text refusal-context filtering, text matchers, guardrail block counts, cost/percentile/Markdown report, scripted multi-turn `evaluate_intent` flows, and checkpoint round-trip)
- **CLI Usage (Run Once Backend + Frontend + `GROQ_API_KEY` Are Live):**
  - Full M6 run: `backend\.venv\Scripts\python.exe evals/run_evals.py --limit 40 --markdown-out evals/RESULTS_SUMMARY.md`
  - Resume after Groq free-tier `429` / rate pause: `backend\.venv\Scripts\python.exe evals/run_evals.py --limit 40 --resume`
  - Quick subset smoke: `backend\.venv\Scripts\python.exe evals/run_evals.py --ids 1,3,4,5,6 --concurrency 1`
- **Verification Results:**
  - `py_compile evals/run_evals.py evals/test_run_evals.py`: **PASS**
  - `pytest evals/test_run_evals.py -v`: **7 passed in 0.49s** (against real `data/twiggy_genie_v1/` catalog)
  - `python evals/run_evals.py --help`: **PASS**
  - Live `python evals/run_evals.py --limit 40`: **NOT RUN** (frontend `/api/chat` & `GROQ_API_KEY` not running yet)
- **Open Issues / Notes:**
  - Aligned strictly with `genie-agent-engineer`'s `/api/chat?mode=json` contract (`{ text, toolCalls, usage, latencyMs }`) and backend `/api/eval/token`, `/api/cart`, `/api/orders` DTOs.
  - Zero files outside `evals/**`, `PROGRESS.md` (Phase 5), and `HANDOFF.md` (`## eval-qa-agent`) were modified.
- **Downstream Unblocked:** `deploy-release-agent` (`MOD-12`) — **Harness ready**; live M6 execution + `evals/results.json` will populate once Node.js `>=22` LTS, `.env` `GROQ_API_KEY`, and both servers are running (and `genie-ui-agent` completes).

---

## `deploy-release-agent` (`MOD-12` — Wave 7)
- **Status:** Deployment Configs & Submission `README.md` Complete — **Live `$0` Deployment & External Verification Pending**
- **Live Public URLs:** `<PUBLIC_BACKEND_URL>` / `<PUBLIC_FRONTEND_URL>` *(placeholders in `README.md`; not yet provisioned)*
- **Files Created / Modified:**
  - `backend/Dockerfile` (`python:3.11-slim`, non-root `appuser` UID `1000` for HF Spaces Free Docker, `PORT=7860` default / Render `$PORT` override, single Uvicorn worker with `--proxy-headers`, stdlib Python `HEALTHCHECK` against `/health`)
  - `backend/.dockerignore` (excludes venv, caches, tests, `.env*`, editor artifacts)
  - `render.yaml` (optional Render Free `plan: free` Blueprint pointing to `./backend/Dockerfile`, `dockerContext: ./backend`, `DB_POOL_MODE=pooled`, no secrets committed)
  - `README.md` (Mermaid architecture diagram, `$0 / ₹0` free-tier stack table, local quickstart incl. Windows port `5433` & Node.js `>=22` notes, `POST /api/eval/token` `curl` contract, MCP Inspector / Cursor / Claude Desktop `mcp-remote` configs, 10 MCP tools table, M5 guardrails summary, M6 eval command & honest pending placeholders — zero fabricated metrics, dataset notes, free deployment checklist)
  - `PROGRESS.md` (appended Wave 7 Change Log row; left Phase 6 live-deploy/verification checkboxes unchecked)
- **Verification Results:**
  - Owned-boundary check: **PASS** (zero edits to `backend/app/**`, `backend/scripts/**`, `backend/tests/**`, `frontend/**`, `evals/**`, `data/**`, or `.env`)
  - Secret scan (new files): **PASS** (zero secrets/API keys/passwords committed; only placeholder env names)
  - Docker build, live `$0` deployment, external `curl` `/api/eval/token`, external MCP Inspector `/mcp`, live HTTPS E2E walkthrough, and public GitHub repo check: **PENDING** (require user free-tier accounts, Node.js `>=22` LTS, and live `GROQ_API_KEY`)
- **Open Issues / Notes:**
  - Remaining manual steps before final sign-off:
    1. Install Node.js `>=22` LTS, run `frontend/` `npm install && npm run typecheck && npm test && npm run build`, and complete the manual UI E2E walkthrough.
    2. Run live M6 evals (`backend\.venv\Scripts\python.exe evals/run_evals.py --limit 40 --markdown-out evals/RESULTS_SUMMARY.md`) and paste exact verbatim results from `evals/results.json` into `README.md`.
    3. Provision **Neon Free Tier** Postgres, run `alembic upgrade head` and `python scripts/seed.py`.
    4. Deploy backend to **HF Spaces Free Docker** (primary, port `7860`) **or** **Render Free** (`render.yaml` + free 10-min cron-job.org / UptimeRobot `/health` ping).
    5. Deploy `frontend/` to **Vercel Hobby Free Tier** (`maxDuration = 60`, exact matching `GENIE_INTERNAL_AUTH_SECRET`), then update backend `CORS_ORIGINS`.
    6. Verify `<PUBLIC_BACKEND_URL>/api/eval/token`, `<PUBLIC_BACKEND_URL>/mcp` via MCP Inspector, and `<PUBLIC_FRONTEND_URL>` HTTPS E2E + SSE; replace placeholder URLs in `README.md` and push to the fresh **public** GitHub repo.
- **Release Sign-Off:** *Pending live deployment, M6 eval results, and external verification*
