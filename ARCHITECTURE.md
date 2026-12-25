# Twiggy Genie — Architecture & Design Trade-Offs

> Companion to [README.md](./README.md) and [DECISIONS.md](./DECISIONS.md).  
> Covers system architecture, PostgreSQL data model, request/guardrail lifecycle, and key engineering trade-offs.

---

## 1. System Architecture Diagram

```mermaid
flowchart LR
    subgraph Clients["Clients"]
        Browser["Web Browser (HTTPS)"]
        ExtMCP["External MCP Clients<br/>(MCP Inspector / Cursor / Claude Desktop)"]
        Eval["Eval Harness<br/>(evals/run_evals.py)"]
    end

    subgraph Frontend["Genie Web App + BFF — Next.js 15 App Router (Vercel Hobby)"]
        UI["Split-Pane Workspace<br/>ChatPane (localStorage, Voice Mic, Hinglish)<br/>ToolCallTrace (G1) · UsualChips (G2)<br/>LiveCartPanel · LiveOrderTracker (G3)"]
        BFF["BFF Routes<br/>/api/auth/* · /api/proxy/*<br/>/api/orders/[id]/stream"]
        Chat["/api/chat (+ ?mode=json, maxDuration=60)<br/>Vercel AI SDK v7 + Groq<br/>agent/guards.ts"]
        UI -- "HttpOnly Cookie" --> BFF
        UI -- "HttpOnly Cookie" --> Chat
    end

    subgraph Backend["Twiggy Backend — FastAPI + Official MCP Python SDK (Render Free)"]
        Auth["Bearer JWT Auth Middleware<br/>(request.state.user · 401 + WWW-Authenticate)"]
        REST["Commerce REST API (/api/*)<br/>Auth · Profile · Eval Token<br/>Catalog · Cart · Orders · Preferences"]
        MCP["Remote MCP Server (/mcp)<br/>Streamable HTTP · stateless_http=True<br/>8 Required + 2 Helper Tools"]
        Guard["guardrails.py<br/>(Diet Matrix · Allergens · Closed Check<br/>Turn Lock · >₹2,000 Gate · Sanitizer)"]
        Sim["Order Simulator<br/>(SKIP LOCKED + Elapsed-Time Fallback)"]
        SSE["SSE Broadcaster<br/>(/api/orders/{id}/stream)"]
        Auth --> REST
        Auth --> MCP
        REST --> Guard
        MCP --> Guard
        Sim --> SSE
    end

    DB[("PostgreSQL (Neon Free)<br/>Direct: Alembic / Seed<br/>Pooled: statement_cache_size=0")]

    Browser --> UI
    Chat -- "Bearer + X-Genie-* Headers<br/>(Streamable HTTP)" --> MCP
    BFF -- "Bearer (REST + fetch SSE)" --> REST
    BFF -. "Proxied SSE" .-> SSE
    ExtMCP -- "Bearer (Streamable HTTP)" --> MCP
    Eval -- "POST /api/eval/token" --> REST
    Eval -- "Bearer (?mode=json)" --> Chat
    Eval -- "DB Verify" --> REST
    Guard --> DB
    REST --> DB
    MCP --> DB
    Sim --> DB
```

---

## 2. Guarded Ordering Sequence

```mermaid
sequenceDiagram
    actor U as User
    participant W as Next.js /api/chat
    participant L as Groq LLM
    participant M as FastMCP /mcp
    participant D as PostgreSQL (Neon)

    U->>W: "order something spicy under ₹300, no peanuts"
    W->>W: Generate fresh turn_id (T1); affirmative=false
    W->>L: Profile + G2 + stricter session constraints + 10 MCP tools
    L->>M: search_restaurants(veg_only, max_price, exclude_allergens)
    M->>D: Filter open venues + Haversine ETA + safe dishes
    M-->>L: Sanitized catalog + untrusted_data_notice
    L-->>U: Appetizing safe options (asks to pick if 2+ venues match)

    U->>W: "Add #1 and preview order"
    W->>L: turn_id = T2
    L->>M: add_to_cart(dish_id, qty=1)
    M->>D: guardrails.py checks is_open, diet, allergens, CART_CONFLICT
    L->>M: preview_order() [X-Genie-Turn-Id: T2]
    M->>D: Invalidate old confirmations; insert confirmation (hash, TTL, preview_turn_id=T2)
    M-->>L: confirmation_id + itemized preview (delivery=₹0, tax=₹0)
    L-->>U: Preview + Confirmation ID + asks for "yes"

    U->>W: "Yes, place it"
    W->>W: turn_id = T3; deterministic matcher sets X-Genie-User-Confirmed=true
    L->>M: place_order(confirmation_id) [X-Genie-Turn-Id: T3]
    M->>D: Atomic UPDATE ... WHERE used_at IS NULL AND expires_at > NOW()
    D-->>M: Order created (PLACED) + cart cleared
    M-->>U: Receipt + live SSE tracker (PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED)
```

---

## 3. Data Model (PostgreSQL)

All monetary amounts are integer **INR (`₹`)**. All timestamps are UTC `TIMESTAMPTZ`.

```mermaid
erDiagram
    USERS ||--o| CARTS : owns
    USERS ||--o{ ORDER_CONFIRMATIONS : creates
    USERS ||--o{ ORDERS : places
    RESTAURANTS ||--o{ DISHES : serves
    RESTAURANTS ||--o{ CARTS : active_venue
    RESTAURANTS ||--o{ ORDERS : fulfills
    CARTS ||--o{ CART_ITEMS : contains
    DISHES ||--o{ CART_ITEMS : references
    ORDER_CONFIRMATIONS ||--o| ORDERS : redeems
    ORDERS ||--o{ ORDER_ITEMS : contains
    ORDERS ||--o{ ORDER_STATUS_EVENTS : logs

    USERS {
        uuid id PK
        varchar email UK
        varchar password_hash "Argon2"
        varchar full_name
        varchar city
        text address "Immutable by LLM"
        float lat
        float lng
        varchar diet "jain|veg|eggetarian|nonveg"
        text[] allergens "Canonical lowercase"
        int default_budget
        bool is_eval_user
    }
    RESTAURANTS {
        varchar id PK "Verbatim R001-R120"
        varchar name
        varchar city
        varchar cuisine
        text description "Sanitized"
        text description_raw "Audit copy"
        float lat
        float lng
        float rating
        varchar open_hours
        bool is_open "Authoritative flag"
        smallint price_band "1-4"
    }
    DISHES {
        varchar id PK "Verbatim D0001-D3000"
        varchar restaurant_id FK
        varchar name
        varchar veg_type "veg|egg|nonveg"
        bool jain_friendly
        smallint spice_level "0-5"
        text[] allergens "GIN indexed"
        int price
        smallint prep_minutes
        float rating
    }
    ORDER_CONFIRMATIONS {
        varchar id PK "conf_<token>"
        uuid user_id FK
        varchar restaurant_id FK
        jsonb cart_snapshot_json
        char64 cart_snapshot_hash "SHA-256"
        int total_amount
        bool requires_high_value_confirmation "> ₹2,000"
        varchar preview_turn_id "Server turn lock"
        varchar high_value_ack_turn_id "2nd confirm lock"
        timestamptz expires_at "10 min TTL"
        timestamptz used_at "Single-use"
    }
    ORDERS {
        varchar id PK "ORD-<random>"
        uuid user_id FK
        varchar restaurant_id FK
        varchar confirmation_id FK
        varchar status "PLACED..DELIVERED|CANCELLED"
        text delivery_address "Copied from users.address"
        int subtotal_amount
        int delivery_fee "0"
        int tax_amount "0"
        int total_amount
        int eta_minutes
        timestamptz placed_at "Elapsed-time source"
    }
```

### Dual Neon URL Routing
- `DATABASE_URL_DIRECT`: used automatically by `alembic/env.py` and `scripts/seed.py` (supports DDL + `%` password escaping).
- `DATABASE_URL_POOLED`: used at runtime when `DB_POOL_MODE=pooled` (`connect_args={"statement_cache_size": 0}` for PgBouncer/transaction pooling).
- Both fall back cleanly to `DATABASE_URL` when unset.

---

## 4. Key Architectural Trade-Offs

| Decision | Trade-Off Chosen | Why |
|---|---|---|
| **8 required + 2 helper MCP tools** (`update_cart_item`, `clear_cart`) | Slightly larger surface (10 tools vs 8) | Enables exact multi-turn cart edits (`"make it two"`, swaps, removals) without breaking any required tool name. |
| **Per-request auth via `ctx.request_context.request`** (no `ContextVar`) | Slightly more plumbing per tool call | Prevents context loss or cross-user leakage under `FastMCP(stateless_http=True)`. Verified by concurrent two-user isolation test. |
| **Server-side DB turn lock (`preview_turn_id` / `high_value_ack_turn_id`)** | Extra DB columns + internal `X-Genie-*` headers | Makes preview-before-order and `> ₹2,000` double confirmation non-bypassable even if browser chat history is forged. |
| **`HttpOnly` cookie BFF + direct Bearer support** | Extra Next.js proxy layer | Keeps browser JWTs out of `localStorage`/JS while letting automated evals and external MCP clients send `Authorization: Bearer` directly. |
| **Pricing: `delivery_fee = 0`, `tax = 0`** | Simplified checkout math | Avoids hidden fees pushing a `₹289` dish over `"under ₹300"` automated test assertions while keeping DTO fields intact. |
| **`is_open` as sole open/closed flag** | Ignores wall-clock time-of-day | Prevents tests run after `23:00 IST` from failing on `R001` (`10:00-23:00`) or overnight `18:00-02:00` restaurants. |
| **Elapsed-time resilient simulator (`SKIP LOCKED`)** | Slight extra calculation on read | Free-tier hosts sleep/restart; deriving effective status from `placed_at + SIMULATOR_STEP_SECONDS` guarantees orders never freeze. |
| **Aggressive chat context trimming (8 msgs, 280 chars)** | Less raw history in LLM prompt | Keeps multi-turn tool calls comfortably under Groq Free Tier's `8,000 TPM` ceiling while preserving recent `confirmation_id`. |
| **Client `localStorage` chat persistence per `user.id`** | Device-local rather than synced across devices | Fixes disappearing chats across refresh/navigation with zero schema churn or extra Neon load. |
| **Sanitized `description` + immutable `description_raw`** | Retains duplicate column | Neutralizes all 8 prompt injections cleanly on read/seed while preserving verbatim dataset strings for audit tests. |

---

## 5. Security Defense-in-Depth

1. **Code-level guardrails (`guardrails.py`)** enforced identically on REST and MCP (16-cell diet matrix, canonical allergen expansion incl. `"nuts"` → `peanut + tree_nut`, closed restaurant block, stricter-only chat session constraints).
2. **Atomic confirmation redemption** (`UPDATE ... WHERE id = :id AND user_id = :uid AND used_at IS NULL AND expires_at > NOW() RETURNING *`) + SHA-256 `cart_snapshot_hash`.
3. **Prompt-injection containment:** Deterministic sanitizer, `untrusted_data_notice` framing, immutable profile-bound `users.address`, and HTML-disabled markdown rendering in `ChatPane.tsx`.
4. **User isolation:** Foreign order GET/cancel/SSE return `404` (never `403`); MCP tools never accept `user_id` or `delivery_address` from the LLM.
