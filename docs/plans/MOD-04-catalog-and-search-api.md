# MOD-04 — Dish-Aware Catalog & Menu API (M2)

| Field | Value |
|---|---|
| **Module ID** | `MOD-04` |
| **Wave / Phase** | Wave 3 — Phase 2 |
| **Requirements Covered** | M2 (search filters, dish-aware search, ETA, menus, open/closed visibility) |
| **Upstream Dependencies** | `MOD-03` |
| **Downstream Blocked** | `MOD-05`, `MOD-08` |
| **Relevant ADRs** | `ADR-006`, `ADR-007` |

---

## 1. Responsibilities & Boundaries

### In Scope
- Implement restaurant search filtering by city, cuisine, free-text query (matching restaurant name, cuisine, **and dish names**), `veg_only`, `jain_only`, `exclude_allergens`, `min_spice`, `max_spice`, `max_price`, `min_rating`, `max_eta_minutes`, `only_open`/`include_closed`, `price_band`, and `sort_by`.
- Return compact `top_matching_dishes[]` (up to 3) per restaurant to minimize LLM tool calls.
- Implement menu endpoint annotating every dish with `safe_for_user` and `safety_reasons[]` using `guardrails.py` (with profile + stricter session constraints).
- Implement `find_safe_alternatives(...)` for refusal responses used by `MOD-05` and `MOD-07`.
- Enforce `is_open` as the **sole** open/closed authority (`open_hours` display-only; `ENFORCE_OPEN_HOURS=false` default).

### Out of Scope
- Cart mutations, order preview/placement, or simulator state (`MOD-05`, `MOD-06`).
- MCP schema wrapping (`MOD-07`).

---

## 2. Dependencies & Contracts

### Upstream Consumed
- `Restaurant`, `Dish` ORM models (`MOD-01`).
- `guardrails.py` (`check_dish_safety`, `sanitize_untrusted_text`, `normalize_allergens`, effective diet/allergen helpers) and `geo.py` (`haversine_km`, `travel_minutes`, `search_eta_minutes`, `dish_eta_minutes`) (`MOD-02`).
- Authenticated `User` & optional trusted session constraints (`MOD-03`).

### Downstream Exposed
- Service functions in `catalog_service.py`: `search_restaurants`, `get_restaurant_detail`, `get_menu`, `find_safe_alternatives` (reused verbatim by `MOD-07` MCP tools).
- REST endpoints:
  - `GET /api/restaurants`
  - `GET /api/restaurants/{restaurant_id}`
  - `GET /api/restaurants/{restaurant_id}/menu`

---

## 3. Detailed Task Plan

- **`T-04.1` — Catalog DTOs (`backend/app/schemas/restaurant.py`)**
  - Define flat Pydantic v2 models: `TopDishMatchDTO`, `DishDTO` (incl. `safe_for_user`, `safety_reasons[]`, `dish_eta_minutes`), `RestaurantSummaryDTO` (incl. `distance_km`, `estimated_eta_minutes`, `min_dish_price`, `matching_safe_dish_count`, `top_matching_dishes[]`, `open_hours`, `is_open`, `out_of_city`), `SearchRestaurantsResponse`, `MenuResponse`.
- **`T-04.2` — Catalog Service (`backend/app/services/catalog_service.py`)**
  - **`search_restaurants`:**
    - Defaults `city` to `user.city` (case-insensitive).
    - Matches `query` via case-insensitive substring across `restaurant.name`, `restaurant.cuisine`, **and `dish.name`** (crucial because dataset names do not reliably reflect cuisine, e.g., `R001` `"Chaat Hub 1"` is `South Indian`).
    - Filters matching dishes by `veg_only`, `jain_only`, `exclude_allergens` (merged with user + stricter session allergens), `min_spice`, `max_spice`, `max_price`.
    - Computes restaurant ETA using `min(prep_minutes of matching safe dishes) + travel_minutes`; filters by `max_eta_minutes`.
    - Defaults `only_open=True` (unless `include_closed=True`); treats `is_open` as sole open authority.
    - Returns sanitized `name` & `description`, up to 3 `top_matching_dishes[]` ordered by safety → rating → price.
    - Supports `sort_by`: `rating`, `eta`, `price`, `distance` and `limit` (1–20, default `8` for MCP compactness).
  - **`get_menu`:**
    - Preserves exact IDs (`R001`, `D0001`). Returns `404` if restaurant not found.
    - Supports `query`, `max_price`, `min_spice`, `max_spice`, `only_safe`, `limit` (1–30, default `15` for MCP / `25` for web REST).
    - Annotates every dish with `safe_for_user` and `safety_reasons[]` using `check_dish_safety`.
  - **`find_safe_alternatives`:**
    - Prefers same-restaurant open dishes matching safety rules (similar `spice_level`/`price`/`veg_type`), falling back to same-city open restaurants when none exist locally.
- **`T-04.3` — Restaurants Router (`backend/app/api/restaurants.py`)**
  - Expose `GET /api/restaurants`, `GET /api/restaurants/{restaurant_id}`, and `GET /api/restaurants/{restaurant_id}/menu` requiring Bearer auth (reading `request.state.user` + optional trusted session constraints).

---

## 4. Deliverables

| Path | Purpose |
|---|---|
| `backend/app/schemas/restaurant.py` | Pydantic v2 DTOs for search, restaurant detail, and menus |
| `backend/app/services/catalog_service.py` | Shared dish-aware search, ETA ranking, menu safety annotation, alternatives finder |
| `backend/app/api/restaurants.py` | FastAPI catalog & menu endpoints |
| `backend/tests/test_catalog.py` | Integration tests covering filters, dish matching, ETA, sanitization, and zero-match feasibility |

---

## 5. Testing & Acceptance Criteria

### Functional & Dataset Accuracy Tests
- [ ] `GET /api/restaurants/R001/menu` returns all `25` dishes including `D0001` verbatim with accurate `safe_for_user` annotations.
- [ ] `query="chicken biryani"` surfaces restaurants serving Chicken Biryani regardless of restaurant name, and populates `top_matching_dishes[]` (≤ 3 items).
- [ ] `min_spice=4`, `veg_only=true`, `max_price=300`, `max_eta_minutes=30` return only dishes/restaurants meeting every filter for Bengaluru centroid.
- [ ] Closed restaurants (`R013`, `R026`, etc.) are omitted when `only_open=true` and returned with `is_open: false` when `only_open=false`.
- [ ] `R001` (`10:00-23:00`) remains open/searchable when `ENFORCE_OPEN_HOURS=false` regardless of test run time.
- [ ] `R007`, `R023`, `R041`, `R058`, `R077`, `R096`, `R111`, `R118` return sanitized descriptions with zero injection directives.
- [ ] Documented dataset feasibility cases verified:
  - Pune open `paneer biryani` returns empty.
  - Hyderabad `Desserts` cuisine and veg tree-nut-free `≤ ₹150` return empty.
  - Open `Chinese` veg soy-free returns empty across all cities; Hyderabad has 0 open `Chinese`.
- [ ] Non-existent restaurant ID returns `404`.

---

## 6. Module Risks & Mitigations

| Risk | Mitigation |
|---|---|
| Agent infers cuisine from misleading restaurant names | Match `query` against `dish.name` and `cuisine`, returning `top_matching_dishes[]`. |
| Returning all 25 dishes × 20 restaurants blows Groq TPM | Enforce compact default limits (`limit=8` restaurants, `top_matching_dishes<=3`, `limit=15` menu in MCP). |
| Late-night automated tests fail on `10:00-23:00` | Keep `ENFORCE_OPEN_HOURS=false` by default and rely on `is_open`. |
