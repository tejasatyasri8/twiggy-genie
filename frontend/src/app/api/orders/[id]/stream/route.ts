import { NextRequest } from "next/server";
import { getBackendApiUrl, readAuthCookie } from "@/lib/auth-cookie";

export const dynamic = "force-dynamic";
export const runtime = "nodejs";

type RouteContext = {
  params: Promise<{ id: string }>;
};

function isValidOrderId(id: string): boolean {
  if (!id || id.length > 64) return false;
  const lower = id.toLowerCase();
  return !(
    id.includes("..") ||
    id.includes("/") ||
    id.includes("\\") ||
    lower.includes("%2e") ||
    lower.includes("%2f") ||
    lower.includes("%5c")
  );
}

export async function GET(req: NextRequest, context: RouteContext) {
  const { id } = await context.params;
  if (!isValidOrderId(id)) {
    return new Response(JSON.stringify({ detail: "Invalid order ID" }), {
      status: 400,
      headers: { "Content-Type": "application/json" },
    });
  }

  const token = await readAuthCookie(req);
  if (!token) {
    return new Response(JSON.stringify({ detail: "Not authenticated" }), {
      status: 401,
      headers: { "Content-Type": "application/json" },
    });
  }

  const upstreamUrl = `${getBackendApiUrl()}/api/orders/${encodeURIComponent(
    id
  )}/stream`;

  try {
    const upstream = await fetch(upstreamUrl, {
      method: "GET",
      headers: {
        Authorization: `Bearer ${token}`,
        Accept: "text/event-stream",
      },
      cache: "no-store",
      signal: req.signal,
    });

    if (!upstream.ok || !upstream.body) {
      const errorText = await upstream.text().catch(() => "");
      return new Response(
        errorText || JSON.stringify({ detail: "Unable to open order stream." }),
        {
          status: upstream.ok ? 502 : upstream.status,
          headers: {
            "Content-Type":
              upstream.headers.get("content-type") || "application/json",
            "Cache-Control": "no-cache, no-store",
          },
        }
      );
    }

    return new Response(upstream.body, {
      status: 200,
      headers: {
        "Content-Type": "text/event-stream; charset=utf-8",
        "Cache-Control": "no-cache, no-store, no-transform",
        Connection: "keep-alive",
        "X-Accel-Buffering": "no",
      },
    });
  } catch (err) {
    if (req.signal.aborted) {
      return new Response(null, { status: 499 });
    }
    const message =
      err instanceof Error && err.name === "AbortError"
        ? "Stream closed"
        : "Unable to connect to order stream.";
    return new Response(JSON.stringify({ detail: message }), {
      status: 502,
      headers: { "Content-Type": "application/json" },
    });
  }
}
