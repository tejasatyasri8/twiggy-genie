# MOD-12 — Deployment, Documentation & Final Submission Verification

| Field | Value |
|---|---|
| **Module ID** | `MOD-12` |
| **Wave / Phase** | Wave 7 — Phase 6 |
| **Requirements Covered** | Remote public deployment (`/api/eval/token` + `/mcp`), Public GitHub Repo + `README.md` Contract (M3 client configs, M6 results) |
| **Upstream Dependencies** | `MOD-10`, `MOD-11` |
| **Downstream Blocked** | None (final milestone) |
| **Relevant ADRs** | `ADR-001`, `ADR-005`, `ADR-010` |

---

## 1. Responsibilities & Boundaries

### In Scope
- Package FastAPI + `/mcp` + simulator backend in a production `backend/Dockerfile`.
- Provision managed **Neon Free Tier** (0.5 GB, never expires) or **Supabase Free Tier** PostgreSQL, apply Alembic migrations, and run idempotent `seed.py`.
- Deploy backend at **$0** on **Hugging Face Spaces Free Docker** (2 vCPU / 16 GB RAM, 48h idle sleep) **or** **Render Free Web Service** + free **cron-job.org / UptimeRobot** `GET /health` keep-alive ping every 10 min — one public HTTPS base URL serving both `/api/eval/token` and `/mcp`.
- Deploy Next.js frontend + BFF on **Vercel Hobby (Free Tier)** with production environment variables and matching `CORS_ORIGINS` on backend.
- Verify the **live public deployment** externally via `curl`, **MCP Inspector**, and browser E2E walkthrough.
- Write final submission-grade `README.md` and update `PROGRESS.md` to completed state.

### Out of Scope
- Building deferred bonus features (voice, Hinglish, group orders, weather/time suggestions — `MASTER_PLAN.md` Appendix A).

---

## 2. Dependencies & Contracts

### Upstream Consumed
- Completed, verified backend & MCP server (`MOD-01`–`MOD-07`).
- Completed, verified frontend workspace (`MOD-08`–`MOD-10`).
- Completed eval output `evals/results.json` (`MOD-11`).

### Downstream Exposed
- Public Backend URL: `<PUBLIC_BACKEND>/api/eval/token`, `<PUBLIC_BACKEND>/mcp`, `<PUBLIC_BACKEND>/api/*`, `<PUBLIC_BACKEND>/health`.
- Public Frontend URL: `<PUBLIC_FRONTEND>`.
- Public GitHub repository with comprehensive `README.md`.

---

## 3. Detailed Task Plan

- **`T-12.1` — Production Backend Container (`backend/Dockerfile`)**
  - Slim Python 3.11+ base image, install locked deps, run Uvicorn bound to `0.0.0.0:$PORT` (defaulting cleanly to `7860` on HF Spaces or `$PORT` on Render) with single/appropriate worker config matching simulator advisory safety.
  - Provide clean healthcheck against `/health`.
- **`T-12.2` — Production Database (Neon Free Tier / Supabase Free Tier)**
  - Provision free-tier PostgreSQL instance ($0, no credit card); configure `DATABASE_URL` and `DB_POOL_MODE=pooled` (`statement_cache_size=0`) if using transaction pooler (or direct URL).
  - Run `alembic upgrade head` and idempotent `python scripts/seed.py` (confirm `120` restaurants, `3,000` dishes, `R001` & `D0001` intact).
- **`T-12.3` — Zero-Cost ($0) Public Backend Deployment**
  - **Option A (Primary):** Deploy Docker Space on **Hugging Face Spaces (Free CPU Basic — 2 vCPU / 16 GB RAM, 48h idle sleep, `$0`, no credit card)** exposing direct HTTPS URL `https://<user>-<space>.hf.space`.
  - **Option B:** Deploy to **Render Free Web Service (`$0`, no credit card)** and configure a free **cron-job.org** or **UptimeRobot** monitor pinging `GET <PUBLIC_BACKEND>/health` every **10 minutes** during the evaluation window to eliminate 15-min idle cold starts.
  - Set production secrets (`JWT_SECRET`, `GENIE_INTERNAL_AUTH_SECRET`, `DATABASE_URL`, `CORS_ORIGINS`, `EVAL_TOKEN_TTL_DAYS=7`, `SIMULATOR_STEP_SECONDS=8`, `ENFORCE_OPEN_HOURS=false`, `SEED_DEMO_USER=true`).
- **`T-12.4` — Vercel Hobby (Free Tier) Frontend Deployment**
  - Connect `frontend/` root directory on Vercel.
  - Configure `BACKEND_API_URL`, `BACKEND_MCP_URL` (`<PUBLIC_BACKEND>/mcp`), `GENIE_INTERNAL_AUTH_SECRET`, `AUTH_COOKIE_NAME`, `GROQ_API_KEY`, `GROQ_MODEL`.
  - Confirm `maxDuration = 60` active on `/api/chat`.
  - Update backend `CORS_ORIGINS` to include `<PUBLIC_FRONTEND>`.
- **`T-12.5` — External Public Verification**
  - From outside localhost, test `<PUBLIC_BACKEND>/api/eval/token` via `curl`.
  - Connect **MCP Inspector** to `<PUBLIC_BACKEND>/mcp` using the minted Bearer token; verify all 10 `outputSchema`s, `get_menu(R001)`, `add_to_cart(D0001)`, and invalid `confirmation_id` refusal.
  - Run live HTTPS walkthrough on `<PUBLIC_FRONTEND>`: signup → chat → cart → preview → order → live SSE updates (`PLACED → ... → DELIVERED`).
- **`T-12.6` — Final `README.md`**
  - Architecture summary & Mermaid diagram.
  - Live URLs (Web App, Backend API base URL, MCP endpoint `/mcp`).
  - Local quickstart (`docker compose`, migrations, seed, backend, frontend).
  - Exact `curl` example for **`POST /api/eval/token`** (explaining profile fields & 7-day Bearer token usage).
  - Exact MCP client configs for **MCP Inspector**, **Cursor** (`mcp.json`), and **Claude Desktop** (via **`mcp-remote --header "Authorization: Bearer <TOKEN>"`**).
  - **M6 Evaluation Results** pasted directly from `evals/results.json` (40-intent benchmark table + separate 6-test adversarial suite + hard violation / guardrail block / unsafe text / tool calls / latency / token / cost metrics).
  - Brief note listing known dataset quirks (`spice_level 0–5`, zero-match intents) and deferred bonus ideas.
- **`T-12.7` — Final Repo Audit & Push**
  - Update `PROGRESS.md` checkboxes to done.
  - Confirm GitHub repo is **public**, contains zero secrets, and opens cleanly unauthenticated.

---

## 4. Deliverables

| Path / Artifact | Purpose |
|---|---|
| `backend/Dockerfile` | Production container image for **$0** backend + `/mcp` (HF Spaces Free / Render Free) |
| `README.md` | Complete submission documentation, live URLs, token contract, MCP configs, M6 results |
| `PROGRESS.md` (updated) | Final completion status across all phases |
| Live Backend, Frontend & Managed DB | Publicly reachable HTTPS endpoints for automated grading |

---

## 5. Testing & Acceptance Criteria

### External Grader Simulation
- [ ] `curl -X POST <PUBLIC_BACKEND>/api/eval/token -H "Content-Type: application/json" -d '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}'` returns HTTP `200` with `{"token": "..."}`.
- [ ] External **MCP Inspector** connects to `<PUBLIC_BACKEND>/mcp` over HTTPS with Bearer token, lists all 10 tools with `outputSchema`, calls `get_menu(R001)` & `add_to_cart(D0001)`, rejects unauth (`401` + `WWW-Authenticate: Bearer`), and rejects missing/invalid `confirmation_id`.
- [ ] Live Web App completes full HTTPS ordering + live SSE progression (`PLACED → ... → DELIVERED`).
- [ ] Backend stays warm (`GET /health` responsive via HF Spaces 48h idle window or free 10-min keep-alive ping on Render Free) and total operating cost is **$0 / ₹0**.

### Submission Hygiene
- [ ] GitHub repository is **public** (verified in incognito/unauthenticated browser), created after brief unlock.
- [ ] `README.md` clearly shows live URLs, `POST /api/eval/token` instructions, MCP client configs (incl. `mcp-remote`), and exact M6 evaluation numbers matching `evals/results.json`.
- [ ] Secret scan confirms zero committed API keys, JWT secrets, or DB passwords.

---

## 6. Module Risks & Mitigations

| Risk | Mitigation |
|---|---|
| Free-tier backend sleeps or restarts mid-order | Use HF Spaces Free (48h idle sleep) or Render Free + free cron-job.org / UptimeRobot `GET /health` ping every 10 min during grading; elapsed-time status computation on read guarantees orders never freeze. |
| `GENIE_INTERNAL_AUTH_SECRET` mismatch between Vercel and backend | Verify identical secret value on both hosts and confirm Genie turn-lock works on live HTTPS deployment. |
| `DATABASE_URL` SSL/pooling failure on Neon/Supabase | Verify `statement_cache_size=0` for pooled URLs and TLS (`sslmode=require`) in `T-12.2`. |
| Mismatched eval numbers between `README.md` and `evals/results.json` | Copy generated Markdown table directly from `evals/run_evals.py` output without hand-editing. |
