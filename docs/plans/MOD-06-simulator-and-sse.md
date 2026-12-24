# MOD-06 — Resilient Order-Status Simulator & SSE Stream (M2 + G3)

| Field | Value |
|---|---|
| **Module ID** | `MOD-06` |
| **Wave / Phase** | Wave 3 — Phase 2 |
| **Requirements Covered** | M2 (order lifecycle simulator), G3 (live order tracking via SSE) |
| **Upstream Dependencies** | `MOD-05` |
| **Downstream Blocked** | `MOD-07`, `MOD-08` |
| **Relevant ADRs** | `ADR-010` |

---

## 1. Responsibilities & Boundaries

### In Scope
- Implement async in-process pub/sub event broadcaster keyed by `order_id`.
- Implement race- and restart-safe background order-status simulator advancing `PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED` (configurable via `SIMULATOR_STEP_SECONDS`, default `8s`).
- Compute effective elapsed status on read from `placed_at + SIMULATOR_STEP_SECONDS` (for non-cancelled orders) so reads stay accurate across host restarts or multi-worker deployments.
- Expose authenticated SSE streaming endpoint `GET /api/orders/{order_id}/stream` with event replay, live push, `: keepalive` heartbeats, and 2s DB poll fallback.
- Wire FastAPI `app/main.py` lifespan to manage simulator startup/shutdown cleanly and register all REST routers + CORS.

### Out of Scope
- Browser SSE consumer UI & BFF proxy (`MOD-08`, `MOD-10`).
- MCP server mounting (`MOD-07` attaches `/mcp` to `app/main.py`).

---

## 2. Dependencies & Contracts

### Upstream Consumed
- `Order`, `OrderStatusEvent` models & async DB session (`MOD-01`).
- `order_service.py` post-commit hook for publishing initial `PLACED` and `CANCELLED` events (`MOD-05`).
- Auth middleware (`request.state.user`) (`MOD-03`).

### Downstream Exposed
- `order_events.py`: `subscribe(order_id)`, `unsubscribe(order_id, queue)`, `publish(order_id, event_dict)`.
- `simulator.py`: `compute_effective_status(placed_at, persisted_status, step_seconds)`, `advance_due_orders()`, background loop `run_simulator(stop_event)`.
- REST SSE endpoint: `GET /api/orders/{order_id}/stream` (`text/event-stream`, Bearer auth).
- Bootable FastAPI application `backend/app/main.py` serving all `/api/*` routes + `/health`.

---

## 3. Detailed Task Plan

- **`T-06.1` — Async Event Broadcaster (`backend/app/services/order_events.py`)**
  - Maintain bounded `asyncio.Queue` subscribers per `order_id` protected safely for concurrent connect/disconnect.
  - Non-blocking `publish` drops/warns safely if a slow client queue fills without stalling simulator ticks.
- **`T-06.2` — Resilient Order Simulator (`backend/app/services/simulator.py`)**
  - Ordered state list: `["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]`.
  - Pure helper `compute_effective_status(placed_at, current_status, step_seconds)`: leaves `CANCELLED` and `DELIVERED` untouched; otherwise calculates step index from elapsed seconds since `placed_at`.
  - Background loop wakes every `1s–2s`:
    - Queries due non-terminal orders (`next_transition_at <= NOW()`) using **`SELECT ... FOR UPDATE SKIP LOCKED`**.
    - Executes conditional **`UPDATE orders SET status = :next, next_transition_at = :next_at, updated_at = NOW() WHERE id = :id AND status = :expected RETURNING *`** (prevents race with `cancel_order` and prevents duplicate transitions across multiple Uvicorn workers).
    - Appends `OrderStatusEvent` with human-friendly message (e.g., *"Chef has started preparing your order"*).
    - Commits **before** publishing to `order_events.py`.
- **`T-06.3` — Authenticated SSE Endpoint (`GET /api/orders/{order_id}/stream`)**
  - Enforces ownership (returns **`404`** if missing or belongs to another user).
  - Replays existing `order_status_events` ordered by `created_at` on connect.
  - If order already terminal (`DELIVERED` or `CANCELLED`), emits final event and closes immediately.
  - Otherwise streams live `event: order_status\ndata: <json>\n\n` frames from `order_events.py` subscription, checks DB every `2s` (multi-worker fallback), emits `: keepalive\n\n` every `15s`, detects client disconnect cleanly, and terminates on terminal status.
  - Sets `Cache-Control: no-cache`, `Connection: keep-alive`, and `X-Accel-Buffering: no`.
- **`T-06.4` — FastAPI Entrypoint (`backend/app/main.py`)**
  - Configure `lifespan` starting `run_simulator` background task on startup and cancelling/awaiting it gracefully on shutdown.
  - Register CORS using `CORS_ORIGINS`.
  - Mount all REST routers (`auth`, `eval`, `profile`, `restaurants`, `cart`, `orders`) plus `GET /health`.

---

## 4. Deliverables

| Path | Purpose |
|---|---|
| `backend/app/services/order_events.py` | In-process async pub/sub broadcaster for live SSE pushes |
| `backend/app/services/simulator.py` | `SKIP LOCKED` + conditional-update simulator & elapsed-time status helper |
| `backend/app/api/orders.py` (SSE addition) | `GET /api/orders/{order_id}/stream` endpoint |
| `backend/app/main.py` | FastAPI app wiring REST routers, CORS, `/health`, and simulator lifespan |
| `backend/tests/test_simulator_and_sse.py` | Unit + integration tests for lifecycle, race safety, and SSE streaming |

---

## 5. Testing & Acceptance Criteria

### Unit & Concurrency Tests
- [ ] `compute_effective_status` maps elapsed times accurately across all 5 states and never resurrects `CANCELLED`.
- [ ] Cancel-vs-transition race test: conditional `WHERE status = :expected` ensures cancelled order never advances to `ACCEPTED`/`PREPARING`.
- [ ] Running `advance_due_orders()` twice concurrently produces zero duplicate `OrderStatusEvent` rows.

### SSE Integration Tests (`SIMULATOR_STEP_SECONDS=1`)
- [ ] Authenticated `httpx` streaming client receives full ordered sequence: `PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED`, then stream closes cleanly.
- [ ] Late subscriber connecting during `PREPARING` receives replayed history (`PLACED`, `ACCEPTED`, `PREPARING`) followed by live `OUT_FOR_DELIVERY` and `DELIVERED`.
- [ ] Cancelling during `PLACED` emits `CANCELLED` and closes stream without further events.
- [ ] Foreign user requesting SSE stream returns **`404`**.
- [ ] Unauthenticated request returns **`401`** with `WWW-Authenticate: Bearer`.
- [ ] `GET /health` returns `200 OK`.

---

## 6. Module Risks & Mitigations

| Risk | Mitigation |
|---|---|
| Reverse proxy buffers SSE frames causing delayed UI updates | Include `X-Accel-Buffering: no` and `: keepalive` comments every `15s`. |
| Multi-worker deployments miss in-process pub/sub events | Keep 2s DB poll fallback inside SSE loop + `SKIP LOCKED` in simulator. |
| Cancelled order overwritten by simulator tick | Conditional `UPDATE ... WHERE status = :expected` in DB transaction. |
