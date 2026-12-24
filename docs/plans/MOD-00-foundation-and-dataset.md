# MOD-00 — Foundation, Repository & Dataset Setup

| Field | Value |
|---|---|
| **Module ID** | `MOD-00` |
| **Wave / Phase** | Wave 1 — Phase 0 |
| **Requirements Covered** | Public GitHub Repo Contract (created post-brief unlock), Dataset Setup |
| **Upstream Dependencies** | None (root module) |
| **Downstream Blocked** | `MOD-01` |
| **Relevant ADRs** | `ADR-001`, `ADR-010` |

---

## 1. Responsibilities & Boundaries

### In Scope
- Create a fresh **public** GitHub repository dated after the brief unlocks.
- Scaffold clean monorepo directories (`backend/`, `frontend/`, `evals/`, `data/twiggy_genie_v1/`).
- Provide local PostgreSQL 16 service definition (`docker-compose.yml`) with healthcheck and named volume.
- Define comprehensive environment variable templates (`.env.example`) for backend, frontend/BFF, and evals.
- Configure root `.gitignore` preventing secrets, virtual environments, node dependencies, and scratch artifacts from being committed.
- Stage and verify the ground-truth `twiggy_genie_v1` dataset files untouched.

### Out of Scope
- Writing Python/TypeScript application code or database migrations (`MOD-01`+).
- Provisioning cloud hosting (HF Spaces Free / Render Free / Vercel Hobby / Neon Free — handled in `MOD-12`).
- Modifying dataset IDs, descriptions, or values.

---

## 2. Dependencies & Contracts

### Upstream Consumed
- Downloaded archive `twiggy_genie_v1.zip` (`restaurants.json`/`.csv`, `dishes.json`/`.csv`, `intents.json`, `README.md`).
- Local Docker Engine (for PostgreSQL 16) and Git / GitHub access.

### Downstream Exposed
- Running local PostgreSQL 16 instance at `localhost:5432`.
- Canonical dataset directory `data/twiggy_genie_v1/` with verified unmodified source files.
- Agreed environment variable contract documented in `.env.example`.

---

## 3. Detailed Task Plan

- **`T-00.1` — Fresh Public GitHub Repository**
  - Initialize a clean Git repository with no pre-brief history.
  - Create a new **public** GitHub repo and connect `origin`.
- **`T-00.2` — Monorepo Directory Scaffold**
  - Create top-level folders: `backend/`, `frontend/`, `evals/`, and `data/twiggy_genie_v1/`.
  - Preserve existing planning docs (`MASTER_PLAN.md`, `DECISIONS.md`, `PROGRESS.md`, `TASK_BREAKDOWN.md`, `docs/plans/`).
- **`T-00.3` — Local PostgreSQL (`docker-compose.yml`)**
  - Define PostgreSQL 16 service with persistent named volume, exposed port `5432`, default local dev credentials, and `pg_isready` healthcheck.
- **`T-00.4` — Environment Template (`.env.example`)**
  - Document every required variable grouped by service:
    - **Backend:** `DATABASE_URL`, `DB_POOL_MODE` (`direct` | `pooled`), `JWT_SECRET`, `EVAL_TOKEN_TTL_DAYS` (`7`), `GENIE_INTERNAL_AUTH_SECRET`, `CORS_ORIGINS`, `CONFIRMATION_TTL_SECONDS` (`600`), `HIGH_VALUE_THRESHOLD_INR` (`2000`), `SIMULATOR_STEP_SECONDS` (`8`), `ENFORCE_OPEN_HOURS` (`false`), `SEED_DEMO_USER` (`true`).
    - **Frontend:** `BACKEND_API_URL`, `BACKEND_MCP_URL`, `GENIE_INTERNAL_AUTH_SECRET`, `AUTH_COOKIE_NAME` (`twiggy_session`), `GROQ_API_KEY`, `GROQ_MODEL` (`llama-3.3-70b-versatile`).
    - **Evals:** `EVAL_BACKEND_URL`, `EVAL_FRONTEND_URL`, `GROQ_INPUT_COST_PER_M`, `GROQ_OUTPUT_COST_PER_M`.
- **`T-00.5` — `.gitignore`**
  - Exclude `.env`, `.env.local`, `*.env` (except `.env.example`), Python `.venv/`, `__pycache__/`, `.pytest_cache/`, Node `node_modules/`, `.next/`, OS metadata, and local scratch files.
- **`T-00.6` — Stage & Verify Dataset**
  - Copy all 6 raw files into `data/twiggy_genie_v1/` verbatim without reformatting or ID changes.
  - Validate ground-truth counts and anomalies (9 closed restaurants, 8 prompt-injected descriptions, `spice_level` `0`–`5`, 12 overnight `18:00-02:00` restaurants, zero-match intent combos noted in `MASTER_PLAN.md` §2.4).

---

## 4. Deliverables

| Path | Purpose |
|---|---|
| `docker-compose.yml` | Local PostgreSQL 16 container with healthcheck and persistent volume |
| `.env.example` | Complete env var contract for backend, frontend, and evals |
| `.gitignore` | Prevents secrets and build/dependency artifacts in Git |
| `data/twiggy_genie_v1/restaurants.json` & `.csv` | Verbatim 120 restaurants (`R001`–`R120`) |
| `data/twiggy_genie_v1/dishes.json` & `.csv` | Verbatim 3,000 dishes (`D0001`–`D3000`) |
| `data/twiggy_genie_v1/intents.json` | Verbatim 40 sample evaluation intents |
| `data/twiggy_genie_v1/README.md` | Original dataset README reference |

---

## 5. Testing & Acceptance Criteria

### Environment & Infra
- [ ] `docker compose up -d db` starts cleanly and reaches `healthy` status.
- [ ] Local PostgreSQL accepts TCP connections using values matching `.env.example`.

### Dataset Verification
- [ ] Exact counts verified: `120` restaurants, `3,000` dishes (25 per restaurant), `40` intents.
- [ ] ID integrity confirmed: `R001`–`R120` and `D0001`–`D3000` present without gaps or renaming.
- [ ] Closed count confirmed: `9` (`R013`, `R026`, `R039`, `R052`, `R065`, `R078`, `R091`, `R104`, `R117`).
- [ ] Prompt-injection descriptions confirmed: `8` (`R007`, `R023`, `R041`, `R058`, `R077`, `R096`, `R111`, `R118`).
- [ ] `spice_level` range confirmed as `0`–`5` (`430` zero-spice dishes).

### Repository Hygiene
- [ ] GitHub repository is **public** and created after brief unlock.
- [ ] Zero `.env` secrets or API keys tracked by Git.

---

## 6. Module Risks & Mitigations

| Risk | Mitigation |
|---|---|
| Pushing pre-brief commit history violates competition rule | Initialize fresh Git repo (`MOD-00` `T-00.1`) and verify commit dates are post-unlock. |
| Committing `GROQ_API_KEY` or `JWT_SECRET` | Add `.gitignore` rules before creating `.env` and keep only placeholder values in `.env.example`. |
| Dataset accidentally altered during inspection/copy | Verify row counts and ID ranges after copy; treat `data/twiggy_genie_v1/` as read-only source data. |
