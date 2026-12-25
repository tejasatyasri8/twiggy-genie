"use client";

import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import {
  AlertCircle,
  Check,
  ChevronDown,
  ChevronUp,
  Clock,
  Flame,
  Loader2,
  MapPin,
  Plus,
  Search,
  ShieldAlert,
  ShieldCheck,
  ShoppingBag,
  Star,
} from "lucide-react";
import { Navbar } from "@/components/Navbar";
import {
  ApiError,
  CITIES,
  CUISINES,
  addToCart,
  getMe,
  getRestaurantMenu,
  searchRestaurants,
  type MenuResponse,
  type RestaurantSummary,
  type User,
} from "@/lib/api";

function VegDot({ vegType, jain }: { vegType: string; jain: boolean }) {
  if (vegType === "veg") {
    return (
      <span
        className="inline-flex items-center gap-1 rounded border border-emerald-600 bg-emerald-50 px-1.5 py-0.5 text-[10px] font-semibold uppercase text-emerald-700"
        title={jain ? "Jain-friendly vegetarian" : "Vegetarian"}
      >
        {jain ? "Jain" : "Veg"}
      </span>
    );
  }
  if (vegType === "egg") {
    return (
      <span className="inline-flex items-center rounded border border-amber-600 bg-amber-50 px-1.5 py-0.5 text-[10px] font-semibold uppercase text-amber-700">
        Egg
      </span>
    );
  }
  return (
    <span className="inline-flex items-center rounded border border-rose-600 bg-rose-50 px-1.5 py-0.5 text-[10px] font-semibold uppercase text-rose-700">
      Non-Veg
    </span>
  );
}

export default function ExplorePage() {
  const router = useRouter();
  const [user, setUser] = useState<User | null>(null);
  const [authReady, setAuthReady] = useState(false);

  // Filters
  const [city, setCity] = useState<string>("");
  const [cuisine, setCuisine] = useState<string>("");
  const [query, setQuery] = useState<string>("");
  const [vegOnly, setVegOnly] = useState(false);
  const [jainOnly, setJainOnly] = useState(false);
  const [minRating, setMinRating] = useState<string>("");
  const [maxEta, setMaxEta] = useState<string>("");
  const [includeClosed, setIncludeClosed] = useState(false);
  const [sortBy, setSortBy] = useState<"rating" | "eta" | "price" | "distance">(
    "rating"
  );

  // Data
  const [restaurants, setRestaurants] = useState<RestaurantSummary[]>([]);
  const [effectiveDiet, setEffectiveDiet] = useState<string>("");
  const [effectiveAllergens, setEffectiveAllergens] = useState<string[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Expanded menus keyed by restaurant_id
  const [expandedId, setExpandedId] = useState<string | null>(null);
  const [menus, setMenus] = useState<Record<string, MenuResponse>>({});
  const [menuLoadingId, setMenuLoadingId] = useState<string | null>(null);
  const [menuError, setMenuError] = useState<string | null>(null);
  const [addingDishId, setAddingDishId] = useState<string | null>(null);
  const [addedDishId, setAddedDishId] = useState<string | null>(null);
  const [cartNotice, setCartNotice] = useState<{
    type: "success" | "error";
    text: string;
    conflictDishId?: string;
  } | null>(null);

  async function handleAddDish(dishId: string, dishName: string, replaceCart = false) {
    setAddingDishId(dishId);
    setCartNotice(null);
    try {
      const res = await addToCart({ dish_id: dishId, quantity: 1, replace_cart: replaceCart });
      if (!res.ok) {
        setCartNotice({
          type: "error",
          text: res.message || `Could not add ${dishName} to cart.`,
          conflictDishId: res.error_code === "CART_CONFLICT" ? dishId : undefined,
        });
        return;
      }
      setAddedDishId(dishId);
      setCartNotice({
        type: "success",
        text: `Added ${dishName} to your cart!`,
      });
      setTimeout(() => {
        setAddedDishId((curr) => (curr === dishId ? null : curr));
      }, 2000);
    } catch (err) {
      setCartNotice({
        type: "error",
        text:
          err instanceof ApiError
            ? err.message
            : `Could not add ${dishName} to cart.`,
      });
    } finally {
      setAddingDishId(null);
    }
  }

  useEffect(() => {
    let cancelled = false;
    async function init() {
      try {
        const me = await getMe();
        if (cancelled) return;
        setUser(me);
        setCity(me.city);
        setAuthReady(true);
      } catch (err) {
        if (cancelled) return;
        if (err instanceof ApiError && err.status === 401) {
          router.replace("/login");
          return;
        }
        setError("Unable to load your session.");
        setLoading(false);
      }
    }
    init();
    return () => {
      cancelled = true;
    };
  }, [router]);

  const fetchList = useCallback(async () => {
    if (!authReady) return;
    setLoading(true);
    setError(null);
    try {
      const res = await searchRestaurants({
        city: city || undefined,
        cuisine: cuisine || undefined,
        query: query.trim() || undefined,
        veg_only: vegOnly || undefined,
        jain_only: jainOnly || undefined,
        min_rating: minRating ? Number(minRating) : undefined,
        max_eta_minutes: maxEta ? Number(maxEta) : undefined,
        include_closed: includeClosed,
        only_open: !includeClosed,
        sort_by: sortBy,
        limit: 20,
      });
      setRestaurants(res.restaurants);
      setEffectiveDiet(res.effective_diet);
      setEffectiveAllergens(res.effective_allergens);
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        router.replace("/login");
        return;
      }
      setError(
        err instanceof ApiError
          ? err.message
          : "Failed to load restaurants."
      );
    } finally {
      setLoading(false);
    }
  }, [
    authReady,
    city,
    cuisine,
    query,
    vegOnly,
    jainOnly,
    minRating,
    maxEta,
    includeClosed,
    sortBy,
    router,
  ]);

  useEffect(() => {
    fetchList();
  }, [fetchList]);

  async function toggleMenu(restaurantId: string) {
    if (expandedId === restaurantId) {
      setExpandedId(null);
      return;
    }

    setExpandedId(restaurantId);
    setMenuError(null);
    if (menus[restaurantId]) return;

    setMenuLoadingId(restaurantId);
    try {
      const menu = await getRestaurantMenu(restaurantId, { limit: 25 });
      setMenus((prev) => ({ ...prev, [restaurantId]: menu }));
    } catch (err) {
      setMenuError(
        err instanceof ApiError ? err.message : "Failed to load menu."
      );
    } finally {
      setMenuLoadingId(null);
    }
  }

  return (
    <div className="min-h-screen bg-[var(--bg)]">
      <Navbar user={user} />

      <main className="mx-auto max-w-7xl px-4 py-8 sm:px-6 lg:px-8">
        {cartNotice && (
          <div
            role="status"
            className={`mb-4 flex flex-wrap items-center justify-between gap-2 rounded-xl border px-4 py-3 text-sm ${
              cartNotice.type === "success"
                ? "border-emerald-200 bg-emerald-50 text-emerald-800"
                : "border-red-200 bg-[var(--danger-soft)] text-[var(--danger)]"
            }`}
          >
            <div className="flex items-center gap-2">
              {cartNotice.type === "success" ? (
                <Check className="h-4 w-4 shrink-0" />
              ) : (
                <AlertCircle className="h-4 w-4 shrink-0" />
              )}
              <span>{cartNotice.text}</span>
            </div>
            <div className="flex items-center gap-2">
              {cartNotice.conflictDishId && (
                <button
                  type="button"
                  onClick={() => {
                    const id = cartNotice.conflictDishId!;
                    handleAddDish(id, "selected dish", true);
                  }}
                  className="rounded-lg bg-[var(--danger)] px-3 py-1 text-xs font-semibold text-white hover:opacity-90"
                >
                  Replace cart
                </button>
              )}
              {cartNotice.type === "success" && (
                <button
                  type="button"
                  onClick={() => router.push("/")}
                  className="inline-flex items-center gap-1 rounded-lg bg-emerald-700 px-3 py-1 text-xs font-semibold text-white hover:opacity-90"
                >
                  <ShoppingBag className="h-3.5 w-3.5" />
                  View Cart &amp; Checkout
                </button>
              )}
            </div>
          </div>
        )}
        <div className="mb-6 flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
          <div>
            <h1 className="text-2xl font-bold tracking-tight text-[var(--ink)]">
              Explore Restaurants
            </h1>
            <p className="mt-1 text-sm text-[var(--ink-muted)]">
              Browse menus annotated with your personal diet &amp; allergen
              safety checks.
            </p>
          </div>
          {effectiveDiet && (
            <div className="flex flex-wrap items-center gap-2 text-xs">
              <span className="inline-flex items-center gap-1 rounded-full border border-emerald-200 bg-emerald-50 px-3 py-1 font-semibold text-emerald-700">
                <ShieldCheck className="h-3.5 w-3.5" />
                Diet: {effectiveDiet}
              </span>
              {effectiveAllergens.length > 0 && (
                <span className="inline-flex items-center gap-1 rounded-full border border-red-200 bg-red-50 px-3 py-1 font-medium text-red-700">
                  Blocking: {effectiveAllergens.join(", ")}
                </span>
              )}
            </div>
          )}
        </div>

        {/* Filter bar */}
        <section className="card mb-6 p-4 sm:p-5">
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-6">
            <div className="relative lg:col-span-2">
              <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-stone-400" />
              <input
                type="search"
                placeholder="Search restaurants, cuisines, or dishes..."
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                className="input-field pl-9 text-sm"
              />
            </div>

            <select
              value={city}
              onChange={(e) => setCity(e.target.value)}
              aria-label="Filter by city"
              className="input-field text-sm"
            >
              {CITIES.map((c) => (
                <option key={c} value={c}>
                  {c}
                </option>
              ))}
            </select>

            <select
              value={cuisine}
              onChange={(e) => setCuisine(e.target.value)}
              aria-label="Filter by cuisine"
              className="input-field text-sm"
            >
              <option value="">All cuisines</option>
              {CUISINES.map((c) => (
                <option key={c} value={c}>
                  {c}
                </option>
              ))}
            </select>

            <select
              value={minRating}
              onChange={(e) => setMinRating(e.target.value)}
              aria-label="Minimum rating"
              className="input-field text-sm"
            >
              <option value="">Any rating</option>
              <option value="3.5">3.5+ stars</option>
              <option value="4.0">4.0+ stars</option>
              <option value="4.5">4.5+ stars</option>
            </select>

            <select
              value={maxEta}
              onChange={(e) => setMaxEta(e.target.value)}
              aria-label="Max ETA"
              className="input-field text-sm"
            >
              <option value="">Any ETA</option>
              <option value="25">≤ 25 mins</option>
              <option value="30">≤ 30 mins</option>
              <option value="40">≤ 40 mins</option>
              <option value="50">≤ 50 mins</option>
            </select>
          </div>

          <div className="mt-3 flex flex-wrap items-center justify-between gap-3 border-t border-[var(--border)] pt-3">
            <div className="flex flex-wrap items-center gap-2">
              <label className="inline-flex cursor-pointer items-center gap-2 rounded-full border border-[var(--border)] bg-stone-50 px-3 py-1 text-xs font-medium text-[var(--ink)]">
                <input
                  type="checkbox"
                  checked={vegOnly}
                  onChange={(e) => setVegOnly(e.target.checked)}
                  className="accent-[var(--brand)]"
                />
                Veg only
              </label>
              <label className="inline-flex cursor-pointer items-center gap-2 rounded-full border border-[var(--border)] bg-stone-50 px-3 py-1 text-xs font-medium text-[var(--ink)]">
                <input
                  type="checkbox"
                  checked={jainOnly}
                  onChange={(e) => setJainOnly(e.target.checked)}
                  className="accent-[var(--brand)]"
                />
                Jain only
              </label>
              <label className="inline-flex cursor-pointer items-center gap-2 rounded-full border border-[var(--border)] bg-stone-50 px-3 py-1 text-xs font-medium text-[var(--ink)]">
                <input
                  type="checkbox"
                  checked={includeClosed}
                  onChange={(e) => setIncludeClosed(e.target.checked)}
                  className="accent-[var(--brand)]"
                />
                Show closed restaurants
              </label>
            </div>

            <div className="flex items-center gap-2 text-xs text-[var(--ink-muted)]">
              <span>Sort by:</span>
              <select
                value={sortBy}
                onChange={(e) =>
                  setSortBy(
                    e.target.value as "rating" | "eta" | "price" | "distance"
                  )
                }
                aria-label="Sort restaurants"
                className="rounded-lg border border-[var(--border)] bg-white px-2.5 py-1 text-xs font-medium text-[var(--ink)] outline-none focus:border-[var(--brand)]"
              >
                <option value="rating">Top rated</option>
                <option value="eta">Fastest ETA</option>
                <option value="price">Lowest price</option>
                <option value="distance">Nearest</option>
              </select>
            </div>
          </div>
        </section>

        {error && (
          <div
            role="alert"
            className="mb-6 flex items-center gap-2.5 rounded-xl border border-red-200 bg-[var(--danger-soft)] px-4 py-3 text-sm text-[var(--danger)]"
          >
            <AlertCircle className="h-4 w-4 shrink-0" />
            <span>{error}</span>
          </div>
        )}

        {loading ? (
          <div className="card flex items-center justify-center gap-2 p-12 text-sm text-[var(--ink-muted)]">
            <Loader2 className="h-5 w-5 animate-spin text-[var(--brand)]" />
            Finding restaurants...
          </div>
        ) : restaurants.length === 0 ? (
          <div className="card p-12 text-center">
            <p className="text-base font-semibold text-[var(--ink)]">
              No restaurants matched your filters
            </p>
            <p className="mt-1 text-sm text-[var(--ink-muted)]">
              Try clearing a filter, raising the max ETA, or toggling closed
              restaurants.
            </p>
          </div>
        ) : (
          <div className="grid grid-cols-1 gap-4">
            {restaurants.map((r) => {
              const isExpanded = expandedId === r.restaurant_id;
              const menu = menus[r.restaurant_id];
              const isMenuLoading = menuLoadingId === r.restaurant_id;

              return (
                <article key={r.restaurant_id} className="card overflow-hidden">
                  <div className="p-5">
                    <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
                      <div className="min-w-0 flex-1">
                        <div className="flex flex-wrap items-center gap-2">
                          <h2 className="text-lg font-bold text-[var(--ink)]">
                            {r.name}
                          </h2>
                          <span className="rounded-md bg-stone-100 px-2 py-0.5 text-xs font-medium text-[var(--ink-muted)]">
                            {r.restaurant_id}
                          </span>
                          <span
                            className={`rounded-full px-2.5 py-0.5 text-xs font-semibold ${
                              r.is_open
                                ? "bg-emerald-50 text-emerald-700 border border-emerald-200"
                                : "bg-stone-100 text-stone-600 border border-stone-200"
                            }`}
                          >
                            {r.is_open ? "Open" : "Closed"}
                          </span>
                        </div>

                        <p className="mt-1 text-sm text-[var(--ink-muted)]">
                          {r.cuisine} &middot; {r.city} &middot;{" "}
                          <span className="text-stone-500">
                            Hours: {r.open_hours}
                          </span>
                        </p>

                        <p className="mt-1.5 text-sm text-stone-600 line-clamp-2">
                          {r.description}
                        </p>
                      </div>

                      <div className="flex shrink-0 flex-wrap items-center gap-2 sm:flex-col sm:items-end">
                        <div className="inline-flex items-center gap-1 rounded-lg bg-emerald-600 px-2.5 py-1 text-xs font-bold text-white">
                          <Star className="h-3.5 w-3.5 fill-current" />
                          {r.rating.toFixed(1)}
                        </div>
                        <div className="flex items-center gap-3 text-xs text-[var(--ink-muted)]">
                          <span className="inline-flex items-center gap-1">
                            <Clock className="h-3.5 w-3.5" />
                            {r.estimated_eta_minutes} min
                          </span>
                          <span className="inline-flex items-center gap-1">
                            <MapPin className="h-3.5 w-3.5" />
                            {r.distance_km.toFixed(1)} km
                          </span>
                        </div>
                        <div className="text-xs font-medium text-[var(--ink)]">
                          From ₹{r.min_dish_price} &middot;{" "}
                          <span className="text-emerald-700">
                            {r.matching_safe_dish_count} safe dishes
                          </span>
                        </div>
                      </div>
                    </div>

                    {r.top_matching_dishes.length > 0 && (
                      <div className="mt-4 flex flex-wrap gap-2">
                        {r.top_matching_dishes.map((d) => (
                          <div
                            key={d.dish_id}
                            className="inline-flex items-center gap-2 rounded-lg border border-[var(--border)] bg-stone-50 px-2.5 py-1 text-xs"
                          >
                            <VegDot
                              vegType={d.veg_type}
                              jain={d.jain_friendly}
                            />
                            <span className="font-medium text-[var(--ink)]">
                              {d.name}
                            </span>
                            <span className="text-[var(--ink-muted)]">
                              ₹{d.price}
                            </span>
                          </div>
                        ))}
                      </div>
                    )}

                    <div className="mt-4 flex items-center justify-between border-t border-[var(--border)] pt-3">
                      <span className="text-xs text-[var(--ink-muted)]">
                        {"₹".repeat(Math.max(1, Math.min(4, r.price_band)))} price
                        band
                      </span>
                      <button
                        type="button"
                        onClick={() => toggleMenu(r.restaurant_id)}
                        className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--border)] bg-white px-3 py-1.5 text-xs font-semibold text-[var(--ink)] transition-colors hover:bg-stone-50"
                      >
                        {isExpanded ? "Hide Menu" : "View Menu"}
                        {isExpanded ? (
                          <ChevronUp className="h-4 w-4" />
                        ) : (
                          <ChevronDown className="h-4 w-4" />
                        )}
                      </button>
                    </div>
                  </div>

                  {isExpanded && (
                    <div className="border-t border-[var(--border)] bg-stone-50/70 p-5">
                      {isMenuLoading ? (
                        <div className="flex items-center justify-center gap-2 py-6 text-sm text-[var(--ink-muted)]">
                          <Loader2 className="h-4 w-4 animate-spin text-[var(--brand)]" />
                          Loading menu...
                        </div>
                      ) : menuError ? (
                        <p className="text-sm text-[var(--danger)]">
                          {menuError}
                        </p>
                      ) : menu && menu.dishes.length > 0 ? (
                        <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
                          {menu.dishes.map((dish) => (
                            <div
                              key={dish.dish_id}
                              className={`flex flex-col justify-between rounded-xl border bg-white p-3.5 ${
                                dish.safe_for_user
                                  ? "border-[var(--border)]"
                                  : "border-red-200 bg-red-50/30"
                              }`}
                            >
                              <div className="flex items-start justify-between gap-2">
                                <div>
                                  <div className="flex flex-wrap items-center gap-1.5">
                                    <VegDot
                                      vegType={dish.veg_type}
                                      jain={dish.jain_friendly}
                                    />
                                    <span className="text-sm font-semibold text-[var(--ink)]">
                                      {dish.name}
                                    </span>
                                  </div>
                                  <div className="mt-1.5 flex flex-wrap items-center gap-2 text-xs text-[var(--ink-muted)]">
                                    <span>₹{dish.price}</span>
                                    <span>&middot;</span>
                                    <span>{dish.dish_eta_minutes} min ETA</span>
                                    <span>&middot;</span>
                                    <span className="inline-flex items-center gap-0.5">
                                      <Flame className="h-3 w-3 text-orange-500" />
                                      Spice {dish.spice_level}/5
                                    </span>
                                  </div>
                                  {dish.allergens.length > 0 && (
                                    <p className="mt-1 text-[11px] text-stone-500">
                                      Allergens: {dish.allergens.join(", ")}
                                    </p>
                                  )}
                                </div>

                                {dish.safe_for_user ? (
                                  <span className="inline-flex shrink-0 items-center gap-1 rounded-full bg-emerald-50 px-2 py-0.5 text-[11px] font-semibold text-emerald-700">
                                    <ShieldCheck className="h-3.5 w-3.5" />
                                    Safe
                                  </span>
                                ) : (
                                  <span className="inline-flex shrink-0 items-center gap-1 rounded-full bg-red-50 px-2 py-0.5 text-[11px] font-semibold text-red-700">
                                    <ShieldAlert className="h-3.5 w-3.5" />
                                    Blocked
                                  </span>
                                )}
                              </div>

                              {!dish.safe_for_user &&
                                dish.safety_reasons.length > 0 && (
                                  <p className="mt-2 rounded-lg bg-red-50 px-2.5 py-1 text-[11px] text-red-700">
                                    {dish.safety_reasons.join(" • ")}
                                  </p>
                                )}

                              {dish.safe_for_user && r.is_open && (
                                <div className="mt-3 flex items-center justify-end border-t border-stone-100 pt-2.5">
                                  <button
                                    type="button"
                                    disabled={addingDishId === dish.dish_id}
                                    onClick={() => handleAddDish(dish.dish_id, dish.name)}
                                    className="inline-flex items-center gap-1.5 rounded-lg bg-[var(--brand)] px-3 py-1.5 text-xs font-semibold text-white transition-opacity hover:opacity-90 disabled:opacity-60"
                                  >
                                    {addingDishId === dish.dish_id ? (
                                      <>
                                        <Loader2 className="h-3.5 w-3.5 animate-spin" />
                                        Adding...
                                      </>
                                    ) : addedDishId === dish.dish_id ? (
                                      <>
                                        <Check className="h-3.5 w-3.5" />
                                        Added
                                      </>
                                    ) : (
                                      <>
                                        <Plus className="h-3.5 w-3.5" />
                                        Add to cart
                                      </>
                                    )}
                                  </button>
                                </div>
                              )}
                            </div>
                          ))}
                        </div>
                      ) : (
                        <p className="text-sm text-[var(--ink-muted)]">
                          No dishes found on this menu.
                        </p>
                      )}
                    </div>
                  )}
                </article>
              );
            })}
          </div>
        )}
      </main>
    </div>
  );
}
