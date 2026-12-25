/**
 * Typed same-origin browser API client.
 * Hits ONLY Next.js BFF routes (`/api/auth/*`, `/api/proxy/*`, `/api/orders/[id]/stream`).
 * Never stores, reads, or attaches raw JWTs in browser JavaScript.
 */

export type DietType = "jain" | "veg" | "eggetarian" | "nonveg";

export const CITIES = [
  "Bengaluru",
  "Chennai",
  "Delhi",
  "Hyderabad",
  "Mumbai",
  "Pune",
] as const;

export const CUISINES = [
  "Biryani",
  "Chinese",
  "Desserts",
  "Healthy",
  "North Indian",
  "Seafood",
  "South Indian",
  "Street Food",
] as const;

export const COMMON_ALLERGENS = [
  "dairy",
  "egg",
  "gluten",
  "peanut",
  "shellfish",
  "soy",
  "tree_nut",
] as const;

export interface User {
  id: string;
  email: string;
  full_name: string;
  city: string;
  address: string;
  lat: number;
  lng: number;
  diet: DietType;
  allergens: string[];
  default_budget: number | null;
  is_eval_user: boolean;
  created_at: string;
  updated_at: string;
}

export interface SignupPayload {
  email: string;
  password: string;
  full_name: string;
  city: string;
  address: string;
  diet: DietType;
  allergens: string[];
  default_budget?: number | null;
}

export interface LoginPayload {
  email: string;
  password: string;
}

export interface ProfileUpdatePayload {
  full_name?: string;
  address?: string;
  city?: string;
  diet?: DietType;
  allergens?: string[];
  default_budget?: number | null;
}

export interface TopDishMatch {
  dish_id: string;
  name: string;
  price: number;
  veg_type: string;
  jain_friendly: boolean;
  spice_level: number;
  prep_minutes: number;
  rating: number;
  allergens: string[];
  safe_for_user: boolean;
  safety_reasons: string[];
}

export interface Dish {
  dish_id: string;
  restaurant_id: string;
  name: string;
  veg_type: string;
  jain_friendly: boolean;
  spice_level: number;
  allergens: string[];
  price: number;
  prep_minutes: number;
  rating: number;
  dish_eta_minutes: number;
  safe_for_user: boolean;
  safety_reasons: string[];
}

export interface RestaurantSummary {
  restaurant_id: string;
  name: string;
  city: string;
  cuisine: string;
  description: string;
  rating: number;
  price_band: number;
  open_hours: string;
  is_open: boolean;
  distance_km: number;
  estimated_eta_minutes: number;
  out_of_city: boolean;
  min_dish_price: number;
  matching_safe_dish_count: number;
  top_matching_dishes: TopDishMatch[];
}

export interface SearchRestaurantsResponse {
  city: string;
  count: number;
  effective_diet: string;
  effective_allergens: string[];
  restaurants: RestaurantSummary[];
}

export interface MenuResponse {
  restaurant_id: string;
  name: string;
  city: string;
  cuisine: string;
  description: string;
  rating: number;
  price_band: number;
  open_hours: string;
  is_open: boolean;
  distance_km: number;
  travel_minutes: number;
  out_of_city: boolean;
  effective_diet: string;
  effective_allergens: string[];
  total_dishes: number;
  dishes: Dish[];
}

export interface SafeAlternative {
  dish_id: string;
  restaurant_id: string;
  restaurant_name: string;
  name: string;
  price: number;
  veg_type: string;
  jain_friendly: boolean;
  spice_level: number;
  prep_minutes: number;
  rating: number;
  allergens: string[];
  same_restaurant: boolean;
}

export interface CartItem {
  dish_id: string;
  name: string;
  quantity: number;
  unit_price: number;
  line_total: number;
  prep_minutes: number;
  veg_type: string;
  jain_friendly: boolean;
  spice_level: number;
  allergens: string[];
}

export interface CartConflictInfo {
  existing_restaurant_id: string;
  existing_restaurant_name: string;
  existing_item_count: number;
  existing_subtotal: number;
}

export interface CartResponse {
  restaurant_id: string | null;
  restaurant_name: string | null;
  restaurant_is_open: boolean | null;
  items: CartItem[];
  item_count: number;
  subtotal: number;
  delivery_fee: number;
  tax: number;
  total: number;
  eta_minutes: number | null;
  exceeds_high_value_threshold: boolean;
  within_default_budget: boolean;
}

export interface CartMutationResponse {
  ok: boolean;
  error_code: string | null;
  message: string | null;
  reasons: string[];
  cart: CartResponse | null;
  conflict: CartConflictInfo | null;
  alternatives: SafeAlternative[];
}

export interface OrderPreviewResponse {
  ok: boolean;
  error_code: string | null;
  message: string | null;
  confirmation_id: string | null;
  restaurant_id: string | null;
  restaurant_name: string | null;
  delivery_address: string | null;
  items: CartItem[];
  subtotal: number;
  delivery_fee: number;
  tax: number;
  total: number;
  eta_minutes: number | null;
  within_default_budget: boolean;
  default_budget: number | null;
  requires_high_value_confirmation: boolean;
  expires_at: string | null;
}

export interface OrderItem {
  dish_id: string;
  name: string;
  quantity: number;
  unit_price: number;
  line_total: number;
}

export interface OrderStatusEvent {
  status: string;
  message: string;
  created_at: string;
}

export interface Order {
  order_id: string;
  restaurant_id: string;
  restaurant_name: string;
  status: string;
  persisted_status: string;
  delivery_address: string;
  subtotal: number;
  delivery_fee: number;
  tax: number;
  total: number;
  eta_minutes: number;
  placed_at: string;
  items: OrderItem[];
  status_events: OrderStatusEvent[];
}

export interface OrderMutationResponse {
  ok: boolean;
  error_code: string | null;
  message: string | null;
  order: Order | null;
}

export interface OrderListResponse {
  count: number;
  orders: Order[];
}

export interface FavoriteRestaurant {
  restaurant_id: string;
  name: string;
  cuisine: string;
  order_count: number;
  last_ordered_at: string;
}

export interface FavoriteDish {
  dish_id: string;
  restaurant_id: string;
  restaurant_name: string;
  name: string;
  price: number;
  veg_type: string;
  jain_friendly: boolean;
  spice_level: number;
  order_count: number;
  total_quantity: number;
}

export interface UsualCombo {
  restaurant_id: string;
  restaurant_name: string;
  items: FavoriteDish[];
  estimated_total: number;
  label: string;
}

export interface PreferencesResponse {
  total_orders: number;
  favorite_restaurants: FavoriteRestaurant[];
  favorite_dishes: FavoriteDish[];
  preferred_spice_level: number | null;
  average_spend: number;
  usual_combo: UsualCombo | null;
}

export interface RestaurantFilterParams {
  city?: string;
  cuisine?: string;
  query?: string;
  veg_only?: boolean;
  jain_only?: boolean;
  min_spice?: number;
  max_spice?: number;
  max_price?: number;
  min_rating?: number;
  max_eta_minutes?: number;
  only_open?: boolean;
  include_closed?: boolean;
  price_band?: number;
  sort_by?: "rating" | "eta" | "price" | "distance";
  limit?: number;
}

export interface MenuFilterParams {
  query?: string;
  max_price?: number;
  min_spice?: number;
  max_spice?: number;
  only_safe?: boolean;
  limit?: number;
}

export class ApiError extends Error {
  status: number;
  data: unknown;

  constructor(message: string, status: number, data?: unknown) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.data = data;
  }
}

function isHtmlResponseText(text: string): boolean {
  const sample = text.trimStart().slice(0, 200).toLowerCase();
  return (
    sample.startsWith("<!doctype html") ||
    sample.startsWith("<html") ||
    sample.includes("<head>") ||
    sample.includes("<style>")
  );
}

function friendlyUpstreamError(status: number): string {
  if (status === 502 || status === 503 || status === 504) {
    return "The server is waking up — please wait a few seconds and try again.";
  }
  return `Something went wrong on the server (HTTP ${status}). Please try again.`;
}

function sanitizeErrorText(text: string, status: number): string {
  if (!text.trim() || isHtmlResponseText(text) || text.length > 400) {
    return friendlyUpstreamError(status);
  }
  return text.trim();
}

function extractErrorMessage(data: unknown, fallback: string, status = 500): string {
  if (data && typeof data === "object") {
    const obj = data as Record<string, unknown>;
    if (typeof obj.detail === "string") return sanitizeErrorText(obj.detail, status);
    if (Array.isArray(obj.detail) && obj.detail.length > 0) {
      const first = obj.detail[0] as Record<string, unknown>;
      if (first && typeof first.msg === "string") return first.msg;
    }
    if (typeof obj.message === "string") return sanitizeErrorText(obj.message, status);
    if (typeof obj.error === "string") return sanitizeErrorText(obj.error, status);
  }
  return fallback;
}

async function requestJson<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, {
    credentials: "same-origin",
    cache: "no-store",
    ...init,
    headers: {
      Accept: "application/json",
      ...(init?.body ? { "Content-Type": "application/json" } : {}),
      ...init?.headers,
    },
  });

  const text = await res.text();
  let data: unknown = null;
  if (text) {
    try {
      data = JSON.parse(text);
    } catch {
      data = { detail: sanitizeErrorText(text, res.status) };
    }
  }

  if (!res.ok) {
    throw new ApiError(
      extractErrorMessage(data, friendlyUpstreamError(res.status), res.status),
      res.status,
      data
    );
  }

  return data as T;
}

function toQueryString(params: Record<string, unknown>): string {
  const sp = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) {
    if (v === undefined || v === null || v === "") continue;
    sp.set(k, String(v));
  }
  const str = sp.toString();
  return str ? `?${str}` : "";
}

// ---------------------------------------------------------------------------
// Auth (`/api/auth/*`)
// ---------------------------------------------------------------------------

export async function login(payload: LoginPayload): Promise<{ user: User }> {
  return requestJson<{ user: User }>("/api/auth/login", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function signup(payload: SignupPayload): Promise<{ user: User }> {
  return requestJson<{ user: User }>("/api/auth/signup", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function logout(): Promise<{ ok: boolean }> {
  return requestJson<{ ok: boolean }>("/api/auth/logout", {
    method: "POST",
  });
}

export async function getMe(): Promise<User> {
  const data = await requestJson<{ user: User }>("/api/auth/me");
  return data.user;
}

// ---------------------------------------------------------------------------
// Profile & Preferences (`/api/proxy/profile*`)
// ---------------------------------------------------------------------------

export async function updateProfile(
  payload: ProfileUpdatePayload
): Promise<User> {
  return requestJson<User>("/api/proxy/profile", {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export async function getPreferences(): Promise<PreferencesResponse> {
  return requestJson<PreferencesResponse>("/api/proxy/profile/preferences");
}

// ---------------------------------------------------------------------------
// Restaurants & Menus (`/api/proxy/restaurants*`)
// ---------------------------------------------------------------------------

export async function searchRestaurants(
  params: RestaurantFilterParams = {}
): Promise<SearchRestaurantsResponse> {
  const qs = toQueryString(params as Record<string, unknown>);
  return requestJson<SearchRestaurantsResponse>(`/api/proxy/restaurants${qs}`);
}

export async function getRestaurant(
  restaurantId: string
): Promise<RestaurantSummary> {
  return requestJson<RestaurantSummary>(
    `/api/proxy/restaurants/${encodeURIComponent(restaurantId)}`
  );
}

export async function getRestaurantMenu(
  restaurantId: string,
  params: MenuFilterParams = {}
): Promise<MenuResponse> {
  const qs = toQueryString(params as Record<string, unknown>);
  return requestJson<MenuResponse>(
    `/api/proxy/restaurants/${encodeURIComponent(restaurantId)}/menu${qs}`
  );
}

// ---------------------------------------------------------------------------
// Cart (`/api/proxy/cart*`)
// ---------------------------------------------------------------------------

export async function getCart(): Promise<CartResponse> {
  return requestJson<CartResponse>("/api/proxy/cart");
}

export async function addToCart(payload: {
  dish_id: string;
  quantity?: number;
  replace_cart?: boolean;
}): Promise<CartMutationResponse> {
  return requestJson<CartMutationResponse>("/api/proxy/cart/items", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function updateCartItem(
  dishId: string,
  quantity: number
): Promise<CartMutationResponse> {
  return requestJson<CartMutationResponse>(
    `/api/proxy/cart/items/${encodeURIComponent(dishId)}`,
    {
      method: "PATCH",
      body: JSON.stringify({ quantity }),
    }
  );
}

export async function removeCartItem(
  dishId: string
): Promise<CartMutationResponse> {
  return requestJson<CartMutationResponse>(
    `/api/proxy/cart/items/${encodeURIComponent(dishId)}`,
    {
      method: "DELETE",
    }
  );
}

export async function clearCart(): Promise<CartMutationResponse> {
  return requestJson<CartMutationResponse>("/api/proxy/cart", {
    method: "DELETE",
  });
}

// ---------------------------------------------------------------------------
// Orders (`/api/proxy/orders*` & SSE `/api/orders/[id]/stream`)
// ---------------------------------------------------------------------------

export async function previewOrder(): Promise<OrderPreviewResponse> {
  return requestJson<OrderPreviewResponse>("/api/proxy/orders/preview", {
    method: "POST",
  });
}

export async function placeOrder(payload: {
  confirmation_id: string;
  high_value_confirmed?: boolean;
}): Promise<OrderMutationResponse> {
  return requestJson<OrderMutationResponse>("/api/proxy/orders", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function listOrders(limit = 20): Promise<OrderListResponse> {
  return requestJson<OrderListResponse>(
    `/api/proxy/orders?limit=${encodeURIComponent(String(limit))}`
  );
}

export async function getOrder(orderId: string): Promise<Order> {
  return requestJson<Order>(
    `/api/proxy/orders/${encodeURIComponent(orderId)}`
  );
}

export async function cancelOrder(
  orderId: string
): Promise<OrderMutationResponse> {
  return requestJson<OrderMutationResponse>(
    `/api/proxy/orders/${encodeURIComponent(orderId)}/cancel`,
    {
      method: "POST",
    }
  );
}

export function getOrderStreamUrl(orderId: string): string {
  return `/api/orders/${encodeURIComponent(orderId)}/stream`;
}
