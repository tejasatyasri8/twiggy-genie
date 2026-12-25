# Twiggy Genie — Architecture

> Companion to [README.md](./README.md) and [DECISIONS.md](./DECISIONS.md).  
> Covers system architecture, repository layout, guarded ordering flow, PostgreSQL schema, security layers, and key trade-offs.

---

## 1. System Overview

```mermaid
flowchart LR
    subgraph Clients["Clients"]
        Browser["Web Browser (HTTPS)"]
        ExtMCP["External MCP Clients"]
        Eval["Eval Harness (run_evals.py)"]
    end

    subgraph Frontend["Frontend + BFF (Next.js 15 / Vercel)"]
        UI["Workspace UI (Chat, Trace, Cart, SSE)"]
        BFF["BFF Routes (HttpOnly Cookie Proxy)"]
        Chat["/api/chat (AI SDK v7 + Groq + guards.ts)"]
        UI -- "HttpOnly Cookie" --> BFF
        UI -- "HttpOnly Cookie" --> Chat
    end

    subgraph Backend["Backend + MCP (FastAPI / Render)"]
        Auth["Bearer JWT Auth (401 + WWW-Authenticate)"]
        REST["Commerce REST API (/api/*)"]
        MCP["FastMCP Server (/mcp, 10 Tools)"]
        Guard["guardrails.py (Diet, Allergen, Turn Lock)"]
        Sim["Order Simulator + SSE Broadcaster"]
        Auth --> REST
        Auth --> MCP
        REST --> Guard
        MCP --> Guard
        Sim --> SSE["/api/orders/{id}/stream"]
    end

    DB[("PostgreSQL 16 (Neon Free)")]

    Browser --> UI
    Chat -- "Bearer + X-Genie-* Headers" --> MCP
    BFF -- "Bearer REST + SSE" --> REST
    BFF -. "Proxied SSE" .-> SSE
    ExtMCP -- "Bearer Streamable HTTP" --> MCP
    Eval -- "POST /api/eval/token" --> REST
    Eval -- "Bearer (?mode=json)" --> Chat
    Eval -- "DB Verify" --> REST
    Guard --> DB
    REST --> DB
    MCP --> DB
    Sim --> DB
```

---

## 2. Repository Layout

```text
twiggy-genie/
├── backend/
│   ├── alembic/                     # DB migrations (0001_initial)
│   ├── app/
│   │   ├── api/                     # Auth, profile, eval token, catalog, cart, orders, prefs, SSE
│   │   ├── core/                    # config.py, security.py, geo.py, guardrails.py
│   │   ├── db/                      # SQLAlchemy 2.0 async models & pooled/direct session
│   │   ├── mcp_server/              # FastMCP server, Bearer auth wrapper, 10 typed tools
│   │   └── main.py                  # Composition root mounting /api/*, /mcp, /health
│   ├── scripts/seed.py              # Idempotent dataset & demo-user seeder
│   ├── tests/                       # 57 backend + MCP pytest tests
│   └── Dockerfile                   # Non-root container image (HF Spaces / Docker ready)
├── frontend/
│   └── src/
│       ├── app/api/                 # BFF cookie/proxy/SSE routes + /api/chat
│       ├── components/              # ChatPane, ToolCallTrace, UsualChips, Cart & SSE tracker
│       └── lib/agent/guards.ts      # Turn IDs, affirmative matcher, stricter session filters
├── evals/                           # Multi-turn 40-intent + 6-prompt adversarial harness
└── data/twiggy_genie_v1/            # Verbatim restaurants, dishes, and eval intents
```

---

## 3. Guarded Ordering Flow

```mermaid
sequenceDiagram
    actor U as User
    participant W as Next.js /api/chat
    participant L as Groq LLM
    participant M as FastMCP /mcp
    participant D as PostgreSQL (Neon)

    U->>W: "Order something spicy under 300, no peanuts"
    W->>W: Generate turn_id T1 (affirmative = false)
    W->>L: Profile + G2 + stricter session filters + 10 MCP tools
    L->>M: search_restaurants(veg_only, max_price, exclude_allergens)
    M->>D: Filter open venues + Haversine ETA + safe dishes
    M-->>L: Sanitized catalog + untrusted_data_notice
    L-->>U: Safe options (asks user to pick if 2+ venues match)

    U->>W: "Add #1 and preview order"
    W->>L: turn_id = T2
    L->>M: add_to_cart(dish_id, qty=1)
    M->>D: Check is_open, diet, allergens, CART_CONFLICT
    L->>M: preview_order() [X-Genie-Turn-Id: T2]
    M->>D: Invalidate old confirmations; insert conf (hash, TTL, T2)
    M-->>L: confirmation_id + itemized preview (fee=0, tax=0)
    L-->>U: Preview + confirmation_id + ask for "yes"

    U->>W: "Yes, place it"
    W->>W: turn_id = T3; X-Genie-User-Confirmed = true
    L->>M: place_order(confirmation_id) [X-Genie-Turn-Id: T3]
    M->>D: Atomic UPDATE WHERE used_at IS NULL AND expires_at > NOW() RETURNING *
    D-->>M: Order created (PLACED) + cart cleared
    M-->>U: Receipt + SSE tracker (PLACED -> ACCEPTED -> PREPARING -> OUT_FOR_DELIVERY -> DELIVERED)
```

---

## 4. Data Model (PostgreSQL 16)

All prices are integer **INR (`₹`)**. All timestamps are UTC `TIMESTAMPTZ`.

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
        varchar password_hash
        varchar city
        text address
        varchar diet
        text_array allergens
        int default_budget
        bool is_eval_user
    }
    RESTAURANTS {
        varchar id PK
        varchar name
        varchar city
        varchar cuisine
        text description
        text description_raw
        bool is_open
        float rating
        smallint price_band
    }
    DISHES {
        varchar id PK
        varchar restaurant_id FK
        varchar name
        varchar veg_type
        bool jain_friendly
        smallint spice_level
        text_array allergens
        int price
        smallint prep_minutes
    }
    CARTS {
        uuid id PK
        uuid user_id FK
        varchar restaurant_id FK
    }
    CART_ITEMS {
        uuid id PK
        uuid cart_id FK
        varchar dish_id FK
        int quantity
    }
    ORDER_CONFIRMATIONS {
        varchar id PK
        uuid user_id FK
        varchar restaurant_id FK
        char64 cart_snapshot_hash
        int total_amount
        bool requires_high_value_confirmation
        varchar preview_turn_id
        varchar high_value_ack_turn_id
        timestamptz expires_at
        timestamptz used_at
    }
    ORDERS {
        varchar id PK
        uuid user_id FK
        varchar restaurant_id FK
        varchar confirmation_id FK
        varchar status
        text delivery_address
        int total_amount
        int eta_minutes
        timestamptz placed_at
    }
    ORDER_ITEMS {
        uuid id PK
        varchar order_id FK
        varchar dish_id FK
        int quantity
        int unit_price
    }
    ORDER_STATUS_EVENTS {
        uuid id PK
        varchar order_id FK
        varchar status
        timestamptz created_at
    }
```

### Dual Neon URL Routing
- `DATABASE_URL_DIRECT`: used automatically by `alembic/env.py` and `scripts/seed.py` for DDL and seeding.
- `DATABASE_URL_POOLED`: used at runtime when `DB_POOL_MODE=pooled` (`connect_args={"statement_cache_size": 0}` for PgBouncer transaction pooling).
- Both fall back cleanly to `DATABASE_URL` when unset.

---

## 5. Security Defense-in-Depth

- **Shared code-level guardrails (`guardrails.py`):** Enforced identically on REST and MCP (16-cell diet matrix, canonical allergen expansion including `"nuts"` → `peanut` + `tree_nut`, closed-venue block, and stricter-only chat session constraints).
- **Atomic confirmations & high-value lock:** Single-use `UPDATE ... WHERE used_at IS NULL AND expires_at > NOW() RETURNING *`, SHA-256 `cart_snapshot_hash`, server-side `preview_turn_id`, and `> ₹2,000` `high_value_ack_turn_id` prevent replay, tampering, and accidental orders.
- **Prompt-injection containment:** Sanitized `description` (with `description_raw` retained for audit), `untrusted_data_notice` framing, immutable profile-bound `users.address`, and HTML-disabled markdown rendering in `ChatPane.tsx`.
- **Strict user isolation:** Foreign order GET/cancel/SSE return `404` (never `403`), browser JWTs live strictly in `HttpOnly` BFF cookies, and MCP tools never accept `user_id` or `delivery_address` from the LLM.

---

## 6. Key Engineering Trade-Offs

| Decision | Why |
|---|---|
| **8 required + 2 helper MCP tools** | Adds `update_cart_item` and `clear_cart` for natural multi-turn edits without altering any required tool contract. |
| **Per-request auth via `ctx.request_context.request`** | Avoids `ContextVar` cross-user leakage under `FastMCP(stateless_http=True)`, verified by concurrent two-user isolation tests. |
| **Server-side DB turn lock & `> ₹2,000` gate** | Makes preview-before-order and double confirmation non-bypassable even if client chat history is modified. |
| **`HttpOnly` cookie BFF + direct Bearer support** | Keeps browser JWTs inaccessible to JS while letting eval scripts and external MCP clients authenticate directly. |
| **Checkout pricing: `delivery_fee = 0`, `tax = 0`** | Prevents hidden fees from pushing a dish over `"under ₹300"` constraints while preserving standard DTO fields. |
| **Authoritative `is_open` flag** | Avoids wall-clock failures across overnight (`18:00-02:00`) or late-night test runs. |
| **Elapsed-time resilient simulator (`SKIP LOCKED`)** | Deriving effective status from `placed_at` keeps order progression accurate even after free-tier sleep or restarts. |
| **Groq `8k TPM` trimming + `localStorage` chat history** | Capping context at 8 msgs / 280 chars fits free-tier TPM limits while keeping chats across refreshes with zero DB churn. |
| **Dual `description` / `description_raw` columns** | Serves sanitized text to users and LLMs while keeping verbatim dataset payloads for security audit tests. |
