import { NextRequest, NextResponse } from "next/server";
import {
  clearAuthCookie,
  DEFAULT_COOKIE_MAX_AGE_SECONDS,
  getBackendApiUrl,
  readAuthCookie,
  setAuthCookie,
} from "@/lib/auth-cookie";

export const dynamic = "force-dynamic";

type RouteContext = {
  params: Promise<{ path: string[] }>;
};

async function safeParseJson(res: Response): Promise<unknown> {
  const text = await res.text();
  if (!text) return null;
  try {
    return JSON.parse(text);
  } catch {
    if (res.status === 502 || res.status === 503 || res.status === 504) {
      return {
        detail: "The server is waking up — please wait a few seconds and try again.",
      };
    }
    const lower = text.trimStart().slice(0, 200).toLowerCase();
    if (lower.startsWith("<!doctype html") || lower.startsWith("<html") || text.length > 400) {
      return {
        detail: `Authentication service returned an unexpected error (HTTP ${res.status}). Please try again.`,
      };
    }
    return { detail: text.trim() };
  }
}

export async function GET(req: NextRequest, context: RouteContext) {
  const { path } = await context.params;
  const action = path.join("/");

  if (action !== "me") {
    return NextResponse.json({ detail: "Not found" }, { status: 404 });
  }

  const token = await readAuthCookie(req);
  if (!token) {
    return NextResponse.json({ detail: "Not authenticated" }, { status: 401 });
  }

  try {
    const upstream = await fetch(`${getBackendApiUrl()}/api/auth/me`, {
      method: "GET",
      headers: {
        Authorization: `Bearer ${token}`,
        Accept: "application/json",
      },
      cache: "no-store",
    });

    const data = await safeParseJson(upstream);
    if (!upstream.ok) {
      const res = NextResponse.json(
        data ?? { detail: "Unauthorized" },
        { status: upstream.status }
      );
      if (upstream.status === 401) {
        clearAuthCookie(res);
      }
      return res;
    }

    return NextResponse.json({ user: data }, { status: 200 });
  } catch {
    return NextResponse.json(
      { detail: "Unable to reach authentication service." },
      { status: 502 }
    );
  }
}

export async function POST(req: NextRequest, context: RouteContext) {
  const { path } = await context.params;
  const action = path.join("/");

  if (action === "logout") {
    const res = NextResponse.json({ ok: true }, { status: 200 });
    clearAuthCookie(res);
    return res;
  }

  if (action !== "login" && action !== "signup") {
    return NextResponse.json({ detail: "Not found" }, { status: 404 });
  }

  let body: string;
  try {
    body = await req.text();
  } catch {
    return NextResponse.json({ detail: "Invalid request body" }, { status: 400 });
  }

  try {
    const upstream = await fetch(`${getBackendApiUrl()}/api/auth/${action}`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Accept: "application/json",
      },
      body,
      cache: "no-store",
    });

    const data = (await safeParseJson(upstream)) as Record<string, unknown> | null;
    if (!upstream.ok) {
      return NextResponse.json(
        data ?? { detail: "Authentication failed." },
        { status: upstream.status }
      );
    }

    const token = typeof data?.token === "string" ? data.token : null;
    const user = data?.user ?? null;
    if (!token || !user) {
      return NextResponse.json(
        { detail: "Invalid response from authentication service." },
        { status: 502 }
      );
    }

    // Return ONLY `{ user }` to browser JS — never expose the raw JWT.
    const res = NextResponse.json(
      { user },
      { status: action === "signup" ? 201 : 200 }
    );
    setAuthCookie(res, token, DEFAULT_COOKIE_MAX_AGE_SECONDS);
    return res;
  } catch {
    return NextResponse.json(
      { detail: "Unable to reach authentication service." },
      { status: 502 }
    );
  }
}
