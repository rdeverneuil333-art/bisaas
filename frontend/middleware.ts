import { NextResponse } from "next/server";
import type { NextRequest } from "next/server";
import { isTokenValid } from "@/lib/jwtUtils";

const ACCESS_COOKIE = "ccaas_access_token";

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
