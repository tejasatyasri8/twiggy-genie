"use client";

import { useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  Clock,
  Loader2,
  ShieldAlert,
  Wrench,
} from "lucide-react";

export type ToolCallState =
  | "input-streaming"
  | "input-available"
  | "output-available"
  | "output-error";

export interface ToolCallTraceProps {
  toolName: string;
  toolCallId?: string;
  state: ToolCallState;
  args?: unknown;
  output?: unknown;
  errorText?: string;
  durationMs?: number;
  defaultExpanded?: boolean;
}

const ERROR_CODE_LABELS: Record<string, string> = {
  ALLERGEN_VIOLATION: "Allergen violation",
  DIET_VIOLATION: "Diet violation",
  RESTAURANT_CLOSED: "Restaurant closed",
  CART_CONFLICT: "Cart conflict",
  HIGH_VALUE_CONFIRMATION_REQUIRED: "High-value confirm required",
  CONFIRMATION_EXPIRED: "Confirmation expired",
  CONFIRMATION_INVALID: "Invalid confirmation",
  CART_CHANGED: "Cart changed",
  EMPTY_CART: "Empty cart",
  NOT_FOUND: "Not found",
  CANNOT_CANCEL: "Cannot cancel",
};

const TOOL_DISPLAY_NAMES: Record<string, string> = {
  search_restaurants: "Searching restaurants",
  get_menu: "Checking the menu",
  add_to_cart: "Adding to cart",
  update_cart_item: "Updating cart",
  remove_from_cart: "Removing from cart",
  clear_cart: "Clearing cart",
  view_cart: "Checking your cart",
  preview_order: "Preparing order summary",
  place_order: "Placing your order",
  track_order: "Tracking your order",
  cancel_order: "Cancelling order",
};

function getFriendlySummary(
  toolName: string,
  payload: Record<string, unknown> | null,
  isRunning: boolean,
  isFailure: boolean
): string {
  if (isRunning) {
    return TOOL_DISPLAY_NAMES[toolName] ?? "Working on it…";
  }
  if (isFailure) {
    const code = payload && typeof payload.error_code === "string" ? payload.error_code : null;
    if (code === "CART_CONFLICT") {
      const rest =
        payload && typeof payload.conflict_restaurant_name === "string"
          ? payload.conflict_restaurant_name
          : null;
      return rest
        ? `Cart already has items from ${rest}`
        : "Cart already has items from another restaurant";
    }
    const msg = payload && typeof payload.message === "string" ? payload.message : null;
    if (msg) return msg.replace(/\s*Pass\s+[a-z_]+=[a-z_]+\s+to\s+[^.]+\.?/gi, "").trim();
    if (code && ERROR_CODE_LABELS[code]) return ERROR_CODE_LABELS[code];
    return "Blocked for your safety";
  }
  if (toolName === "search_restaurants") {
    const count = payload && typeof payload.count === "number" ? payload.count : null;
    return count !== null ? `Found ${count} safe place${count === 1 ? "" : "s"}` : "Found matching places";
  }
  if (toolName === "get_menu") {
    const name = payload && typeof payload.name === "string" ? payload.name : null;
    return name ? `Checked ${name} menu` : "Checked menu";
  }
  if (toolName === "add_to_cart") {
    const items = payload && Array.isArray(payload.items) ? payload.items : [];
    const last = items[items.length - 1] as Record<string, unknown> | undefined;
    const dishName = last && typeof last.name === "string" ? last.name : null;
    return dishName ? `Added ${dishName} to cart` : "Added to cart";
  }
  if (toolName === "preview_order") {
    const total = payload && typeof payload.total === "number" ? payload.total : null;
    return total !== null ? `Order summary ready · ₹${total}` : "Order summary ready";
  }
  if (toolName === "place_order") {
    const orderId = payload && typeof payload.order_id === "string" ? payload.order_id : null;
    return orderId ? `Order placed · ${orderId}` : "Order placed!";
  }
  if (toolName === "clear_cart") return "Cleared your cart";
  if (toolName === "update_cart_item") return "Updated your cart";
  if (toolName === "cancel_order") return "Order cancelled";
  return TOOL_DISPLAY_NAMES[toolName] ?? toolName;
}

export function unwrapToolPayload(raw: unknown): Record<string, unknown> | null {
  if (!raw || typeof raw !== "object") return null;
  const obj = raw as Record<string, unknown>;

  if (obj.structuredContent && typeof obj.structuredContent === "object") {
    return obj.structuredContent as Record<string, unknown>;
  }

  if (Array.isArray(obj.content)) {
    for (const part of obj.content) {
      if (
        part &&
        typeof part === "object" &&
        (part as Record<string, unknown>).type === "text" &&
        typeof (part as Record<string, unknown>).text === "string"
      ) {
        try {
          const parsed = JSON.parse(
            (part as Record<string, unknown>).text as string
          );
          if (parsed && typeof parsed === "object") {
            return parsed as Record<string, unknown>;
          }
        } catch {
          // leave unparsed
        }
      }
    }
  }

  return obj;
}

function safePrettyJson(value: unknown): string {
  if (value === undefined) return "null";
  if (typeof value === "string") return value;
  try {
    return JSON.stringify(value, null, 2);
  } catch {
    return String(value);
  }
}

export function ToolCallTrace({
  toolName,
  state,
  args,
  output,
  errorText,
  durationMs,
  defaultExpanded = false,
}: ToolCallTraceProps) {
  const [expanded, setExpanded] = useState(defaultExpanded);
  const [showRawJson, setShowRawJson] = useState(false);

  const isRunning = state === "input-streaming" || state === "input-available";
  const payload = unwrapToolPayload(output);
  const rawObj =
    output && typeof output === "object"
      ? (output as Record<string, unknown>)
      : null;

  const isExplicitFailure =
    state === "output-error" ||
    Boolean(errorText) ||
    rawObj?.isError === true ||
    payload?.ok === false;

  const errorCode =
    payload && typeof payload.error_code === "string" && payload.error_code
      ? payload.error_code
      : null;

  const friendlySummary = getFriendlySummary(
    toolName,
    payload,
    isRunning,
    isExplicitFailure
  );

  const effectiveDuration =
    typeof durationMs === "number"
      ? durationMs
      : payload && typeof payload.duration_ms === "number"
        ? payload.duration_ms
        : undefined;

  const badge = isRunning ? (
    <span className="inline-flex items-center gap-1 rounded-full border border-amber-200 bg-amber-50 px-2 py-0.5 text-[11px] font-medium text-amber-800">
      <Loader2 className="h-3 w-3 animate-spin" />
      Running…
    </span>
  ) : isExplicitFailure ? (
    <span className="inline-flex items-center gap-1 rounded-full border border-rose-200 bg-rose-50 px-2 py-0.5 text-[11px] font-semibold text-rose-700">
      <ShieldAlert className="h-3 w-3" />
      Blocked
    </span>
  ) : (
    <span className="inline-flex items-center gap-1 rounded-full border border-emerald-200 bg-emerald-50 px-2 py-0.5 text-[11px] font-medium text-emerald-700">
      <CheckCircle2 className="h-3 w-3" />
      Done
    </span>
  );

  const containerTone = isExplicitFailure
    ? "border-rose-200 bg-rose-50/40"
    : isRunning
      ? "border-amber-200/80 bg-amber-50/30"
      : "border-[var(--border)] bg-stone-50/70";

  return (
    <div
      className={`rounded-xl border text-xs transition-colors ${containerTone}`}
      data-testid="tool-call-trace"
      data-tool-name={toolName}
      data-tool-status={
        isRunning ? "running" : isExplicitFailure ? "blocked" : "ok"
      }
    >
      <button
        type="button"
        onClick={() => setExpanded((prev) => !prev)}
        className="flex w-full flex-wrap items-center justify-between gap-2 px-3 py-2 text-left hover:bg-black/[0.02]"
        aria-expanded={expanded}
      >
        <div className="flex min-w-0 items-center gap-2">
          {expanded ? (
            <ChevronDown className="h-3.5 w-3.5 shrink-0 text-[var(--ink-muted)]" />
          ) : (
            <ChevronRight className="h-3.5 w-3.5 shrink-0 text-[var(--ink-muted)]" />
          )}
          <Wrench className="h-3.5 w-3.5 shrink-0 text-[var(--ink-muted)]" />
          <span className="truncate font-medium text-[var(--ink)]">
            {friendlySummary}
          </span>
        </div>

        <div className="flex flex-wrap items-center gap-1.5">
          {errorCode && (
            <span className="inline-flex items-center gap-1 rounded-full border border-rose-300 bg-white px-2 py-0.5 text-[10px] font-medium text-rose-700">
              <AlertTriangle className="h-2.5 w-2.5" />
              {ERROR_CODE_LABELS[errorCode] ?? errorCode}
            </span>
          )}
          {effectiveDuration !== undefined && (
            <span className="inline-flex items-center gap-1 text-[10px] text-[var(--ink-muted)]">
              <Clock className="h-2.5 w-2.5" />
              {effectiveDuration < 1000
                ? `${Math.round(effectiveDuration)}ms`
                : `${(effectiveDuration / 1000).toFixed(1)}s`}
            </span>
          )}
          {badge}
        </div>
      </button>

      {expanded && (
        <div className="space-y-2 border-t border-[var(--border)] bg-white/80 px-3 py-2.5 rounded-b-xl">
          <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-[var(--ink-muted)]">
            <span>
              Action: <strong className="text-[var(--ink)]">{TOOL_DISPLAY_NAMES[toolName] ?? toolName}</strong>
            </span>
            <button
              type="button"
              onClick={() => setShowRawJson((prev) => !prev)}
              className="font-medium text-[var(--brand)] hover:underline"
            >
              {showRawJson ? "Hide technical details" : "Show technical details"}
            </button>
          </div>

          {errorText && (
            <p className="rounded-lg border border-rose-200 bg-rose-50 px-2.5 py-1.5 text-[11px] text-rose-800">
              {errorText}
            </p>
          )}

          {showRawJson && (
            <div className="space-y-2 pt-1">
              <div className="font-mono text-[10px] text-stone-500">
                Tool: {toolName}
              </div>
              {args !== undefined && (
                <div>
                  <div className="mb-1 text-[10px] font-semibold uppercase tracking-wide text-[var(--ink-muted)]">
                    Arguments
                  </div>
                  <pre className="max-h-40 overflow-auto rounded-lg border border-[var(--border)] bg-stone-950 p-2 font-mono text-[11px] leading-relaxed text-stone-100">
                    {safePrettyJson(args)}
                  </pre>
                </div>
              )}

              {output !== undefined && (
                <div>
                  <div className="mb-1 text-[10px] font-semibold uppercase tracking-wide text-[var(--ink-muted)]">
                    Output Preview
                  </div>
                  <pre className="max-h-56 overflow-auto rounded-lg border border-[var(--border)] bg-stone-950 p-2 font-mono text-[11px] leading-relaxed text-emerald-200">
                    {safePrettyJson(payload ?? output)}
                  </pre>
                </div>
              )}
            </div>
          )}

          {isRunning && output === undefined && !errorText && (
            <div className="text-[11px] italic text-[var(--ink-muted)]">
              Waiting for response…
            </div>
          )}
        </div>
      )}
    </div>
  );
}
