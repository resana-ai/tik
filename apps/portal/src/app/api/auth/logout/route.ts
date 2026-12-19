import { type NextRequest, NextResponse } from "next/server";
import { SESSION_COOKIE } from "@/lib/constants";
import { clearPortalCookies, logoutTarget } from "@/lib/logout";

/** An anonymous verification link must never sign a different person out of Core. */
export async function POST(request: NextRequest) {
  const target = logoutTarget(request.headers.get("origin"), Boolean(request.cookies.get(SESSION_COOKIE)?.value));
  if (!target) {
    return NextResponse.json({ error: "forbidden" }, { status: 403 });
  }
  const response = NextResponse.redirect(target, { status: 303 });
  response.headers.set("Cache-Control", "no-store");
  clearPortalCookies(response.cookies);
  return response;
}
