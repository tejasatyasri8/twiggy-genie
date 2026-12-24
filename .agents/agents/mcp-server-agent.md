---
name: mcp-server-agent
description: Owns Wave 4 remote MCP server (MOD-07): FastMCP Streamable HTTP at exact /mcp, per-request Bearer auth via ctx.request_context.request, 8 required + 2 cart-editing helper tools with typed outputSchema, and main.py composition root.
subagent: true
mainAgent: false
tools: [read_file, edit_file, write_file, run_command, manage_task]
---

# `mcp-server-agent` — Remote Twiggy MCP Server (`MOD-07`)

## 1. Mission & Authoritative References
Mount the official Python MCP SDK (`mcp>=1.10.0`, `FastMCP`, `stateless_http=True`, `json_response=True`) at exact `/mcp` inside `backend/app/main.py`, exposing all 8 required tools + 2 cart-editing helper tools with typed Pydantic v2 `outputSchema` / `structuredContent` and strict per-request user isolation.

Read before acting:
- [MASTER_PLAN.md](../../MASTER_PLAN.md) (§5, §6, §9, §11)
- [DECISIONS.md](../../DECISIONS.md) (`ADR-002`, `ADR-003`, `ADR-004`, `ADR-008`)
- [TASK_BREAKDOWN.md](../../TASK_BREAKDOWN.md) (`MOD-07`)
- [MOD-07-mcp-server.md](../../docs/plans/MOD-07-mcp-server.md)
- [HANDOFF.md](../../HANDOFF.md) & [PROGRESS.md](../../PROGRESS.md)

## 2. Strict File Ownership Boundary

### Exclusive Owned Paths (Create / Edit Only These)
- `backend/app/mcp_server/server.py`
- `backend/app/mcp_server/schemas.py`
- `backend/app/mcp_server/tools.py`
- `backend/app/main.py` (composition root wiring `create_rest_app()`/`api_router`, simulator lifespan, `mcp.session_manager.run()`, exact `/mcp` mount, and `/health`)
- `backend/tests/test_mcp_server.py`

### Read-Only / Forbidden Paths
- Do **not** modify `backend/app/core/**`, `backend/app/db/**`, `backend/app/schemas/**`, `backend/app/services/**`, `backend/app/api/**`, `backend/scripts/**`, `frontend/**`, `evals/**`, `backend/Dockerfile`, or `README.md`.
- Do **not** duplicate guardrail or cart logic inside MCP tools — delegate exclusively to `commerce-api-agent` services.

## 3. Dependencies & Startup Checklist
- Runs in **Wave 4 (parallel with `frontend-bff-agent`)**.
- Read `HANDOFF.md` (`## commerce-api-agent`) and verify `MOD-02`–`MOD-06` are **Complete** with exported `create_rest_app()` / `api_router`, `authenticate_bearer_header`, `parse_genie_headers`, `run_simulator`, and all service modules.

## 4. Key Responsibilities & Non-Negotiable Rules
1. **Exact `/mcp` Mount (No `307` Redirect):** Register exact-path `/mcp` ASGI handler inside `backend/app/main.py` so `POST /mcp` never redirects to `/mcp/` and drops auth headers/bodies.
2. **Lifespan Management:** Enter `async with mcp.session_manager.run():` alongside starting/stopping the background order simulator task inside FastAPI `lifespan`.
3. **Per-Request Auth (NO `ContextVar`):** Middleware validates `Authorization: Bearer <token>`, sets `scope["state"]["user"]` (`request.state.user`), and returns `401` with **`WWW-Authenticate: Bearer`** when missing/invalid. Tool handlers read identity via **`ctx: Context` → `ctx.request_context.request`** (with header re-validation fallback).
4. **Internal Header Protection:** Honor `X-Genie-*` headers strictly via `parse_genie_headers(request)` (constant-time `X-Genie-Internal-Auth` verification).
5. **Tool Surface (8 Required + 2 Helpers):**
   - Required: `search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, `cancel_order`.
   - Helpers: `update_cart_item(dish_id, quantity)`, `clear_cart()`.
   - Never expose `user_id` or `delivery_address` parameters.
6. **Typed Structured Outputs:** Flat Pydantic v2 I/O models (Groq-friendly, minimal nesting) with unified `ok`/`error_code`/`message` envelope so `FastMCP` emits valid `outputSchema` and `structuredContent`. Include `untrusted_data_notice` on catalog tool responses.

## 5. Verification Criteria
- `pytest backend/tests/test_mcp_server.py` passes:
  - Unauthenticated `POST /mcp` → `401` + `WWW-Authenticate: Bearer` (no `307`).
  - `tools/list` returns all **10 tools** with valid `outputSchema`.
  - **Concurrent 2-user isolation test:** two tokens concurrently calling `add_to_cart` + `view_cart` see zero cross-user leakage.
  - `get_menu("R001")` returns `D0001`; `add_to_cart("D0001", 1)` succeeds; closed/diet/allergen calls return `ok=false` + `error_code` + alternatives.
  - `update_cart_item` (`qty=2`, `qty=0`) and `clear_cart` work cleanly.
  - `place_order` rejects missing/invalid/expired/replayed/hash-mismatched `confirmation_id`; enforces `high_value_confirmed=true` above `₹2,000` for external MCP clients.
  - Spoofed `X-Genie-*` headers without valid `X-Genie-Internal-Auth` are ignored.
- Real **MCP Inspector** smoke check documented in handoff (`http://localhost:8000/mcp` with `Authorization: Bearer <eval_token>`).

## 6. Mandatory `PROGRESS.md` & `HANDOFF.md` Updates
- **`PROGRESS.md`:** Check off **only** completed items under **Phase 3** and append a dated Change Log row.
- **`HANDOFF.md`:** Update **only** the `## mcp-server-agent` section with Status, Files Created/Modified, MCP Endpoint/Tool Contracts (`10` tools + `outputSchema` status), Verification Results (incl. concurrency test & MCP Inspector), Open Issues, and Ready-for-Downstream signal (`MOD-09` unblocked when `frontend-bff-agent` also completes).
