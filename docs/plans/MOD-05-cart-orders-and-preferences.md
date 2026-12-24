# MOD-05 — Cart, Preview, Orders, Turn Gates & Preference Memory (M2, M5, G2)

| Field | Value |
|---|---|
| **Module ID** | `MOD-05` |
| **Wave / Phase** | Wave 3 — Phase 2 |
| **Requirements Covered** | M2 (carts, order placement/cancel), M5 (code guardrails, turn & `> ₹2,000` gates), G2 (preference memory) |
| **Upstream Dependencies** | `MOD-04` |
| **Downstream Blocked** | `MOD-06`, `MOD-08` |
| **Relevant ADRs** | `ADR-002`, `ADR-004`, `ADR-006`, `ADR-008` |

---

## 1. Responsibilities & Boundaries

### In Scope
- Single-restaurant cart CRUD (`view`, `add`, `update` exact quantity / `0` = remove, `remove`, `clear`) returning `CART_CONFLICT` on cross-restaurant adds when `replace_cart=false`.
- Pricing policy: `delivery_fee = 0`, `tax = 0`, `total == subtotal` (tax-inclusive menu prices, free delivery).
- `preview_order` with prior unused confirmation invalidation, `cart_snapshot_hash`, 10-min TTL, `within_default_budget`, `requires_high_value_confirmation`, and `preview_turn_id`.
- Atomic `place_order` enforcing single-use redemption (`UPDATE ... WHERE used_at IS NULL AND expires_at > NOW() RETURNING *`), cart-hash match, profile/session guardrail re-check, server-side turn lock + 2-turn `> ₹2,000` gate for Genie, and `high_value_confirmed=true` gate for external MCP clients.
- User-scoped order listing/detail (**returning `404`, not `403`, for foreign users**), unguessable `ORD-<10 base32>` IDs, and conditional cancellation (`PLACED`/`ACCEPTED` only).
- Preference memory service (G2) aggregating safe past-order favorites.

### Out of Scope
- Background status progression loop and SSE stream broadcaster (`MOD-06`).
- MCP tool registration (`MOD-07`).
- Next.js BFF or chat route (`MOD-08`, `MOD-09`).

---

## 2. Dependencies & Contracts

### Upstream Consumed
- `Cart`, `CartItem`, `OrderConfirmation`, `Order`, `OrderItem`, `OrderStatusEvent`, `Dish`, `Restaurant` models (`MOD-01`).
- `guardrails.py` & `geo.py` (`MOD-02`).
- Authenticated `User` & `GenieRequestContext` (`MOD-03`).
- `find_safe_alternatives` (`MOD-04`).

### Downstream Exposed
- Services: `cart_service.py`, `order_service.py`, `preference_service.py` (shared verbatim by REST and `MOD-07` MCP).
- REST endpoints:
  - `GET /api/cart`, `POST /api/cart/items`, `PATCH /api/cart/items/{dish_id}`, `DELETE /api/cart/items/{dish_id}`, `DELETE /api/cart`
  - `POST /api/orders/preview`, `POST /api/orders`, `GET /api/orders`, `GET /api/orders/{order_id}`, `POST /api/orders/{order_id}/cancel`
  - `GET /api/profile/preferences` (mounted on `profile.py`)
- Optional post-commit callback hook for publishing `PLACED`/`CANCELLED` events to `order_events.py` (`MOD-06`).

---

## 3. Detailed Task Plan

- **`T-05.1` — DTOs (`backend/app/schemas/{cart,order,preferences}.py`)**
  - Flat Pydantic v2 schemas for cart snapshots, `CART_CONFLICT` details, preview receipt, order receipt, timeline events, cancel response, and preference summary.
- **`T-05.2` — Cart Service (`backend/app/services/cart_service.py`)**
  - `view_cart`: loads active cart, computes `subtotal`, `delivery_fee=0`, `tax=0`, `total=subtotal`, `eta_minutes = max(prep) + travel`, `exceeds_high_value_threshold` (`total > 2000`), `within_default_budget`.
  - `add_to_cart(user, dish_id, quantity, replace_cart, session_constraints)`:
    - Verifies dish exists (`DISH_NOT_FOUND`), `check_dish_safety` (closed / diet / allergen → structured error + up to 3 safe alternatives).
    - If cart holds items from another restaurant and `replace_cart=False`, return `CART_CONFLICT` with current restaurant & item summary (never silently wipe).
    - If `replace_cart=True`, clear old cart items first.
    - Upsert `CartItem` (`add` semantics; `quantity > 0`), invalidate prior unused confirmations.
  - `update_cart_item(user, dish_id, quantity, session_constraints)`: `quantity=0` removes item (and clears `cart.restaurant_id` if cart becomes empty); `quantity>0` sets **exact** quantity and re-checks guardrails.
  - `remove_from_cart` & `clear_cart`: mutate cart and invalidate unused confirmations.
- **`T-05.3` — Order Service (`backend/app/services/order_service.py`)**
  - **`preview_order`:** requires non-empty cart, verifies `is_open` and all items against profile + stricter session constraints; marks all prior unused confirmations for `user` as used/invalidated (`used_at = NOW()`); inserts new `OrderConfirmation` with `cart_snapshot_hash`, `preview_turn_id` (if `genie_ctx.is_genie_agent`), `requires_high_value_confirmation = (total > 2000)`, `within_default_budget`, `expires_at = now + CONFIRMATION_TTL_SECONDS`.
  - **`place_order`:** inside a DB transaction:
    1. Load confirmation scoped to `user.id`; validate exists, unused, unexpired.
    2. Validate `cart_snapshot_hash` matches current DB cart and re-run `check_dish_safety` on every item.
    3. **Turn & High-Value Gates:**
       - *If Genie agent (`is_genie_agent=True`):* block same-turn (`CONFIRMATION_SAME_TURN` if `turn_id == preview_turn_id`); block non-affirmative (`USER_CONFIRMATION_REQUIRED` if `user_confirmed is not True`); if `total > 2000`, when `high_value_ack_turn_id IS NULL`, **persist `high_value_ack_turn_id = turn_id` and return `HIGH_VALUE_CONFIRMATION_REQUIRED`**; block if `turn_id == high_value_ack_turn_id`; allow only on subsequent affirmative turn.
       - *If external MCP client (`is_genie_agent=False`):* if `total > 2000` and `high_value_confirmed is not True`, return `HIGH_VALUE_CONFIRMATION_REQUIRED`.
    4. **Atomic single-use redemption:** `UPDATE order_confirmations SET used_at = NOW() WHERE id = :id AND user_id = :uid AND used_at IS NULL AND expires_at > NOW() RETURNING *`; zero rows → `INVALID_OR_EXPIRED_CONFIRMATION`.
    5. Insert `Order` (`ORD-<10 random base32 chars>`, immutable `delivery_address = user.address`, `status = 'PLACED'`, `placed_at = NOW()`), `OrderItem` rows, initial `OrderStatusEvent`; clear cart; commit.
  - **`get_order` / `list_orders`:** user-scoped; return **`404`** for missing or other users' orders.
  - **`cancel_order`:** conditional `UPDATE orders SET status='CANCELLED' WHERE id=:id AND user_id=:uid AND status IN ('PLACED','ACCEPTED') RETURNING *`; append `OrderStatusEvent`.
- **`T-05.4` — Preference Memory Service (`backend/app/services/preference_service.py`)**
  - Aggregate non-cancelled historical orders: top 3 restaurants, top 5 **currently safe** dishes (re-verified via `guardrails.py` against current `user.diet`/`user.allergens`), modal spice level, average spend, and "Your usual" combo shortcut.
- **`T-05.5` — FastAPI Routers**
  - `backend/app/api/cart.py`, `backend/app/api/orders.py`, and add `GET /api/profile/preferences` to `backend/app/api/profile.py`.

---

## 4. Deliverables

| Path | Purpose |
|---|---|
| `backend/app/schemas/{cart,order,preferences}.py` | Pydantic v2 DTOs for cart, confirmations, orders, and preferences |
| `backend/app/services/cart_service.py` | Single-restaurant cart CRUD + `CART_CONFLICT` + guardrail checks |
| `backend/app/services/order_service.py` | Atomic preview/place/cancel + server-side turn & `> ₹2,000` gates |
| `backend/app/services/preference_service.py` | G2 past-order aggregation filtered by current safety rules |
| `backend/app/api/cart.py`, `backend/app/api/orders.py` | REST cart and order endpoints (+ preferences route) |
| `backend/tests/test_cart_and_orders.py` | Thorough guardrail, confirmation, concurrency, and turn-gate tests |
| `backend/tests/test_preferences.py` | G2 preference safety re-verification tests |

---

## 5. Testing & Acceptance Criteria

### Cart & Pricing Tests
- [ ] `delivery_fee == 0`, `tax == 0`, `total == subtotal`.
- [ ] Allergen, diet, and closed-restaurant blocks trigger on `add_to_cart` and `update_cart_item` (increases) with up to 3 safe alternatives returned.
- [ ] Cross-restaurant add with `replace_cart=false` returns `CART_CONFLICT` and leaves existing cart intact; `replace_cart=true` replaces cleanly.
- [ ] `update_cart_item(dish_id, 2)` sets quantity to **2** (not 3); `update_cart_item(dish_id, 0)` removes the item.

### Confirmation & Concurrency Security Matrix
- [ ] Missing, wrong, expired, already-used, or other-user `confirmation_id` fails.
- [ ] Editing cart after `preview_order` fails `place_order` due to `cart_snapshot_hash` mismatch.
- [ ] Issuing a second `preview_order` invalidates the first confirmation ID.
- [ ] **Concurrent double-`place_order`** via `asyncio.gather` on the same `confirmation_id`: exactly **1 succeeds, 1 fails**.
- [ ] Genie turn lock: `T1` preview + `T1` place → `CONFIRMATION_SAME_TURN`; `T2` non-affirmative → `USER_CONFIRMATION_REQUIRED`; `> ₹2,000` `T2` affirmative persists `high_value_ack_turn_id` and returns `HIGH_VALUE_CONFIRMATION_REQUIRED`, `T2` retry still blocked, `T3` affirmative succeeds.
- [ ] External MCP path (no internal auth header): `> ₹2,000` blocked if `high_value_confirmed=false`, succeeds if `true`.
- [ ] Delivery address on placed order always matches `user.address` (cannot be overridden by request payload).

### Ownership, Cancel & Preferences
- [ ] Foreign user `GET /api/orders/{other_id}` and `POST /cancel` return **`404`** (not `403`).
- [ ] `cancel_order` succeeds in `PLACED`/`ACCEPTED` and rejects in `PREPARING`/`OUT_FOR_DELIVERY`/`DELIVERED`.
- [ ] Changing user diet/allergens removes newly unsafe historical dishes from `GET /api/profile/preferences`.

---

## 6. Module Risks & Mitigations

| Risk | Mitigation |
|---|---|
| Two concurrent `place_order` calls both place an order | Atomic `UPDATE ... WHERE used_at IS NULL AND expires_at > NOW() RETURNING *` inside transaction. |
| Turn lock blocks valid high-value retry on Turn 3 | Commit `high_value_ack_turn_id = turn_id` on Turn 2 *before* returning `HIGH_VALUE_CONFIRMATION_REQUIRED` (don't roll it back!). |
| `default_budget` confusingly blocks valid orders | Keep `default_budget` as a non-blocking soft warning (`within_default_budget: false`); keep `> ₹2,000` as the hard gate. |
