"use client";

import { useEffect, useRef, useState } from "react";
import {
  Ban,
  Bike,
  CheckCircle2,
  ChefHat,
  Clock,
  Loader2,
  MapPin,
  PackageCheck,
  ReceiptText,
  Wifi,
  WifiOff,
} from "lucide-react";
import {
  cancelOrder,
  getOrder,
  getOrderStreamUrl,
  type Order,
  type OrderStatusEvent,
} from "@/lib/api";

export interface LiveOrderTrackerProps {
  orderId: string;
  compact?: boolean;
  onStatusChange?: (orderId: string, status: string) => void;
}

const STEPS = [
  { key: "PLACED", label: "Placed", icon: ReceiptText },
  { key: "ACCEPTED", label: "Accepted", icon: CheckCircle2 },
  { key: "PREPARING", label: "Preparing", icon: ChefHat },
  { key: "OUT_FOR_DELIVERY", label: "On the way", icon: Bike },
  { key: "DELIVERED", label: "Delivered", icon: PackageCheck },
] as const;

const TERMINAL_STATUSES = new Set(["DELIVERED", "CANCELLED"]);
const CANCELLABLE_STATUSES = new Set(["PLACED", "ACCEPTED"]);

interface SseOrderEventPayload {
  order_id?: string;
  status: string;
  message?: string;
  created_at?: string;
}

function formatTime(iso?: string): string {
  if (!iso) return "";
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return "";
  return date.toLocaleTimeString([], {
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  });
}

function formatInr(amount: number): string {
  return `₹${Math.round(amount).toLocaleString("en-IN")}`;
}

export function LiveOrderTracker({
  orderId,
  compact = false,
  onStatusChange,
}: LiveOrderTrackerProps) {
  const [order, setOrder] = useState<Order | null>(null);
  const [status, setStatus] = useState<string>("PLACED");
  const [events, setEvents] = useState<OrderStatusEvent[]>([]);
  const [streamState, setStreamState] = useState<
    "connecting" | "live" | "complete" | "disconnected"
  >("connecting");
  const [cancelling, setCancelling] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const onStatusChangeRef = useRef(onStatusChange);
  onStatusChangeRef.current = onStatusChange;

  useEffect(() => {
    let active = true;
    const controller = new AbortController();

    setError(null);
    setStreamState("connecting");

    const upsertEvent = (incoming: SseOrderEventPayload) => {
      if (!active || !incoming.status) return;
      const nextEvent: OrderStatusEvent = {
        status: incoming.status,
        message: incoming.message || `Order is ${incoming.status.replaceAll("_", " ").toLowerCase()}.`,
        created_at: incoming.created_at || new Date().toISOString(),
      };

      setStatus(incoming.status);
      onStatusChangeRef.current?.(orderId, incoming.status);

      setEvents((prev) => {
        const exists = prev.some(
          (ev) =>
            ev.status === nextEvent.status &&
            ev.created_at === nextEvent.created_at
        );
        if (exists) return prev;
        return [...prev, nextEvent];
      });

      if (TERMINAL_STATUSES.has(incoming.status)) {
        setStreamState("complete");
      }
    };

    // 1. Load initial order metadata (address, items, total, ETA)
    getOrder(orderId)
      .then((data) => {
        if (!active) return;
        setOrder(data);
        setStatus(data.status);
        onStatusChangeRef.current?.(orderId, data.status);
        if (Array.isArray(data.status_events) && data.status_events.length > 0) {
          setEvents(data.status_events);
        }
        if (TERMINAL_STATUSES.has(data.status)) {
          setStreamState("complete");
        }
      })
      .catch((err) => {
        if (!active) return;
        setError(
          err instanceof Error ? err.message : "Could not load order details."
        );
      });

    // 2. Open same-origin BFF SSE stream via fetch() + ReadableStream
    async function connectSse() {
      try {
        const response = await fetch(getOrderStreamUrl(orderId), {
          method: "GET",
          credentials: "same-origin",
          cache: "no-store",
          headers: {
            Accept: "text/event-stream",
          },
          signal: controller.signal,
        });

        if (!response.ok || !response.body) {
          if (!active) return;
          setStreamState("disconnected");
          return;
        }

        if (active) {
          setStreamState("live");
        }

        const reader = response.body.getReader();
        const decoder = new TextDecoder();
        let buffer = "";
        let currentEvent = "";
        let dataLines: string[] = [];

        const flushEvent = () => {
          if (dataLines.length === 0) {
            currentEvent = "";
            return;
          }
          const rawData = dataLines.join("\n").trim();
          const eventName = currentEvent;
          currentEvent = "";
          dataLines = [];

          if (!rawData) return;
          if (eventName && eventName !== "order_status" && eventName !== "message") {
            return;
          }

          try {
            const parsed = JSON.parse(rawData) as SseOrderEventPayload;
            if (parsed && typeof parsed.status === "string") {
              upsertEvent(parsed);
            }
          } catch {
            // ignore malformed event chunks
          }
        };

        while (true) {
          const { value, done } = await reader.read();
          if (done) {
            flushEvent();
            break;
          }

          buffer += decoder.decode(value, { stream: true });
          const lines = buffer.split(/\r?\n/);
          buffer = lines.pop() ?? "";

          for (const line of lines) {
            if (line === "") {
              flushEvent();
            } else if (line.startsWith(":")) {
              // keepalive comment
              continue;
            } else if (line.startsWith("event:")) {
              currentEvent = line.slice(6).trim();
            } else if (line.startsWith("data:")) {
              dataLines.push(line.slice(5).trimStart());
            }
          }
        }

        if (active) {
          setStreamState((prev) => (prev === "complete" ? "complete" : "disconnected"));
        }
      } catch (err) {
        if (!active || controller.signal.aborted) return;
        if (err instanceof Error && err.name === "AbortError") return;
        setStreamState("disconnected");
      }
    }

    connectSse();

    return () => {
      active = false;
      controller.abort();
    };
  }, [orderId]);

  async function handleCancel() {
    if (!CANCELLABLE_STATUSES.has(status) || cancelling) return;
    setCancelling(true);
    setError(null);
    try {
      const res = await cancelOrder(orderId);
      if (!res.ok) {
        setError(res.message || "Unable to cancel order.");
      } else if (res.order) {
        setOrder(res.order);
        setStatus(res.order.status);
        setEvents(res.order.status_events);
        setStreamState("complete");
        onStatusChangeRef.current?.(orderId, res.order.status);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to cancel order.");
    } finally {
      setCancelling(false);
    }
  }

  const isCancelled = status === "CANCELLED";
  const isDelivered = status === "DELIVERED";
  const canCancel = CANCELLABLE_STATUSES.has(status);
  const currentStepIndex = Math.max(
    0,
    STEPS.findIndex((s) => s.key === status)
  );
  const progressPercent = isCancelled
    ? 0
    : Math.round((currentStepIndex / (STEPS.length - 1)) * 100);

  return (
    <div
      className={`rounded-2xl border bg-white shadow-sm ${
        isCancelled
          ? "border-rose-200"
          : isDelivered
            ? "border-emerald-200"
            : "border-[var(--border)]"
      } ${compact ? "p-3.5" : "p-4"}`}
      data-testid="live-order-tracker"
      data-order-id={orderId}
      data-order-status={status}
    >
      {/* Header */}
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <span className="font-mono text-xs font-semibold text-[var(--ink)]">
              {orderId}
            </span>
            <span
              className={`rounded-full px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wide ${
                isCancelled
                  ? "bg-rose-100 text-rose-700"
                  : isDelivered
                    ? "bg-emerald-100 text-emerald-700"
                    : "bg-[var(--brand-soft)] text-[var(--brand)]"
              }`}
            >
              {status.replaceAll("_", " ")}
            </span>
          </div>
          {order && (
            <p className="mt-0.5 truncate text-xs text-[var(--ink-muted)]">
              {order.restaurant_name} · {formatInr(order.total)}
            </p>
          )}
        </div>

        <div className="flex items-center gap-1.5 text-[11px]">
          {streamState === "live" && (
            <span className="inline-flex items-center gap-1 rounded-full bg-emerald-50 px-2 py-0.5 font-medium text-emerald-700">
              <Wifi className="h-3 w-3" />
              Live
            </span>
          )}
          {streamState === "connecting" && (
            <span className="inline-flex items-center gap-1 rounded-full bg-stone-100 px-2 py-0.5 text-stone-600">
              <Loader2 className="h-3 w-3 animate-spin" />
              Connecting
            </span>
          )}
          {streamState === "disconnected" && !TERMINAL_STATUSES.has(status) && (
            <span className="inline-flex items-center gap-1 rounded-full bg-amber-50 px-2 py-0.5 text-amber-700">
              <WifiOff className="h-3 w-3" />
              Offline
            </span>
          )}
          {order && !isCancelled && !isDelivered && (
            <span className="inline-flex items-center gap-1 rounded-full bg-stone-100 px-2 py-0.5 text-stone-700">
              <Clock className="h-3 w-3" />
              {order.eta_minutes} min
            </span>
          )}
        </div>
      </div>

      {/* Progress bar or Cancelled banner */}
      {isCancelled ? (
        <div className="mt-3 flex items-center gap-2 rounded-xl border border-rose-200 bg-rose-50 px-3 py-2 text-xs font-medium text-rose-700">
          <Ban className="h-4 w-4 shrink-0" />
          This order has been cancelled.
        </div>
      ) : (
        <div className="mt-4">
          <div className="relative h-1.5 w-full overflow-hidden rounded-full bg-stone-100">
            <div
              className={`h-full rounded-full transition-all duration-700 ease-out ${
                isDelivered ? "bg-emerald-600" : "bg-[var(--brand)]"
              }`}
              style={{ width: `${progressPercent}%` }}
            />
          </div>

          <div className="mt-2.5 grid grid-cols-5 gap-1">
            {STEPS.map((step, index) => {
              const Icon = step.icon;
              const completed = index < currentStepIndex || isDelivered;
              const active = index === currentStepIndex && !isDelivered;
              return (
                <div
                  key={step.key}
                  className="flex flex-col items-center text-center"
                >
                  <div
                    className={`flex h-7 w-7 items-center justify-center rounded-full border transition-all duration-500 ${
                      completed
                        ? "border-emerald-600 bg-emerald-600 text-white"
                        : active
                          ? "border-[var(--brand)] bg-[var(--brand-soft)] text-[var(--brand)] ring-2 ring-orange-200"
                          : "border-[var(--border)] bg-stone-50 text-stone-400"
                    }`}
                  >
                    <Icon className="h-3.5 w-3.5" />
                  </div>
                  <span
                    className={`mt-1 text-[10px] leading-tight ${
                      completed || active
                        ? "font-semibold text-[var(--ink)]"
                        : "text-stone-400"
                    }`}
                  >
                    {step.label}
                  </span>
                </div>
              );
            })}
          </div>
        </div>
      )}

      {/* Delivery address */}
      {order && !compact && (
        <div className="mt-3 flex items-start gap-1.5 rounded-lg bg-stone-50 px-2.5 py-2 text-[11px] text-[var(--ink-muted)]">
          <MapPin className="mt-0.5 h-3.5 w-3.5 shrink-0 text-[var(--brand)]" />
          <span className="line-clamp-2">{order.delivery_address}</span>
        </div>
      )}

      {/* Event timeline */}
      {events.length > 0 && (
        <div className="mt-3 space-y-1.5 border-t border-[var(--border)] pt-2.5">
          {(compact ? events.slice(-2) : events).map((ev, idx) => (
            <div
              key={`${ev.status}-${ev.created_at}-${idx}`}
              className="flex items-start justify-between gap-2 text-[11px]"
            >
              <span className="text-[var(--ink)]">
                <span className="font-semibold">
                  {ev.status.replaceAll("_", " ")}
                </span>
                {ev.message ? ` — ${ev.message}` : ""}
              </span>
              <span className="shrink-0 font-mono text-[10px] text-[var(--ink-muted)]">
                {formatTime(ev.created_at)}
              </span>
            </div>
          ))}
        </div>
      )}

      {error && (
        <div className="mt-2.5 rounded-lg border border-rose-200 bg-rose-50 px-2.5 py-1.5 text-[11px] text-rose-700">
          {error}
        </div>
      )}

      {/* Cancel button (strictly enabled only while PLACED / ACCEPTED) */}
      {!TERMINAL_STATUSES.has(status) && (
        <div className="mt-3 flex items-center justify-between gap-2 border-t border-[var(--border)] pt-2.5">
          <span className="text-[10px] text-[var(--ink-muted)]">
            {canCancel
              ? "Cancel available until preparation starts."
              : "Preparation started — cancellation disabled."}
          </span>
          <button
            type="button"
            onClick={handleCancel}
            disabled={!canCancel || cancelling}
            className="inline-flex items-center gap-1 rounded-lg border border-rose-200 bg-white px-2.5 py-1 text-xs font-medium text-rose-700 transition-colors hover:bg-rose-50 disabled:cursor-not-allowed disabled:border-stone-200 disabled:bg-stone-50 disabled:text-stone-400"
          >
            {cancelling ? (
              <>
                <Loader2 className="h-3 w-3 animate-spin" />
                Cancelling…
              </>
            ) : (
              "Cancel Order"
            )}
          </button>
        </div>
      )}
    </div>
  );
}
