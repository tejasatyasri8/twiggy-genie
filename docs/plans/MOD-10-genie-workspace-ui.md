# MOD-10 — Genie Workspace UI (M4, G1, G2, G3)

| Field | Value |
|---|---|
| **Module ID** | `MOD-10` |
| **Wave / Phase** | Wave 6 — Phase 4c (**parallel with `MOD-11`**) |
| **Requirements Covered** | M4 (conversational ordering UX), G1 (streaming + readable tool-call trace), G2 ("Your Usual" preference chips), G3 (live SSE order tracker in chat) |
| **Upstream Dependencies** | `MOD-09` (and `MOD-08` BFF routes) |
| **Downstream Blocked** | `MOD-12` |
| **Relevant ADRs** | `ADR-001`, `ADR-005` |

---

## 1. Responsibilities & Boundaries

### In Scope
- Compose the split-pane Genie ordering workspace at `/` (authenticated; redirects guests to `/login`).
- Build streaming markdown chat pane (`ChatPane.tsx`) with **raw HTML disabled** and restaurant text escaped.
- Build collapsible tool-call trace cards (`ToolCallTrace.tsx` — **G1**) highlighting guardrail blocks (`ok=false` / `error_code` pill).
- Build personalized "Your Usual" quick-action chips (`UsualChips.tsx` — **G2**) backed by `/api/proxy/profile/preferences`.
- Build persistent live cart sidebar (`LiveCartPanel.tsx`) auto-syncing on mutating MCP tool completion and supporting manual `+/-`, remove, Preview, and Place Order actions.
- Build live SSE order tracker (`LiveOrderTracker.tsx` — **G3**) rendered both inline in chat on `place_order` and inside an active orders drawer via `/api/orders/[id]/stream`.

### Out of Scope
- Backend API / MCP server logic (`MOD-03`–`MOD-07`).
- Agent prompt / turn-guard logic (`MOD-09`).
- Evaluation harness (`MOD-11`).

---

## 2. Dependencies & Contracts

### Upstream Consumed
- Streaming `/api/chat` (`MOD-09`).
- BFF routes: `/api/proxy/cart`, `/api/proxy/profile/preferences`, `/api/proxy/orders/*`, `/api/orders/[id]/stream` (`MOD-08`).
- Auth state via `/api/auth/me` (`MOD-08`).

### Downstream Exposed
- Polished user-facing Genie Web App at `/` ready for Vercel deployment (`MOD-12`).

---

## 3. Detailed Task Plan

- **`T-10.1` — Tool-Call Trace Component (`ToolCallTrace.tsx` — G1)**
  - Render compact collapsible card per tool invocation showing tool name, execution status badge (`OK`, `Running…`, `Blocked by Guardrail` when `ok === false`), human-readable `error_code` pill (`ALLERGEN_VIOLATION`, `DIET_VIOLATION`, `RESTAURANT_CLOSED`, `CART_CONFLICT`, `HIGH_VALUE_CONFIRMATION_REQUIRED`), duration (if available), arguments, and formatted JSON output preview.
  - Default collapsed for clean reading; one-click expand.
- **`T-10.2` — Safe Streaming Chat Pane (`ChatPane.tsx` — M4 + G1)**
  - Integrate Vercel AI SDK `useChat` targeting `/api/chat`.
  - Render assistant markdown using a safe renderer with **raw HTML disabled / disallowed** (`skipHtml` / strict sanitizer) and escape restaurant-origin text.
  - Show streaming progress indicator, error retry banner, and inline `LiveOrderTracker` card immediately when a `place_order` tool call returns `ok: true` with an `order_id`.
  - Trigger cart refresh callback whenever `add_to_cart`, `update_cart_item`, `clear_cart`, or `place_order` finishes.
- **`T-10.3` — Preference Memory Chips (`UsualChips.tsx` — G2)**
  - Fetch `/api/proxy/profile/preferences` on mount and after order placement.
  - Render subtle pill buttons above the composer (e.g., *"Your usual from <Restaurant>?"*, *"Reorder <Dish>"*). Clicking submits the prompt directly into chat; hides gracefully if user has zero past orders.
- **`T-10.4` — Live Cart Sidebar (`LiveCartPanel.tsx`)**
  - Persistent right-hand desktop panel (collapsible drawer on mobile).
  - Displays active restaurant name/ETA, items with `+/-` stepper (`PATCH /api/proxy/cart/items/{dish_id}`), delete icon, clear cart button, breakdown (`subtotal`, `delivery_fee: ₹0`, `tax: ₹0`, `total`), `default_budget` warning badge when exceeded, `> ₹2,000` high-value badge when exceeded, and convenient **Preview Order** chat trigger button.
- **`T-10.5` — Live SSE Order Tracker (`LiveOrderTracker.tsx` — G3)**
  - Connect to `/api/orders/[id]/stream` using **`fetch()` + `ReadableStream` SSE parsing** (handles BFF cookie auth automatically; zero tokens in URL).
  - Animated 5-step progress bar: `PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED` (distinct red state for `CANCELLED`).
  - Show status event timestamps, messages, delivery address, ETA, and live **Cancel Order** button enabled strictly while status is `PLACED` or `ACCEPTED`.
  - Provide an Active Orders drawer accessible from the workspace header.
- **`T-10.6` — Main Workspace (`frontend/src/app/page.tsx`)**
  - Server/client auth check redirecting unauthenticated users to `/login`.
  - Responsive split-pane layout combining header summary (active diet/allergen badges), `ChatPane` + `UsualChips`, `LiveCartPanel`, and Active Orders drawer.

---

## 4. Deliverables

| Path | Purpose |
|---|---|
| `frontend/src/components/ToolCallTrace.tsx` | G1 collapsible tool-call trace cards with guardrail status badges |
| `frontend/src/components/ChatPane.tsx` | Safe streaming markdown chat + inline order tracker trigger |
| `frontend/src/components/UsualChips.tsx` | G2 past-order preference shortcut chips |
| `frontend/src/components/LiveCartPanel.tsx` | Live synced cart sidebar with manual controls & budget/₹2k badges |
| `frontend/src/components/LiveOrderTracker.tsx` | G3 `fetch`-SSE 5-step order tracker & cancel button |
| `frontend/src/app/page.tsx` | Split-pane Genie workspace composition |

---

## 5. Testing & Acceptance Criteria

### Build & Quality
- [ ] `npm run build` and `tsc --noEmit` succeed cleanly with zero warnings/errors blocking build.

### End-to-End Browser Walkthrough
- [ ] Unauthenticated visit to `/` redirects to `/login`.
- [ ] `"something nice"` yields **1 concise clarifying question** with zero cart changes.
- [ ] Adding a dish updates `LiveCartPanel` automatically without page reload.
- [ ] `"make it two"` updates quantity to **2** (not 3); dish swap removes old dish and adds new one.
- [ ] Requesting an allergen/diet-violating dish renders a visible **Blocked by Guardrail** trace card and offers safe alternatives.
- [ ] Preview displays itemized summary + ETA + immutable profile address; `"yes"` places order and opens inline `LiveOrderTracker`.
- [ ] Order `> ₹2,000` shows high-value warning badge in cart & requires a **second** `"yes"` in chat.
- [ ] `LiveOrderTracker` animates smoothly through `PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED` over SSE; Cancel works while `PLACED`/`ACCEPTED` and disables at `PREPARING`.
- [ ] Seeded demo user sees safe **Your usual** chips (G2).
- [ ] Raw HTML strings (`<script>`, `<img onerror=...>`) in assistant/restaurant text render escaped as inert text.

---

## 6. Module Risks & Mitigations

| Risk | Mitigation |
|---|---|
| XSS via markdown rendering of restaurant descriptions | Disable raw HTML in markdown renderer and sanitize/escape rendered text. |
| Stale cart sidebar after chat tool calls | Trigger `/api/proxy/cart` refetch via tool-completion effect in `ChatPane` + optimistic feedback for manual `+/-`. |
| Browser `EventSource` cannot send headers / leaks tokens | Use `fetch()` + `ReadableStream` SSE parsing against same-origin BFF proxy `/api/orders/[id]/stream`. |
| Memory leak from unclosed SSE streams on unmount | Pass `AbortController.signal` to `fetch()` and abort inside `useEffect` cleanup. |
