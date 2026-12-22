// Next.js 16 renamed middleware.ts to proxy.ts: locale routing (next-intl) + a session gate.
import { type NextRequest, NextResponse } from "next/server";
import createMiddleware from "next-intl/middleware";
import { SESSION_COOKIE } from "./lib/constants";
import { keepInternal } from "./lib/keep-internal";
import { routing } from "./i18n/routing";

const intl = createMiddleware(routing);

/** Pages that need "Sign in with Resana" (paths without the locale prefix). */
const PROTECTED = [/^\/(requests|packages|settings|reports|wallet|me|console)(\/|$)/];

export default function proxy(request: NextRequest) {
  const { pathname, search } = request.nextUrl;
  const bare = pathname.replace(/^\/(fa|en)(?=\/|$)/, "") || "/";
  // Private headers are supplied here, never taken from the browser. A stale
  // access cookie can survive until the API handles a nested page request.
  request.headers.delete("x-resana-return-to");
  if (PROTECTED.some((pattern) => pattern.test(bare))) {
    const query = new URLSearchParams(search);
    query.delete("_rsc");
    const destination = pathname + (query.size ? "?" + query.toString() : "");
    if (!request.cookies.has(SESSION_COOKIE)) {
      const login = new URL("/api/auth/refresh", request.url);
      login.searchParams.set("returnTo", destination);
      // Never replay a submitted form on the sign-in endpoint.
      return NextResponse.redirect(login, request.method === "GET" || request.method === "HEAD" ? 307 : 303);
    }
    request.headers.set("x-resana-return-to", destination);
  }
  return keepInternal(intl(request), request);
}

export const config = {
  matcher: ["/", "/((?!api|_next|_vercel|.*\\..*).*)"],
};
