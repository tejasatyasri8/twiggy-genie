"use client";

import { useCallback, useEffect, useState } from "react";
import {
  AlertTriangle,
  Clock,
  Loader2,
  Minus,
  Plus,
  ShieldAlert,
  ShoppingBag,
  Sparkles,
  Store,
  Trash2,
  X,
} from "lucide-react";
import {
  clearCart,
  getCart,
  removeCartItem,
  updateCartItem,
  type CartResponse,
} from "@/lib/api";

export interface LiveCartPanelProps {
  refreshKey: number;
  defaultBudget?: number | null;
  onPreviewOrder: () => void;
  onCartUpdated?: (cart: CartResponse) => void;
  mobileOpen?: boolean;
  onCloseMobile?: () => void;
}

function formatInr(amount: number): string {
  return `₹${Math.round(amount).toLocaleString("en-IN")}`;
}

export function LiveCartPanel({
  refreshKey,
  defaultBudget = null,
  onPreviewOrder,
  onCartUpdated,
  mobileOpen = false,
  onCloseMobile,
}: LiveCartPanelProps) {
  const [cart, setCart] = useState<CartResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [busyDishId, setBusyDishId] = useState<string | null>(null);
  const [clearing, setClearing] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const fetchCart = useCallback(async () => {
    try {
      const data = await getCart();
      setCart(data);
      setError(null);
      onCartUpdated?.(data);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Could not load your cart."
      );
    } finally {
      setLoading(false);
    }
  }, [onCartUpdated]);

  useEffect(() => {
    fetchCart();
  }, [fetchCart, refreshKey]);

  async function handleQuantityChange(dishId: string, nextQty: number) {
    setBusyDishId(dishId);
    setError(null);
    try {
      const res =
        nextQty <= 0
          ? await removeCartItem(dishId)
          : await updateCartItem(dishId, nextQty);
      if (!res.ok) {
        setError(res.message || "Could not update cart item.");
      }
      if (res.cart) {
        setCart(res.cart);
        onCartUpdated?.(res.cart);
      } else {
        await fetchCart();
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to update item.");
    } finally {
      setBusyDishId(null);
    }
  }

  async function handleRemove(dishId: string) {
    setBusyDishId(dishId);
    setError(null);
    try {
      const res = await removeCartItem(dishId);
      if (res.cart) {
        setCart(res.cart);
        onCartUpdated?.(res.cart);
      } else {
        await fetchCart();
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to remove item.");
    } finally {
      setBusyDishId(null);
    }
  }

  async function handleClearCart() {
    setClearing(true);
    setError(null);
    try {
      const res = await clearCart();
      if (res.cart) {
        setCart(res.cart);
        onCartUpdated?.(res.cart);
      } else {
        await fetchCart();
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to clear cart.");
    } finally {
      setClearing(false);
    }
  }

  const itemCount = cart?.item_count ?? 0;
  const isEmpty = !cart || cart.items.length === 0;
  const exceedsHighValue =
    Boolean(cart?.exceeds_high_value_threshold) ||
    (cart !== null && cart.total > 2000);
  const exceedsBudget =
    cart !== null &&
    !isEmpty &&
    (cart.within_default_budget === false ||
      (typeof defaultBudget === "number" &&
        defaultBudget > 0 &&
        cart.total > defaultBudget));

  const panelContent = (
    <div
      className="flex h-full flex-col bg-white"
      data-testid="live-cart-panel"
    >
      {/* Header */}
      <div className="flex items-center justify-between border-b border-[var(--border)] px-4 py-3.5">
        <div className="flex items-center gap-2">
          <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-[var(--brand-soft)] text-[var(--brand)]">
            <ShoppingBag className="h-4 w-4" />
          </div>
          <div>
            <h2 className="text-sm font-semibold text-[var(--ink)]">
              Live Cart
            </h2>
            <p className="text-[11px] text-[var(--ink-muted)]">
              {itemCount === 0
                ? "Empty"
                : `${itemCount} item${itemCount === 1 ? "" : "s"}`}
            </p>
          </div>
        </div>

        <div className="flex items-center gap-1.5">
          {!isEmpty && (
            <button
              type="button"
              onClick={handleClearCart}
              disabled={clearing}
              className="rounded-lg px-2 py-1 text-xs font-medium text-rose-600 transition-colors hover:bg-rose-50 disabled:opacity-50"
            >
              {clearing ? "Clearing…" : "Clear"}
            </button>
          )}
          {onCloseMobile && (
            <button
              type="button"
              onClick={onCloseMobile}
              className="rounded-lg p-1.5 text-[var(--ink-muted)] hover:bg-stone-100 lg:hidden"
              aria-label="Close cart drawer"
            >
              <X className="h-4 w-4" />
            </button>
          )}
        </div>
      </div>

      {/* Body */}
      <div className="flex-1 overflow-y-auto px-4 py-3">
        {loading ? (
          <div className="flex h-40 items-center justify-center text-sm text-[var(--ink-muted)]">
            <Loader2 className="mr-2 h-4 w-4 animate-spin" />
            Syncing cart…
          </div>
        ) : isEmpty ? (
          <div className="flex h-full min-h-[220px] flex-col items-center justify-center text-center">
            <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-[var(--surface-muted)] text-[var(--ink-muted)]">
              <ShoppingBag className="h-5 w-5" />
            </div>
            <p className="mt-3 text-sm font-medium text-[var(--ink)]">
              Your cart is empty
            </p>
            <p className="mt-1 max-w-[200px] text-xs text-[var(--ink-muted)]">
              Ask Genie for a meal or tap a chip — items sync here live.
            </p>
          </div>
        ) : (
          <div className="space-y-3">
            {/* Restaurant info */}
            {cart.restaurant_name && (
              <div className="rounded-xl border border-[var(--border)] bg-[var(--surface-muted)]/60 p-3">
                <div className="flex items-start justify-between gap-2">
                  <div className="flex min-w-0 items-center gap-2">
                    <Store className="h-4 w-4 shrink-0 text-[var(--brand)]" />
                    <span className="truncate text-sm font-semibold text-[var(--ink)]">
                      {cart.restaurant_name}
                    </span>
                  </div>
                  {cart.restaurant_is_open === false && (
                    <span className="shrink-0 rounded-full bg-rose-100 px-2 py-0.5 text-[10px] font-semibold text-rose-700">
                      Closed
                    </span>
                  )}
                </div>
                {typeof cart.eta_minutes === "number" && (
                  <div className="mt-1.5 flex items-center gap-1 text-xs text-[var(--ink-muted)]">
                    <Clock className="h-3.5 w-3.5" />
                    Est. delivery: {cart.eta_minutes} min
                  </div>
                )}
              </div>
            )}

            {/* Safety / budget badges */}
            {exceedsHighValue && (
              <div
                className="flex items-start gap-2 rounded-xl border border-amber-300 bg-amber-50 px-3 py-2 text-xs text-amber-900"
                data-testid="high-value-badge"
              >
                <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0 text-amber-700" />
                <div>
                  <span className="font-semibold">
                    High-value order (&gt; ₹2,000)
                  </span>
                  <p className="mt-0.5 text-[11px] text-amber-800">
                    Genie will require a second explicit &ldquo;yes&rdquo;
                    before placing this order.
                  </p>
                </div>
              </div>
            )}

            {exceedsBudget && (
              <div
                className="flex items-start gap-2 rounded-xl border border-orange-200 bg-orange-50 px-3 py-2 text-xs text-orange-900"
                data-testid="budget-warning-badge"
              >
                <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-orange-700" />
                <div>
                  <span className="font-semibold">Above default budget</span>
                  {defaultBudget ? (
                    <p className="mt-0.5 text-[11px] text-orange-800">
                      Total {formatInr(cart.total)} exceeds your{" "}
                      {formatInr(defaultBudget)} budget.
                    </p>
                  ) : null}
                </div>
              </div>
            )}

            {/* Items list */}
            <div className="divide-y divide-[var(--border)] rounded-xl border border-[var(--border)] bg-white">
              {cart.items.map((item) => {
                const isBusy = busyDishId === item.dish_id;
                return (
                  <div
                    key={item.dish_id}
                    className="flex items-start justify-between gap-2.5 p-3"
                  >
                    <div className="min-w-0 flex-1">
                      <p className="truncate text-sm font-medium text-[var(--ink)]">
                        {item.name}
                      </p>
                      <p className="mt-0.5 text-xs text-[var(--ink-muted)]">
                        {formatInr(item.unit_price)} each
                        {item.jain_friendly ? " · Jain" : ""}
                      </p>

                      <div className="mt-2 flex items-center gap-2">
                        <div className="inline-flex items-center rounded-lg border border-[var(--border)] bg-stone-50">
                          <button
                            type="button"
                            disabled={isBusy}
                            onClick={() =>
                              handleQuantityChange(
                                item.dish_id,
                                item.quantity - 1
                              )
                            }
                            className="p-1.5 text-[var(--ink-muted)] hover:text-[var(--ink)] disabled:opacity-40"
                            aria-label={`Decrease quantity of ${item.name}`}
                          >
                            <Minus className="h-3 w-3" />
                          </button>
                          <span className="min-w-[24px] text-center text-xs font-semibold text-[var(--ink)]">
                            {isBusy ? (
                              <Loader2 className="mx-auto h-3 w-3 animate-spin" />
                            ) : (
                              item.quantity
                            )}
                          </span>
                          <button
                            type="button"
                            disabled={isBusy}
                            onClick={() =>
                              handleQuantityChange(
                                item.dish_id,
                                item.quantity + 1
                              )
                            }
                            className="p-1.5 text-[var(--ink-muted)] hover:text-[var(--ink)] disabled:opacity-40"
                            aria-label={`Increase quantity of ${item.name}`}
                          >
                            <Plus className="h-3 w-3" />
                          </button>
                        </div>

                        <button
                          type="button"
                          disabled={isBusy}
                          onClick={() => handleRemove(item.dish_id)}
                          className="rounded-lg p-1.5 text-stone-400 transition-colors hover:bg-rose-50 hover:text-rose-600 disabled:opacity-40"
                          aria-label={`Remove ${item.name}`}
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </button>
                      </div>
                    </div>

                    <div className="shrink-0 text-right text-sm font-semibold text-[var(--ink)]">
                      {formatInr(item.line_total)}
                    </div>
                  </div>
                );
              })}
            </div>
          </div>
        )}

        {error && (
          <div className="mt-3 rounded-xl border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-700">
            {error}
          </div>
        )}
      </div>

      {/* Footer Totals + Preview Trigger */}
      {!isEmpty && cart && (
        <div className="border-t border-[var(--border)] bg-[var(--bg)]/60 p-4">
          <div className="space-y-1.5 text-xs">
            <div className="flex items-center justify-between text-[var(--ink-muted)]">
              <span>Subtotal</span>
              <span>{formatInr(cart.subtotal)}</span>
            </div>
            <div className="flex items-center justify-between text-[var(--ink-muted)]">
              <span>Delivery fee</span>
              <span className="font-medium text-emerald-700">₹0</span>
            </div>
            <div className="flex items-center justify-between text-[var(--ink-muted)]">
              <span>Tax</span>
              <span>₹0</span>
            </div>
            <div className="flex items-center justify-between border-t border-[var(--border)] pt-2 text-sm font-bold text-[var(--ink)]">
              <span>Total</span>
              <span>{formatInr(cart.total)}</span>
            </div>
          </div>

          <button
            type="button"
            onClick={() => {
              onPreviewOrder();
              onCloseMobile?.();
            }}
            className="btn-primary mt-3 flex w-full items-center justify-center gap-2 px-4 py-2.5 text-sm"
          >
            <Sparkles className="h-4 w-4" />
            Preview Order
          </button>
        </div>
      )}
    </div>
  );

  return (
    <>
      {/* Desktop persistent sidebar */}
      <aside className="hidden h-full w-[340px] shrink-0 flex-col border-l border-[var(--border)] bg-white lg:flex xl:w-[370px]">
        {panelContent}
      </aside>

      {/* Mobile slide-over drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 flex justify-end lg:hidden">
          <div
            className="fixed inset-0 bg-black/40 backdrop-blur-[1px]"
            onClick={onCloseMobile}
            aria-hidden="true"
          />
          <aside className="relative z-10 flex h-full w-full max-w-sm flex-col bg-white shadow-2xl">
            {panelContent}
          </aside>
        </div>
      )}
    </>
  );
}
