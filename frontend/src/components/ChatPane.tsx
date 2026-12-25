"use client";

import { useEffect, useMemo, useRef, useState, type FormEvent } from "react";
import { useChat } from "@ai-sdk/react";
import { DefaultChatTransport, type UIMessage } from "ai";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import {
  AlertCircle,
  ArrowUp,
  Bot,
  Loader2,
  Mic,
  MicOff,
  RefreshCw,
  RotateCcw,
  ShieldCheck,
  Sparkles,
  Square,
  User as UserIcon,
} from "lucide-react";
import {
  ToolCallTrace,
  unwrapToolPayload,
  type ToolCallState,
} from "@/components/ToolCallTrace";
import { LiveOrderTracker } from "@/components/LiveOrderTracker";
import { UsualChips } from "@/components/UsualChips";

export interface QueuedPrompt {
  id: number;
  text: string;
}

export interface ChatPaneProps {
  userId?: string;
  userName?: string;
  userCity?: string;
  userDiet?: string;
  preferencesRefreshKey?: number;
  queuedPrompt?: QueuedPrompt | null;
  onQueuedPromptConsumed?: () => void;
  onCartMutated: () => void;
  onOrderPlaced: (orderId: string) => void;
}

const MUTATING_CART_TOOLS = new Set([
  "add_to_cart",
  "update_cart_item",
  "remove_from_cart",
  "clear_cart",
  "place_order",
]);

interface NormalizedToolPart {
  toolCallId: string;
  toolName: string;
  state: ToolCallState;
  args: unknown;
  output: unknown;
  errorText?: string;
}

function normalizeToolPart(part: Record<string, unknown>): NormalizedToolPart | null {
  const rawType = typeof part.type === "string" ? part.type : "";
  let toolName = "";

  if (rawType === "dynamic-tool") {
    toolName = typeof part.toolName === "string" ? part.toolName : "tool";
  } else if (rawType.startsWith("tool-")) {
    toolName = rawType.slice(5);
  } else {
    return null;
  }

  const rawState = typeof part.state === "string" ? part.state : "output-available";
  let state: ToolCallState = "output-available";
  if (rawState === "input-streaming" || rawState === "partial-call") {
    state = "input-streaming";
  } else if (rawState === "input-available" || rawState === "call") {
    state = "input-available";
  } else if (rawState === "output-error" || rawState === "error") {
    state = "output-error";
  }

  return {
    toolCallId:
      typeof part.toolCallId === "string"
        ? part.toolCallId
        : `${toolName}-${Math.random().toString(36).slice(2)}`,
    toolName,
    state,
    args: part.input !== undefined ? part.input : part.args,
    output: part.output !== undefined ? part.output : part.result,
    errorText: typeof part.errorText === "string" ? part.errorText : undefined,
  };
}

function extractPlacedOrderId(output: unknown): string | null {
  const payload = unwrapToolPayload(output);
  if (!payload || payload.ok !== true) return null;

  if (typeof payload.order_id === "string" && payload.order_id) {
    return payload.order_id;
  }

  const nestedOrder = payload.order;
  if (nestedOrder && typeof nestedOrder === "object") {
    const nestedId = (nestedOrder as Record<string, unknown>).order_id;
    if (typeof nestedId === "string" && nestedId) {
      return nestedId;
    }
  }

  return null;
}

function isSafeHref(href?: string): boolean {
  if (!href) return false;
  try {
    const parsed = new URL(href, "https://example.com");
    return (
      parsed.protocol === "http:" ||
      parsed.protocol === "https:" ||
      parsed.protocol === "mailto:"
    );
  } catch {
    return false;
  }
}

function SafeMarkdown({ content }: { content: string }) {
  return (
    <div className="space-y-2 text-sm leading-relaxed text-[var(--ink)]">
      {/*
        Security: NO rehype-raw plugin is used. Raw HTML tags (<script>, <img onerror=...>)
        are never parsed into DOM nodes and are rendered safely escaped as inert text.
      */}
      <ReactMarkdown
        remarkPlugins={[remarkGfm]}
        skipHtml={false}
        components={{
          p: ({ children }) => <p className="whitespace-pre-wrap">{children}</p>,
          ul: ({ children }) => (
            <ul className="list-disc space-y-1 pl-5">{children}</ul>
          ),
          ol: ({ children }) => (
            <ol className="list-decimal space-y-1 pl-5">{children}</ol>
          ),
          li: ({ children }) => <li className="leading-relaxed">{children}</li>,
          strong: ({ children }) => (
            <strong className="font-semibold text-[var(--ink)]">{children}</strong>
          ),
          em: ({ children }) => <em className="italic">{children}</em>,
          h1: ({ children }) => (
            <h3 className="text-base font-bold text-[var(--ink)]">{children}</h3>
          ),
          h2: ({ children }) => (
            <h4 className="text-sm font-bold text-[var(--ink)]">{children}</h4>
          ),
          h3: ({ children }) => (
            <h5 className="text-sm font-semibold text-[var(--ink)]">{children}</h5>
          ),
          blockquote: ({ children }) => (
            <blockquote className="border-l-2 border-[var(--brand)]/40 pl-3 text-[var(--ink-muted)] italic">
              {children}
            </blockquote>
          ),
          code: ({ className, children }) => {
            const isBlock = Boolean(className?.includes("language-"));
            if (isBlock) {
              return (
                <code className="block overflow-x-auto rounded-lg bg-stone-950 p-3 font-mono text-xs text-stone-100">
                  {children}
                </code>
              );
            }
            return (
              <code className="rounded bg-stone-100 px-1.5 py-0.5 font-mono text-[12px] text-[var(--ink)]">
                {children}
              </code>
            );
          },
          pre: ({ children }) => <pre className="my-2">{children}</pre>,
          table: ({ children }) => (
            <div className="my-2 overflow-x-auto rounded-lg border border-[var(--border)]">
              <table className="w-full border-collapse text-xs">{children}</table>
            </div>
          ),
          thead: ({ children }) => (
            <thead className="bg-[var(--surface-muted)] text-left font-semibold">
              {children}
            </thead>
          ),
          th: ({ children }) => (
            <th className="border-b border-[var(--border)] px-2.5 py-1.5">
              {children}
            </th>
          ),
          td: ({ children }) => (
            <td className="border-b border-[var(--border)] px-2.5 py-1.5">
              {children}
            </td>
          ),
          a: ({ href, children }) => {
            if (!isSafeHref(href)) {
              return <span>{children}</span>;
            }
            return (
              <a
                href={href}
                target="_blank"
                rel="noopener noreferrer nofollow"
                className="font-medium text-[var(--brand)] underline underline-offset-2"
              >
                {children}
              </a>
            );
          },
          img: ({ alt }) => (
            <span className="inline-block rounded bg-stone-100 px-1.5 py-0.5 text-xs text-[var(--ink-muted)]">
              [image: {alt || "blocked"}]
            </span>
          ),
        }}
      >
        {content}
      </ReactMarkdown>
    </div>
  );
}

const STARTER_PROMPTS = [
  "Something nice under ₹400",
  "Show me top-rated open restaurants near me",
  "I want mild comfort food delivered fast",
  "Preview my order",
];

export function ChatPane({
  userId,
  userName,
  userCity,
  userDiet,
  preferencesRefreshKey = 0,
  queuedPrompt,
  onQueuedPromptConsumed,
  onCartMutated,
  onOrderPlaced,
}: ChatPaneProps) {
  const [input, setInput] = useState("");
  const [speechSupported, setSpeechSupported] = useState(false);
  const [listening, setListening] = useState(false);
  const [hydrated, setHydrated] = useState(false);
  const scrollEndRef = useRef<HTMLDivElement | null>(null);
  const textareaRef = useRef<HTMLTextAreaElement | null>(null);
  const recognitionRef = useRef<{ stop: () => void } | null>(null);

  const syncedToolCallsRef = useRef<Set<string>>(new Set());
  const notifiedOrdersRef = useRef<Set<string>>(new Set());
  const lastQueuedIdRef = useRef<number | null>(null);

  const storageKey = userId ? `twiggy_genie_chat_${userId}` : null;

  const transport = useMemo(
    () => new DefaultChatTransport({ api: "/api/chat" }),
    []
  );

  const { messages, setMessages, sendMessage, status, error, stop, regenerate } =
    useChat({
      transport,
    });

  const isBusy = status === "submitted" || status === "streaming";

  // Detect browser Web Speech API support (Voice Ordering bonus — $0 cost)
  useEffect(() => {
    const win = window as unknown as Record<string, unknown>;
    setSpeechSupported(
      Boolean(win.SpeechRecognition || win.webkitSpeechRecognition)
    );
    return () => {
      recognitionRef.current?.stop();
    };
  }, []);

  // Restore persisted chat history per user on mount (survives refresh & page navigation)
  useEffect(() => {
    if (!storageKey) {
      setHydrated(true);
      return;
    }
    try {
      const saved = window.localStorage.getItem(storageKey);
      if (saved) {
        const parsed = JSON.parse(saved) as UIMessage[];
        if (Array.isArray(parsed) && parsed.length > 0) {
          setMessages(parsed);
        }
      }
    } catch {
      // ignore corrupted storage
    } finally {
      setHydrated(true);
    }
  }, [storageKey, setMessages]);

  // Save chat history whenever messages update
  useEffect(() => {
    if (!hydrated || !storageKey) return;
    try {
      if (messages.length === 0) {
        window.localStorage.removeItem(storageKey);
      } else {
        window.localStorage.setItem(storageKey, JSON.stringify(messages.slice(-40)));
      }
    } catch {
      // ignore quota errors
    }
  }, [messages, hydrated, storageKey]);

  function handleClearChat() {
    if (isBusy) stop();
    setMessages([]);
    if (storageKey) {
      try {
        window.localStorage.removeItem(storageKey);
      } catch {
        // ignore
      }
    }
  }

  function handleToggleVoice() {
    if (listening) {
      recognitionRef.current?.stop();
      setListening(false);
      return;
    }
    const win = window as unknown as Record<
      string,
      new () => {
        lang: string;
        interimResults: boolean;
        maxAlternatives: number;
        onresult: ((e: { results: ArrayLike<ArrayLike<{ transcript: string }>> }) => void) | null;
        onerror: (() => void) | null;
        onend: (() => void) | null;
        start: () => void;
        stop: () => void;
      }
    >;
    const SpeechRec = win.SpeechRecognition || win.webkitSpeechRecognition;
    if (!SpeechRec) return;

    const rec = new SpeechRec();
    rec.lang = "en-IN";
    rec.interimResults = false;
    rec.maxAlternatives = 1;
    rec.onresult = (event) => {
      const transcript = event.results?.[0]?.[0]?.transcript?.trim();
      if (transcript) {
        setInput((prev) => (prev ? `${prev} ${transcript}` : transcript));
      }
    };
    rec.onerror = () => setListening(false);
    rec.onend = () => setListening(false);
    recognitionRef.current = rec;
    setListening(true);
    try {
      rec.start();
    } catch {
      setListening(false);
    }
  }

  // Auto-scroll smoothly as messages stream in
  useEffect(() => {
    scrollEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, status]);

  // Handle externally queued prompts (UsualChips, LiveCartPanel Preview Order)
  useEffect(() => {
    if (!queuedPrompt) return;
    if (lastQueuedIdRef.current === queuedPrompt.id) return;
    if (isBusy) return;

    lastQueuedIdRef.current = queuedPrompt.id;
    sendMessage({ text: queuedPrompt.text });
    onQueuedPromptConsumed?.();
  }, [queuedPrompt, isBusy, sendMessage, onQueuedPromptConsumed]);

  // Trigger LiveCartPanel refresh & Active Orders update when mutating tools finish
  useEffect(() => {
    let cartChanged = false;

    for (const msg of messages) {
      if (msg.role !== "assistant" || !Array.isArray(msg.parts)) continue;

      for (const rawPart of msg.parts) {
        const part = normalizeToolPart(
          rawPart as unknown as Record<string, unknown>
        );
        if (!part) continue;

        const isFinished =
          part.state === "output-available" || part.state === "output-error";
        if (!isFinished) continue;

        if (!syncedToolCallsRef.current.has(part.toolCallId)) {
          syncedToolCallsRef.current.add(part.toolCallId);
          if (MUTATING_CART_TOOLS.has(part.toolName)) {
            cartChanged = true;
          }
        }

        if (part.toolName === "place_order" && part.state === "output-available") {
          const orderId = extractPlacedOrderId(part.output);
          if (orderId && !notifiedOrdersRef.current.has(orderId)) {
            notifiedOrdersRef.current.add(orderId);
            onOrderPlaced(orderId);
          }
        }
      }
    }

    if (cartChanged) {
      onCartMutated();
    }
  }, [messages, onCartMutated, onOrderPlaced]);

  function handleSubmit(e?: FormEvent) {
    e?.preventDefault();
    const trimmed = input.trim();
    if (!trimmed || isBusy) return;
    setInput("");
    if (textareaRef.current) {
      textareaRef.current.style.height = "auto";
    }
    sendMessage({ text: trimmed });
  }

  function handleSendPrompt(prompt: string) {
    const trimmed = prompt.trim();
    if (!trimmed || isBusy) return;
    sendMessage({ text: trimmed });
  }

  function renderMessage(message: UIMessage) {
    const isUser = message.role === "user";
    const parts = Array.isArray(message.parts) ? message.parts : [];

    const textParts: string[] = [];
    const toolParts: NormalizedToolPart[] = [];
    const placedOrderIds: string[] = [];

    for (const rawPart of parts) {
      const partObj = rawPart as unknown as Record<string, unknown>;
      if (partObj.type === "text" && typeof partObj.text === "string") {
        textParts.push(partObj.text);
        continue;
      }

      const normalized = normalizeToolPart(partObj);
      if (normalized) {
        toolParts.push(normalized);
        if (
          normalized.toolName === "place_order" &&
          normalized.state === "output-available"
        ) {
          const oid = extractPlacedOrderId(normalized.output);
          if (oid && !placedOrderIds.includes(oid)) {
            placedOrderIds.push(oid);
          }
        }
      }
    }

    const combinedText = textParts.join("\n").trim();

    if (isUser) {
      return (
        <div key={message.id} className="flex justify-end gap-2.5">
          <div className="max-w-[82%] rounded-2xl rounded-tr-sm bg-[var(--ink)] px-4 py-2.5 text-sm leading-relaxed text-white shadow-sm sm:max-w-[75%]">
            <p className="whitespace-pre-wrap">{combinedText}</p>
          </div>
          <div className="mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-stone-200 text-stone-700">
            <UserIcon className="h-3.5 w-3.5" />
          </div>
        </div>
      );
    }

    return (
      <div key={message.id} className="flex items-start gap-2.5">
        <div className="mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-[var(--brand)] text-white shadow-sm">
          <Bot className="h-4 w-4" />
        </div>

        <div className="min-w-0 max-w-[88%] flex-1 space-y-2 sm:max-w-[84%]">
          {/* G1 Collapsible tool-call trace cards */}
          {toolParts.length > 0 && (
            <div className="space-y-1.5">
              {toolParts.map((tp) => (
                <ToolCallTrace
                  key={tp.toolCallId}
                  toolCallId={tp.toolCallId}
                  toolName={tp.toolName}
                  state={tp.state}
                  args={tp.args}
                  output={tp.output}
                  errorText={tp.errorText}
                />
              ))}
            </div>
          )}

          {/* Safe markdown assistant reply */}
          {combinedText && (
            <div className="rounded-2xl rounded-tl-sm border border-[var(--border)] bg-white px-4 py-3 shadow-sm">
              <SafeMarkdown content={combinedText} />
            </div>
          )}

          {/* G3 Inline LiveOrderTracker triggered by successful place_order */}
          {placedOrderIds.length > 0 && (
            <div className="space-y-2 pt-1">
              {placedOrderIds.map((orderId) => (
                <LiveOrderTracker
                  key={orderId}
                  orderId={orderId}
                  compact
                />
              ))}
            </div>
          )}
        </div>
      </div>
    );
  }

  return (
    <div className="flex min-h-0 flex-1 flex-col bg-[var(--bg)]">
      {/* Scrollable conversation stream */}
      <div className="flex-1 overflow-y-auto px-4 py-5 sm:px-6">
        <div className="mx-auto max-w-3xl space-y-5">
          {messages.length === 0 ? (
            <div className="py-10 text-center sm:py-16">
              <div className="mx-auto flex h-14 w-14 items-center justify-center rounded-2xl bg-[var(--brand-soft)] text-[var(--brand)] shadow-sm">
                <Sparkles className="h-7 w-7" />
              </div>
              <h1 className="mt-4 text-xl font-bold tracking-tight text-[var(--ink)] sm:text-2xl">
                Hey{userName ? `, ${userName.split(" ")[0]}` : ""}! What are you
                craving?
              </h1>
              <p className="mx-auto mt-2 max-w-md text-sm text-[var(--ink-muted)]">
                Ordering safely in{" "}
                <span className="font-medium text-[var(--ink)]">
                  {userCity || "your city"}
                </span>
                {userDiet ? (
                  <>
                    {" "}
                    with{" "}
                    <span className="font-medium text-[var(--ink)]">
                      {userDiet}
                    </span>{" "}
                    &amp; allergen guardrails enforced on every tool call.
                  </>
                ) : (
                  " with diet, allergen, and budget guardrails."
                )}
              </p>

              <div className="mt-6 flex flex-wrap justify-center gap-2">
                {STARTER_PROMPTS.map((prompt) => (
                  <button
                    key={prompt}
                    type="button"
                    onClick={() => handleSendPrompt(prompt)}
                    className="rounded-full border border-[var(--border)] bg-white px-3.5 py-2 text-xs font-medium text-[var(--ink)] shadow-sm transition-colors hover:border-[var(--brand)] hover:bg-[var(--brand-soft)] hover:text-[var(--brand)]"
                  >
                    {prompt}
                  </button>
                ))}
              </div>

              <div className="mt-6 inline-flex items-center gap-1.5 rounded-full border border-emerald-200 bg-emerald-50 px-3 py-1 text-[11px] font-medium text-emerald-700">
                <ShieldCheck className="h-3.5 w-3.5" />
                Orders always preview first &amp; require your explicit &ldquo;yes&rdquo;
              </div>
            </div>
          ) : (
            messages.map(renderMessage)
          )}

          {/* Streaming indicator */}
          {isBusy && (
            <div className="flex items-center gap-2.5 text-xs text-[var(--ink-muted)]">
              <div className="flex h-7 w-7 items-center justify-center rounded-full bg-[var(--brand-soft)] text-[var(--brand)]">
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
              </div>
              <span>
                {status === "submitted"
                  ? "Genie is checking your request…"
                  : "Genie is responding…"}
              </span>
            </div>
          )}

          {/* Error banner with Retry */}
          {error && (
            <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-xs text-rose-800">
              <div className="flex items-center gap-2">
                <AlertCircle className="h-4 w-4 shrink-0 text-rose-600" />
                <span>
                  {(() => {
                    const msg = error.message || "";
                    const lower = msg.toLowerCase();
                    if (
                      lower.includes("tokens per minute") ||
                      lower.includes("request too large") ||
                      lower.includes("rate limit") ||
                      lower.includes("429")
                    ) {
                      return "Genie is catching its breath for a few seconds — please tap Retry.";
                    }
                    if (
                      lower.includes("<!doctype html") ||
                      lower.includes("<html")
                    ) {
                      return "The server is waking up — wait a few seconds and tap Retry.";
                    }
                    return msg || "Something went wrong while talking to Genie.";
                  })()}
                </span>
              </div>
              <button
                type="button"
                onClick={() => regenerate()}
                className="inline-flex items-center gap-1 rounded-lg border border-rose-300 bg-white px-2.5 py-1 font-medium text-rose-700 hover:bg-rose-100"
              >
                <RefreshCw className="h-3 w-3" />
                Retry
              </button>
            </div>
          )}

          <div ref={scrollEndRef} />
        </div>
      </div>

      {/* Composer + G2 UsualChips */}
      <div className="border-t border-[var(--border)] bg-white px-4 py-3 sm:px-6">
        <div className="mx-auto max-w-3xl">
          <UsualChips
            onSelectPrompt={handleSendPrompt}
            disabled={isBusy}
            refreshKey={preferencesRefreshKey}
          />

          <form
            onSubmit={handleSubmit}
            className="flex items-end gap-2 rounded-2xl border border-[#d6d3d1] bg-white p-1.5 shadow-sm focus-within:border-[var(--brand)] focus-within:ring-2 focus-within:ring-orange-100"
          >
            <textarea
              ref={textareaRef}
              rows={1}
              value={input}
              onChange={(e) => {
                setInput(e.target.value);
                e.target.style.height = "auto";
                e.target.style.height = `${Math.min(e.target.scrollHeight, 140)}px`;
              }}
              onKeyDown={(e) => {
                if (e.key === "Enter" && !e.shiftKey) {
                  e.preventDefault();
                  handleSubmit();
                }
              }}
              placeholder={
                listening
                  ? "Listening… speak your craving!"
                  : "Ask Genie for food (English or Hinglish), edit cart, or say yes…"
              }
              className="max-h-36 min-h-[40px] flex-1 resize-none bg-transparent px-3 py-2 text-sm text-[var(--ink)] placeholder:text-stone-400 focus:outline-none"
            />

            {speechSupported && !isBusy && (
              <button
                type="button"
                onClick={handleToggleVoice}
                className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-xl transition-colors ${
                  listening
                    ? "bg-rose-600 text-white animate-pulse"
                    : "border border-[var(--border)] bg-stone-50 text-stone-600 hover:bg-stone-100"
                }`}
                aria-label={listening ? "Stop voice input" : "Voice order"}
                title={listening ? "Stop listening" : "Speak your order (Voice)"}
              >
                {listening ? (
                  <MicOff className="h-4 w-4" />
                ) : (
                  <Mic className="h-4 w-4" />
                )}
              </button>
            )}

            {isBusy ? (
              <button
                type="button"
                onClick={() => stop()}
                className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-stone-800 text-white transition-colors hover:bg-stone-900"
                aria-label="Stop generating"
                title="Stop"
              >
                <Square className="h-3.5 w-3.5 fill-current" />
              </button>
            ) : (
              <button
                type="submit"
                disabled={!input.trim()}
                className="btn-primary flex h-9 w-9 shrink-0 items-center justify-center rounded-xl"
                aria-label="Send message"
                title="Send"
              >
                <ArrowUp className="h-4 w-4" />
              </button>
            )}
          </form>

          <div className="mt-1.5 flex items-center justify-between px-1 text-[10px] text-stone-400">
            <span>
              Dietary &amp; allergen rules are enforced on the server. Untrusted
              restaurant text is sanitized.
            </span>
            {messages.length > 0 && (
              <button
                type="button"
                onClick={handleClearChat}
                className="inline-flex shrink-0 items-center gap-1 font-medium text-stone-500 hover:text-[var(--brand)]"
                title="Start a fresh conversation"
              >
                <RotateCcw className="h-3 w-3" />
                New chat
              </button>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
