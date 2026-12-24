# MOD-08 — Frontend BFF Auth/Proxy & Core Pages (M1, M2, G3 Plumbing)

| Field | Value |
|---|---|
| **Module ID** | `MOD-08` |
| **Wave / Phase** | Wave 4 — Phase 4a (**parallel with `MOD-07`**) |
| **Requirements Covered** | M1 (Auth & Profile UI), M2 (Explore catalog), G3 (BFF SSE proxy plumbing) |
| **Upstream Dependencies** | `MOD-03`, `MOD-04`, `MOD-05`, `MOD-06` |
| **Downstream Blocked** | `MOD-09`, `MOD-10` |
| **Relevant ADRs** | `ADR-001`, `ADR-005` |

---

## 1. Responsibilities & Boundaries

### In Scope
- Initialize Next.js (App Router, TypeScript, Tailwind CSS) project in `frontend/`.
- Implement secure **Backend-for-Frontend (BFF)** routes keeping browser JWTs inside **`HttpOnly`, `SameSite=Lax`, `Secure` (prod)** cookies (zero raw JWTs in `localStorage`).
- Provide allowlisted REST proxy (`/api/proxy/[...path]`) and streaming SSE proxy (`/api/orders/[id]/stream`) attaching `Authorization: Bearer <token>` server-to-server to FastAPI.
- Implement typed same-origin browser API client (`frontend/src/lib/api.ts`).
- Build `Navbar.tsx`, `/login`, `/signup`, `/profile` (address, city, diet, allergen chips, `default_budget`), and `/explore` (browse/filter restaurants & menus).

### Out of Scope
- Vercel AI SDK / Groq integration and `/api/chat` (`MOD-09`).
- Genie split-pane chat workspace, tool traces, cart sidebar, and order stepper UI (`MOD-10`).

---

## 2. Dependencies & Contracts

### Upstream Consumed
- Backend REST & SSE APIs (`MOD-03`–`MOD-06`): `/api/auth/*`, `/api/profile`, `/api/profile/preferences`, `/api/restaurants/*`, `/api/cart/*`, `/api/orders/*`, `/api/orders/{id}/stream`.
- Frontend env vars: `BACKEND_API_URL`, `AUTH_COOKIE_NAME`.

### Downstream Exposed
- Same-origin BFF routes consumed by `MOD-09` & `MOD-10`:
  - `POST /api/auth/login`, `POST /api/auth/signup`, `POST /api/auth/logout`, `GET /api/auth/me`
  - `/api/proxy/{profile,profile/preferences,restaurants,cart,orders}/**`
  - `GET /api/orders/[id]/stream` (SSE pass-through)
- Shared server helper `readAuthCookie(req)` reused by `/api/chat` (`MOD-09`).
- Typed client module `frontend/src/lib/api.ts`.

---

## 3. Detailed Task Plan

- **`T-08.1` — Next.js Scaffold (`frontend/`)**
  - Initialize Next.js App Router + TypeScript + Tailwind CSS + ESLint; clean layout & global design tokens (`app/layout.tsx`, `app/globals.css`).
- **`T-08.2` — BFF Auth Routes (`frontend/src/app/api/auth/[...path]/route.ts`)**
  - `login` / `signup`: proxy credentials to FastAPI, store returned JWT in **`HttpOnly`, `SameSite=Lax`, `Path=/`, `Secure` (when `NODE_ENV=production`)** cookie (`AUTH_COOKIE_NAME`), return only `{ user }` to browser JS.
  - `logout`: clear cookie.
  - `me`: read cookie, forward as Bearer to `GET /api/auth/me`, return `user` or `401`.
- **`T-08.3` — Allowlisted BFF REST Proxy (`frontend/src/app/api/proxy/[...path]/route.ts`)**
  - Strict prefix allowlist: `profile`, `profile/preferences`, `restaurants`, `cart`, `orders`. Reject disallowed routes (e.g., `eval/token`, path traversal `..`) with `403`/`404`.
  - Forward HTTP method, safe query params, JSON body, and `Authorization: Bearer <cookie_jwt>` to `BACKEND_API_URL/api/...`.
  - Return backend status code and JSON cleanly without leaking server env vars.
- **`T-08.4` — BFF SSE Stream Proxy (`frontend/src/app/api/orders/[id]/stream/route.ts`)**
  - Read `HttpOnly` cookie, initiate server-side `fetch` to `${BACKEND_API_URL}/api/orders/${id}/stream` with `Authorization: Bearer <token>`, pipe `ReadableStream` directly to response with `Content-Type: text/event-stream`, `Cache-Control: no-cache, no-store`, and `X-Accel-Buffering: no`. Propagate abort signal on client disconnect.
- **`T-08.5` — Typed Browser Client (`frontend/src/lib/api.ts`)**
  - Typed helpers for auth, profile, preferences, restaurants/menus, cart CRUD, and orders hitting only same-origin `/api/*` BFF endpoints.
- **`T-08.6` — Core Pages & Navigation**
  - `Navbar.tsx`: links to Genie (`/`), Explore (`/explore`), Profile (`/profile`), user diet badge, and Logout button.
  - `/login` & `/signup`: clean forms with inline error handling; signup captures city, address, diet (`jain`/`veg`/`eggetarian`/`nonveg`), allergen chips, and optional `default_budget`.
  - `/profile`: edit address, city, diet, allergen chips, and default budget via `PATCH /api/proxy/profile` with confirmation feedback.
  - `/explore`: filterable restaurant directory (city, cuisine, veg/jain, query, rating, max ETA, open/closed toggle) displaying `open_hours`, ETA, rating, and expandable menu preview showing per-dish safety badges.

---

## 4. Deliverables

| Path | Purpose |
|---|---|
| `frontend/package.json`, `frontend/next.config.ts`, `frontend/tsconfig.json` | Next.js App Router + TypeScript + Tailwind configuration |
| `frontend/src/app/layout.tsx`, `frontend/src/app/globals.css` | Root shell, metadata, and theme tokens |
| `frontend/src/app/api/auth/[...path]/route.ts` | BFF `HttpOnly` cookie auth handlers |
| `frontend/src/app/api/proxy/[...path]/route.ts` | Allowlisted BFF REST proxy (cookie → Bearer) |
| `frontend/src/app/api/orders/[id]/stream/route.ts` | BFF SSE stream proxy (cookie → Bearer) |
| `frontend/src/lib/api.ts` | Typed browser API client (same-origin BFF only) |
| `frontend/src/components/Navbar.tsx` | Shared navigation bar with diet badge & logout |
| `frontend/src/app/{login,signup,profile,explore}/page.tsx` | Core auth, profile editor, and catalog explorer pages |

---

## 5. Testing & Acceptance Criteria

### Build & Type Safety
- [ ] `npm run build` and `tsc --noEmit` pass with zero errors.

### Auth & Security Verification
- [ ] Browser DevTools confirm **zero JWTs** stored in `localStorage`, `sessionStorage`, or JS-accessible `document.cookie` (`HttpOnly` verified in response `Set-Cookie`).
- [ ] Full flow: `/signup` → `/profile` (edit diet/allergens/budget, reload persists) → `/explore` (filters & open/closed badges accurate) → Logout → `/profile` redirects to `/login`.
- [ ] Requests to `/api/proxy/eval/token` or `/api/proxy/../auth/me` return `403`/`404`.
- [ ] BFF SSE proxy streams events from a real order without placing any token in URL query strings.

---

## 6. Module Risks & Mitigations

| Risk | Mitigation |
|---|---|
| Open proxy exposes unintended backend endpoints | Enforce strict allowlist (`profile`, `restaurants`, `cart`, `orders`) and reject `..` / encoded slashes. |
| Next.js buffers proxied SSE response | Set `dynamic = "force-dynamic"`, `Cache-Control: no-cache, no-store`, and pipe `upstream.body` directly. |
| `Secure` cookie dropped on `http://localhost:3000` | Gate `Secure` attribute on `process.env.NODE_ENV === "production"` (or HTTPS header). |
