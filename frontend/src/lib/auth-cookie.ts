import { cookies } from "next/headers";
import type { NextRequest, NextResponse } from "next/server";

export const AUTH_COOKIE_NAME =
  process.env.AUTH_COOKIE_NAME?.trim() || "twiggy_session";

export const DEFAULT_COOKIE_MAX_AGE_SECONDS = 60 * 60 * 24; // 24 hours

export function getBackendApiUrl(): string {
  return (process.env.BACKEND_API_URL?.trim() || "http://localhost:8000").replace(
    /\/+$/,
    ""
  );
}

export function isSecureCookieEnv(): boolean {
  return process.env.NODE_ENV === "production";
}

function parseCookieHeader(header: string, name: string): string | null {
  const parts = header.split(";");
  for (const part of parts) {
    const eqIndex = part.indexOf("=");
    if (eqIndex === -1) continue;
    const key = part.slice(0, eqIndex).trim();
    if (key === name) {
      const rawVal = part.slice(eqIndex + 1).trim();
      if (!rawVal) return null;
      try {
        return decodeURIComponent(rawVal);
      } catch {
        return rawVal;
      }
    }
  }
  return null;
}

/**
 * Shared server-side helper to read the HttpOnly session JWT cookie.
 * Safe to reuse in `/api/chat` (MOD-09), BFF proxy routes, and Server Components.
 */
export async function readAuthCookie(
  req?: Request | NextRequest
): Promise<string | null> {
  if (req) {
    if ("cookies" in req && typeof req.cookies?.get === "function") {
      const fromNext = req.cookies.get(AUTH_COOKIE_NAME)?.value;
      if (fromNext) return fromNext;
    }
    const cookieHeader = req.headers.get("cookie");
    if (!cookieHeader) return null;
    return parseCookieHeader(cookieHeader, AUTH_COOKIE_NAME);
  }

  const cookieStore = await cookies();
  return cookieStore.get(AUTH_COOKIE_NAME)?.value ?? null;
}

export function setAuthCookie(
  res: NextResponse,
  token: string,
  maxAgeSeconds: number = DEFAULT_COOKIE_MAX_AGE_SECONDS
): void {
  res.cookies.set({
    name: AUTH_COOKIE_NAME,
    value: token,
    httpOnly: true,
    sameSite: "lax",
    path: "/",
    secure: isSecureCookieEnv(),
    maxAge: maxAgeSeconds,
  });
}

export function clearAuthCookie(res: NextResponse): void {
  res.cookies.set({
    name: AUTH_COOKIE_NAME,
    value: "",
    httpOnly: true,
    sameSite: "lax",
    path: "/",
    secure: isSecureCookieEnv(),
    maxAge: 0,
  });
}
