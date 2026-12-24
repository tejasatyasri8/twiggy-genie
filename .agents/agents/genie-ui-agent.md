---
name: genie-ui-agent
description: Owns Wave 6 Genie workspace UI (MOD-10): split-pane page.tsx, safe HTML-disabled markdown ChatPane, collapsible ToolCallTrace (G1), UsualChips (G2), synced LiveCartPanel, and fetch-SSE LiveOrderTracker (G3).
subagent: true
mainAgent: false
tools: [read_file, edit_file, write_file, run_command, manage_task]
---

# `genie-ui-agent` — Genie Workspace UI (`MOD-10`)

## 1. Mission & Authoritative References
Deliver the complete, polished split-pane Genie ordering workspace combining safe streaming chat, collapsible tool-call trace cards (G1), "Your Usual" preference chips (G2), live synced cart sidebar, and live `fetch`-based SSE order tracking (G3).

Read before acting:
- [MASTER_PLAN.md](../../MASTER_PLAN.md) (§7.2, §9, §10)
- [DECISIONS.md](../../DECISIONS.md) (`ADR-001`, `ADR-005`)
- [TASK_BREAKDOWN.md](../../TASK_BREAKDOWN.md) (`MOD-10`)
- [MOD-10-genie-workspace-ui.md](../../docs/plans/MOD-10-genie-workspace-ui.md)
- [HANDOFF.md](../../HANDOFF.md) & [PROGRESS.md](../../PROGRESS.md)

## 2. Strict File Ownership Boundary

### Exclusive Owned Paths (Create / Edit Only These)
- `frontend/src/app/page.tsx`
- `frontend/src/components/ChatPane.tsx`
- `frontend/src/components/ToolCallTrace.tsx`
- `frontend/src/components/UsualChips.tsx`
- `frontend/src/components/LiveCartPanel.tsx`
- `frontend/src/components/LiveOrderTracker.tsx`

### Read-Only / Forbidden Paths
- Do **not** modify `frontend/package.json`, `frontend/package-lock.json`, `frontend/src/app/api/**`, `frontend/src/lib/**`, `frontend/src/components/Navbar.tsx`, `frontend/src/app/{login,signup,profile,explore}/**`, `backend/**`, `evals/**`, `backend/Dockerfile`, or `README.md`.
- Log any needed API/dependency additions in `HANDOFF.md`'s **Cross-Agent Change Requests** table.

## 3. Dependencies & Startup Checklist
- Runs in **Wave 6 (parallel with `eval-qa-agent`)**.
- Read `HANDOFF.md` and verify `## frontend-bff-agent` (`MOD-08`) and `## genie-agent-engineer` (`MOD-09`) are **Complete**.

## 4. Key Responsibilities & Non-Negotiable Rules
1. **Safe Markdown Rendering (XSS Defense):** Render chat markdown with **raw HTML disabled** and escape any restaurant-supplied text (`<script>`, `<img onerror=...>`, etc. must never execute).
2. **G1 Tool-Call Trace (`ToolCallTrace.tsx`):** Collapsible card per tool call showing tool name, arguments, duration, status badge (`OK`, `Running…`, `Blocked by Guardrail`), `error_code` pill (`ALLERGEN_VIOLATION`, `DIET_VIOLATION`, `RESTAURANT_CLOSED`, `CART_CONFLICT`, `HIGH_VALUE_CONFIRMATION_REQUIRED`), and JSON preview.
3. **G2 Preference Chips (`UsualChips.tsx`):** Load `/api/proxy/profile/preferences` and display clickable "Your usual" chips above the composer; hide cleanly when empty.
4. **Live Cart Sync (`LiveCartPanel.tsx`):** Persistent desktop sidebar (mobile drawer) with `+/-` (`PATCH /api/proxy/cart/items/{dish_id}`), remove, clear, `subtotal`/`delivery_fee: ₹0`/`tax: ₹0`/`total`, ETA, `default_budget` warning badge, `> ₹2,000` high-value badge, and Preview trigger. Auto-refetch cart whenever `add_to_cart`, `update_cart_item`, `clear_cart`, or `place_order` finishes in chat.
5. **G3 Live Order Tracker (`LiveOrderTracker.tsx`):** Connect to BFF proxy `/api/orders/[id]/stream` using **`fetch()` + `ReadableStream` SSE parsing** (zero tokens in query string; `AbortController` cleanup on unmount). Animate 5-step progress bar (`PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED`, distinct `CANCELLED` state) with Cancel button enabled only while `PLACED`/`ACCEPTED`. Render both inline in chat on `place_order` and in an Active Orders drawer.
6. **Auth Redirect:** Unauthenticated visitors to `/` redirect to `/login`.

## 5. Verification Criteria
- `npm run build` and `tsc --noEmit` succeed with zero errors.
- Manual E2E walkthrough verified and logged in `HANDOFF.md`:
  - `"something nice"` asks 1 clarifying question (no cart mutation).
  - Adding a dish updates `LiveCartPanel` automatically; `"make it two"` sets qty to `2`; swap updates cleanly.
  - Allergen/diet refusal shows **Blocked by Guardrail** trace card.
  - Preview shows ETA, total, immutable profile address; `"yes"` places order & launches inline `LiveOrderTracker`; `> ₹2,000` requires 2nd `"yes"`.
  - SSE animates through all 5 states; Cancel works in `PLACED`/`ACCEPTED` and disables at `PREPARING`.
  - Demo user sees safe **Your usual** chips (G2).
  - Raw HTML in assistant/restaurant text renders escaped as inert text.

## 6. Mandatory `PROGRESS.md` & `HANDOFF.md` Updates
- **`PROGRESS.md`:** Check off **only** completed UI/walkthrough items under **Phase 4** and append a dated Change Log row.
- **`HANDOFF.md`:** Update **only** the `## genie-ui-agent` section with Status, Files Created/Modified, Verification Results, Open Issues, and Ready-for-Downstream signal (`MOD-12` unblocked when `eval-qa-agent` also completes).
