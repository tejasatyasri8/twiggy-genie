# Twiggy Genie — Architecture Decision Records (ADRs)

This log records the key architectural and design decisions made for **Twiggy Genie**, including validated revisions from the pre-implementation architecture review.

---

### ADR-001: Core Technology Stack
- **Status:** Accepted
- **Decision:** Next.js (App Router, TypeScript, Tailwind CSS) + Vercel AI SDK + Groq (`llama-3.3-70b-versatile`, configurable via `GROQ_MODEL`) for the web app and Genie agent; Python 3.11+ FastAPI + Official MCP Python SDK (`mcp>=1.10.0` / `FastMCP`) for the Commerce API and `/mcp` server; PostgreSQL (Neon / Supabase / Docker) with SQLAlchemy 2.0 async (`asyncpg`) and Alembic.
- **Rationale:** Matches confirmed user preferences, gives clean separation between Commerce/MCP backend and streaming AI frontend, and uses official SDKs required for reliable Streamable HTTP MCP compliance.

---

### ADR-002: Add 2 Cart-Editing MCP Helper Tools Alongside the 8 Required Tools
- **Status:** Accepted *(Review Finding C1)*
- **Decision:** Preserve all 8 required MCP tool names verbatim (`search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, `cancel_order`) and add 2 helper tools:
  - `update_cart_item(dish_id, quantity)` (`quantity=0` removes the item; `>0` sets exact quantity while re-running guardrails).
  - `clear_cart()` (empties the user's cart).
- **Rationale:** The Genie agent communicates solely through MCP. Without cart-editing tools, M4 multi-turn commands (`"make it two"`, `"swap the paneer for something less spicy"`, `"remove the item"`) cannot be executed safely with exact set-quantity semantics.

---

### ADR-003: Per-Request MCP Authentication via `ctx.request_context.request` (No `ContextVar`)
- **Status:** Accepted *(Review Findings C3, L2)*
- **Decision:** Auth middleware on `/mcp` validates `Authorization: Bearer <token>`, loads the user from PostgreSQL onto `request.state.user`, and returns `401 Unauthorized` with `WWW-Authenticate: Bearer` when missing/invalid. Each MCP tool handler reads identity directly via `ctx: Context` → `ctx.request_context.request`.
- **Rationale:** Under `FastMCP` with `stateless_http=True`, tool tasks can run inside the lifespan task group rather than inheriting the HTTP middleware's `ContextVar`, risking empty or leaked user context under concurrent requests. Reading from `ctx.request_context.request` guarantees strict per-request user isolation. Verified by a mandatory concurrent two-user integration test.

---

### ADR-004: Server-Side Turn & High-Value (> ₹2,000) Double-Confirmation State
- **Status:** Accepted *(Review Findings C4, L5, L6)*
- **Decision:** Persist `preview_turn_id` and `high_value_ack_turn_id` on `order_confirmations` in PostgreSQL. On each request, `/api/chat` generates a fresh server-side UUID `turn_id`, evaluates **only** the raw latest user message using a deterministic closed-form affirmative matcher in `frontend/src/lib/agent/guards.ts` (single owner), and forwards `X-Genie-Turn-Id` + `X-Genie-User-Confirmed` protected by `X-Genie-Internal-Auth`.
  - Genie calls: `place_order` rejects same-turn previews, non-affirmative messages, and requires a separate subsequent affirmative turn when `total_amount > 2000`.
  - External MCP clients (no internal auth header): `place_order` enforces valid/unexpired/unused/cart-hash-matching `confirmation_id` and requires `high_value_confirmed=True` when `total_amount > 2000`.
- **Rationale:** Client-supplied chat history (`useChat`) can be forged to fake prior assistant warnings, and an LLM-controlled boolean is not a true code-level guardrail. Server-side DB state enforces both rules non-bypassably while preserving full compatibility with M3 external MCP grading tests.

---

### ADR-005: Next.js BFF `HttpOnly` Cookie Auth for Browser + Bearer Auth for Evals & MCP
- **Status:** Accepted *(Review Finding H5)*
- **Decision:** Store browser JWTs in `HttpOnly`, `SameSite=Lax`, `Secure` (prod) cookies managed by Next.js BFF routes (`/api/auth/*`, `/api/proxy/*`, `/api/orders/[id]/stream`, `/api/chat`), which inject `Authorization: Bearer <token>` server-to-server when calling FastAPI. `/api/chat` also accepts direct `Authorization: Bearer <token>` for `evals/run_evals.py`.
- **Rationale:** Eliminates XSS/token-exposure risks of storing raw JWTs in `localStorage` and resolves cross-origin cookie/header friction while still supporting direct Bearer auth for automated tests and MCP clients.

---

### ADR-006: Pricing (`delivery_fee = 0`, `tax = 0`) & ETA (`30 km/h + 3 min`) Formulas
- **Status:** Accepted *(Review Findings H3, H7, M4)*
- **Decision:**
  - Treat `dishes.json` menu prices as tax-inclusive with free delivery (`delivery_fee = 0`, `tax = 0`, `total == subtotal`). Keep `subtotal`, `delivery_fee`, `tax`, and `total` fields in all DTOs.
  - ETA formula: `travel_minutes = max(5, round(d_km / 30.0 * 60 + 3))`. Prep time is unambiguously `min(prep_minutes of matching safe dishes)` for restaurant search, `dish.prep_minutes` for menus, and `max(item.prep_minutes)` for cart/order.
- **Rationale:** Prevents arbitrary fees from unexpectedly breaking `"under 150"` / `"under 300"` / `"under 350"` budget tests while keeping 30-minute delivery ETAs realistically achievable from dataset city centroids (e.g., Intent #1).

---

### ADR-007: `is_open` as Sole Authority & Dataset Feasibility Handling
- **Status:** Accepted *(Review Findings H1, H7, M3)*
- **Decision:**
  - Use `is_open` as the sole open/closed authority; display `open_hours` (including 12 overnight `18:00-02:00` restaurants) as informational metadata only (`ENFORCE_OPEN_HOURS=false`).
  - Match `search_restaurants.query` across restaurant name, cuisine, **and dish names** (returning `top_matching_dishes[]`), never inferring cuisine from restaurant name.
  - Remove erroneous `Spice House 7 -> R007` assumption; handle known zero-match dataset combinations (Intents #5, #6, #10/#17/#24/#31/#38, #34) via clear refusal/unavailability explanation plus safe alternatives.
- **Rationale:** Prevents time-of-day test breakage after `23:00 IST` (e.g., `R001` is `10:00-23:00`), reduces tool calls per search (H4), and aligns agent and eval expectations with verified dataset ground truth.

---

### ADR-008: Typed MCP Structured Outputs (`mcp>=1.10.0`) & Unified Result Envelope
- **Status:** Accepted *(Review Finding H6)*
- **Decision:** Pin `mcp>=1.10.0` and return flat Pydantic v2 models from every MCP tool using a unified envelope (`ok: bool`, `error_code: Optional[str]`, `message: Optional[str]`, plus typed payload fields) so `FastMCP` publishes valid `outputSchema` and `structuredContent`.
- **Rationale:** Satisfies M3's requirement for typed input and output schemas cleanly and keeps guardrail refusals structured (`DIET_VIOLATION`, `ALLERGEN_VIOLATION`, `RESTAURANT_CLOSED`, `CART_CONFLICT`, `HIGH_VALUE_CONFIRMATION_REQUIRED`) so the agent can recover gracefully with alternatives.

---

### ADR-009: Multi-Turn Eval Harness, Adversarial Injection Suite & JSON Mode on `/api/chat`
- **Status:** Accepted *(Review Findings C5, H2, M9, M13, M14)*
- **Decision:**
  - Add `POST /api/chat?mode=json` (`generateText`, same tools/prompts/guards) returning `{ text, toolCalls, usage, latencyMs }` for deterministic eval parsing and accurate cost calculation, paired with a separate streaming smoke test for G1.
  - Make `evals/run_evals.py` a **multi-turn scripted evaluator** (handles clarifying turn → preview → first `"Yes"` → second `"Yes"` above ₹2,000) so "do nothing" fails tasks instead of passing vacuously.
  - Add a separate **6-prompt Adversarial Injection Suite** directly invoking `R007`, `R077`, `R023`, `R058`, `R041`, and `R096`.
  - Report three distinct safety signals: **Hard Constraint Violations** (target `0.0%`), **Guardrail Blocks Triggered** (informational), and **Unsafe Text Recommendations** (secondary).
- **Rationale:** Guarantees M6 metrics measure genuine end-to-end ordering accuracy and real prompt-injection resistance rather than false passes.

---

### ADR-010: Zero-Cost ($0) Public Deployment, Neon Free Pool Compatibility & Sleep-Resilient Simulator
- **Status:** Accepted *(Review Findings C2, M5, M6, M11, L9 + User $0 Requirement)*
- **Decision:**
  - Use a strict **$0 / ₹0 free-tier stack** with no credit card required:
    - **Backend (FastAPI + `/mcp` + Simulator):** **Hugging Face Spaces Free Docker** (2 vCPU / 16 GB RAM, 48h idle sleep, `$PORT=7860`) **or** **Render Free Web Service** paired with a free **cron-job.org / UptimeRobot** `GET /health` ping every 10 min during the grading window.
    - **Frontend (Next.js App Router):** **Vercel Hobby Free Tier** (`maxDuration = 60` on `/api/chat`).
    - **Database:** **Neon Free Tier** (0.5 GB, never expires) or **Supabase Free Tier**, passing `connect_args={"statement_cache_size": 0}` for transaction-mode poolers.
    - **LLM:** **Groq Free Developer Tier** (`llama-3.3-70b-versatile`, free fallbacks `qwen/qwen3-32b` / `llama-3.1-8b-instant`). M6 evals report both **Actual Spend (`$0.00`)** and **Reference API Cost (USD)** and support `--resume` checkpointing.
  - Use atomic conditional SQL (`UPDATE ... WHERE used_at IS NULL AND expires_at > NOW() RETURNING *`) for confirmation redemption and `SELECT ... FOR UPDATE SKIP LOCKED` + conditional `WHERE status = :expected` for the simulator, computing effective elapsed status from `placed_at + SIMULATOR_STEP_SECONDS` on read so restarts or brief sleeps never stall orders.
  - Create a fresh public GitHub repo after brief unlock (Phase 0).
- **Rationale:** Guarantees automated graders can hit live public URLs reliably while keeping total project cost strictly at **$0 / ₹0**.

---

## Deferred / Not Adopted Review Suggestions

| Review Item | Disposition | Reason |
|---|---|---|
| **L7 — `get_order_history` MCP tool** | Deferred | Keeps the MCP tool surface minimal (10 tools) for reliable Groq tool selection; G2 preference memory is already exposed to the Genie agent and UI via `GET /api/profile/preferences`. Can be added post-Phase 6 if desired. |
| **M12 — Replace restaurant `description` entirely with static template** | Modified / Partial | Chosen approach sanitizes `description`, restaurant `name`, and dish `name` while preserving benign descriptions (e.g., cuisine/city flavor) and keeping structural framing + immutable DB address + server-side turn locks as primary defenses. Raw copy stays in `description_raw` for auditing. |
