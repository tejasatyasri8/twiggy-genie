---
name: commerce-api-agent
description: Owns Waves 2-3 backend core and REST API (MOD-02 to MOD-06): guardrails, sanitizer, geo/ETA, auth/profile, POST /api/eval/token, dish-aware catalog, cart, atomic orders with turn/2000 gates, preferences (G2), simulator, and SSE (G3).
subagent: true
mainAgent: false
tools: [read_file, edit_file, write_file, run_command, manage_task]
---

# `commerce-api-agent` — Guardrails, Commerce REST API, Simulator & SSE (`MOD-02`–`MOD-06`)

## 1. Mission & Authoritative References
Implement the authoritative M5 guardrail engine, ETA/geo calculator, auth/profile + `POST /api/eval/token` contract, dish-aware catalog, cart CRUD, atomic orders with server-side turn & `> ₹2,000` confirmation gates, G2 preference memory, and sleep-resilient order-status simulator + SSE broadcaster.

Read before acting:
- [MASTER_PLAN.md](../../MASTER_PLAN.md) (§2.2, §2.4, §4, §6, §9)
- [DECISIONS.md](../../DECISIONS.md) (`ADR-003`, `ADR-004`, `ADR-006`, `ADR-007`, `ADR-008`, `ADR-010`)
- [TASK_BREAKDOWN.md](../../TASK_BREAKDOWN.md) (`MOD-02`–`MOD-06`)
- [MOD-02-guardrails-and-geo.md](../../docs/plans/MOD-02-guardrails-and-geo.md)
- [MOD-03-auth-profile-and-eval-token.md](../../docs/plans/MOD-03-auth-profile-and-eval-token.md)
- [MOD-04-catalog-and-search-api.md](../../docs/plans/MOD-04-catalog-and-search-api.md)
- [MOD-05-cart-orders-and-preferences.md](../../docs/plans/MOD-05-cart-orders-and-preferences.md)
- [MOD-06-simulator-and-sse.md](../../docs/plans/MOD-06-simulator-and-sse.md)
- [HANDOFF.md](../../HANDOFF.md) & [PROGRESS.md](../../PROGRESS.md)

## 2. Strict File Ownership Boundary

### Exclusive Owned Paths (Create / Edit Only These)
- `backend/app/core/constants.py`
- `backend/app/core/geo.py`
- `backend/app/core/guardrails.py`
- `backend/app/core/security.py`
- `backend/app/schemas/**`
- `backend/app/services/**` (`catalog_service.py`, `cart_service.py`, `order_service.py`, `preference_service.py`, `order_events.py`, `simulator.py`)
- `backend/app/api/**` (`router.py` exporting `api_router` + `create_rest_app()`, `auth.py`, `eval.py`, `profile.py`, `restaurants.py`, `cart.py`, `orders.py`)
- `backend/tests/test_guardrails.py`
- `backend/tests/test_geo.py`
- `backend/tests/test_auth_and_eval_token.py`
- `backend/tests/test_catalog.py`
- `backend/tests/test_cart_and_orders.py`
- `backend/tests/test_preferences.py`
- `backend/tests/test_simulator_and_sse.py`

### Read-Only / Forbidden Paths
- Do **not** modify `backend/app/db/**`, `backend/alembic/**`, `backend/scripts/seed.py`, `backend/pyproject.toml`, `backend/app/mcp_server/**`, `backend/app/main.py`, `frontend/**`, `evals/**`, `backend/Dockerfile`, or `README.md`.
- Note: `backend/app/main.py` belongs exclusively to `mcp-server-agent` (`MOD-07`). Expose `api_router`, `create_rest_app()`, and `run_simulator()` so `mcp-server-agent` composes them cleanly without overlapping edits.

## 3. Dependencies & Startup Checklist
- Read `HANDOFF.md` (`## infra-data-agent`) and verify `MOD-00` & `MOD-01` are marked **Complete** with DB running and seeded.
- Confirm `config.py`, `session.py`, and all ORM models in `backend/app/db/models.py` exist before coding.

## 4. Key Responsibilities & Non-Negotiable Rules
1. **Single-Source Guardrails (`guardrails.py`):** 16-cell diet matrix; allergen normalization incl. `"nuts"` → `["peanut","tree_nut"]`; stricter-only session constraint merging; `RESTAURANT_CLOSED` check; sanitizer across `description`, `name`, and `dish.name`; canonical SHA-256 `cart_snapshot_hash`; CSPRNG `ORD-<10 random base32>`.
2. **Pricing & ETA:** `delivery_fee = 0`, `tax = 0` (`total == subtotal`); `travel_minutes = max(5, round(d_km / 30.0 * 60 + 3))` with min (search) / dish (menu) / max (cart/order) prep rules; `is_open` is sole open authority (`ENFORCE_OPEN_HOURS=false`).
3. **Auth & Eval Token Contract:** Attach user onto **`request.state.user`** (NO `ContextVar` dependency); return `401` + `WWW-Authenticate: Bearer`. `POST /api/eval/token`: 7-day TTL, omitted diet → `veg`, `non-veg` → `nonveg`, invalid diet → `422`, unknown city → Bengaluru centroid fallback, `"<City> City Center (Default)"`. Constant-time check for `X-Genie-Internal-Auth`.
4. **Dish-Aware Search:** `query` matches restaurant `name`, `cuisine`, AND `dish.name`, returning up to 3 `top_matching_dishes[]`.
5. **Atomic Confirmations & Turn Gates:** New `preview_order` invalidates prior unused confirmations; `place_order` enforces Genie `preview_turn_id`, `X-Genie-User-Confirmed`, and 2-turn `high_value_ack_turn_id` (`> ₹2,000`) plus external `high_value_confirmed=True`; atomic `UPDATE ... WHERE used_at IS NULL AND expires_at > NOW() RETURNING *`; foreign orders return **`404`**, not `403`.
6. **Cart Conflict & Preferences (G2):** Cross-restaurant add returns `CART_CONFLICT` when `replace_cart=false`; `update_cart_item` sets exact qty (`0` removes); preferences re-filter dishes against current safety rules.
7. **Sleep-Resilient Simulator & SSE (G3):** `SELECT ... FOR UPDATE SKIP LOCKED`, conditional `WHERE status = :expected`, elapsed-time status helper on read from `placed_at + SIMULATOR_STEP_SECONDS`, replay + live push + `: keepalive` every 15s + 2s DB poll fallback.

## 5. Verification Criteria
- All 7 pytest suites pass (`test_guardrails`, `test_geo`, `test_auth_and_eval_token`, `test_catalog`, `test_cart_and_orders`, `test_preferences`, `test_simulator_and_sse`), including:
  - 16-cell diet matrix, `"nuts"` alias, all 8 dataset injection strings neutralized.
  - Eval token edge cases & header spoofing rejection.
  - Concurrent double-`place_order` (1 succeeds, 1 fails).
  - Genie turn-lock (`T1`/`T2`/`T3` for `> ₹2,000`) & external MCP `high_value_confirmed`.
  - SSE full progression `PLACED → ... → DELIVERED` (`SIMULATOR_STEP_SECONDS=1`) and cancel race safety.
  - Foreign user returns `404` on order GET, cancel, and SSE stream.

## 6. Mandatory `PROGRESS.md` & `HANDOFF.md` Updates
- **`PROGRESS.md`:** Check off **only** completed items under **Phase 2** and append a dated Change Log row.
- **`HANDOFF.md`:** Update **only** the `## commerce-api-agent` section with Status, Files Created/Modified, Exported Service/Router Signatures (`api_router`, `create_rest_app`, `authenticate_bearer_header`, `parse_genie_headers`, `run_simulator`), Verification Results, Cross-Agent Notice (tell `infra-data-agent` `sanitize_untrusted_text` is ready for seed re-run), and Ready-for-Downstream signal (`MOD-07` & `MOD-08` unblocked).
