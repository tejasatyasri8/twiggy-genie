# MOD-03 — Auth, Profile & Required Test Token API (M1 + Contract)

| Field | Value |
|---|---|
| **Module ID** | `MOD-03` |
| **Wave / Phase** | Wave 3 — Phase 2 |
| **Requirements Covered** | M1 (Auth & Profile), Required Automated-Test Contract (`POST /api/eval/token`) |
| **Upstream Dependencies** | `MOD-02` |
| **Downstream Blocked** | `MOD-04`, `MOD-08` |
| **Relevant ADRs** | `ADR-003`, `ADR-005` |

---

## 1. Responsibilities & Boundaries

### In Scope
- Password hashing/verification (Argon2 or bcrypt) and HS256 JWT issuance/validation.
- Request-scoped Bearer authentication attaching `User` onto **`request.state.user`** (NO `ContextVar` dependency) and returning `401` with `WWW-Authenticate: Bearer` when unauthenticated or invalid.
- Constant-time verification of `X-Genie-Internal-Auth` before trusting `X-Genie-*` headers (`X-Genie-Turn-Id`, `X-Genie-User-Confirmed`, `X-Genie-Session-Diet`, `X-Genie-Session-Allergens`).
- User signup, login, current-user fetch (`/api/auth/me`), and profile update (`PATCH /api/profile` with unused confirmation invalidation).
- Automated-test endpoint **`POST /api/eval/token`** (7-day TTL, safe defaults, aliases, unknown-city fallback, strict invalid-diet `422`).

### Out of Scope
- Browser `HttpOnly` cookie management (`MOD-08` Next.js BFF).
- Restaurant/menu catalog queries (`MOD-04`), cart/order/preference logic (`MOD-05`).
- MCP server transport (`MOD-07`).

---

## 2. Dependencies & Contracts

### Upstream Consumed
- `app/db/session.py` & `User`, `OrderConfirmation` models (`MOD-01`).
- `normalize_diet`, `normalize_allergens`, `CITY_CENTROIDS`, `DEFAULT_FALLBACK_CITY` (`MOD-02`).

### Downstream Exposed
- REST endpoints:
  - `POST /api/auth/signup` → `{ token, user }`
  - `POST /api/auth/login` → `{ token, user }`
  - `GET /api/auth/me` (Bearer) → `UserResponse`
  - `PATCH /api/profile` (Bearer) → `UserResponse`
  - `POST /api/eval/token` (Public Contract) → `{ token }`
- Shared security helpers: `get_current_user`, `decode_bearer_token`, `authenticate_bearer_header`, `parse_genie_headers(request)`.

---

## 3. Detailed Task Plan

- **`T-03.1` — Security Core (`backend/app/core/security.py`)**
  - Configure Argon2/bcrypt password hasher.
  - Implement `create_access_token(user_id, ttl_seconds)` with `sub`, `jti`, `iat`, `exp`.
  - Standard login/signup tokens: `24h` TTL. Eval tokens: `EVAL_TOKEN_TTL_DAYS * 86400` (`7 days`).
  - Always re-fetch user from PostgreSQL on every request so profile edits take immediate effect.
  - Return `401 Unauthorized` with header `WWW-Authenticate: Bearer` on missing, malformed, or expired tokens or deleted users.
  - Store loaded user on `request.state.user` for downstream reuse (including `/mcp` in `MOD-07`).
- **`T-03.2` — Trusted Internal Header Parser**
  - Implement `parse_genie_headers(request)` returning a typed `GenieRequestContext(turn_id, user_confirmed, session_diet, session_allergens, is_genie_agent)`.
  - Only populate fields when `X-Genie-Internal-Auth` matches `GENIE_INTERNAL_AUTH_SECRET` via `hmac.compare_digest`; otherwise return `is_genie_agent=False` with all trusted fields empty/None so external callers cannot spoof turn locks.
- **`T-03.3` — Pydantic Auth/Profile DTOs (`backend/app/schemas/auth.py`)**
  - `SignupRequest`, `LoginRequest`, `ProfileUpdateRequest`, `EvalTokenRequest` (all fields optional with explicit validation), `UserResponse` (never exposes `password_hash`), `AuthResponse`, `TokenResponse`.
- **`T-03.4` — Auth Router (`backend/app/api/auth.py`)**
  - `POST /api/auth/signup`: lowercase email, reject duplicates with `409`, normalize diet (`non-veg` → `nonveg`) & allergens, populate city centroid if `lat`/`lng` omitted.
  - `POST /api/auth/login`: verify password, return `401` on mismatch without leaking whether email exists.
  - `GET /api/auth/me`: return current user profile.
- **`T-03.5` — Profile Router (`backend/app/api/profile.py`)**
  - `PATCH /api/profile`: update `full_name`, `address`, `city`, `lat`/`lng` (recompute centroid if `city` changes without explicit coords), `diet`, `allergens`, `default_budget`.
  - **Safety Invariant:** Whenever `diet`, `allergens`, `city`, or `address` changes, immediately mark all unused `order_confirmations` for that user as invalidated (`used_at = NOW()`).
- **`T-03.6` — Required Eval Token Endpoint (`backend/app/api/eval.py`)**
  - `POST /api/eval/token`:
    - Input: `{ diet?, allergens?, city?, budget? }`.
    - `diet`: omitted → default safely to **`veg`**; `non-veg` alias → `nonveg`; invalid value → **`422 Unprocessable Entity`**.
    - `allergens`: omitted → `[]`; normalized via `normalize_allergens` (expands `"nuts"` → `["peanut", "tree_nut"]`).
    - `city`: omitted or unknown → fall back to `Bengaluru` centroid coordinates without crashing.
    - `address`: `"<City> City Center (Default)"`.
    - Create fresh isolated user with `is_eval_user=True`, synthetic `eval-<uuid>@twiggy.local` email, and random unusable password hash.
    - Return `{"token": "..."}` (`7-day` TTL).

---

## 4. Deliverables

| Path | Purpose |
|---|---|
| `backend/app/core/security.py` | Hashing, JWT encode/decode, `request.state.user` auth, internal header verifier |
| `backend/app/schemas/auth.py` | Typed Pydantic v2 DTOs for auth, profile, and eval token |
| `backend/app/api/auth.py` | `/api/auth/signup`, `/api/auth/login`, `/api/auth/me` |
| `backend/app/api/profile.py` | `PATCH /api/profile` (with confirmation invalidation) |
| `backend/app/api/eval.py` | Required `POST /api/eval/token` contract endpoint |
| `backend/tests/test_auth_and_eval_token.py` | Integration tests for auth, profile updates, eval token edge cases, header spoofing |

---

## 5. Testing & Acceptance Criteria

### Auth & Profile Tests
- [ ] Signup → Login → `/api/auth/me` succeeds; `password_hash` absent from all responses.
- [ ] Duplicate email signup returns `409`; invalid password returns `401` + `WWW-Authenticate: Bearer`.
- [ ] Missing/tampered/expired Bearer token returns `401` + `WWW-Authenticate: Bearer`.
- [ ] `PATCH /api/profile` persists diet/allergen/address edits and immediately invalidates any unused `order_confirmations` rows belonging to that user.

### Eval Token Contract Tests
- [ ] Two consecutive calls to `POST /api/eval/token` create two distinct `users` rows (`is_eval_user=True`) and distinct tokens.
- [ ] Returned token works on `GET /api/auth/me` and has `exp - iat == 7 days`.
- [ ] Omitted `diet` creates user with `diet == "veg"`.
- [ ] `"non-veg"` stored as `"nonveg"`; invalid `diet` (e.g., `"paleo"`) returns `422`.
- [ ] `allergens: ["nuts", "milk"]` stored as `["dairy", "peanut", "tree_nut"]` (deduplicated/canonical).
- [ ] Unknown `city: "Atlantis"` does not crash and gets valid Bengaluru centroid coordinates.

### Security Check
- [ ] Requests sending `X-Genie-Turn-Id` + `X-Genie-User-Confirmed: true` **without** matching `X-Genie-Internal-Auth` parse as `is_genie_agent=False`.

---

## 6. Module Risks & Mitigations

| Risk | Mitigation |
|---|---|
| Graders run MCP tests hours/days after minting token | Use `7-day` TTL for eval tokens (`EVAL_TOKEN_TTL_DAYS=7`). |
| Unsafe default `nonveg` if eval payload omits `diet` | Default explicitly to `"veg"`. |
| Changing profile allergies leaves stale preview usable | Invalidate all unused `order_confirmations` inside the same transaction as `PATCH /api/profile`. |
