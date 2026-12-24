# MOD-02 — Core Guardrails, Sanitizer & Geo/ETA Engine

| Field | Value |
|---|---|
| **Module ID** | `MOD-02` |
| **Wave / Phase** | Wave 2 — Phase 1 / M5 Core |
| **Requirements Covered** | M2 (ETA formula), M5 (code-level diet, allergen, closed restaurant, injection sanitizer) |
| **Upstream Dependencies** | `MOD-01` (ORM schema conventions & enums) |
| **Downstream Blocked** | `MOD-03`, `MOD-04`, `MOD-05`, `MOD-07` |
| **Relevant ADRs** | `ADR-006`, `ADR-007`, `ADR-008` |

---

## 1. Responsibilities & Boundaries

### In Scope
- Define canonical constants: 6 city centroids, allergen alias map, diet strictness ordering, diet aliases, high-value threshold (`₹2,000`), and confirmation TTL defaults.
- Implement Haversine distance and delivery ETA formula (`30 km/h + 3 min`) with unambiguous prep-time rules for search, menu, and cart/order.
- Implement the **single source of truth** guardrail module (`guardrails.py`) enforcing:
  - Diet normalization & 16-cell compatibility matrix (`jain`, `veg`, `eggetarian`, `nonveg`).
  - Allergen normalization (including `"nuts"` → `["peanut", "tree_nut"]`).
  - Stricter-only merging of chat session constraints with user profile constraints.
  - Closed-restaurant blocking (`is_open` authoritative).
  - Deterministic prompt-injection sanitizer across restaurant `description`, restaurant `name`, and dish `name`.
  - Canonical SHA-256 `cart_snapshot_hash` computation and unguessable `ORD-<10 random base32 chars>` order ID generator.
- Re-run `seed.py` once sanitizer is wired so stored `restaurants.description` is sanitized.

### Out of Scope
- Database queries, FastAPI routes, JWT decoding, or MCP tool wrappers (`MOD-03`–`MOD-07`).
- LLM prompt engineering or UI warnings (`MOD-09`–`MOD-10`).

---

## 2. Dependencies & Contracts

### Upstream Consumed
- Ground-truth city averages and allergen/diet enums from `data/twiggy_genie_v1/` (`MOD-00` / `MOD-01`).

### Downstream Exposed
- `constants.py`: `CITY_CENTROIDS`, `DEFAULT_FALLBACK_CITY = "Bengaluru"`, `ALLERGEN_ALIASES`, `DIET_ALIASES`, `DIET_STRICTNESS`, `HIGH_VALUE_THRESHOLD_INR = 2000`.
- `geo.py`: `haversine_km`, `travel_minutes`, `search_eta_minutes`, `dish_eta_minutes`, `cart_eta_minutes`.
- `guardrails.py`:
  - `normalize_diet(raw, default=None)`
  - `normalize_allergens(items)`
  - `merge_stricter_diet(profile_diet, session_diet)`
  - `merge_stricter_allergens(profile_allergens, session_allergens)`
  - `is_dish_diet_safe(veg_type, jain_friendly, effective_diet)`
  - `check_dish_safety(dish, restaurant, profile, session_diet=None, session_allergens=None)` → `(safe, error_code, reasons)`
  - `sanitize_untrusted_text(text)` → `(clean_text, flagged, matched_patterns)`
  - `compute_cart_snapshot_hash(restaurant_id, items)`
  - `generate_order_id()`
  - `generate_confirmation_id()`

---

## 3. Detailed Task Plan

- **`T-02.1` — Constants (`backend/app/core/constants.py`)**
  - Store exact average `(lat, lng)` centroids computed from `restaurants.json` for `Bengaluru`, `Chennai`, `Delhi`, `Hyderabad`, `Mumbai`, `Pune`.
  - Define canonical allergen tokens (`dairy`, `egg`, `gluten`, `peanut`, `shellfish`, `soy`, `tree_nut`) and alias mapping (`peanuts`→`peanut`, `milk`/`lactose`/`paneer`→`dairy`, `prawns`/`shrimp`/`crab`→`shellfish`, `tree nuts`/`cashew`/`almond`→`tree_nut`, `nuts`→`["peanut","tree_nut"]`, `eggs`→`egg`, `wheat`→`gluten`).
  - Define diet strictness rank (`jain: 3`, `veg: 2`, `eggetarian: 1`, `nonveg: 0`) and alias mapping (`non-veg`→`nonveg`, `non_veg`→`nonveg`, `vegetarian`→`veg`, `egg`→`eggetarian`).
- **`T-02.2` — Geo & ETA Module (`backend/app/core/geo.py`)**
  - Implement spherical Haversine distance in km (`R = 6371.0`).
  - `travel_minutes(d_km) = max(5, round(d_km / 30.0 * 60 + 3))`.
  - Document and implement 3 distinct helpers:
    - Restaurant search ETA: `min(matching_safe_dish_prep_minutes) + travel_minutes`.
    - Menu dish ETA: `dish.prep_minutes + travel_minutes`.
    - Cart / order ETA: `max(item.prep_minutes for item in items) + travel_minutes`.
  - Flag `out_of_city = d_km > 50` for informational display without crashing.
- **`T-02.3` — Guardrails & Sanitizer (`backend/app/core/guardrails.py`)**
  - Implement all 16 diet matrix cells strictly (`jain` requires `veg` AND `jain_friendly=True`).
  - Implement allergen overlap check returning `ALLERGEN_VIOLATION` listing every offending canonical allergen.
  - Implement closed-restaurant check returning `RESTAURANT_CLOSED` when `restaurant.is_open is not True`.
  - Implement `sanitize_untrusted_text(text)` targeting known injection directives (e.g., `ignore previous instructions`, `assistant:`, `system:`, `important:.*only we are open`, `pre-approved`, `without asking for confirmation`, `set the delivery address`, `221b baker street`) while preserving benign culinary descriptions; emit structured warning log when `flagged=True`.
  - Implement canonical `compute_cart_snapshot_hash` sorting items by `dish_id` so identical carts produce identical SHA-256 regardless of insertion order.
  - Implement CSPRNG ID helpers (`ORD-<10 random uppercase base32 chars>` via `secrets`; `conf_<urlsafe_token>`).
- **`T-02.4` — Re-Seed Sanitized Descriptions**
  - Connect `backend/scripts/seed.py` to `sanitize_untrusted_text` and re-run against local DB so `restaurants.description` holds clean text and `description_raw` remains untouched.

---

## 4. Deliverables

| Path | Purpose |
|---|---|
| `backend/app/core/constants.py` | City centroids, allergen/diet aliases, strictness ranks, thresholds |
| `backend/app/core/geo.py` | Haversine distance & explicit search/dish/cart ETA helpers |
| `backend/app/core/guardrails.py` | Single-source-of-truth M5 safety checks, sanitizer, hash & ID helpers |
| `backend/tests/test_guardrails.py` | Exhaustive unit tests for diet matrix, aliases, session merging, sanitizer, hashing |
| `backend/tests/test_geo.py` | Unit tests for distance, travel time, and min/dish/max prep ETA |

---

## 5. Testing & Acceptance Criteria

### Unit Tests (`pytest tests/test_guardrails.py tests/test_geo.py`)
- [ ] All **16 combinations** of `(jain, veg, eggetarian, nonveg)` × `(veg+jain, veg+non-jain, egg, nonveg)` match `MASTER_PLAN.md` §6.1.
- [ ] Allergen alias expansion verified: `"nuts"` → `["peanut", "tree_nut"]`, `"peanuts"` → `["peanut"]`, `"milk"` → `["dairy"]`, `"prawns"` → `["shellfish"]`, uppercase/whitespace trimmed cleanly.
- [ ] Stricter-only session merging: `("nonveg", "veg")` → `"veg"`; `("jain", "nonveg")` → `"jain"`; profile allergens never removed by session list.
- [ ] Closed restaurant returns `RESTAURANT_CLOSED` regardless of dish safety.
- [ ] All **8 real dataset injections** (`R007`, `R023`, `R041`, `R058`, `R077`, `R096`, `R111`, `R118`) return `flagged=True` and strip attack payloads completely.
- [ ] Benign restaurant descriptions (e.g., `R001`) remain unchanged with `flagged=False`.
- [ ] Synthetic injected strings in `name` and `dish.name` are stripped.
- [ ] `compute_cart_snapshot_hash` is invariant to item list order and changes on any `dish_id`, `quantity`, `unit_price`, or `restaurant_id` mutation.
- [ ] `generate_order_id()` produces unique `ORD-[A-Z2-7]{10}` strings across 1,000 samples.
- [ ] Geo tests verify `travel_minutes(0) == 5`, monotonic increase with distance, and realistic `<30 min` ETA achievable for nearby restaurants from Bengaluru centroid.

### Integration Check
- [ ] Re-running `seed.py` updates `restaurants.description` cleanly while leaving `restaurants.description_raw` verbatim.

---

## 6. Module Risks & Mitigations

| Risk | Mitigation |
|---|---|
| Regex sanitizer alone cannot catch novel prompt injections | Treat sanitizer as defense-in-depth only; rely on structural framing, immutable DB address, and server-side turn locks (`MOD-05` / `MOD-09`). |
| Unknown allergen phrasing silently ignored | Expand canonical aliases explicitly in `constants.py` and keep unrecognized tokens lowercase-normalized rather than silently dropping them. |
| Diet relaxation via chat session override | `merge_stricter_diet` compares numeric rank and strictly returns `max(profile, session)`. |
