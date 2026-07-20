import { NextResponse } from "next/server";
import type { NextRequest } from "next/server";

const ACCESS_COOKIE = "ccaas_access_token";

function decodeJwtExp(token: string): number | null {
  try {
    const parts = token.split(".");
    if (parts.length < 2) return null;
    const payload = parts[1].replace(/-/g, "+").replace(/_/g, "/");
    const padded = payload + "=".repeat((4 - (payload.length % 4)) % 4);
    const json = JSON.parse(atob(padded)) as { exp?: number };
    return typeof json.exp === "number" ? json.exp : null;
  } catch {
    return null;
  }
}

function isTokenValid(token: string | undefined | null): boolean {
  if (!token) return false;
  const exp = decodeJwtExp(token);
  if (exp === null) return true;
  return exp * 1000 > Date.now();
}

export function middleware(request: NextRequest) {
  const { pathname } = request.nextUrl;

  // /wallboard and /dashboards/* handle authentication client-side.
  if (pathname.startsWith("/dashboards/")) {
    return NextResponse.next();
  }

  if (pathname.startsWith("/dashboard") || pathname.startsWith("/admin")) {
    const token = request.cookies.get(ACCESS_COOKIE)?.value;

    if (!token || !isTokenValid(token)) {
      const loginUrl = new URL("/login", request.url);
      if (token && !isTokenValid(token)) {
        loginUrl.searchParams.set("reason", "session_expired");
      }
      return NextResponse.redirect(loginUrl);
    }
  }

  return NextResponse.next();
}

export const config = {
  matcher: ["/dashboard/:path*", "/admin/:path*"],
};
