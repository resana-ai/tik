import { type NextRequest, NextResponse } from "next/server";
import { OIDC_COOKIE, SESSION_COOKIE } from "@/lib/constants";
import { env } from "@/lib/env";
import { discover, readTokens, unseal } from "@/lib/oidc";
import { failedLogin } from "@/lib/sign-in-retry";

interface Pending {
  state: string;
  verifier: string;
  returnTo: string;
}

export async function GET(request: NextRequest) {
  const { APP_URL, OIDC_CLIENT_ID } = env();
  const pending = await unseal<Pending>(request.cookies.get(OIDC_COOKIE)?.value);
  const code = request.nextUrl.searchParams.get("code");
  if (!pending || !code || request.nextUrl.searchParams.get("state") !== pending.state) {
    return failedLogin(pending?.returnTo);
  }

  const found = await discover().catch(() => undefined);
  if (!found) return failedLogin(pending.returnTo);
  const body = new URLSearchParams({
    grant_type: "authorization_code",
    code,
    redirect_uri: `${APP_URL}/api/auth/callback`,
    client_id: OIDC_CLIENT_ID,
    code_verifier: pending.verifier,
  });
  const tokenResponse = await fetch(found.token_endpoint, {
    method: "POST",
    body,
    cache: "no-store",
    signal: AbortSignal.timeout(10_000),
  }).catch(() => undefined);
  if (!tokenResponse?.ok) return failedLogin(pending.returnTo);
  const tokens = await readTokens(tokenResponse).catch(() => undefined);
  if (!tokens) return failedLogin(pending.returnTo);

  const response = NextResponse.redirect(new URL(pending.returnTo, APP_URL));
  response.cookies.set(SESSION_COOKIE, tokens.access_token, {
    httpOnly: true,
    secure: APP_URL.startsWith("https://"),
    sameSite: "lax",
    path: "/",
    maxAge: tokens.expires_in ?? 3600,
  });
  response.cookies.delete({ name: OIDC_COOKIE, path: "/api/auth" });
  return response;
}
