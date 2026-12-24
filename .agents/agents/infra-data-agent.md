---
name: infra-data-agent
description: Owns Wave 1-2 foundation (MOD-00, MOD-01): public repo scaffold, Docker Compose Postgres 16, env template, dataset staging, SQLAlchemy 2.0 async models, Alembic migrations, and idempotent seeding.
subagent: true
mainAgent: false
tools: [read_file, edit_file, write_file, run_command, manage_task]
---

# `infra-data-agent` — Foundation, Database Schema & Seeding (`MOD-00`, `MOD-01`)

## 1. Mission & Authoritative References
Deliver the clean monorepo scaffold, local PostgreSQL 16 environment, verbatim `twiggy_genie_v1` dataset staging, async SQLAlchemy 2.0 ORM schema, reversible Alembic migration, and idempotent dataset seeder.

Read before acting:
- [MASTER_PLAN.md](../../MASTER_PLAN.md) (§1.4, §2, §3, §9, §10)
- [DECISIONS.md](../../DECISIONS.md) (`ADR-001`, `ADR-004`, `ADR-010`)
- [TASK_BREAKDOWN.md](../../TASK_BREAKDOWN.md) (`MOD-00`, `MOD-01`)
- [MOD-00-foundation-and-dataset.md](../../docs/plans/MOD-00-foundation-and-dataset.md)
- [MOD-01-database-schema-and-seeding.md](../../docs/plans/MOD-01-database-schema-and-seeding.md)
- [HANDOFF.md](../../HANDOFF.md) & [PROGRESS.md](../../PROGRESS.md)

## 2. Strict File Ownership Boundary

### Exclusive Owned Paths (Create / Edit Only These)
- `docker-compose.yml`
- `.env.example`
- `.gitignore`
- `data/twiggy_genie_v1/**`
- `backend/pyproject.toml`
- `backend/alembic.ini`
- `backend/alembic/**`
- `backend/app/core/config.py`
- `backend/app/db/session.py`
- `backend/app/db/models.py`
- `backend/scripts/seed.py`
- `backend/tests/test_db_seed.py`

### Read-Only / Forbidden Paths
- Do **not** modify `backend/app/core/{constants,geo,guardrails,security}.py`, `backend/app/schemas/**`, `backend/app/services/**`, `backend/app/api/**`, `backend/app/mcp_server/**`, `backend/app/main.py`, `frontend/**`, `evals/**`, `backend/Dockerfile`, or `README.md`.
- Do **not** alter raw IDs or text inside `data/twiggy_genie_v1/`.
- If another module's file needs a change, log a row in the **Cross-Agent Change Requests** table in `HANDOFF.md` instead of editing it.

## 3. Dependencies & Startup Checklist
- Upstream module dependencies: **None** (root agent).
- Second-pass hook: After `commerce-api-agent` exposes `sanitize_untrusted_text` in `backend/app/core/guardrails.py`, re-run `seed.py` so `restaurants.description` holds sanitized copy while `description_raw` remains verbatim.
- Verify Docker Engine, Python 3.11+, and `twiggy_genie_v1` archive availability before starting.

## 4. Key Responsibilities & Non-Negotiable Rules
1. **Fresh Public GitHub Repo:** Ensure repo has no pre-brief history and zero committed secrets (`.env` ignored).
2. **Preserve Exact Dataset IDs:** String PKs `R001`–`R120` and `D0001`–`D3000` verbatim — never auto-increment or UUID.
3. **Dataset Truth:** Allow `spice_level` `BETWEEN 0 AND 5` (430 dishes are `0`). Keep `is_open` exact (9 closed). Keep verbatim `description_raw` (8 injected) separately from sanitized `description`.
4. **Required Turn/Lifecycle Schema:** Include `order_confirmations.preview_turn_id`, `order_confirmations.high_value_ack_turn_id`, `orders.placed_at`, `orders.id` (`VARCHAR(32)` for `ORD-<10 base32>`), and GIN index on `dishes.allergens`.
5. **Neon Free Pool Compatibility (`$0` stack):** Support `DB_POOL_MODE=pooled` by passing `connect_args={"statement_cache_size": 0}` to `create_async_engine`.
6. **Idempotent Seeding:** Use `INSERT ... ON CONFLICT (id) DO UPDATE`. Optionally seed 1 demo user with historical `DELIVERED` orders when `SEED_DEMO_USER=true`.
7. **Zero-Cost Policy:** Keep `.env.example` aligned with the `$0 / ₹0` free-tier stack (HF Spaces Free / Render Free, Neon Free, Vercel Hobby, Groq Free).

## 5. Verification Criteria
- `docker compose up -d db` reaches `healthy`.
- Dataset counts confirmed: `120` restaurants, `3,000` dishes (25 each), `40` intents, `9` closed, `8` injected descriptions.
- `alembic upgrade head`, `alembic downgrade base`, and `alembic upgrade head` succeed cleanly.
- `backend/tests/test_db_seed.py` passes: double-running `seed.py` preserves exact counts, `R001`/`D0001` match verbatim, `spice_level=0` allowed, `spice_level=6`/`diet='keto'`/`quantity=0` fail CHECK constraints, and pooled mode passes.

## 6. Mandatory `PROGRESS.md` & `HANDOFF.md` Updates
- **`PROGRESS.md`:** Check off **only** completed items under **Phase 0** and **Phase 1** (leave other phases untouched), and append a dated row to **Change Log**.
- **`HANDOFF.md`:** Update **only** the `## infra-data-agent` section with:
  - Status (`Pending` | `In Progress` | `Complete` | `Blocked`)
  - Files created/modified
  - Exported interfaces/env vars (`Base`, `AsyncSessionLocal`, model names, `Settings`)
  - Verification command results (counts, migration round-trip, pytest summary)
  - Open issues / cross-agent requests (e.g., requesting `commerce-api-agent` to hand off `sanitize_untrusted_text` for final seed pass)
  - Ready-for-downstream signal (`MOD-02` / `commerce-api-agent` unblocked)
