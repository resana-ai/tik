// Locale routing (next-intl). The portal has no gate of its own: a link's token and a one-time code are the proof,
// and the pages that need a signed-in candidate send them to sign in themselves.
import type { NextRequest } from "next/server";
import createMiddleware from "next-intl/middleware";
import { FLOW_COOKIE, NATIVE_FORM_HEADER, SESSION_COOKIE } from "./lib/constants";
import { keepInternal } from "./lib/keep-internal";
import { routing } from "./i18n/routing";

const intl = createMiddleware(routing);

export default function proxy(request: NextRequest) {
  // Pass just a boolean. Neither a private path nor a token belongs in a header.
  const invite = /^\/(?:en\/|fa\/)?[cer]\/[A-Za-z0-9_-]{10,200}(?:\/|$)/.test(request.nextUrl.pathname);
  const signOut = request.cookies.has(SESSION_COOKIE) || request.cookies.has(FLOW_COOKIE);
  request.headers.set(NATIVE_FORM_HEADER, invite || signOut ? "1" : "0");
  return keepInternal(intl(request), request);
}

export const config = {
  matcher: ["/", "/((?!api|_next|_vercel|.*\\..*).*)"],
};
