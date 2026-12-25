"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import {
  ClipboardList,
  Loader2,
  MapPin,
  ShieldAlert,
  ShoppingBag,
  Wallet,
  X,
} from "lucide-react";
import { Navbar } from "@/components/Navbar";
import { ChatPane, type QueuedPrompt } from "@/components/ChatPane";
import { LiveCartPanel } from "@/components/LiveCartPanel";
import { LiveOrderTracker } from "@/components/LiveOrderTracker";
import {
  getMe,
  listOrders,
  type CartResponse,
  type DietType,
  type Order,
  type User,
} from "@/lib/api";

const DIET_LABELS: Record<DietType, { label: string; className: string }> = {
  jain: {
    label: "Jain",
    className: "border-emerald-200 bg-emerald-50 text-emerald-700",
  },
  veg: {
    label: "Veg",
    className: "border-green-200 bg-green-50 text-green-700",
  },
  eggetarian: {
    label: "Eggetarian",
    className: "border-amber-200 bg-amber-50 text-amber-700",
  },
  nonveg: {
    label: "Non-Veg",
    className: "border-rose-200 bg-rose-50 text-rose-700",
  },
};

const TERMINAL_STATUSES = new Set(["DELIVERED", "CANCELLED"]);

export default function GenieWorkspacePage() {
  const router = useRouter();
  const [user, setUser] = useState<User | null>(null);
  const [checkingAuth, setCheckingAuth] = useState(true);

  const [cartRefreshKey, setCartRefreshKey] = useState(0);
  const [preferencesRefreshKey, setPreferencesRefreshKey] = useState(0);
  const [cartCount, setCartCount] = useState(0);

  const [mobileCartOpen, setMobileCartOpen] = useState(false);
  const [ordersDrawerOpen, setOrdersDrawerOpen] = useState(false);

  const [orders, setOrders] = useState<Order[]>([]);
  const [loadingOrders, setLoadingOrders] = useState(false);
  const [trackedOrderIds, setTrackedOrderIds] = useState<string[]>([]);

  const promptSeqRef = useRef(0);
  const [queuedPrompt, setQueuedPrompt] = useState<QueuedPrompt | null>(null);

  const loadOrders = useCallback(async () => {
    setLoadingOrders(true);
    try {
      const res = await listOrders(15);
      setOrders(res.orders);
      setTrackedOrderIds((prev) => {
        const merged = new Set(prev);
        for (const o of res.orders) {
          merged.add(o.order_id);
        }
        return Array.from(merged);
      });
    } catch {
      // ignore transient error
    } finally {
      setLoadingOrders(false);
    }
  }, []);

  useEffect(() => {
    let cancelled = false;
    getMe()
      .then((me) => {
        if (cancelled) return;
        setUser(me);
        setCheckingAuth(false);
        loadOrders();
      })
      .catch(() => {
        if (cancelled) return;
        router.replace("/login");
      });

    return () => {
      cancelled = true;
    };
  }, [router, loadOrders]);

  const handleCartMutated = useCallback(() => {
    setCartRefreshKey((k) => k + 1);
  }, []);

  const handleCartUpdated = useCallback((cart: CartResponse) => {
    setCartCount(cart.item_count);
  }, []);

  const handleOrderPlaced = useCallback(
    (orderId: string) => {
      setCartRefreshKey((k) => k + 1);
      setPreferencesRefreshKey((k) => k + 1);
      setTrackedOrderIds((prev) =>
        prev.includes(orderId) ? prev : [orderId, ...prev]
      );
      loadOrders();
    },
    [loadOrders]
  );

  const handleOrderStatusChange = useCallback(
    (orderId: string, status: string) => {
      setOrders((prev) =>
        prev.map((o) => (o.order_id === orderId ? { ...o, status } : o))
      );
    },
    []
  );

  const handlePreviewOrder = useCallback(() => {
    promptSeqRef.current += 1;
    setQueuedPrompt({
      id: promptSeqRef.current,
      text: "Preview my order",
    });
  }, []);

  const handleQueuedPromptConsumed = useCallback(() => {
    setQueuedPrompt(null);
  }, []);

  if (checkingAuth || !user) {
    return (
      <div className="flex min-h-screen flex-col items-center justify-center bg-[var(--bg)] text-sm text-[var(--ink-muted)]">
        <Loader2 className="mb-3 h-6 w-6 animate-spin text-[var(--brand)]" />
        Loading your Genie workspace…
      </div>
    );
  }

  const dietMeta = DIET_LABELS[user.diet];
  const activeOrdersCount = orders.filter(
    (o) => !TERMINAL_STATUSES.has(o.status)
  ).length;

  return (
    <div className="flex h-screen flex-col overflow-hidden bg-[var(--bg)]">
      <Navbar user={user} />

      {/* Workspace summary strip */}
      <div className="shrink-0 border-b border-[var(--border)] bg-white px-4 py-2 sm:px-6">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex min-w-0 flex-wrap items-center gap-1.5 text-xs">
            <span className="inline-flex items-center gap-1 rounded-full border border-[var(--border)] bg-[var(--surface-muted)] px-2.5 py-0.5 font-medium text-[var(--ink)]">
              <MapPin className="h-3 w-3 text-[var(--brand)]" />
              {user.city}
            </span>

            <span
              className={`rounded-full border px-2.5 py-0.5 font-semibold ${dietMeta.className}`}
            >
              {dietMeta.label}
            </span>

            {user.allergens.length > 0 && (
              <span className="inline-flex items-center gap-1 rounded-full border border-amber-200 bg-amber-50 px-2.5 py-0.5 font-medium text-amber-800">
                <ShieldAlert className="h-3 w-3" />
                No {user.allergens.join(", ")}
              </span>
            )}

            {typeof user.default_budget === "number" &&
              user.default_budget > 0 && (
                <span className="hidden items-center gap-1 rounded-full border border-[var(--border)] bg-white px-2.5 py-0.5 text-[var(--ink-muted)] sm:inline-flex">
                  <Wallet className="h-3 w-3" />
                  Budget ₹{Math.round(user.default_budget).toLocaleString("en-IN")}
                </span>
              )}
          </div>

          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => {
                setOrdersDrawerOpen(true);
                loadOrders();
              }}
              className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--border)] bg-white px-2.5 py-1.5 text-xs font-medium text-[var(--ink)] transition-colors hover:bg-stone-50"
            >
              <ClipboardList className="h-3.5 w-3.5 text-[var(--brand)]" />
              <span>Orders</span>
              {activeOrdersCount > 0 && (
                <span className="inline-flex h-4 min-w-[16px] items-center justify-center rounded-full bg-[var(--brand)] px-1 text-[10px] font-bold text-white">
                  {activeOrdersCount}
                </span>
              )}
            </button>

            <button
              type="button"
              onClick={() => setMobileCartOpen(true)}
              className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--border)] bg-white px-2.5 py-1.5 text-xs font-medium text-[var(--ink)] transition-colors hover:bg-stone-50 lg:hidden"
            >
              <ShoppingBag className="h-3.5 w-3.5 text-[var(--brand)]" />
              <span>Cart</span>
              {cartCount > 0 && (
                <span className="inline-flex h-4 min-w-[16px] items-center justify-center rounded-full bg-[var(--brand)] px-1 text-[10px] font-bold text-white">
                  {cartCount}
                </span>
              )}
            </button>
          </div>
        </div>
      </div>

      {/* Main Split-Pane Workspace */}
      <div className="flex min-h-0 flex-1 overflow-hidden">
        <main className="flex min-w-0 flex-1 flex-col overflow-hidden">
          <ChatPane
            userId={user.id}
            userName={user.full_name}
            userCity={user.city}
            userDiet={dietMeta.label}
            preferencesRefreshKey={preferencesRefreshKey}
            queuedPrompt={queuedPrompt}
            onQueuedPromptConsumed={handleQueuedPromptConsumed}
            onCartMutated={handleCartMutated}
            onOrderPlaced={handleOrderPlaced}
          />
        </main>

        <LiveCartPanel
          refreshKey={cartRefreshKey}
          defaultBudget={user.default_budget}
          onPreviewOrder={handlePreviewOrder}
          onCartUpdated={handleCartUpdated}
          mobileOpen={mobileCartOpen}
          onCloseMobile={() => setMobileCartOpen(false)}
        />
      </div>

      {/* Active Orders Slide-Over Drawer (G3) */}
      {ordersDrawerOpen && (
        <div className="fixed inset-0 z-50 flex justify-end">
          <div
            className="fixed inset-0 bg-black/40 backdrop-blur-[1px]"
            onClick={() => setOrdersDrawerOpen(false)}
            aria-hidden="true"
          />
          <aside
            className="relative z-10 flex h-full w-full max-w-md flex-col bg-[var(--bg)] shadow-2xl"
            data-testid="active-orders-drawer"
          >
            <div className="flex items-center justify-between border-b border-[var(--border)] bg-white px-4 py-3.5">
              <div className="flex items-center gap-2">
                <ClipboardList className="h-4 w-4 text-[var(--brand)]" />
                <h2 className="text-sm font-semibold text-[var(--ink)]">
                  Active &amp; Recent Orders
                </h2>
              </div>
              <button
                type="button"
                onClick={() => setOrdersDrawerOpen(false)}
                className="rounded-lg p-1.5 text-[var(--ink-muted)] hover:bg-stone-100"
                aria-label="Close orders drawer"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            <div className="flex-1 space-y-3 overflow-y-auto p-4">
              {loadingOrders && trackedOrderIds.length === 0 ? (
                <div className="flex h-36 items-center justify-center text-sm text-[var(--ink-muted)]">
                  <Loader2 className="mr-2 h-4 w-4 animate-spin" />
                  Loading orders…
                </div>
              ) : trackedOrderIds.length === 0 ? (
                <div className="flex h-48 flex-col items-center justify-center rounded-2xl border border-dashed border-[var(--border)] bg-white text-center">
                  <ClipboardList className="h-6 w-6 text-stone-400" />
                  <p className="mt-2 text-sm font-medium text-[var(--ink)]">
                    No orders yet
                  </p>
                  <p className="mt-1 max-w-[220px] text-xs text-[var(--ink-muted)]">
                    When you place an order, live step-by-step tracking appears
                    here and in chat.
                  </p>
                </div>
              ) : (
                trackedOrderIds.map((orderId) => (
                  <LiveOrderTracker
                    key={orderId}
                    orderId={orderId}
                    onStatusChange={handleOrderStatusChange}
                  />
                ))
              )}
            </div>
          </aside>
        </div>
      )}
    </div>
  );
}
