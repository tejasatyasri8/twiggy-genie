# MOD-01 — Database Schema, Migrations & Idempotent Seeding

| Field | Value |
|---|---|
| **Module ID** | `MOD-01` |
| **Wave / Phase** | Wave 2 — Phase 1 |
| **Requirements Covered** | Data foundation for M1–M5, G2, and server-side turn locking |
| **Upstream Dependencies** | `MOD-00` |
| **Downstream Blocked** | `MOD-02` (and transitively all backend modules) |
| **Relevant ADRs** | `ADR-001`, `ADR-004`, `ADR-010` |

---

## 1. Responsibilities & Boundaries

### In Scope
- Define backend Python packaging and pinned dependency versions (`backend/pyproject.toml`).
- Load typed runtime configuration from environment variables (`config.py`).
- Configure async SQLAlchemy 2.0 (`asyncpg`) session factory with Neon/Supavisor pooled-mode compatibility (`statement_cache_size=0`).
- Define all relational ORM models, constraints, and indexes matching `MASTER_PLAN.md` §3.
- Author and verify reversible Alembic initial migration (`0001_initial`).
- Implement idempotent dataset seeding script preserving verbatim IDs (`R001`–`R120`, `D0001`–`D3000`) and keeping raw descriptions alongside sanitized copies.

### Out of Scope
- Guardrail business logic, sanitizer regex implementation, and ETA calculations (`MOD-02`).
- REST API endpoints, JWT auth, and middleware (`MOD-03`–`MOD-06`).
- MCP tool handlers (`MOD-07`).

---

## 2. Dependencies & Contracts

### Upstream Consumed
- Running PostgreSQL 16 instance from `MOD-00`.
- Raw dataset files in `data/twiggy_genie_v1/`.
- Environment variables matching `.env.example`.

### Downstream Exposed
- Async DB engine & `get_db` session dependency (`app/db/session.py`).
- Complete SQLAlchemy ORM models (`app/db/models.py`): `User`, `Restaurant`, `Dish`, `Cart`, `CartItem`, `OrderConfirmation`, `Order`, `OrderItem`, `OrderStatusEvent`.
- Seeded database with 120 restaurants, 3,000 dishes, and optional demo user with past orders (for G2).

---

## 3. Detailed Task Plan

- **`T-01.1` — Backend Packaging (`backend/pyproject.toml`)**
  - Target Python `>=3.11`.
  - Include pinned/compatible versions for `fastapi`, `uvicorn[standard]`, `sqlalchemy[asyncio]>=2.0`, `asyncpg`, `alembic`, `pydantic>=2.7`, `pydantic-settings`, `mcp>=1.10.0`, `pyjwt`, `argon2-cffi` (or `bcrypt`), `httpx`, `pytest`, `pytest-asyncio`.
- **`T-01.2` — Configuration Module (`backend/app/core/config.py`)**
  - Define `Settings` validating `DATABASE_URL`, `DB_POOL_MODE`, `JWT_SECRET`, `EVAL_TOKEN_TTL_DAYS` (`7`), `GENIE_INTERNAL_AUTH_SECRET`, `CORS_ORIGINS`, `CONFIRMATION_TTL_SECONDS` (`600`), `HIGH_VALUE_THRESHOLD_INR` (`2000`), `SIMULATOR_STEP_SECONDS` (`8`), `ENFORCE_OPEN_HOURS` (`false`), `SEED_DEMO_USER` (`true`).
  - Normalize `postgresql://` URLs to `postgresql+asyncpg://` cleanly if needed for Neon/Supabase copy-paste URLs.
- **`T-01.3` — Async Database Engine (`backend/app/db/session.py`)**
  - When `DB_POOL_MODE == "pooled"`, pass `connect_args={"statement_cache_size": 0}` to `create_async_engine` to avoid Neon/Supavisor transaction-mode prepared statement errors.
  - Export `AsyncSessionLocal` (`expire_on_commit=False`) and `Base`.
- **`T-01.4` — Relational ORM Models (`backend/app/db/models.py`)**
  - **`users`**: `id (UUID PK)`, `email (UNIQUE)`, `password_hash`, `full_name`, `city` (indexed), `address`, `lat`, `lng`, `diet` CHECK `IN ('jain','veg','eggetarian','nonveg')`, `allergens (TEXT[])`, `default_budget (NULLABLE INT)`, `is_eval_user (BOOL)`, `created_at`, `updated_at`.
  - **`restaurants`**: `id (VARCHAR(16) PK — verbatim R001–R120)`, `name`, `city` (idx), `cuisine` (idx), `description` (sanitized), `description_raw` (verbatim), `lat`, `lng`, `rating` (idx), `open_hours`, `is_open` (idx), `price_band (CHECK 1–4)`.
  - **`dishes`**: `id (VARCHAR(16) PK — verbatim D0001–D3000)`, `restaurant_id (FK CASCADE, idx)`, `name`, `veg_type (CHECK 'veg','egg','nonveg', idx)`, `jain_friendly (idx)`, `spice_level (CHECK 0–5, idx)`, `allergens (TEXT[], GIN idx)`, `price (CHECK >= 0, idx)`, `prep_minutes (CHECK >= 0)`, `rating`.
  - **`carts` / `cart_items`**: `carts.user_id UNIQUE`, `carts.restaurant_id (NULLABLE FK)`; `cart_items` with `UNIQUE(cart_id, dish_id)` and `CHECK (quantity > 0)`.
  - **`order_confirmations`**: `id (VARCHAR(64) PK)`, `user_id (FK, idx)`, `restaurant_id (FK)`, `cart_snapshot_json (JSONB)`, `cart_snapshot_hash (CHAR(64))`, `total_amount (INT)`, `requires_high_value_confirmation (BOOL)`, `preview_turn_id (VARCHAR(64) NULL)`, `high_value_ack_turn_id (VARCHAR(64) NULL)`, `expires_at`, `used_at (NULL)`, `created_at`.
  - **`orders` / `order_items` / `order_status_events`**: `orders.id (VARCHAR(32) PK — unguessable ORD-<10 base32 chars>)`, `confirmation_id (UNIQUE FK)`, `status (CHECK 6 valid states)`, `delivery_address`, `subtotal_amount`, `delivery_fee`, `tax_amount`, `total_amount`, `eta_minutes`, `placed_at`, `next_transition_at (NULL)`, `created_at`, `updated_at`.
- **`T-01.5` — Alembic Setup & Initial Migration**
  - Configure async migrations reading `DATABASE_URL` from `config.py`.
  - Generate `0001_initial.py` including all CHECK constraints and GIN index on `dishes.allergens`.
- **`T-01.6` — Idempotent Seeding Script (`backend/scripts/seed.py`)**
  - Read `restaurants.json` and `dishes.json` from `data/twiggy_genie_v1/`.
  - Upsert via `INSERT ... ON CONFLICT (id) DO UPDATE`.
  - Store verbatim dataset text in `restaurants.description_raw`; populate `restaurants.description` with sanitized output (hooked to `MOD-02` `sanitize_untrusted_text` once available, re-run verified at end of `MOD-02`).
  - Log computed per-city `(lat, lng)` centroids to cross-check `app/core/constants.py`.
  - When `SEED_DEMO_USER=true`, idempotently seed 1 demo user with 2–3 historical `DELIVERED` orders for immediate G2 preference chip testing.

---

## 4. Deliverables

| Path | Purpose |
|---|---|
| `backend/pyproject.toml` | Backend dependency pins & project metadata |
| `backend/app/core/config.py` | Typed environment settings loader |
| `backend/app/db/session.py` | Async SQLAlchemy engine (`statement_cache_size=0` option) & session maker |
| `backend/app/db/models.py` | Complete ORM models, CHECK constraints, FKs, and indexes |
| `backend/alembic.ini` & `backend/alembic/env.py` | Async Alembic configuration |
| `backend/alembic/versions/0001_initial.py` | Reversible initial schema migration |
| `backend/scripts/seed.py` | Idempotent dataset + optional demo user seeder |

---

## 5. Testing & Acceptance Criteria

### Migration & Schema Tests
- [ ] `alembic upgrade head` applies cleanly on an empty database.
- [ ] `alembic downgrade base` followed by `alembic upgrade head` succeeds with zero orphan objects.
- [ ] CHECK constraints verified: `spice_level=0` succeeds; `spice_level=6` fails; `diet='keto'` fails; `quantity=0` in `cart_items` fails; invalid order `status` fails.
- [ ] GIN index exists on `dishes.allergens`; unique constraints exist on `users.email`, `carts.user_id`, `(cart_id, dish_id)`, and `orders.confirmation_id`.

### Seeding Idempotency & Data Integrity
- [ ] Running `seed.py` **twice consecutively** yields identical row counts: `restaurants=120`, `dishes=3000`.
- [ ] `R001` (`Chaat Hub 1`, `Bengaluru`, `South Indian`) and `D0001` (`Mysore Masala Dosa`, `343`) match raw JSON verbatim.
- [ ] Exactly `9` rows in `restaurants` have `is_open = false`.
- [ ] Exactly `8` rows preserve prompt injections in `description_raw`.
- [ ] Pooled-mode connection setting (`DB_POOL_MODE=pooled`) passes simple prepared-query test without `DuplicatePreparedStatementError`.

---

## 6. Module Risks & Mitigations

| Risk | Mitigation |
|---|---|
| `asyncpg` fails on Neon/Supavisor transaction pooler | Pass `connect_args={"statement_cache_size": 0}` whenever `DB_POOL_MODE=pooled`. |
| Dataset `spice_level=0` rejected by DB CHECK | Explicitly use `CHECK (spice_level BETWEEN 0 AND 5)` (430 rows have `0`). |
| Accidental ID remapping breaks automated tests | Use string PKs directly from JSON (`R001`–`R120`, `D0001`–`D3000`), never auto-increment or UUIDs. |
| Timezone bugs between UTC DB and IST comparisons | Enforce `TIMESTAMPTZ` everywhere and store all timestamps in UTC. |
