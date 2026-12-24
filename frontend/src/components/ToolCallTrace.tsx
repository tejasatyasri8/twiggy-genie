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
  search_restaurants: "Search restaurants",
  get_menu: "Get menu",
  add_to_cart: "Add to cart",
  update_cart_item: "Update cart item",
  remove_from_cart: "Remove from cart",
  clear_cart: "Clear cart",
  view_cart: "View cart",
  preview_order: "Preview order",
  place_order: "Place order",
  track_order: "Track order",
  cancel_order: "Cancel order",
};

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

  const displayTitle = TOOL_DISPLAY_NAMES[toolName] ?? toolName;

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
      Blocked by Guardrail
    </span>
  ) : (
    <span className="inline-flex items-center gap-1 rounded-full border border-emerald-200 bg-emerald-50 px-2 py-0.5 text-[11px] font-medium text-emerald-700">
      <CheckCircle2 className="h-3 w-3" />
      OK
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
            {displayTitle}
          </span>
          <span className="hidden rounded bg-stone-200/70 px-1.5 py-0.5 font-mono text-[10px] text-stone-600 sm:inline">
            {toolName}
          </span>
        </div>

        <div className="flex flex-wrap items-center gap-1.5">
          {errorCode && (
            <span className="inline-flex items-center gap-1 rounded-full border border-rose-300 bg-white px-2 py-0.5 font-mono text-[10px] font-semibold text-rose-700">
              <AlertTriangle className="h-2.5 w-2.5" />
              {ERROR_CODE_LABELS[errorCode] ? errorCode : errorCode}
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
        <div className="space-y-2.5 border-t border-[var(--border)] bg-white/80 px-3 py-2.5 rounded-b-xl">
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

          {errorText && (
            <div>
              <div className="mb-1 text-[10px] font-semibold uppercase tracking-wide text-rose-700">
                Error
              </div>
              <pre className="max-h-40 overflow-auto rounded-lg border border-rose-200 bg-rose-50 p-2 font-mono text-[11px] leading-relaxed text-rose-900">
                {errorText}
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

          {isRunning && output === undefined && !errorText && (
            <div className="text-[11px] italic text-[var(--ink-muted)]">
              Waiting for tool response…
            </div>
          )}
        </div>
      )}
    </div>
  );
}
