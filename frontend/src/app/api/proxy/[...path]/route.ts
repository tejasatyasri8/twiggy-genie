import { NextRequest, NextResponse } from "next/server";
import { getBackendApiUrl, readAuthCookie } from "@/lib/auth-cookie";

export const dynamic = "force-dynamic";

const ALLOWED_EXACT_OR_PREFIX = [
  "profile",
  "restaurants",
  "cart",
  "orders",
] as const;

type RouteContext = {
  params: Promise<{ path: string[] }>;
};

function hasDangerousRawPath(pathname: string): boolean {
  const marker = "/api/proxy/";
  const idx = pathname.indexOf(marker);
  const rawSuffix = idx === -1 ? pathname : pathname.slice(idx + marker.length);
  const lower = rawSuffix.toLowerCase();

  // Reject encoded dots, slashes, backslashes, null bytes, or raw traversal.
  return (
    lower.includes("..") ||
    lower.includes("\\") ||
    lower.includes("%2e") ||
    lower.includes("%2f") ||
    lower.includes("%5c") ||
    lower.includes("%00")
  );
}

function isAllowedProxyPath(segments: string[]): boolean {
  if (segments.length === 0) return false;

  for (const seg of segments) {
    if (
      !seg ||
      seg === "." ||
      seg === ".." ||
      seg.includes("/") ||
      seg.includes("\\") ||
      seg.includes("\0")
    ) {
      return false;
    }
  }

  const root = segments[0];
  if (
    !ALLOWED_EXACT_OR_PREFIX.includes(
      root as (typeof ALLOWED_EXACT_OR_PREFIX)[number]
    )
  ) {
    return false;
  }

  // Strictly restrict `profile` subpaths to `profile` or `profile/preferences`.
  if (root === "profile") {
    return (
      segments.length === 1 ||
      (segments.length === 2 && segments[1] === "preferences")
    );
  }

  // Disallow proxying SSE stream through REST proxy; clients must use /api/orders/[id]/stream.
  if (root === "orders" && segments.includes("stream")) {
    return false;
  }

  return true;
}

async function handleProxy(req: NextRequest, context: RouteContext) {
  if (hasDangerousRawPath(req.nextUrl.pathname)) {
    return NextResponse.json({ detail: "Forbidden path" }, { status: 403 });
  }

  const { path } = await context.params;
  if (!isAllowedProxyPath(path)) {
    return NextResponse.json(
      { detail: "Path not allowed through proxy." },
      { status: 403 }
    );
  }

  const token = await readAuthCookie(req);
  if (!token) {
    return NextResponse.json({ detail: "Not authenticated" }, { status: 401 });
  }

  const encodedPath = path.map((seg) => encodeURIComponent(seg)).join("/");
  const search = req.nextUrl.search || "";
  const upstreamUrl = `${getBackendApiUrl()}/api/${encodedPath}${search}`;

  const method = req.method.toUpperCase();
  const headers: Record<string, string> = {
    Authorization: `Bearer ${token}`,
    Accept: "application/json",
  };

  let body: string | undefined;
  if (method !== "GET" && method !== "HEAD") {
    const rawBody = await req.text();
    if (rawBody.length > 0) {
      body = rawBody;
      headers["Content-Type"] =
        req.headers.get("content-type") || "application/json";
    }
  }

  try {
    const upstream = await fetch(upstreamUrl, {
      method,
      headers,
      body,
      cache: "no-store",
      signal: req.signal,
    });

    const contentType = upstream.headers.get("content-type") || "";
    const text = await upstream.text();

    if (upstream.status === 204 || !text) {
      return new NextResponse(null, { status: upstream.status });
    }

    if (contentType.includes("application/json")) {
      try {
        const json = JSON.parse(text);
        return NextResponse.json(json, { status: upstream.status });
      } catch {
        // Fall through to raw text response
      }
    }

    const lower = text.trimStart().slice(0, 200).toLowerCase();
    if (!upstream.ok && (lower.startsWith("<!doctype html") || lower.startsWith("<html"))) {
      const msg =
        upstream.status === 502 || upstream.status === 503 || upstream.status === 504
          ? "The server is waking up — please wait a few seconds and try again."
          : `Backend service returned an unexpected error (HTTP ${upstream.status}). Please try again.`;
      return NextResponse.json({ detail: msg }, { status: upstream.status });
    }

    return new NextResponse(text, {
      status: upstream.status,
      headers: {
        "Content-Type": contentType || "text/plain; charset=utf-8",
      },
    });
  } catch {
    return NextResponse.json(
      { detail: "Unable to reach backend API service." },
      { status: 502 }
    );
  }
}

export const GET = handleProxy;
export const POST = handleProxy;
export const PUT = handleProxy;
export const PATCH = handleProxy;
export const DELETE = handleProxy;
